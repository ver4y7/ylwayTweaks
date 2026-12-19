# -*- coding: utf-8 -*-
"""
Async (Fixed Background Engine for Android 8–16 & exteraGram 13.4.6).
Fixes:
- No more System.gc() stalls during background memory trim
- Gentle ImageLoader trim only when system lowMemory or RSS threshold exceeded
- Explicit screen-off pause blocking (old Async skipped !byScreen!)
- Doze whitelist live status check + quick system battery settings button
- Graceful Android 15/16 FGS timeout handling
"""
import time

from android_utils import log, run_on_ui_thread
from base_plugin import AppEvent, MethodHook
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue
from hook_utils import find_class
from java.lang import Boolean as JBoolean
from ui.bulletin import BulletinHelper

from ..i18n import get_lang, tr

PING_INTERVALS = [60, 120, 180, 300]
TRIM_DELAYS = [30, 45, 60, 120]

MOD_ID = "async"
ENABLED_KEY = "mod_async_enabled"
SECTION = "bg"
TITLE_KEY = "t_async_title"
DESC_KEY = "t_async_desc"

_hooks = []


class _AppPausedHook(MethodHook):
    def __init__(self, svc):
        self.svc = svc

    def before_hooked_method(self, param):
        try:
            if self.svc.shouldBlockAppPaused(bool(param.args[0]), bool(param.args[1])):
                param.args[0] = JBoolean(False)
        except Exception:
            pass


class _SvcLifecycleHook(MethodHook):
    def __init__(self, svc):
        self.svc = svc

    def before_hooked_method(self, param):
        try:
            self.svc.onServiceLifecycleHook(param.thisObject)
        except Exception:
            pass


class _SvcDestroyHook(MethodHook):
    def __init__(self, svc):
        self.svc = svc

    def after_hooked_method(self, param):
        try:
            self.svc.onServiceDestroyed(param.thisObject)
        except Exception:
            pass


class _SvcTimeoutHook(MethodHook):
    def __init__(self, svc):
        self.svc = svc

    def after_hooked_method(self, param):
        try:
            self.svc.onServiceTimeout(param.thisObject)
        except Exception:
            pass


class _StartPushHook(MethodHook):
    def __init__(self, svc):
        self.svc = svc

    def replace_hooked_method(self, param):
        try:
            self.svc.safeStartPushService(None)
        except Exception:
            pass


def _sync_service_config(ctx):
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    if svc is None:
        return None
    cfg = ctx.config
    ping_idx = max(0, min(len(PING_INTERVALS) - 1, cfg.get_int("async_ping_interval_idx", 1)))
    trim_idx = max(0, min(len(TRIM_DELAYS) - 1, cfg.get_int("async_trim_delay_idx", 2)))
    svc.configure(
        cfg.get_bool(ENABLED_KEY, True),
        cfg.get_bool("mod_fservice_enabled", True),
        cfg.get_int("async_mode", 3),
        cfg.get_bool("async_no_pause", True),
        cfg.get_bool("async_keep_screen_off", True),
        cfg.get_bool("fservice_track_uptime", True),
        cfg.get_bool("fservice_live_notif", True),
        cfg.get_bool("fservice_stop_btn", True),
        cfg.get_bool("async_net_watchdog", True),
        cfg.get_bool("async_wake_pulse", True),
        int(PING_INTERVALS[ping_idx]),
        cfg.get_bool("async_trim_mem", True),
        int(TRIM_DELAYS[trim_idx]),
        cfg.get_int("async_trim_rss_mb", 900),
    )
    return svc


def sync_config(ctx):
    return _sync_service_config(ctx)


def _ensure_hooks(ctx, svc):
    if _hooks:
        return
    try:
        cm_cls = find_class("org.telegram.tgnet.ConnectionsManager")
        if cm_cls:
            m = cm_cls.getDeclaredMethod("setAppPaused", JBoolean.TYPE, JBoolean.TYPE)
            m.setAccessible(True)
            _hooks.append(ctx.plugin.hook_method(m, _AppPausedHook(svc)))
    except Exception as e:
        log(f"[yiway_tweaks:async] setAppPaused hook warn: {e}")

    svc_cls = find_class("org.telegram.messenger.NotificationsService")
    if svc_cls:
        for mname, h in (
            ("onCreate", _SvcLifecycleHook(svc)),
            ("onStartCommand", _SvcLifecycleHook(svc)),
            ("onDestroy", _SvcDestroyHook(svc)),
            ("onTimeout", _SvcTimeoutHook(svc)),
        ):
            try:
                res = ctx.plugin.hook_all_methods(svc_cls, mname, h)
                if res:
                    _hooks.extend(res if isinstance(res, (list, tuple, set)) else [res])
            except Exception:
                pass

    app_cls = find_class("org.telegram.messenger.ApplicationLoader")
    if app_cls:
        try:
            res = ctx.plugin.hook_all_methods(app_cls, "startPushService", _StartPushHook(svc))
            if res:
                _hooks.extend(res if isinstance(res, (list, tuple, set)) else [res])
        except Exception as e:
            log(f"[yiway_tweaks:async] startPushService hook warn: {e}")


def get_status_badge(ctx) -> str:
    if not ctx.config.get_bool(ENABLED_KEY, True):
        return ""
    bridge = ctx.get_java_class("com.ylway.tweaks.YiwayDexBridge")
    app_ctx = ctx.get_app_context()
    if bridge is not None and app_ctx is not None:
        try:
            if not bool(bridge.isIgnoringBatteryOptimizations(app_ctx)):
                return "Doze!"
        except Exception:
            pass
    return "Hybrid" if ctx.config.get_int("async_mode", 3) == 3 else ""


def enable(ctx):
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    if svc is None:
        return
    app_ctx = ctx.get_app_context()
    svc.init(app_ctx)
    _sync_service_config(ctx)
    _ensure_hooks(ctx, svc)
    if ctx.config.get_bool("async_auto_start", True):
        run_on_queue(lambda: svc.startEngine(ctx.get_app_context()), GLOBAL_QUEUE, 2500)


def disable(ctx):
    svc = _sync_service_config(ctx)
    if svc is not None and not ctx.config.get_bool("mod_fservice_enabled", True):
        try:
            svc.stopEngine(ctx.get_app_context())
        except Exception:
            pass


def on_unload(ctx):
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    if svc is not None:
        try:
            svc.shutdownCompletely()
        except Exception:
            pass


def on_app_event(ctx, event_type):
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    if svc is None:
        return
    if event_type == AppEvent.PAUSE:
        svc.onAppPaused()
    elif event_type == AppEvent.RESUME:
        svc.onAppResumed()


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    bridge = ctx.get_java_class("com.ylway.tweaks.YiwayDexBridge")
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    app_ctx = ctx.get_app_context()
    doze_ok = False
    if bridge is not None and app_ctx is not None:
        try:
            doze_ok = bool(bridge.isIgnoringBatteryOptimizations(app_ctx))
        except Exception:
            pass

    def _sync(_v=None):
        _sync_service_config(ctx)
        if svc is not None and ctx.config.get_bool(ENABLED_KEY, True):
            run_on_queue(lambda: svc.startEngine(ctx.get_app_context()), GLOBAL_QUEUE, 0)

    sheet.new_group("Батарея и Doze (Android 16)" if ru else "Battery & Doze (Android 16)")
    sheet.add_action(
        ("Исключение из оптимизации батареи" if ru else "Battery optimization whitelist"),
        (
            "OK — система не душит exteraGram в простое" if doze_ok
            else "ВАЖНО: сейчас Doze может рвать сеть и выгружать процесс! Нажми → выбери «Не экономить»"
        ) if ru else (
            "OK — system won't throttle exteraGram while idle" if doze_ok
            else "IMPORTANT: Doze may kill/throttle exteraGram! Tap → set Unrestricted"
        ),
        on_click=lambda: bridge.openBatteryOptimizationSettings(app_ctx) if (bridge and app_ctx) else None,
        badge="OK" if doze_ok else "Doze!",
        danger=(not doze_ok),
    )

    sheet.new_group("Режим движка" if ru else "Engine Mode")
    sheet.add_selector(
        "async_mode",
        "Режим удержания" if ru else "Keep-alive mode",
        ["Ping", "Hook", "Service", "Hybrid"],
        default=3,
        subtext="Hybrid = FGS + сокет + авто-реконнект (рекомендуется)" if ru else "Hybrid = FGS + socket + auto-reconnect",
        on_change=_sync,
    )
    sheet.add_switch(
        "async_auto_start",
        "Автозапуск при старте" if ru else "Auto-start on launch",
        default=True,
        on_change=_sync,
    )
    sheet.add_switch(
        "async_no_pause",
        "Не ставить сокеты на паузу" if ru else "Block setAppPaused(true)",
        "Удерживает TCP-соединение Telegram при сворачивании" if ru else "Keeps Telegram TCP connection active",
        default=True,
        on_change=_sync,
    )
    sheet.add_switch(
        "async_keep_screen_off",
        "Держать сеть при выключенном экране" if ru else "Keep alive when screen is off",
        "Исправляет баг старого Async (после часа простоя)" if ru else "Fixes old Async idle bug (screen-off gap)",
        default=True,
        on_change=_sync,
    )
    sheet.add_switch(
        "async_wake_pulse",
        "Короткий WakeLock-пульс" if ru else "Short WakeLock pulse",
        "До 4 сек только в момент пинга/реконнекта" if ru else "Max 4s only during ping/reconnect",
        default=True,
        on_change=_sync,
    )
    sheet.add_switch(
        "async_net_watchdog",
        "Авто-реконнект при смене сети" if ru else "Network switch watchdog",
        "Мгновенно будит сокеты Wi-Fi ↔ LTE" if ru else "Instant reconnect on Wi-Fi/LTE switch",
        default=True,
        on_change=_sync,
    )
    sheet.add_selector(
        "async_ping_interval_idx",
        "Интервал пинга" if ru else "Ping interval",
        ["60с", "120с", "180с", "300с"] if ru else ["60s", "120s", "180s", "300s"],
        default=1,
        on_change=_sync,
    )

    sheet.new_group("Оптимизация памяти" if ru else "Memory Optimization")
    sheet.add_switch(
        "async_trim_mem",
        "Умная очистка ImageLoader (без System.gc)" if ru else "Gentle ImageLoader trim (no System.gc)",
        "Очищает кэш картинок только при нехватке RAM" if ru else "Trims only on lowMemory or high heap",
        default=True,
        on_change=_sync,
    )
    sheet.add_selector(
        "async_trim_delay_idx",
        "Задержка проверки памяти" if ru else "Trim check delay",
        ["30с", "45с", "60с", "120с"] if ru else ["30s", "45s", "60s", "120s"],
        default=2,
        on_change=_sync,
    )
    sheet.add_input(
        "async_trim_rss_mb",
        "Порог Java heap (МБ)" if ru else "Java heap threshold (MB)",
        "Выше этого значения кэш мягко сбрасывается" if ru else "Trim triggers above this usage",
        default="900",
        numeric=True,
        on_change=_sync,
    )

    def _restart():
        if svc is None:
            return
        def _bg():
            c = ctx.get_app_context()
            svc.stopEngine(c)
            time.sleep(0.5)
            _sync_service_config(ctx)
            svc.startEngine(c)
            run_on_ui_thread(lambda: BulletinHelper.show_success(tr("applied"), get_last_fragment()))
        run_on_queue(_bg, GLOBAL_QUEUE, 0)

    sheet.new_group("Управление" if ru else "Control")
    sheet.add_action(
        "Перезапустить фоновый движок" if ru else "Restart background engine",
        on_click=_restart,
        accent=True,
    )
    sheet.add_action(
        "Остановить движок" if ru else "Stop engine",
        on_click=lambda: run_on_queue(lambda: svc.stopEngine(ctx.get_app_context()), GLOBAL_QUEUE, 0) if svc else None,
        danger=True,
    )

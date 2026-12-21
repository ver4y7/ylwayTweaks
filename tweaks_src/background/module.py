# -*- coding: utf-8 -*-
"""
Background (unified Async keep-alive + Foreground Service + Plugin Hibernation).
v0.1 for ylwayTweaks Store.
"""
import json
import threading
import time

from android.app import AlertDialog as AndroidAlertDialog
from android.content import DialogInterface
from android_utils import log, run_on_ui_thread
from base_plugin import AppEvent, MethodHook
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue
from com.exteragram.messenger.plugins import PluginsController
from hook_utils import find_class
from java import dynamic_proxy, jarray
from java.lang import Boolean as JBoolean
from ui.bulletin import BulletinHelper

MOD_ID = "background"
ENABLED_KEY = "mod_background_enabled"
SECTION = "bg"
TITLE_KEY = "t_background_title"
DESC_KEY = "t_background_desc"

PING_INTERVALS = [60, 120, 180, 300]
TRIM_DELAYS = [30, 45, 60, 120]
HIB_DELAYS = [0, 15, 30, 60, 120]

_hooks = []
_hib_lock = threading.Lock()
_hib_timer = [None]
_frozen = {}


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


def _sync_service(ctx):
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    if svc is None:
        return None
    cfg = ctx.config
    en = cfg.get_bool(ENABLED_KEY, True)
    p_idx = max(0, min(len(PING_INTERVALS) - 1, cfg.get_int("bg_ping_interval_idx", 1)))
    t_idx = max(0, min(len(TRIM_DELAYS) - 1, cfg.get_int("bg_trim_delay_idx", 2)))
    svc.setRussian(ctx.get_lang() == "ru")
    svc.configure(
        en,
        en and cfg.get_bool("bg_fgs_enabled", True),
        cfg.get_int("bg_mode", 3),
        cfg.get_bool("bg_no_pause", True),
        cfg.get_bool("bg_keep_screen_off", True),
        cfg.get_bool("bg_track_uptime", True),
        cfg.get_bool("bg_live_notif", True),
        cfg.get_bool("bg_stop_btn", True),
        cfg.get_bool("bg_net_watchdog", True),
        cfg.get_bool("bg_wake_pulse", True),
        int(PING_INTERVALS[p_idx]),
        cfg.get_bool("bg_trim_mem", True),
        int(TRIM_DELAYS[t_idx]),
        cfg.get_int("bg_trim_rss_mb", 900),
    )
    return svc


def _ensure_hooks(ctx, svc):
    if _hooks:
        return
    try:
        from java.lang import Class as JClass
        cm = JClass.forName("org.telegram.tgnet.ConnectionsManager")
        if cm:
            m = cm.getDeclaredMethod("setAppPaused", JBoolean.TYPE, JBoolean.TYPE)
            m.setAccessible(True)
            _hooks.append(ctx.plugin.hook_method(m, _AppPausedHook(svc)))
    except Exception as e:
        log(f"[ylwayTweaks:background] setAppPaused hook warn: {e}")

    sc = find_class("org.telegram.messenger.NotificationsService")
    if sc:
        for mn, hk in (
            ("onCreate", _SvcLifecycleHook(svc)),
            ("onStartCommand", _SvcLifecycleHook(svc)),
            ("onDestroy", _SvcDestroyHook(svc)),
            ("onTimeout", _SvcTimeoutHook(svc)),
        ):
            try:
                r = ctx.plugin.hook_all_methods(sc, mn, hk)
                if r:
                    _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
            except Exception:
                pass

    ac = find_class("org.telegram.messenger.ApplicationLoader")
    if ac:
        try:
            r = ctx.plugin.hook_all_methods(ac, "startPushService", _StartPushHook(svc))
            if r:
                _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
        except Exception as e:
            log(f"[ylwayTweaks:background] startPushService hook warn: {e}")


# ---- Plugin Hibernation (Exterium Reborn) ----
def _excluded_ids(ctx) -> set:
    raw = ctx.config.get_str("bg_hib_excluded_ids", "")
    s = {x.strip() for x in raw.split(",") if x.strip()}
    s.add("ylwayTweaks")
    return s


def _cancel_hib_timer():
    t = _hib_timer[0]
    if t is not None:
        try:
            t.cancel()
        except Exception:
            pass
        _hib_timer[0] = None


def _freeze_now(ctx):
    if not (ctx.config.get_bool(ENABLED_KEY, True) and ctx.config.get_bool("bg_hibernation_enabled", False)):
        return
    with _hib_lock:
        if ctx.config.get_bool("bg_hib_skip_dl", True):
            dl = ctx.get_java_class("com.ylway.tweaks.YiwayDownloadController")
            if dl is not None:
                try:
                    if int(dl.getActiveDownloadCount()) > 0:
                        return
                except Exception:
                    pass
        excl = _excluded_ids(ctx)
        try:
            ctrl = PluginsController.getInstance()
            pmap = ctrl.plugins
            for k in pmap.keySet().toArray():
                pid = str(k)
                if pid in excl:
                    continue
                p_obj = pmap.get(k)
                if p_obj and hasattr(p_obj, "isEnabled") and p_obj.isEnabled():
                    if pid not in _frozen:
                        _frozen[pid] = True
                        try:
                            ctrl.setPluginEnabled(pid, False)
                        except Exception:
                            p_obj.setEnabled(False)
            if _frozen:
                ctx.config.set("bg_hib_frozen_json", json.dumps(_frozen))
                ctx.config.set("bg_hib_frozen_flag", True)
        except Exception as e:
            log(f"[ylwayTweaks:background] hib freeze warn: {e}")


def _restore_now(ctx):
    with _hib_lock:
        if not _frozen:
            return
        try:
            ctrl = PluginsController.getInstance()
            pmap = ctrl.plugins
            for pid in list(_frozen.keys()):
                p_obj = pmap.get(pid)
                if p_obj and hasattr(p_obj, "isEnabled") and not p_obj.isEnabled():
                    try:
                        ctrl.setPluginEnabled(pid, True)
                    except Exception:
                        p_obj.setEnabled(True)
        except Exception as e:
            log(f"[ylwayTweaks:background] hib restore warn: {e}")
        finally:
            _frozen.clear()
            ctx.config.set("bg_hib_frozen_json", "{}")
            ctx.config.set("bg_hib_frozen_flag", False)


def _pick_excluded(ctx):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = ctx.get_lang() == "ru"
    try:
        ctrl = PluginsController.getInstance()
        pmap = ctrl.plugins
        excl = _excluded_ids(ctx)
        ids, labels, state = [], [], []
        for k in pmap.keySet().toArray():
            pid = str(k)
            if pid == "ylwayTweaks":
                continue
            p_obj = pmap.get(k)
            nm = str(p_obj.getName()) if (p_obj and hasattr(p_obj, "getName")) else pid
            ids.append(pid)
            labels.append(f"{nm} ({pid})")
            state.append(pid in excl)
        if not ids:
            return

        class _Multi(dynamic_proxy(DialogInterface.OnMultiChoiceClickListener)):
            def onClick(self, _d, which, checked):
                state[int(which)] = bool(checked)

        class _Ok(dynamic_proxy(DialogInterface.OnClickListener)):
            def onClick(self, _d, _w):
                ctx.config.set("bg_hib_excluded_ids", ", ".join(ids[i] for i, on in enumerate(state) if on))

        b = AndroidAlertDialog.Builder(act)
        b.setTitle("Не замораживать" if ru else "Keep active")
        b.setMultiChoiceItems(jarray("java.lang.CharSequence")(labels), jarray("boolean")(state), _Multi())
        b.setPositiveButton(ctx.tr("ok"), _Ok())
        b.setNegativeButton(ctx.tr("cancel"), None)
        b.show()
    except Exception as e:
        log(f"[ylwayTweaks:background] excl picker warn: {e}")
        BulletinHelper.show_error(f"Ошибка списка: {e}" if ru else f"Picker error: {e}", get_last_fragment())


def get_status_badge(ctx) -> str:
    if not ctx.config.get_bool(ENABLED_KEY, True):
        return ""
    br = ctx.get_java_class("com.ylway.tweaks.YiwayDexBridge")
    app = ctx.get_app_context()
    if br and app:
        try:
            if not bool(br.isIgnoringBatteryOptimizations(app)):
                return "Doze!"
        except Exception:
            pass
    return "Hybrid" if ctx.config.get_int("bg_mode", 3) == 3 else ""


def enable(ctx):
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    if svc is None:
        return
    svc.init(ctx.get_app_context())
    _sync_service(ctx)
    _ensure_hooks(ctx, svc)
    if ctx.config.get_bool("bg_auto_start", True):
        run_on_queue(lambda: svc.startEngine(ctx.get_app_context()), GLOBAL_QUEUE, 1500)
    if ctx.config.get_bool("bg_hib_frozen_flag", False):
        saved = ctx.config.get_json("bg_hib_frozen_json", {})
        if isinstance(saved, dict) and saved:
            _frozen.update(saved)
            run_on_queue(lambda: _restore_now(ctx), GLOBAL_QUEUE, 2500)


def disable(ctx):
    _cancel_hib_timer()
    if _frozen:
        _restore_now(ctx)
    svc = _sync_service(ctx)
    if svc is not None:
        try:
            svc.stopEngine(ctx.get_app_context())
        except Exception:
            pass


def on_unload(ctx):
    disable(ctx)
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def on_app_event(ctx, event_type):
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    if svc is not None:
        if event_type == AppEvent.PAUSE:
            svc.onAppPaused()
        elif event_type == AppEvent.RESUME:
            svc.onAppResumed()
    if ctx.config.get_bool("bg_hibernation_enabled", False):
        if event_type == AppEvent.PAUSE:
            _cancel_hib_timer()
            idx = max(0, min(len(HIB_DELAYS) - 1, ctx.config.get_int("bg_hib_delay_idx", 2)))
            d = HIB_DELAYS[idx]
            if d <= 0:
                threading.Thread(target=_freeze_now, args=(ctx,), daemon=True).start()
            else:
                t = threading.Timer(d, _freeze_now, args=(ctx,))
                t.daemon = True
                _hib_timer[0] = t
                t.start()
        elif event_type == AppEvent.RESUME:
            _cancel_hib_timer()
            if _frozen:
                threading.Thread(target=_restore_now, args=(ctx,), daemon=True).start()


def build_settings(ctx, sheet):
    ru = ctx.get_lang() == "ru"
    br = ctx.get_java_class("com.ylway.tweaks.YiwayDexBridge")
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    dl = ctx.get_java_class("com.ylway.tweaks.YiwayDownloadController")
    app = ctx.get_app_context()
    doze_ok = bool(br.isIgnoringBatteryOptimizations(app)) if (br and app) else False

    def _sync(_v=None):
        _sync_service(ctx)
        if svc and ctx.config.get_bool(ENABLED_KEY, True):
            run_on_queue(lambda: svc.startEngine(ctx.get_app_context()), GLOBAL_QUEUE, 0)

    def _live_status():
        up = str(svc.getFormattedUptime()) if svc else "—"
        age = int(svc.getLastPingAgeSec()) if svc else -1
        ad = int(dl.getActiveDownloadCount()) if dl else 0
        to = int(svc.getTimeoutCount()) if svc else 0
        kl = int(svc.getUnexpectedKillCount()) if svc else 0
        if ru:
            return f"Аптайм: {up} • Загрузок: {ad}\nПоследний пинг: {f'{age}с назад' if age >= 0 else '—'}\nFGS таймауты / стопы: {to} / {kl}"
        return f"Uptime: {up} • Downloads: {ad}\nLast ping: {f'{age}s ago' if age >= 0 else '—'}\nFGS timeouts / kills: {to} / {kl}"

    sheet.new_group("Живой статус" if ru else "Live Status")
    sheet.add_info("", "", live_body_fn=_live_status)
    sheet.add_action(
        "Исключение из оптимизации батареи" if ru else "Battery optimization whitelist",
        ("OK — Doze не душит процесс" if doze_ok else "Нажми → выбери «Не экономить»") if ru else ("OK — unrestricted in Doze" if doze_ok else "Tap → set Unrestricted"),
        on_click=lambda: br.openBatteryOptimizationSettings(app) if (br and app) else None,
        badge="OK" if doze_ok else "Doze!",
        danger=(not doze_ok),
    )

    sheet.new_group("Режим и удержание" if ru else "Engine & Keep-Alive")
    sheet.add_selector("bg_mode", "Режим" if ru else "Mode", ["Ping", "Hook", "Service", "Hybrid"], default=3, on_change=_sync)
    sheet.add_switch("bg_auto_start", "Автозапуск при старте" if ru else "Auto-start on launch", default=True, on_change=_sync)
    sheet.add_switch("bg_no_pause", "Не ставить сокеты на паузу" if ru else "Block setAppPaused(true)", default=True, on_change=_sync)
    sheet.add_switch("bg_keep_screen_off", "Держать сеть при выкл. экране" if ru else "Keep alive when screen off", default=True, on_change=_sync)
    sheet.add_switch("bg_wake_pulse", "Короткий WakeLock-пульс" if ru else "Short WakeLock pulse", default=True, on_change=_sync)
    sheet.add_switch("bg_net_watchdog", "Авто-реконнект Wi-Fi ↔ LTE" if ru else "Network switch watchdog", default=True, on_change=_sync)
    sheet.add_selector("bg_ping_interval_idx", "Интервал пинга" if ru else "Ping interval", ["60с", "120с", "180с", "300с"] if ru else ["60s", "120s", "180s", "300s"], default=1, on_change=_sync)

    sheet.new_group("Уведомление (Foreground Service)" if ru else "Foreground Service")
    sheet.add_switch("bg_fgs_enabled", "Держать уведомление в шторке" if ru else "Show ongoing notification", default=True, on_change=_sync)
    sheet.add_switch("bg_track_uptime", "Живой таймер (каждую секунду)" if ru else "Live chronometer timer (1s)", default=True, on_change=_sync)
    sheet.add_switch("bg_live_notif", "Показывать число загрузок" if ru else "Show active downloads count", default=True, on_change=_sync)
    sheet.add_switch("bg_stop_btn", "Кнопка «Стоп загрузки»" if ru else "'Stop downloads' action button", default=True, on_change=_sync)

    sheet.new_group("Оптимизация памяти" if ru else "Memory")
    sheet.add_switch("bg_trim_mem", "Мягкая очистка ImageLoader" if ru else "Gentle ImageLoader trim", "Без System.gc()" if ru else "No System.gc() stalls", default=True, on_change=_sync)
    sheet.add_selector("bg_trim_delay_idx", "Задержка проверки" if ru else "Check delay", ["30с", "45с", "60с", "120с"] if ru else ["30s", "45s", "60s", "120s"], default=2, on_change=_sync)
    sheet.add_input("bg_trim_rss_mb", "Порог Java heap (МБ)" if ru else "Java heap threshold (MB)", default="900", numeric=True, on_change=_sync)

    sheet.new_group("Гибернация плагинов (Exterium)" if ru else "Plugin Hibernation (Exterium)")
    sheet.add_switch("bg_hibernation_enabled", "Замораживать плагины в фоне" if ru else "Freeze plugins in background", default=False)
    sheet.add_selector("bg_hib_delay_idx", "Задержка" if ru else "Delay", ["Сразу", "15с", "30с", "60с", "120с"] if ru else ["Instant", "15s", "30s", "60s", "120s"], default=2)
    sheet.add_switch("bg_hib_skip_dl", "Не замораживать при загрузках" if ru else "Skip while downloading", default=True)
    sheet.add_action("Выбрать исключения" if ru else "Pick excluded plugins", on_click=lambda: _pick_excluded(ctx))

    def _restart():
        if svc is None:
            BulletinHelper.show_error("Движок недоступен" if ru else "Service engine unavailable", get_last_fragment())
            return
        BulletinHelper.show_info("Перезапуск движка…" if ru else "Restarting engine…", get_last_fragment())

        def _bg():
            try:
                c = ctx.get_app_context()
                svc.stopEngine(c)
                time.sleep(0.4)
                _sync_service(ctx)
                svc.startEngine(c)
                run_on_ui_thread(lambda: BulletinHelper.show_success("Движок перезапущен" if ru else "Engine restarted", get_last_fragment()))
            except Exception as e:
                run_on_ui_thread(lambda: BulletinHelper.show_error(f"Ошибка: {e}" if ru else f"Error: {e}", get_last_fragment()))
        run_on_queue(_bg, GLOBAL_QUEUE, 0)

    def _stop():
        if svc is None:
            BulletinHelper.show_error("Движок недоступен" if ru else "Service engine unavailable", get_last_fragment())
            return
        run_on_queue(
            lambda: (
                svc.stopEngine(ctx.get_app_context()),
                run_on_ui_thread(lambda: BulletinHelper.show_success("Движок остановлен" if ru else "Engine stopped", get_last_fragment())),
            ),
            GLOBAL_QUEUE,
            0,
        )

    sheet.new_group()
    sheet.add_action("Перезапустить движок" if ru else "Restart engine", "Останавливает и заново запускает фоновый сервис" if ru else "Stops and restarts the keep-alive service", on_click=_restart, accent=True)
    sheet.add_action("Остановить движок" if ru else "Stop engine", "Убирает уведомление и отключает удержание" if ru else "Removes notification and stops keep-alive", on_click=_stop, danger=True)

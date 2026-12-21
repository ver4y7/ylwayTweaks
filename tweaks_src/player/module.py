# -*- coding: utf-8 -*-
"""
Vanilla Player v0.3 — forces default Telegram music player everywhere in exteraGram 13.4.6.
Verified directly against NowPlayingController.java in classes3.dex:
- isSeparateStylesSupported() -> boolean
- shouldShowCard(NowPlayingCardData) -> boolean
- DebugConfig.getForceCompactSavedMusic() -> boolean
"""
from android_utils import log, run_on_ui_thread
from base_plugin import MethodHook
from client_utils import get_last_fragment
from hook_utils import find_class
from java.lang import Boolean as JBoolean
from ui.bulletin import BulletinHelper

MOD_ID = "player"
ENABLED_KEY = "mod_player_enabled"
SECTION = "ui"
TITLE_KEY = "t_player_title"
DESC_KEY = "t_player_desc"

_hooks = []


class _AlwaysTrueHook(MethodHook):
    def __init__(self, ctx, pref_key):
        self.ctx = ctx
        self.pref_key = pref_key

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        if not (self.ctx.config.get_bool(self.pref_key, True) or self.ctx.config.get_bool("player_force_telegram", True)):
            return
        param.setResult(JBoolean.TRUE)


class _ShouldShowCardHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        if not self.ctx.config.get_bool("player_hide_card", True):
            return
        if self.ctx.config.get_bool("player_force_telegram", True):
            param.setResult(JBoolean.FALSE)
            return
        try:
            card_data = param.args[0] if param.args else None
            if card_data is not None:
                dto = card_data.getNowPlayingDTO()
                if dto is not None and str(dto.getPlatform()) == "TELEGRAM":
                    param.setResult(JBoolean.FALSE)
        except Exception:
            param.setResult(JBoolean.FALSE)


def _install_hooks(ctx):
    if _hooks:
        return
    try:
        ctrl = find_class("com.exteragram.messenger.nowplaying.NowPlayingController")
        if ctrl is not None:
            cls = ctrl.getClass() if not hasattr(ctrl, "getDeclaredMethods") else ctrl
            for mn, hk in (
                ("isSeparateStylesSupported", _AlwaysTrueHook(ctx, "player_separate_styles")),
                ("shouldShowCard", _ShouldShowCardHook(ctx)),
            ):
                try:
                    res = ctx.plugin.hook_all_methods(cls, mn, hk)
                    if res:
                        _hooks.extend(res if isinstance(res, (list, tuple, set)) else [res])
                except Exception as e:
                    log(f"[ylwayTweaks:player] hook {mn} skip: {e}")
        else:
            log("[ylwayTweaks:player] NowPlayingController not found")
    except Exception as e:
        log(f"[ylwayTweaks:player] NowPlayingController warn: {e}")

    try:
        dbg = find_class("com.exteragram.messenger.debug.DebugConfig")
        if dbg is not None:
            dcls = dbg.getClass() if not hasattr(dbg, "getDeclaredMethods") else dbg
            res = ctx.plugin.hook_all_methods(dcls, "getForceCompactSavedMusic", _AlwaysTrueHook(ctx, "player_force_telegram"))
            if res:
                _hooks.extend(res if isinstance(res, (list, tuple, set)) else [res])
    except Exception as e:
        log(f"[ylwayTweaks:player] DebugConfig hook skip: {e}")

    log(f"[ylwayTweaks:player] installed {len(_hooks)} hooks")


def get_status_badge(ctx) -> str:
    return "TG" if _hooks else ""


def enable(ctx):
    _install_hooks(ctx)


def disable(ctx):
    pass


def on_unload(ctx):
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def build_settings(ctx, sheet):
    ru = ctx.get_lang() == "ru"
    sheet.new_group("Дефолтный плеер Telegram" if ru else "Default Telegram Player")
    sheet.add_switch(
        "player_hide_card",
        "Убирать карточку Now Playing в профиле" if ru else "Hide Now Playing card in profile",
        "Заменяет новый плеер exteraGram в профилях на классическую полоску Telegram" if ru else "Replaces exteraGram's profile card with the native Telegram bar",
        default=True,
    )
    sheet.add_switch(
        "player_separate_styles",
        "Раздельные стили плеера" if ru else "Enable separate player styles",
        "Включает isSeparateStylesSupported() для exteraGram 13.4.6" if ru else "Enables isSeparateStylesSupported() on exteraGram 13.4.6",
        default=True,
    )
    sheet.add_switch(
        "player_force_telegram",
        "Принудительно везде стиль Telegram" if ru else "Force Telegram style everywhere",
        "Скрывает даже сторонние карточки (Spotify / Last.fm) и включает компактный стиль" if ru else "Hides external Now Playing cards too & forces compact Telegram style",
        default=True,
    )
    sheet.new_group()
    sheet.add_action(
        "Переустановить хуки" if ru else "Reapply hooks",
        f"Активных хуков: {len(_hooks)}" if ru else f"Active hooks: {len(_hooks)}",
        on_click=lambda: (_install_hooks(ctx), run_on_ui_thread(lambda: BulletinHelper.show_success("Хуки обновлены" if ru else "Hooks reapplied", get_last_fragment()))),
        accent=True,
    )

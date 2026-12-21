# -*- coding: utf-8 -*-
"""
Vanilla Player v0.3 — forces default Telegram music player everywhere in exteraGram 13.4.6
(profiles, mini-player, now-playing card). Upgraded from shareui_vanillamusicplayer.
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
        if not self.ctx.config.get_bool(self.pref_key, True):
            return
        param.setResult(JBoolean.TRUE)


class _AlwaysFalseHook(MethodHook):
    def __init__(self, ctx, pref_key):
        self.ctx = ctx
        self.pref_key = pref_key

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        if not self.ctx.config.get_bool(self.pref_key, True):
            return
        param.setResult(JBoolean.FALSE)


def _install_hooks(ctx):
    if _hooks:
        return
    try:
        ctrl = find_class("com.exteragram.messenger.nowplaying.NowPlayingController")
        if ctrl is None:
            log("[ylwayTweaks:player] NowPlayingController not found")
            return
        cls = ctrl.getClass()
        for mn, hk in (
            ("isSeparateStylesSupported", _AlwaysTrueHook(ctx, "player_separate_styles")),
            ("shouldShowCard", _AlwaysFalseHook(ctx, "player_hide_card")),
            ("isCardEnabled", _AlwaysFalseHook(ctx, "player_hide_card")),
            ("isNowPlayingEnabled", _AlwaysFalseHook(ctx, "player_force_telegram")),
        ):
            try:
                res = ctx.plugin.hook_all_methods(cls, mn, hk)
                if res:
                    _hooks.extend(res if isinstance(res, (list, tuple, set)) else [res])
            except Exception as e:
                log(f"[ylwayTweaks:player] hook {mn} skip: {e}")
        log(f"[ylwayTweaks:player] installed {len(_hooks)} hooks")
    except Exception as e:
        log(f"[ylwayTweaks:player] init warn: {e}")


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
        "Разблокирует системный переключатель стиля плеера для 13.4.6" if ru else "Unlocks separate style support on exteraGram 13.4.6",
        default=True,
    )
    sheet.add_switch(
        "player_force_telegram",
        "Принудительно везде стиль Telegram" if ru else "Force Telegram style everywhere",
        "Скрывает кастомный плеер exteraGram там, где обычный тумблер не срабатывает" if ru else "Overrides exteraGram player even where built-in toggle fails",
        default=True,
    )
    sheet.new_group()
    sheet.add_action(
        "Переустановить хуки" if ru else "Reapply hooks",
        "Обновляет перехваты для текущего сеанса" if ru else "Re-attaches hooks for this session",
        on_click=lambda: (_install_hooks(ctx), run_on_ui_thread(lambda: BulletinHelper.show_success("Хуки обновлены" if ru else "Hooks reapplied", get_last_fragment()))),
        accent=True,
    )

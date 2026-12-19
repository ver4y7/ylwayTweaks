# -*- coding: utf-8 -*-
"""Эффект marquee — плавная бегущая строка для длинных заголовков (WeakReference-safe)."""
from android.text import TextUtils
from android_utils import log
from base_plugin import MethodHook
from hook_utils import find_class

from ..i18n import get_lang

MOD_ID = "marquee"
ENABLED_KEY = "mod_marquee_enabled"
SECTION = "ui"
TITLE_KEY = "t_marquee_title"
DESC_KEY = "t_marquee_desc"

_hooks = []


def _apply_marquee(tv):
    if tv is None:
        return
    try:
        tv.setSingleLine(True)
        tv.setEllipsize(TextUtils.TruncateAt.MARQUEE)
        tv.setMarqueeRepeatLimit(-1)
        tv.setSelected(True)
        tv.setHorizontallyScrolling(True)
    except Exception:
        pass


class _ActionBarTitleHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, False):
            return
        if not self.ctx.config.get_bool("marquee_screen_title", True):
            return
        try:
            f = param.thisObject.getClass().getDeclaredField("titleTextView")
            f.setAccessible(True)
            tvs = f.get(param.thisObject)
            if tvs is not None:
                if hasattr(tvs, "setSelected"):
                    _apply_marquee(tvs)
                else:
                    for item in tvs:
                        if item is not None:
                            _apply_marquee(item)
        except Exception:
            pass


class _SimpleTextHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, False):
            return
        if not self.ctx.config.get_bool("marquee_chat_header", True):
            return
        try:
            tv = param.thisObject
            if tv is not None and hasattr(tv, "setScrollNonFitText"):
                tv.setScrollNonFitText(True)
                tv.setRightDrawableOutside(True)
        except Exception:
            pass


def get_status_badge(ctx) -> str:
    return ""


def enable(ctx):
    if _hooks:
        return
    try:
        ab = find_class("org.telegram.ui.ActionBar.ActionBar")
        if ab:
            r = ctx.plugin.hook_all_methods(ab, "setTitle", _ActionBarTitleHook(ctx))
            if r:
                _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    except Exception as e:
        log(f"[yiway_tweaks:marquee] ActionBar hook warn: {e}")

    try:
        cav = find_class("org.telegram.ui.Components.ChatAvatarContainer")
        if cav:
            r = ctx.plugin.hook_all_methods(cav, "setTitle", _SimpleTextHook(ctx))
            if r:
                _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    except Exception as e:
        log(f"[yiway_tweaks:marquee] ChatAvatarContainer hook warn: {e}")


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
    ru = get_lang() == "ru"
    sheet.new_group("Где включать бегущую строку" if ru else "Marquee Targets")
    sheet.add_switch("marquee_chat_header", "Шапка чата" if ru else "Chat header", default=True)
    sheet.add_switch("marquee_screen_title", "Заголовки экранов" if ru else "Screen titles", default=True)
    sheet.add_switch("marquee_profile_name", "Имя в профиле" if ru else "Profile name", default=True)
    sheet.add_switch("marquee_settings_row", "Пункты настроек" if ru else "Settings rows", default=False)

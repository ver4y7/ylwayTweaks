# -*- coding: utf-8 -*-
"""Эффект marquee — плавная бегущая строка для длинных заголовков (ETG 13.4.6 safe)."""
from android.text import TextUtils
from android_utils import log
from base_plugin import MethodHook
from java.lang import Class as JClass

from ylway_pkg.i18n import get_lang

MOD_ID = "marquee"
ENABLED_KEY = "mod_marquee_enabled"
SECTION = "ui"
TITLE_KEY = "t_marquee_title"
DESC_KEY = "t_marquee_desc"

_hooks = []


def _get_field(obj, name: str):
    c = obj.getClass()
    while c is not None:
        try:
            f = c.getDeclaredField(name)
            f.setAccessible(True)
            return f.get(obj)
        except Exception:
            c = c.getSuperclass()
    return None


def _apply_marquee(view):
    if view is None:
        return
    try:
        # SimpleTextView (ActionBar, ChatAvatarContainer, ProfileActivity)
        if hasattr(view, "setScrollNonFitText"):
            view.setScrollNonFitText(True)
            if hasattr(view, "setRightDrawableOutside"):
                view.setRightDrawableOutside(True)
            if hasattr(view, "invalidate"):
                view.invalidate()
            return
    except Exception:
        pass
    try:
        # Standard Android TextView
        view.setSingleLine(True)
        view.setEllipsize(TextUtils.TruncateAt.MARQUEE)
        view.setMarqueeRepeatLimit(-1)
        view.setSelected(True)
        view.setHorizontallyScrolling(True)
    except Exception:
        pass


def _apply_field_views(obj, field_name: str):
    tvs = _get_field(obj, field_name)
    if tvs is None:
        return
    try:
        if hasattr(tvs, "setScrollNonFitText") or hasattr(tvs, "setEllipsize"):
            _apply_marquee(tvs)
        else:
            for item in tvs:
                if item is not None:
                    _apply_marquee(item)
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
        _apply_field_views(param.thisObject, "titleTextView")


class _ChatAvatarTitleHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, False):
            return
        if not self.ctx.config.get_bool("marquee_chat_header", True):
            return
        _apply_field_views(param.thisObject, "titleTextView")


class _ProfileNameHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, False):
            return
        if not self.ctx.config.get_bool("marquee_profile_name", True):
            return
        _apply_field_views(param.thisObject, "nameTextView")


def _hook_named_methods(ctx, class_name: str, method_name: str, hook) -> int:
    count = 0
    cls = JClass.forName(class_name)
    if cls is None:
        return 0
    for m in cls.getDeclaredMethods():
        if str(m.getName()) == method_name:
            m.setAccessible(True)
            res = ctx.plugin.hook_method(m, hook)
            if res is not None:
                _hooks.append(res)
                count += 1
    return count


def get_status_badge(ctx) -> str:
    return "ON" if _hooks else ""


def enable(ctx):
    if _hooks:
        return
    try:
        n = _hook_named_methods(ctx, "org.telegram.ui.ActionBar.ActionBar", "setTitle", _ActionBarTitleHook(ctx))
        log(f"[ylwayTweaks:marquee] ActionBar.setTitle hooked ({n})")
    except Exception as e:
        log(f"[ylwayTweaks:marquee] ActionBar hook warn: {e}")

    try:
        n = _hook_named_methods(ctx, "org.telegram.ui.Components.ChatAvatarContainer", "setTitle", _ChatAvatarTitleHook(ctx))
        log(f"[ylwayTweaks:marquee] ChatAvatarContainer.setTitle hooked ({n})")
    except Exception as e:
        log(f"[ylwayTweaks:marquee] ChatAvatarContainer hook warn: {e}")

    try:
        n = _hook_named_methods(ctx, "org.telegram.ui.ProfileActivity", "updateProfileData", _ProfileNameHook(ctx))
        log(f"[ylwayTweaks:marquee] ProfileActivity.updateProfileData hooked ({n})")
    except Exception as e:
        log(f"[ylwayTweaks:marquee] ProfileActivity hook warn: {e}")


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

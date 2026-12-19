# -*- coding: utf-8 -*-
"""
TDesktop (Relative Last Seen).
Note: exteraGram 13.4.6 ALREADY has native ExteraConfig.relativeLastSeen built in!
This module lets you toggle the native setting directly AND optionally override
LocaleController.formatDateOnline with custom TDesktop formatting.
"""
from android_utils import log
from base_plugin import MethodReplacement
from hook_utils import find_class
from java.lang import System
from java.text import SimpleDateFormat
from java.util import Date, Locale

from ..i18n import get_lang

MOD_ID = "tdesktop"
ENABLED_KEY = "mod_tdesktop_enabled"
SECTION = "ui"
TITLE_KEY = "t_tdesktop_title"
DESC_KEY = "t_tdesktop_desc"

_hooks = []

_PACKS = {
    "ru": ("был(а)", "только что", "назад", ("минуту", "минуты", "минут"), ("час", "часа", "часов")),
    "en": ("last seen", "just now", "ago", ("minute", "minutes", "minutes"), ("hour", "hours", "hours")),
}


def _plural_ru(n: int, forms) -> str:
    n = abs(n)
    n100, n10 = n % 100, n % 10
    if 10 < n100 < 20:
        return forms[2]
    if 1 < n10 < 5:
        return forms[1]
    if n10 == 1:
        return forms[0]
    return forms[2]


def _set_native_relative_last_seen(flag: bool) -> bool:
    try:
        ec = find_class("com.exteragram.messenger.ExteraConfig")
        if ec is None:
            return False
        for m in ec.getClass().getDeclaredMethods():
            if m.getName() == "setRelativeLastSeen" and len(m.getParameterTypes()) == 1:
                m.setAccessible(True)
                m.invoke(None, bool(flag))
                return True
        # Fallback: direct SharedPreferences write used by ExteraConfig
        from org.telegram.messenger import ApplicationLoader
        prefs = ApplicationLoader.applicationContext.getSharedPreferences("exteraconfig", 0)
        prefs.edit().putBoolean("relativeLastSeen", bool(flag)).apply()
        return True
    except Exception as e:
        log(f"[yiway_tweaks:tdesktop] native toggle warn: {e}")
        return False


def _has_native() -> bool:
    try:
        ec = find_class("com.exteragram.messenger.ExteraConfig")
        if ec is None:
            return False
        for m in ec.getClass().getDeclaredMethods():
            if m.getName() == "getRelativeLastSeen":
                return True
    except Exception:
        pass
    return False


class _FormatHook(MethodReplacement):
    def __init__(self, ctx):
        self.ctx = ctx
        self._fmt = SimpleDateFormat("dd.MM.yyyy", Locale.getDefault())

    def replace_hooked_method(self, param):
        if not self.ctx.config.get_bool("tdesktop_custom_fmt", False):
            return param.invokeOriginalMethod()
        try:
            lang = get_lang()
            prefix, just_now, ago, mins, hrs = _PACKS.get(lang, _PACKS["en"])
            ts = int(param.args[0])
            now = int(System.currentTimeMillis() // 1000)
            diff_min = (now - ts) // 60
            if diff_min < 1:
                return f"{prefix} {just_now}"
            if diff_min < 60:
                unit = _plural_ru(diff_min, mins) if lang == "ru" else (mins[0] if diff_min == 1 else mins[1])
                return f"{prefix} {diff_min} {unit} {ago}"
            diff_hr = diff_min // 60
            if diff_hr < 24:
                unit = _plural_ru(diff_hr, hrs) if lang == "ru" else (hrs[0] if diff_hr == 1 else hrs[1])
                return f"{prefix} {diff_hr} {unit} {ago}"
            return f"{prefix} {self._fmt.format(Date(ts * 1000))}"
        except Exception:
            return param.invokeOriginalMethod()


def get_status_badge(ctx) -> str:
    return "ETG" if _has_native() else ""


def enable(ctx):
    if ctx.config.get_bool("tdesktop_use_native", True) and _has_native():
        _set_native_relative_last_seen(True)
    if ctx.config.get_bool("tdesktop_custom_fmt", False) and not _hooks:
        lc = find_class("org.telegram.messenger.LocaleController")
        if lc:
            for m in lc.getClass().getDeclaredMethods():
                if m.getName() == "formatDateOnline" and len(m.getParameterTypes()) == 2:
                    _hooks.append(ctx.plugin.hook_method(m, _FormatHook(ctx)))
                    break


def disable(ctx):
    if _has_native() and ctx.config.get_bool("tdesktop_use_native", True):
        _set_native_relative_last_seen(False)
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def on_unload(ctx):
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    has_nat = _has_native()
    sheet.new_group("Отображение времени" if ru else "Time Display")
    if has_nat:
        sheet.add_info(
            "Обнова уже была!" if ru else "Already built into ETG 13.4.6!",
            "В exteraGram 13.4.6 относительное время (relativeLastSeen) уже встроено нативно. Плагин включает его без лишних хуков."
            if ru else
            "exteraGram 13.4.6 already includes native relativeLastSeen. Zero hook overhead when using native mode.",
        )
    sheet.add_switch(
        "tdesktop_use_native",
        "Нативный режим exteraGram" if ru else "Native exteraGram mode",
        "Использует встроенную опцию relativeLastSeen" if ru else "Uses built-in relativeLastSeen",
        default=True,
        on_change=lambda v: _set_native_relative_last_seen(v),
    )
    sheet.add_switch(
        "tdesktop_custom_fmt",
        "Кастомный формат (хук formatDateOnline)" if ru else "Custom formatter hook",
        "Формат «был(а) 5 минут назад» как в старом плагине" if ru else "Classic 'last seen 5 minutes ago' style",
        default=False,
        on_change=lambda v: enable(ctx) if v else on_unload(ctx),
    )

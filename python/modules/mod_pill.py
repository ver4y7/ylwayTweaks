# -*- coding: utf-8 -*-
"""
Пилл (Pill Stack to Header).
Uses bundled pillstack.dex — lazy-loaded ONLY when enabled (zero startup cost!).
"""
from android_utils import log
from org.telegram.messenger import ApplicationLoader

from ..i18n import get_lang

MOD_ID = "pill"
ENABLED_KEY = "mod_pill_enabled"
SECTION = "ui"
TITLE_KEY = "t_pill_title"
DESC_KEY = "t_pill_desc"

ENTRY_CLASS = "com.maxplugins.pillstack.Main"
PREFS_NAME = "pill_stack_prefs"

_cls = [None]
_loaded = [False]


def _sync_prefs(ctx):
    try:
        sp = ApplicationLoader.applicationContext.getSharedPreferences(PREFS_NAME, 0)
        ed = sp.edit()
        for k in ("hide_title", "expanded_only", "align_right"):
            ed.putBoolean(k, ctx.config.get_bool(f"pill_{k}", False))
        for k in ("offset_dp", "offset_top_dp", "offset_right_dp"):
            ed.putInt(k, ctx.config.get_int(f"pill_{k}", 0))
        ed.apply()
    except Exception:
        pass


def get_status_badge(ctx) -> str:
    return "ON" if _loaded[0] else ""


def enable(ctx):
    _sync_prefs(ctx)
    if _loaded[0]:
        return
    try:
        cl = ctx.load_bundled_dex("pillstack.dex")
        if cl is None:
            return
        entry = cl.loadClass(ENTRY_CLASS)
        _cls[0] = entry
        invoked = False
        # PillStack Main.load() is a 0-arg static method!
        for mname in ("load", "init", "enable"):
            try:
                m = entry.getDeclaredMethod(mname)
                m.setAccessible(True)
                m.invoke(None)
                invoked = True
                break
            except Exception:
                pass
        if not invoked:
            for mname in ("init", "load", "enable"):
                try:
                    m = entry.getDeclaredMethod(mname, ApplicationLoader.applicationContext.getClass())
                    m.setAccessible(True)
                    m.invoke(None, ApplicationLoader.applicationContext)
                    invoked = True
                    break
                except Exception:
                    pass
        if not invoked:
            log("[ylwayTweaks:pill] ERROR: no load()/init() method invoked!")
            return
        _loaded[0] = True
        log("[ylwayTweaks:pill] pillstack.dex loaded & activated")
    except Exception as e:
        log(f"[ylwayTweaks:pill] load warn: {e}")


def disable(ctx):
    if not _loaded[0] or _cls[0] is None:
        return
    for mname in ("unload", "disable", "stop"):
        try:
            m = _cls[0].getDeclaredMethod(mname)
            m.setAccessible(True)
            m.invoke(None)
            break
        except Exception:
            pass
    _loaded[0] = False


def on_unload(ctx):
    disable(ctx)


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    _s = lambda _v=None: _sync_prefs(ctx)
    sheet.new_group("Положение Pill Stack" if ru else "Pill Stack Position")
    sheet.add_switch("pill_hide_title", "Скрывать заголовок" if ru else "Hide title", default=False, on_change=_s)
    sheet.add_switch("pill_expanded_only", "Только при развёрнутой шапке" if ru else "Expanded header only", default=False, on_change=_s)
    sheet.add_switch("pill_align_right", "Выравнивать вправо" if ru else "Align right", default=False, on_change=_s)
    sheet.add_input("pill_offset_dp", "Смещение X (dp)" if ru else "X offset (dp)", default="0", numeric=True, on_change=_s)
    sheet.add_input("pill_offset_top_dp", "Смещение Y (dp)" if ru else "Y offset (dp)", default="0", numeric=True, on_change=_s)
    sheet.add_input("pill_offset_right_dp", "Отступ справа (dp)" if ru else "Right offset (dp)", default="0", numeric=True, on_change=_s)

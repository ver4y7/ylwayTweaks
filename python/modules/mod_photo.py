# -*- coding: utf-8 -*-
"""
Фото (merges HiRez Photo + lazy Google Photo Picker).
- HiRez Photo hooks AndroidUtilities.getPhotoSize(boolean) -> configurable HD limit (default 4080px).
- Google Photo Picker loads lazily only if installed/enabled inside ElyxPlugins/google_photo_picker or bundled.
"""
import importlib.util
import os
import sys

from android_utils import log, run_on_ui_thread
from base_plugin import MethodHook
from client_utils import get_last_fragment
from hook_utils import find_class
from java import jint
from java.lang import Boolean
from org.telegram.messenger import ApplicationLoader
from ui.bulletin import BulletinHelper

from ..i18n import get_lang

MOD_ID = "photo"
ENABLED_KEY = "mod_photo_enabled"
SECTION = "ui"
TITLE_KEY = "t_photo_title"
DESC_KEY = "t_photo_desc"

_hooks = []
_gpp_instance = [None]


class _ForceRezHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        if not self.ctx.config.get_bool("photo_hirez_enabled", True):
            return
        try:
            if len(param.args) > 0 and param.args[0]:
                px = max(1280, min(4096, self.ctx.config.get_int("photo_hirez_px", 4080)))
                param.setResult(jint(px))
        except Exception:
            pass


def _gpp_dir(ctx=None):
    try:
        if ctx is not None and getattr(ctx, "mod_dir", ""):
            cand = os.path.join(ctx.mod_dir, "gpp")
            if os.path.isfile(os.path.join(cand, "main.py")):
                return cand
        files_dir = str(ApplicationLoader.applicationContext.getFilesDir().getAbsolutePath())
        store_cand = os.path.join(files_dir, "ylwayTweaks_store", "tweaks", "photo", "gpp")
        if os.path.isfile(os.path.join(store_cand, "main.py")):
            return store_cand
        bundled = os.path.join(files_dir, "plugins", "ElyxPlugins", "ylwayTweaks", "ylwayTweaks", "res", "gpp")
        if os.path.isfile(os.path.join(bundled, "main.py")):
            return bundled
        return os.path.join(files_dir, "plugins", "ElyxPlugins", "google_photo_picker")
    except Exception:
        return ""


def _load_gpp_lazy(ctx):
    if _gpp_instance[0] is not None:
        return True
    gdir = _gpp_dir()
    main_py = os.path.join(gdir, "main.py")
    if not os.path.isfile(main_py):
        return False
    try:
        if gdir not in sys.path:
            sys.path.insert(0, gdir)
        spec = importlib.util.spec_from_file_location("yiway_gpp_main", main_py)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cls = getattr(mod, "GooglePhotoPickerPlugin", None)
        if cls is None:
            return False
        inst = cls()
        inst.on_plugin_load()
        _gpp_instance[0] = inst
        log("[ylwayTweaks:photo] Google Photo Picker loaded lazily")
        return True
    except Exception as e:
        log(f"[ylwayTweaks:photo] GPP lazy load warn: {e}")
        return False


def _unload_gpp():
    inst = _gpp_instance[0]
    if inst is not None:
        try:
            inst.on_plugin_unload()
        except Exception:
            pass
        _gpp_instance[0] = None


def get_status_badge(ctx) -> str:
    if ctx.config.get_bool("photo_hirez_enabled", True):
        return f"{ctx.config.get_int('photo_hirez_px', 4080)}"
    return ""


def enable(ctx):
    if ctx.config.get_bool("photo_hirez_enabled", True) and not _hooks:
        au = find_class("org.telegram.messenger.AndroidUtilities")
        if au:
            try:
                m = au.getClass().getDeclaredMethod("getPhotoSize", [Boolean.TYPE])
                _hooks.append(ctx.plugin.hook_method(m, _ForceRezHook(ctx)))
            except Exception as e:
                log(f"[ylwayTweaks:photo] getPhotoSize hook warn: {e}")
    if ctx.config.get_bool("photo_gpp_enabled", True):
        _load_gpp_lazy(ctx)


def disable(ctx):
    _unload_gpp()
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def on_unload(ctx):
    disable(ctx)


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    gpp_ready = os.path.isfile(os.path.join(_gpp_dir(), "main.py"))

    sheet.new_group("HiRez Photo (HD)")
    sheet.add_switch(
        "photo_hirez_enabled",
        "Макс. разрешение для кнопки HD" if ru else "Max resolution for HD button",
        "Отправка фото в высоком качестве без «как файл»" if ru else "Sends HD photos without 'Send as file'",
        default=True,
        on_change=lambda v: enable(ctx) if v else None,
    )
    sheet.add_input(
        "photo_hirez_px",
        "Максимальный размер (px)" if ru else "Max dimension (px)",
        "1280–4096 (рекомендуется 4080)" if ru else "1280–4096 (recommended 4080)",
        default="4080",
        numeric=True,
    )

    sheet.new_group("Google Photo Picker")
    sheet.add_switch(
        "photo_gpp_enabled",
        "Пункт «Google Photo» в меню вложений" if ru else "Google Photo item in attach menu",
        ("Готов (ленивая загрузка)" if gpp_ready else "Установи пакет google_photo_picker в ElyxPlugins")
        if ru else
        ("Ready (lazy-loaded)" if gpp_ready else "Install google_photo_picker assets in ElyxPlugins"),
        default=True,
        on_change=lambda v: _load_gpp_lazy(ctx) if v else _unload_gpp(),
    )

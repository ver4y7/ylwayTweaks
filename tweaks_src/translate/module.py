# -*- coding: utf-8 -*-
"""
PSTranslate v0.3 — auto-translate plugin settings (Bing + Google Translate with caching).
Lazy-loads bundled pst_core.py ONLY when enabled.
"""
import importlib.util
import os

from android_utils import log, run_on_ui_thread
from client_utils import get_last_fragment
from ui.bulletin import BulletinHelper

MOD_ID = "translate"
ENABLED_KEY = "mod_translate_enabled"
SECTION = "tools"
TITLE_KEY = "t_translate_title"
DESC_KEY = "t_translate_desc"

_inst = [None]
_mod = [None]


def _load_core(ctx):
    if _inst[0] is not None:
        return True
    try:
        base = getattr(ctx, "mod_dir", "") or ""
        cand = os.path.join(base, "pst_core.py")
        if not os.path.isfile(cand):
            from org.telegram.messenger import ApplicationLoader
            fd = str(ApplicationLoader.applicationContext.getFilesDir().getAbsolutePath())
            cand = os.path.join(fd, "ylwayTweaks_store", "tweaks", "translate", "pst_core.py")
        if not os.path.isfile(cand):
            log("[ylwayTweaks:translate] pst_core.py not found")
            return False
        spec = importlib.util.spec_from_file_location("ylway_pst_core", cand)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cls = getattr(mod, "PSTranslatePlugin", None)
        if cls is None:
            for nm in dir(mod):
                obj = getattr(mod, nm)
                if isinstance(obj, type) and hasattr(obj, "on_plugin_load") and nm != "BasePlugin":
                    cls = obj
                    break
        if cls is None:
            log("[ylwayTweaks:translate] plugin class not found in pst_core.py")
            return False
        inst = cls()
        inst.on_plugin_load()
        _mod[0] = mod
        _inst[0] = inst
        log("[ylwayTweaks:translate] PSTranslate core loaded lazily")
        return True
    except Exception as e:
        log(f"[ylwayTweaks:translate] load warn: {e}")
        return False


def _unload_core():
    inst = _inst[0]
    if inst is not None:
        try:
            inst.on_plugin_unload()
        except Exception:
            pass
        _inst[0] = None


def get_status_badge(ctx) -> str:
    return "ON" if _inst[0] is not None else ""


def enable(ctx):
    _load_core(ctx)


def disable(ctx):
    _unload_core()


def on_unload(ctx):
    _unload_core()


def build_settings(ctx, sheet):
    ru = ctx.get_lang() == "ru"
    sheet.new_group("Переводчик настроек" if ru else "Settings Translator")
    sheet.add_info(
        "Как работает" if ru else "How it works",
        "Переводит интерфейс настроек плагинов через Bing / Google Translate с кэшированием."
        if ru else
        "Auto-translates plugin settings via Bing / Google Translate with caching.",
    )
    sheet.add_action(
        "Перезапустить переводчик" if ru else "Reload translator",
        "Сбрасывает кэш и перезапускает движок перевода" if ru else "Clears cache and reloads translator core",
        on_click=lambda: (
            _unload_core(),
            _load_core(ctx),
            run_on_ui_thread(lambda: BulletinHelper.show_success("Переводчик обновлён" if ru else "Translator reloaded", get_last_fragment())),
        ),
        accent=True,
    )

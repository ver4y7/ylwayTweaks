# -*- coding: utf-8 -*-
"""
PSTranslate v0.3 — auto-translate plugin settings (Bing + Google Translate with caching).
Lazy-loads bundled pst_core.py ONLY when enabled, with proper config & hook shims
so it stores settings cleanly inside ylwayTweaks and avoids adding a duplicate button
to ylwayTweaks' own ActionBar.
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
        cls = getattr(mod, "PluginSettingsTranslatePlugin", None) or getattr(mod, "PSTranslatePlugin", None)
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
        # Shim settings & hooks directly onto ylwayTweaks loader!
        inst.get_setting = lambda k, d=None: ctx.config.get(f"pst_{k}", d)
        inst.set_setting = lambda k, v, reload_settings=False: ctx.config.set(f"pst_{k}", v)
        inst.hook_method = lambda m, h: ctx.plugin.hook_method(m, h)
        inst.unhook_method = lambda h: ctx.plugin.unhook_method(h)

        # Avoid injecting a duplicate translate/language button onto ylwayTweaks itself
        orig_create_view = inst.on_settings_create_view

        def _guarded_create_view(fragment):
            try:
                f_plug = fragment.getClass().getDeclaredField("plugin")
                f_plug.setAccessible(True)
                p_obj = f_plug.get(fragment)
                if p_obj is not None and str(p_obj.getId()) == "ylwayTweaks":
                    return
            except Exception:
                pass
            return orig_create_view(fragment)

        inst.on_settings_create_view = _guarded_create_view
        inst.on_plugin_load()
        _mod[0] = mod
        _inst[0] = inst
        log("[ylwayTweaks:translate] PSTranslate core loaded lazily with shims")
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
    sheet.add_switch(
        "pst_auto_translate_plugin_settings",
        "Автоперевод настроек плагинов" if ru else "Auto-translate plugin settings",
        "Автоматически переводит текст в настройках других плагинов (Bing + Google с кэшем)"
        if ru else
        "Translates other plugins' settings UI using Bing + Google Translate with caching",
        default=True,
    )
    sheet.add_action(
        "Выбрать язык перевода" if ru else "Pick target language",
        "Открывает меню выбора языка из 33 языков" if ru else "Opens the 33-language picker sheet",
        on_click=lambda: (
            _load_core(ctx) and run_on_ui_thread(lambda: _inst[0].open_picker())
        ),
        accent=True,
    )
    sheet.add_action(
        "Перезапустить переводчик" if ru else "Reload translator",
        "Сбрасывает кэш и перезапускает движок перевода" if ru else "Clears cache and reloads translator core",
        on_click=lambda: (
            _unload_core(),
            _load_core(ctx),
            run_on_ui_thread(lambda: BulletinHelper.show_success("Переводчик обновлён" if ru else "Translator reloaded", get_last_fragment())),
        ),
    )

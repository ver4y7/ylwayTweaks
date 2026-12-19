# -*- coding: utf-8 -*-
"""
yiway_tweaks — Unified modular tweaks suite for exteraGram 13.4.6+
Author: @ylway
UI: Material Design 3 Expressive connected cards (modeled on hs6)
"""
import json
import os
import shutil
import sys
import threading
import time
import traceback

from android_utils import log, run_on_ui_thread
from base_plugin import AppEvent, BasePlugin
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue
from com.exteragram.messenger.plugins import PluginsController
from dalvik.system import DexClassLoader, InMemoryDexClassLoader
from java import dynamic_proxy, jarray, jboolean, jclass, jdouble, jfloat, jint, jlong
from java.io import File as JFile
from java.lang import Boolean as JBoolean, Object
from java.nio import ByteBuffer
from org.telegram.messenger import ApplicationLoader
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper

# Note: Elyx custom importer does not define __file__; package imports work natively!
from .config import PLUGIN_ID, PLUGIN_VERSION, ConfigStore
from .github_sync import check_for_updates
from .i18n import get_lang, tr
from .modules import (
    mod_anon_stickers,
    mod_async,
    mod_cherry,
    mod_dkta,
    mod_exterium,
    mod_export,
    mod_fservice,
    mod_link_guard,
    mod_local_name,
    mod_marquee,
    mod_msg_editor,
    mod_photo,
    mod_pill,
    mod_shortcuts,
    mod_tdesktop,
    mod_zwy,
)
from .ui_m3 import (
    M3SheetBuilder,
    make_hero_card,
    make_quick_actions_row,
    make_section_header,
    make_tweak_card,
)

__id__ = "yiway_tweaks"
__name__ = "yiway_tweaks"
__description__ = "yiway_tweaks — единый оптимизированный набор твиков для exteraGram 13.4.6 с Material Design 3 настройками."
__author__ = "@ylway"
__version__ = "1.0.0"
__app_version__ = ">=12.10.6"
__sdk_version__ = ">=1.4.4.3"

ALL_MODULES = [
    # Background & Performance
    mod_async,
    mod_dkta,
    mod_fservice,
    mod_exterium,
    # UI & Badges
    mod_cherry,
    mod_photo,
    mod_pill,
    mod_marquee,
    mod_tdesktop,
    mod_zwy,
    # Tools & Security
    mod_export,
    mod_shortcuts,
    mod_anon_stickers,
    mod_local_name,
    mod_msg_editor,
    mod_link_guard,
]


class _StaticJavaWrapper:
    """Thin cached reflection wrapper around classes loaded from InMemoryDexClassLoader."""

    def __init__(self, java_cls):
        self._cls = java_cls
        self._methods = {}
        for m in java_cls.getMethods():
            self._methods.setdefault(m.getName(), []).append(m)

    @staticmethod
    def _coerce(ptypes, args):
        out = []
        for pt, a in zip(ptypes, args):
            if a is not None:
                pn = pt.getName()
                if pn == "int":
                    a = jint(int(a))
                elif pn == "long":
                    a = jlong(int(a))
                elif pn == "boolean":
                    a = JBoolean(bool(a))
                elif pn == "float":
                    a = jfloat(float(a))
                elif pn == "double":
                    a = jdouble(float(a))
            out.append(a)
        return out

    def __getattr__(self, name):
        cands = self._methods.get(name)
        if not cands:
            raise AttributeError(name)

        def _call(*args):
            target = cands[0]
            for m in cands:
                if len(m.getParameterTypes()) == len(args):
                    target = m
                    break
            if not args:
                return target.invoke(None, jarray(Object)([]))
            coerced = self._coerce(target.getParameterTypes(), args)
            return target.invoke(None, jarray(Object)(coerced))

        return _call


class _PluginContext:
    """Shared context passed to every tweak module for clean isolation."""

    def __init__(self, plugin):
        self.plugin = plugin
        self.config = plugin.config

    def get_app_context(self):
        try:
            return ApplicationLoader.applicationContext
        except Exception:
            return None

    def get_java_class(self, class_name: str):
        return self.plugin.get_java_class(class_name)

    def load_bundled_dex(self, filename: str):
        return self.plugin.load_bundled_dex(filename)


class YiwayTweaksPlugin(BasePlugin):
    def __init__(self):
        super().__init__()
        self.config = ConfigStore(self)
        self.ctx = _PluginContext(self)
        self._dex_cl = None
        self._java_cache = {}
        self._sub_dex_cache = {}
        self._module_errors = {}

    def _find_res_file(self, filename: str):
        # 1. Try Elyx assets API
        try:
            from elyx import assets
            a = assets.get(filename)
            if a is not None and hasattr(a, "path") and os.path.exists(str(a.path)):
                return str(a.path), a
        except Exception:
            pass
        # 2. Direct disk candidates
        app_ctx = self.ctx.get_app_context()
        if app_ctx is not None:
            base = str(app_ctx.getFilesDir().getAbsolutePath())
            for cand in (
                os.path.join(base, "plugins", "ElyxPlugins", PLUGIN_ID, PLUGIN_ID, "res", filename),
                os.path.join(base, "plugins", "ElyxPlugins", PLUGIN_ID, "res", filename),
                os.path.join(base, "plugins", "ElyxPlugins", PLUGIN_ID, "assets", filename),
            ):
                if os.path.isfile(cand):
                    return cand, None
        return None, None

    def load_bundled_dex(self, filename: str):
        if filename in self._sub_dex_cache:
            return self._sub_dex_cache[filename]
        app_ctx = self.ctx.get_app_context()
        parent_cl = app_ctx.getClassLoader() if app_ctx is not None else None
        path, asset_obj = self._find_res_file(filename)
        try:
            raw = None
            if asset_obj is not None and hasattr(asset_obj, "content_bytes"):
                raw = asset_obj.content_bytes()
            elif path is not None:
                with open(path, "rb") as f:
                    raw = f.read()
            if not raw:
                return None
            from android.os import Build
            if Build.VERSION.SDK_INT >= 26:
                try:
                    cl = InMemoryDexClassLoader(ByteBuffer.wrap(raw), parent_cl)
                    self._sub_dex_cache[filename] = cl
                    return cl
                except Exception:
                    pass
            if path and app_ctx is not None:
                dest_dir = JFile(app_ctx.getFilesDir(), "yiway_dex")
                if not dest_dir.exists():
                    dest_dir.mkdirs()
                dest = JFile(dest_dir, filename)
                if dest.exists():
                    dest.setWritable(True, True)
                    dest.delete()
                shutil.copyfile(path, dest.getAbsolutePath())
                dest.setWritable(False, False)
                dest.setReadOnly()
                opt = app_ctx.getDir("yiway_dex_opt", 0).getAbsolutePath()
                cl = DexClassLoader(dest.getAbsolutePath(), opt, None, parent_cl)
                self._sub_dex_cache[filename] = cl
                return cl
        except Exception as e:
            log(f"[yiway_tweaks] load_bundled_dex({filename}) err: {e}")
        return None

    def get_java_class(self, class_name: str):
        if class_name in self._java_cache:
            return self._java_cache[class_name]
        if self._dex_cl is None:
            self._dex_cl = self.load_bundled_dex("classes.dex")
        if self._dex_cl is None:
            return None
        try:
            jcls = self._dex_cl.loadClass(class_name)
            wrap = _StaticJavaWrapper(jcls)
            self._java_cache[class_name] = wrap
            return wrap
        except Exception as e:
            log(f"[yiway_tweaks] get_java_class({class_name}) err: {e}")
            return None

    def on_plugin_load(self):
        # Load core DEX first
        self._dex_cl = self.load_bundled_dex("classes.dex")
        enabled_n = 0
        for mod in ALL_MODULES:
            if not self.config.get_bool(mod.ENABLED_KEY):
                continue
            try:
                mod.enable(self.ctx)
                enabled_n += 1
            except Exception as e:
                self._module_errors[mod.MOD_ID] = str(e)
                log(f"[yiway_tweaks] enable {mod.MOD_ID} err: {e}\n{traceback.format_exc()}")
        self.log(f"yiway_tweaks v{PLUGIN_VERSION} loaded ({enabled_n}/{len(ALL_MODULES)} tweaks active)")

    def on_plugin_unload(self):
        for mod in ALL_MODULES:
            try:
                mod.on_unload(self.ctx)
            except Exception as e:
                log(f"[yiway_tweaks] unload {mod.MOD_ID} err: {e}")
        self._java_cache.clear()
        self._sub_dex_cache.clear()
        self._dex_cl = None
        self.log("yiway_tweaks unloaded cleanly")

    def on_app_event(self, event_type: AppEvent):
        for mod in (mod_async, mod_exterium):
            try:
                mod.on_app_event(self.ctx, event_type)
            except Exception as e:
                log(f"[yiway_tweaks] app_event {mod.MOD_ID} err: {e}")

    def pre_request_hook(self, request_name: str, account: int, request):
        try:
            res = mod_msg_editor.on_pre_request(request_name)
            if res is not None:
                return res
        except Exception:
            pass
        return None

    def _toggle_module(self, mod, checked: bool):
        self.config.set(mod.ENABLED_KEY, bool(checked))
        try:
            if checked:
                mod.enable(self.ctx)
                self._module_errors.pop(mod.MOD_ID, None)
            else:
                mod.disable(self.ctx)
            BulletinHelper.show_success(tr("applied"), get_last_fragment())
        except Exception as e:
            self._module_errors[mod.MOD_ID] = str(e)
            log(f"[yiway_tweaks] toggle {mod.MOD_ID} err: {e}")
            BulletinHelper.show_error(tr("error_mod", name=mod.MOD_ID, err=str(e)[:60]), get_last_fragment())

    def _open_module_sheet(self, mod):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        sheet = M3SheetBuilder(self, act, tr(mod.TITLE_KEY), tr(mod.DESC_KEY))
        sheet.new_group()
        sheet.add_switch(
            mod.ENABLED_KEY,
            "Включить этот твик" if get_lang() == "ru" else "Enable this tweak",
            default=self.config.get_bool(mod.ENABLED_KEY),
            on_change=lambda v: self._toggle_module(mod, v),
        )
        try:
            mod.build_settings(self.ctx, sheet)
        except Exception as e:
            log(f"[yiway_tweaks] build_settings {mod.MOD_ID} err: {e}\n{traceback.format_exc()}")
            sheet.new_group().add_info("Ошибка настроек", str(e))
        sheet.show()

    def _open_diagnostics(self):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        ru = get_lang() == "ru"
        svc = self.get_java_class("com.ylway.tweaks.YiwayServiceManager")
        bridge = self.get_java_class("com.ylway.tweaks.YiwayDexBridge")
        app_ctx = self.ctx.get_app_context()
        doze = bool(bridge.isIgnoringBatteryOptimizations(app_ctx)) if (bridge and app_ctx) else False
        lines = [
            f"yiway_tweaks v{PLUGIN_VERSION} (@ylway)",
            f"Core DEX: {'OK' if self._dex_cl else 'MISSING'}",
            f"Doze whitelist: {'OK' if doze else 'NO (ограничено!)'}",
            f"Engine running: {bool(svc.isEngineRunning()) if svc else False}",
            f"Uptime: {svc.getFormattedUptime() if svc else '-'}",
            f"FGS timeouts: {svc.getTimeoutCount() if svc else 0}",
            f"Unexpected stops: {svc.getUnexpectedKillCount() if svc else 0}",
            f"Module errors: {len(self._module_errors)}",
        ]
        for mid, err in self._module_errors.items():
            lines.append(f"  • {mid}: {err[:80]}")

        sheet = M3SheetBuilder(self, act, tr("btn_diag"), "ETG 13.4.6 • Android Runtime")
        sheet.new_group().add_info("Состояние" if ru else "Status", "\n".join(lines))
        if not doze and bridge and app_ctx:
            sheet.add_action(
                "Открыть настройки батареи" if ru else "Open battery settings",
                "Поставь exteraGram → «Не экономить»" if ru else "Set exteraGram to Unrestricted",
                on_click=lambda: bridge.openBatteryOptimizationSettings(app_ctx),
                accent=True,
            )
        sheet.show()

    def _open_github_sheet(self):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        ru = get_lang() == "ru"
        sheet = M3SheetBuilder(self, act, tr("gh_title"), "Локальный режим + опциональный GitHub каталог" if ru else "Local-first + optional GitHub catalog")
        sheet.new_group()
        sheet.add_selector("gh_mode", tr("gh_mode"), tr("gh_mode_opts"), default=0)
        sheet.add_input("gh_owner", tr("gh_repo_owner"), "Например: your-github-nick" if ru else "Your GitHub username", default="")
        sheet.add_input("gh_repo", tr("gh_repo_name"), default="yiway_tweaks")

        def _check():
            owner = self.config.get_str("gh_owner", "")
            repo = self.config.get_str("gh_repo", "yiway_tweaks")
            branch = self.config.get_str("gh_branch", "main")
            if not owner:
                BulletinHelper.show_info(tr("gh_not_configured"), get_last_fragment())
                return
            def _bg():
                try:
                    res = check_for_updates(owner, repo, branch)
                    msg = tr("gh_update_found", ver=res["remote_version"]) if res["has_update"] else tr("gh_up_to_date", ver=res["local_version"])
                    run_on_ui_thread(lambda: BulletinHelper.show_success(msg, get_last_fragment()))
                except Exception as e:
                    run_on_ui_thread(lambda: BulletinHelper.show_error(tr("gh_err", err=str(e)[:60]), get_last_fragment()))
            threading.Thread(target=_bg, daemon=True).start()

        sheet.new_group().add_action(tr("gh_check_btn"), on_click=_check, accent=True)
        sheet.show()

    def _backup_settings(self):
        try:
            d = self.config.get_data_dir()
            ts = time.strftime("%Y%m%d_%H%M%S")
            out = os.path.join(d, f"yiway_settings_{ts}.json")
            with open(out, "w", encoding="utf-8") as f:
                json.dump(self.config.dump_all(), f, ensure_ascii=False, indent=2)
            BulletinHelper.show_success(tr("export_done", path=os.path.basename(out)), get_last_fragment())
        except Exception as e:
            BulletinHelper.show_error(str(e), get_last_fragment())

    def _reset_settings(self):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        b = AlertDialogBuilder(act)
        b.set_title(tr("btn_reset"))
        b.set_message("Сбросить все настройки yiway_tweaks по умолчанию?" if get_lang() == "ru" else "Reset all yiway_tweaks settings?")
        b.set_positive_button(tr("ok"), lambda d, _w: (
            self.config.reset_all(),
            BulletinHelper.show_success(tr("reset_done"), frag),
            self._reload_ui(),
            d.dismiss(),
        ))
        b.set_negative_button(tr("cancel"), lambda d, _w: d.dismiss())
        b.show()

    def _reload_ui(self):
        try:
            PluginsController.getInstance().loadPluginSettings(PLUGIN_ID)
        except Exception:
            pass

    def create_settings(self):
        on_n = sum(1 for m in ALL_MODULES if self.config.get_bool(m.ENABLED_KEY))
        items = [
            make_hero_card(self, on_n, len(ALL_MODULES), PLUGIN_VERSION),
            make_quick_actions_row(self, [
                (tr("btn_diag"), self._open_diagnostics),
                (tr("btn_github"), self._open_github_sheet),
                (tr("btn_backup"), self._backup_settings),
                ("Сброс" if get_lang() == "ru" else "Reset", self._reset_settings),
            ]),
        ]

        sections = [
            ("bg", tr("sec_bg")),
            ("ui", tr("sec_ui")),
            ("tools", tr("sec_tools")),
        ]
        for sec_id, sec_title in sections:
            mods = [m for m in ALL_MODULES if m.SECTION == sec_id]
            if not mods:
                continue
            items.append(make_section_header(sec_title))
            total = len(mods)
            for idx, m in enumerate(mods):
                items.append(make_tweak_card(self, m, idx, total, self._toggle_module, self._open_module_sheet))

        return items


plugin = YiwayTweaksPlugin()

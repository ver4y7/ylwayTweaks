# -*- coding: utf-8 -*-
"""
ylwayTweaks Store Loader v0.4 (@ylway)
- Unified M3 Expressive geometry: flat telemetry header -> gradient -> convex 28dp body -> pinned bottom nav (28dp top corners)
- Live RAM (process + baseline delta), battery temperature, CPU & per-module telemetry breakdown
- M3 Expressive ⋮ popup menu + long-press multiselect (Select all / Deselect all / conditional Remove selected)
- Pull-to-refresh wavy circular progress & elastic bottom "End" overscroll
- Internal deeplink router: tg://ylway?... and tg://shortcuts?...
"""
import importlib.util
import json
import os
import shutil
import sys
import threading
import time
import traceback

from android.content import Intent
from android.graphics import Color, PorterDuff, PorterDuffColorFilter, Typeface
from android.graphics.drawable import GradientDrawable
from android.net import Uri
from android.os import Handler, Looper
from android.text import TextUtils, TextWatcher
from android.util import TypedValue
from android.view import Gravity, HapticFeedbackConstants, View
from android.webkit import ValueCallback
from android.widget import EditText, FrameLayout, ImageView, LinearLayout, ScrollView, TextView
from android_utils import log, run_on_ui_thread
from base_plugin import AppEvent, BasePlugin, MethodHook
from client_utils import get_last_fragment
from com.exteragram.messenger.plugins import PluginsController
from dalvik.system import DexClassLoader, InMemoryDexClassLoader
from java import dynamic_proxy, jarray, jboolean, jclass, jdouble, jfloat, jint, jlong
from java.io import File as JFile
from java.lang import Boolean as JBoolean, Class as JClass, Object, Runnable as JRunnable
from java.nio import ByteBuffer
from org.telegram.messenger import ApplicationLoader
from ui.alert import AlertDialogBuilder

from .config import (
    DEFAULT_GH_BRANCH,
    DEFAULT_GH_OWNER,
    DEFAULT_GH_REPO,
    PLUGIN_ID,
    PLUGIN_VERSION,
    ConfigStore,
    is_newer_version,
)
from .github_sync import (
    check_updates_summary,
    fetch_catalog,
    install_tweak_from_github,
    load_cached_catalog,
    load_installed,
    uninstall_tweak,
)
from .i18n import get_lang, get_lang_mode, set_lang_mode, tr
from .ui_m3 import (
    MATCH_PARENT,
    WRAP_CONTENT,
    M3SheetBuilder,
    _dp,
    _dpf,
    _i32,
    _keep,
    accent_color,
    alpha_color,
    apply_card_shape,
    apply_press_scale,
    canvas_bg_color,
    contrast_on,
    make_click,
    make_custom_row,
    make_hero_header,
    make_pill_badge,
    make_pill_button,
    make_section_header,
    make_switch_view,
    show_sheet_toast,
    surface_color,
    text_primary,
    text_secondary,
)

__id__ = "ylwayTweaks"
__name__ = "ylwayTweaks"
__description__ = "ylwayTweaks v0.4 — modular M3 Expressive tweak store & loader for exteraGram 13.4.6+ (@ylway)."
__author__ = "@ylway"
__version__ = "0.4"
__app_version__ = ">=12.10.6"
__sdk_version__ = ">=1.4.4.3"

class _StaticJavaWrapper:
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
    def __init__(self, plugin, mod_dir=""):
        self.plugin = plugin
        self.config = plugin.config
        self.mod_dir = mod_dir

    def get_app_context(self):
        try:
            return ApplicationLoader.applicationContext
        except Exception:
            return None

    def get_java_class(self, class_name: str):
        return self.plugin.get_java_class(class_name)

    def load_bundled_dex(self, filename: str):
        if self.mod_dir:
            cand = os.path.join(self.mod_dir, filename)
            if os.path.isfile(cand):
                return self.plugin.load_dex_file(cand)
        return self.plugin.load_bundled_dex(filename)

    def tr(self, key: str, **kwargs):
        return tr(key, **kwargs)

    def get_lang(self):
        return get_lang()

    def get_loaded_module(self, mod_id: str):
        return self.plugin._loaded_mods.get(mod_id)

    def refresh_ui(self):
        self.plugin._reload_ui()


class _ActivityResultHook(MethodHook):
    """Routes system file picker (SAF) results back into YiwayNativeTweaks."""

    def __init__(self, plugin):
        self.plugin = plugin

    def before_hooked_method(self, param):
        try:
            nt = self.plugin.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
            if nt is None:
                return
            req_code = int(param.args[0])
            res_code = int(param.args[1])
            data = param.args[2] if len(param.args) > 2 else None
            if bool(nt.handleActivityResult(param.thisObject, req_code, res_code, data)):
                param.setResult(None)
        except Exception as e:
            log(f"[ylwayTweaks] onActivityResult warn: {e}")


class _OpenUrlHook(MethodHook):
    """Intercepts internal tg://ylway?... and tg://shortcuts?... deeplinks."""

    def __init__(self, plugin):
        self.plugin = plugin

    def before_hooked_method(self, param):
        try:
            if not param.args or len(param.args) < 2:
                return
            raw = param.args[1]
            url_str = str(raw).strip() if raw is not None else ""
            low = url_str.lower()
            if low == "tg://ylway" or low.startswith("tg://ylway?"):
                param.setResult(None)
                run_on_ui_thread(lambda u=url_str: self.plugin.handle_internal_deeplink(u))
            elif low == "tg://shortcuts" or low.startswith("tg://shortcuts?"):
                pair = self.plugin._loaded_mods.get("shortcuts")
                if pair is not None:
                    fn = getattr(pair[0], "handle_deeplink", None)
                    if fn is not None:
                        param.setResult(None)
                        fn(pair[1], url_str)
        except Exception as e:
            log(f"[ylwayTweaks] OpenUrl hook warn: {e}")


class _ActionBarMenuHook(MethodHook):
    """Applies unified M3 Expressive shell (flat telemetry header -> gradient -> 28dp body -> pinned bottom nav) & working ⋮ popup."""

    def __init__(self, plugin):
        self.plugin = plugin

    def after_hooked_method(self, param):
        try:
            act_frag = param.thisObject
            f_plug = act_frag.getClass().getDeclaredField("plugin")
            f_plug.setAccessible(True)
            p_obj = f_plug.get(act_frag)
            if p_obj is None or str(p_obj.getId()) != PLUGIN_ID:
                return
            for fname in ("translateItem", "resetItem", "headerFadeView"):
                c = act_frag.getClass()
                while c is not None:
                    try:
                        f = c.getDeclaredField(fname)
                        f.setAccessible(True)
                        item = f.get(act_frag)
                        if item is not None:
                            item.setVisibility(View.GONE)
                        break
                    except Exception:
                        c = c.getSuperclass()

            ab = None
            c = act_frag.getClass()
            while c is not None:
                try:
                    f_ab = c.getDeclaredField("actionBar")
                    f_ab.setAccessible(True)
                    ab = f_ab.get(act_frag)
                    break
                except Exception:
                    c = c.getSuperclass()
            if ab is None:
                return

            menu = ab.createMenu()
            if menu is not None:
                more = menu.getItem(9701)
                if more is None:
                    from org.telegram.messenger import R
                    more = menu.addItem(9701, R.drawable.ic_ab_other)
                    more.setContentDescription("Menu")
                plugin_ref = self.plugin
                plugin_ref._more_menu_item = more
                # Native TG ActionBarMenuItem submenu — rebuilt right before toggleSubMenu() so items stay dynamic!
                more.setOnClickListener(make_click(lambda _v, m=more: plugin_ref._show_native_overflow_menu(m)))

            root = param.getResult()
            if root is not None:
                self.plugin._attach_main_shell(act_frag, root, ab)
        except Exception as e:
            log(f"[ylwayTweaks] header menu/shell hook warn: {e}\n{traceback.format_exc()}")


class _HideTranslateHook(MethodHook):
    """Keeps ETG's standalone translate and reset buttons hidden on ylwayTweaks (they live inside ⋮ menu)."""

    def after_hooked_method(self, param):
        try:
            act_frag = param.thisObject
            f_plug = act_frag.getClass().getDeclaredField("plugin")
            f_plug.setAccessible(True)
            p_obj = f_plug.get(act_frag)
            if p_obj is None or str(p_obj.getId()) != PLUGIN_ID:
                return
            for fname in ("translateItem", "resetItem"):
                try:
                    f = act_frag.getClass().getDeclaredField(fname)
                    f.setAccessible(True)
                    item = f.get(act_frag)
                    if item is not None:
                        item.setVisibility(View.GONE)
                except Exception:
                    pass
        except Exception:
            pass


class YiwayTweaksPlugin(BasePlugin):
    def __init__(self):
        super().__init__()
        self.config = ConfigStore(self)
        self.ctx = _PluginContext(self)
        self._dex_cl = None
        self._java_cache = {}
        self._sub_dex_cache = {}
        self._loaded_mods = {}       # tid -> (module_obj, mod_ctx)
        self._module_errors = {}
        self._mod_metrics = {}       # tid -> {"load_ms": float, "pss_delta": float}
        self._current_tab = 0        # 0=Installed (legacy alias kept for plugins)
        self._busy_ids = set()
        self._selected_ids = set()
        self._select_mode = False
        self._header_hook = None
        self._header_hook_ok = False
        self._url_hooks = []
        self._catalog_fetching = False
        self._bulk_updating = False
        self._shell_attached = False
        self._active_elastic = None
        self._active_list = None
        self._tel_refs = {}
        self._tel_handler = None
        self._tel_runnable = None
        self._startup_baseline_pss = 0.0
        self._startup_baseline_temp = 0.0
        self._sheet_stack = []
        self._installed_cache = None
        self._catalog_cache = None
        self._more_menu_item = None
        # Dual-drawer state
        self._settings_open = False
        self._catalog_open = False
        self._settings_drawer = None
        self._catalog_drawer = None
        self._catalog_dock_bg = None
        self._catalog_content = None
        self._catalog_elastic = None
        self._settings_content = None
        self._scrim_view = None
        self._dock_normal_row = None
        self._dock_sel_row = None
        self._dock_cat_pill = None
        self._dock_sel_count = None
        self._dock_sel_all_btn = None
        self._search_bar = None
        self._search_input = None
        self._search_open = False
        self._search_query = ""
        self._settings_h = 0
        self._cat_collapsed_y = 0
        self._dock_body_h = 0
        self._dock_total_h = 0
        self._shell_ctx = None
        self._shell_proxies = []

    def _keep_shell(self, obj):
        self._shell_proxies.append(obj)
        return obj

    def _matches_search(self, entry: dict) -> bool:
        q = (self._search_query or "").strip().lower()
        if not q:
            return True
        hay = " ".join([
            str(entry.get("id", "")),
            str(entry.get("title", "")),
            str(entry.get("title_ru", "")),
            str(entry.get("desc", "")),
            str(entry.get("desc_ru", "")),
            self._tweak_title(entry),
            self._tweak_desc(entry),
        ]).lower()
        return q in hay

    def _update_dock_state(self):
        try:
            installed = self._get_installed()
            cat = self._get_catalog()
            store_dir = self.config.get_store_dir()
            upd = check_updates_summary(store_dir, cat) if cat else {"total_updates": 0}
            upd_n = int(upd.get("total_updates", 0) or 0)
            cat_n = len((cat or {}).get("tweaks") or [])

            if self._dock_cat_pill is not None:
                if upd_n > 0:
                    self._dock_cat_pill.setText(tr("dock_updates", n=upd_n))
                else:
                    self._dock_cat_pill.setText(str(cat_n))

            sel_mode = bool(self._select_mode or self._selected_ids)
            if self._dock_normal_row is not None and self._dock_sel_row is not None:
                self._dock_normal_row.setVisibility(View.GONE if sel_mode else View.VISIBLE)
                self._dock_sel_row.setVisibility(View.VISIBLE if sel_mode else View.GONE)
            if sel_mode:
                if self._dock_sel_count is not None:
                    self._dock_sel_count.setText(tr("multiselect_hint", n=len(self._selected_ids)))
                if self._dock_sel_all_btn is not None:
                    all_sel = bool(installed) and len(self._selected_ids) >= len(installed)
                    self._dock_sel_all_btn.setText(tr("dock_clear_all") if all_sel else tr("dock_select_all"))
        except Exception as e:
            log(f"[ylwayTweaks] _update_dock_state warn: {e}")

    def show_toast(self, message: str, is_error: bool = False):
        """Shows toast OVER active BottomSheet when one is open, else native Bulletin."""
        run_on_ui_thread(lambda: show_sheet_toast(self, None, str(message), is_error=bool(is_error)))

    def _get_installed(self, force: bool = False) -> dict:
        if force or self._installed_cache is None:
            self._installed_cache = load_installed(self.config.get_store_dir())
        return self._installed_cache

    def _get_catalog(self, force: bool = False) -> dict:
        if force or self._catalog_cache is None:
            self._catalog_cache = load_cached_catalog(self.config.get_store_dir())
        return self._catalog_cache

    def _find_res_file(self, filename: str):
        try:
            from elyx import assets
            a = assets.get(filename)
            if a is not None and hasattr(a, "path") and os.path.exists(str(a.path)):
                return str(a.path), a
        except Exception:
            pass
        app_ctx = self.ctx.get_app_context()
        if app_ctx is not None:
            base = str(app_ctx.getFilesDir().getAbsolutePath())
            for cand in (
                os.path.join(base, "plugins", "ElyxPlugins", PLUGIN_ID, PLUGIN_ID, "res", filename),
                os.path.join(base, "plugins", "ElyxPlugins", PLUGIN_ID, "res", filename),
            ):
                if os.path.isfile(cand):
                    return cand, None
        return None, None

    def load_dex_file(self, abs_path: str):
        if abs_path in self._sub_dex_cache:
            return self._sub_dex_cache[abs_path]
        bridge = self.get_java_class("com.ylway.tweaks.YiwayDexBridge")
        app_ctx = self.ctx.get_app_context()
        if bridge is not None and app_ctx is not None:
            try:
                cl = bridge.loadDexFromPath(app_ctx, str(abs_path))
                if cl is not None:
                    self._sub_dex_cache[abs_path] = cl
                    return cl
            except Exception as e:
                log(f"[ylwayTweaks] load_dex_file warn: {e}")
        return None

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
                dest_dir = JFile(app_ctx.getFilesDir(), "ylway_dex")
                if not dest_dir.exists():
                    dest_dir.mkdirs()
                dest = JFile(dest_dir, filename)
                if dest.exists():
                    dest.setWritable(True, True)
                    dest.delete()
                shutil.copyfile(path, dest.getAbsolutePath())
                dest.setWritable(False, False)
                dest.setReadOnly()
                opt = app_ctx.getDir("ylway_dex_opt", 0).getAbsolutePath()
                cl = DexClassLoader(dest.getAbsolutePath(), opt, None, parent_cl)
                self._sub_dex_cache[filename] = cl
                return cl
        except Exception as e:
            log(f"[ylwayTweaks] load_bundled_dex({filename}) err: {e}")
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
            log(f"[ylwayTweaks] get_java_class({class_name}) err: {e}")
            return None

    def _sync_lang(self):
        mode = self.config.get_str("ui_lang_mode", "en")
        set_lang_mode(mode)
        self._apply_anim_scale()
        svc = self.get_java_class("com.ylway.tweaks.YiwayServiceManager")
        if svc is not None:
            try:
                svc.setRussian(get_lang() == "ru")
            except Exception:
                pass

    def _anim_scale(self) -> float:
        mode = self.config.get_int("ui_anim_mode", 0)
        if mode == 1:
            return 0.55
        if mode == 2:
            return 0.05
        return 1.0

    def _anim_ms(self, base_ms: int) -> int:
        s = self._anim_scale()
        return 0 if s <= 0.01 else max(1, int(round(base_ms * s)))

    def _apply_anim_scale(self):
        m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
        if m3 is not None:
            try:
                m3.setAnimationScale(self._anim_scale())
            except Exception:
                pass

    def _dbg(self, msg: str):
        if self.config.get_bool("ui_debug_logs", False):
            log(f"[ylwayTweaks:dbg] {msg}")

    def _install_header_menu_hook(self):
        if self._header_hook is not None:
            return
        try:
            cls = JClass.forName("com.exteragram.messenger.plugins.ui.PluginSettingsActivity")
            for m in cls.getDeclaredMethods():
                if m.getName() == "createView" and len(m.getParameterTypes()) == 1:
                    m.setAccessible(True)
                    self._header_hook = self.hook_method(m, _ActionBarMenuHook(self))
                    self._header_hook_ok = self._header_hook is not None
                elif m.getName() == "updateTranslateItem":
                    m.setAccessible(True)
                    self.hook_method(m, _HideTranslateHook())
        except Exception as e:
            log(f"[ylwayTweaks] PluginSettingsActivity hook skipped: {e}")
            self._header_hook_ok = False
        try:
            la = JClass.forName("org.telegram.ui.LaunchActivity")
            for m in la.getDeclaredMethods():
                if m.getName() == "onActivityResult" and len(m.getParameterTypes()) == 3:
                    m.setAccessible(True)
                    self.hook_method(m, _ActivityResultHook(self))
                    break
        except Exception as e:
            log(f"[ylwayTweaks] LaunchActivity.onActivityResult hook warn: {e}")
        try:
            br = JClass.forName("org.telegram.messenger.browser.Browser")
            res = self.hook_all_methods(br, "openUrl", _OpenUrlHook(self))
            if res:
                self._url_hooks.extend(res if isinstance(res, (list, tuple, set)) else [res])
                log(f"[ylwayTweaks] Browser.openUrl hooked ({len(self._url_hooks)})")
        except Exception as e:
            log(f"[ylwayTweaks] Browser.openUrl hook warn: {e}")

    def _register_loader_modules(self):
        """Expose loader submodules under 'ylway_pkg' for dynamically downloaded tweaks."""
        import types as _types
        from . import config as _cfg, i18n as _i18n, ui_m3 as _ui_m3
        pkg = sys.modules.get("ylway_pkg")
        if pkg is None:
            pkg = _types.ModuleType("ylway_pkg")
            sys.modules["ylway_pkg"] = pkg
        sys.modules["ylway_pkg.config"] = _cfg
        sys.modules["ylway_pkg.i18n"] = _i18n
        sys.modules["ylway_pkg.ui_m3"] = _ui_m3
        pkg.config = _cfg
        pkg.i18n = _i18n
        pkg.ui_m3 = _ui_m3

    def _load_tweak_module(self, tid: str, meta: dict):
        store_dir = self.config.get_store_dir()
        mod_dir = os.path.join(store_dir, "tweaks", tid)
        mod_py = os.path.join(mod_dir, "module.py")
        if not os.path.isfile(mod_py):
            return None
        try:
            tel = self.get_java_class("com.ylway.tweaks.YiwayTelemetry")
            pss_before = float(tel.getProcessPssMb()) if tel is not None else 0.0
            t0 = time.monotonic()
            self._register_loader_modules()
            if mod_dir not in sys.path:
                sys.path.insert(0, mod_dir)
            spec = importlib.util.spec_from_file_location(f"ylway_tweak_{tid}_{int(time.time())}", mod_py)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mctx = _PluginContext(self, mod_dir=mod_dir)
            self._loaded_mods[tid] = (mod, mctx)
            self._module_errors.pop(tid, None)
            if self.config.get_bool(mod.ENABLED_KEY, True):
                mod.enable(mctx)
            load_ms = (time.monotonic() - t0) * 1000.0
            pss_after = float(tel.getProcessPssMb()) if tel is not None else pss_before
            self._mod_metrics[tid] = {
                "load_ms": round(load_ms, 1),
                "pss_delta": round(max(0.0, pss_after - pss_before), 2),
            }
            return mod
        except Exception as e:
            self._module_errors[tid] = str(e)
            log(f"[ylwayTweaks] load tweak {tid} err: {e}\n{traceback.format_exc()}")
            return None

    def _unload_tweak_module(self, tid: str):
        pair = self._loaded_mods.pop(tid, None)
        self._mod_metrics.pop(tid, None)
        if pair is None:
            return
        mod, mctx = pair
        try:
            mod.on_unload(mctx)
        except Exception as e:
            log(f"[ylwayTweaks] unload tweak {tid} err: {e}")

    def _capture_startup_baseline(self, installed: dict):
        try:
            tel = self.get_java_class("com.ylway.tweaks.YiwayTelemetry")
            app_ctx = self.ctx.get_app_context()
            if tel is None:
                return
            pss = float(tel.getProcessPssMb())
            temp = float(tel.getBatteryTempC(app_ctx)) if app_ctx is not None else -1.0
            self._startup_baseline_pss = pss
            self._startup_baseline_temp = temp
            saved_base = float(self.config.get("telemetry_baseline_pss_mb", 0.0) or 0.0)
            if saved_base <= 0.0 or not installed:
                self.config.set("telemetry_baseline_pss_mb", round(pss, 1))
                self.config.set("telemetry_baseline_temp_c", round(temp, 1))
                self.config.set("telemetry_baseline_ts", int(time.time()))
        except Exception as e:
            log(f"[ylwayTweaks] baseline capture warn: {e}")

    def on_plugin_load(self):
        self._dex_cl = self.load_bundled_dex("classes.dex")
        self._sync_lang()
        self._install_header_menu_hook()

        store_dir = self.config.get_store_dir()
        installed = self._get_installed(force=True)
        self._capture_startup_baseline(installed)
        tel = self.get_java_class("com.ylway.tweaks.YiwayTelemetry")
        if tel is not None:
            try:
                tel.startBackground(self.ctx.get_app_context())
            except Exception:
                pass
        for tid, meta in installed.items():
            self._load_tweak_module(tid, meta)
        self.log(f"ylwayTweaks v{PLUGIN_VERSION} store loader ready ({len(self._loaded_mods)} installed)")

    def on_plugin_unload(self):
        self._stop_tel_ticker()
        tel = self.get_java_class("com.ylway.tweaks.YiwayTelemetry")
        if tel is not None:
            try:
                tel.stopBackground()
            except Exception:
                pass
        for tid in list(self._loaded_mods.keys()):
            self._unload_tweak_module(tid)
        if self._header_hook is not None:
            try:
                self.unhook_method(self._header_hook)
            except Exception:
                pass
            self._header_hook = None
        for h in list(self._url_hooks):
            try:
                self.unhook_method(h)
            except Exception:
                pass
        self._url_hooks.clear()
        self._java_cache.clear()
        self._sub_dex_cache.clear()
        self._dex_cl = None

    def on_send_message_hook(self, account: int, params):
        pair = self._loaded_mods.get("export")
        if pair is not None:
            fn = getattr(pair[0], "on_send_message_hook", None)
            if fn is not None:
                try:
                    res = fn(pair[1], account, params)
                    if res is not None:
                        return res
                except Exception as e:
                    log(f"[ylwayTweaks] send_message forward warn: {e}")
        return HookResult()

    def on_app_event(self, event_type: AppEvent):
        for tid, (mod, mctx) in list(self._loaded_mods.items()):
            fn = getattr(mod, "on_app_event", None)
            if fn is not None:
                try:
                    fn(mctx, event_type)
                except Exception:
                    pass

    def pre_request_hook(self, request_name: str, account: int, request):
        pair = self._loaded_mods.get("messages")
        if pair is not None:
            fn = getattr(pair[0], "on_pre_request", None)
            if fn is not None:
                try:
                    return fn(request_name)
                except Exception:
                    pass
        return None

    def _reload_ui(self):
        run_on_ui_thread(self._reload_ui_sync)

    def _reload_ui_sync(self):
        try:
            PluginsController.getInstance().loadPluginSettings(PLUGIN_ID)
        except Exception:
            pass

    def _tweak_title(self, meta: dict) -> str:
        tid = meta.get("id", "")
        if get_lang() == "ru":
            return meta.get("title_ru") or tr(f"t_{tid}_title")
        return meta.get("title") or tr(f"t_{tid}_title")

    def _tweak_desc(self, meta: dict) -> str:
        tid = meta.get("id", "")
        if get_lang() == "ru":
            return meta.get("desc_ru") or tr(f"t_{tid}_desc")
        return meta.get("desc") or tr(f"t_{tid}_desc")

    def _gh_coords(self):
        return (
            self.config.get_str("gh_owner", DEFAULT_GH_OWNER).strip() or DEFAULT_GH_OWNER,
            self.config.get_str("gh_repo", DEFAULT_GH_REPO).strip() or DEFAULT_GH_REPO,
            self.config.get_str("gh_branch", DEFAULT_GH_BRANCH).strip() or DEFAULT_GH_BRANCH,
        )

    def _open_url(self, url: str):
        try:
            app = self.ctx.get_app_context()
            if app is not None:
                intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                app.startActivity(intent)
        except Exception as e:
            self.show_toast(str(e), is_error=True)

    def _telemetry_summary(self) -> dict:
        tel = self.get_java_class("com.ylway.tweaks.YiwayTelemetry")
        app_ctx = self.ctx.get_app_context()
        pss = heap = hmax = temp = cpu = 0.0
        batt = -1
        if tel is not None:
            try:
                raw = str(tel.snapshot(app_ctx) or "")
                parts = raw.split("|")
                if len(parts) >= 6:
                    pss = float(parts[0])
                    heap = float(parts[1])
                    hmax = float(parts[2])
                    temp = float(parts[3])
                    batt = int(parts[4])
                    cpu = float(parts[5])
            except Exception:
                pass
        base = float(self.config.get("telemetry_baseline_pss_mb", 0.0) or 0.0)
        if base <= 0.0:
            base = self._startup_baseline_pss or pss
        delta = pss - base
        if delta >= 110.0 or temp >= 41.0 or cpu >= 25.0:
            sk, sc = "tel_load_high", 0xFFEF5350
        elif delta >= 55.0 or temp >= 37.5 or cpu >= 10.0:
            sk, sc = "tel_load_med", 0xFFFFA726
        else:
            sk, sc = "tel_load_low", 0xFF66BB6A
        return {
            "pss": pss, "baseline": base, "delta": delta,
            "heap": heap, "hmax": hmax, "temp": temp, "batt": batt, "cpu": cpu,
            "status_key": sk, "status_color": sc,
        }

    def _update_telemetry_views(self):
        refs = self._tel_refs
        if not refs:
            return
        try:
            installed = self._get_installed()
            active_n = sum(
                1 for _t, (mod, _mc) in self._loaded_mods.items()
                if self.config.get_bool(mod.ENABLED_KEY, True)
            )
            info = self._telemetry_summary()
            sel_n = len(self._selected_ids)

            top_tv = refs.get("top")
            bot_tv = refs.get("bot")
            badge_tv = refs.get("badge")
            if top_tv is not None:
                if sel_n > 0 or self._select_mode:
                    top_txt = tr("multiselect_hint", n=sel_n)
                else:
                    top_txt = tr("brand_sub", ver=PLUGIN_VERSION, installed=len(installed), active=active_n)
                if getattr(self, "_last_tel_top", None) != top_txt:
                    self._last_tel_top = top_txt
                    top_tv.setText(top_txt)
            if badge_tv is not None:
                b_key = info["status_key"]
                if getattr(self, "_last_tel_badge", None) != b_key:
                    self._last_tel_badge = b_key
                    bc = _i32(info["status_color"])
                    badge_tv.setText(tr(b_key))
                    badge_tv.setTextColor(bc)
                    gd = badge_tv.getBackground()
                    if gd is not None:
                        gd.setColor(alpha_color(bc, 0x26))
            if bot_tv is not None:
                sign = "+" if info["delta"] >= 0 else ""
                temp_s = f"{info['temp']:.1f}°C" if info["temp"] > 0 else "—"
                bot_txt = f"RAM {info['pss']:.0f} MB ({sign}{info['delta']:.0f} MB)  •  {temp_s}  •  CPU {info['cpu']:.1f}%"
                if getattr(self, "_last_tel_bot", None) != bot_txt:
                    self._last_tel_bot = bot_txt
                    bot_tv.setText(bot_txt)
            dock_sig = (sel_n, bool(self._select_mode), len(installed))
            if getattr(self, "_last_dock_sig", None) != dock_sig:
                self._last_dock_sig = dock_sig
                self._update_dock_state()
        except Exception as e:
            log(f"[ylwayTweaks] telemetry update warn: {e}")

    def _start_tel_ticker(self):
        self._stop_tel_ticker()
        if not self._tel_refs:
            return
        self._tel_handler = Handler(Looper.getMainLooper())
        plugin_ref = self

        class _TelTick(dynamic_proxy(JRunnable)):
            def run(inner_self):
                if plugin_ref._tel_handler is None:
                    return
                plugin_ref._update_telemetry_views()
                if plugin_ref._tel_handler is not None:
                    plugin_ref._tel_handler.postDelayed(inner_self, 5000)

        self._tel_runnable = self._keep_shell(_TelTick())
        self._tel_handler.postDelayed(self._tel_runnable, 5000)

    def _stop_tel_ticker(self):
        if self._tel_handler is not None and self._tel_runnable is not None:
            try:
                self._tel_handler.removeCallbacks(self._tel_runnable)
            except Exception:
                pass
        self._tel_handler = None
        self._tel_runnable = None

    def _open_telemetry_sheet(self):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return

        def _live_tel():
            d = self._telemetry_summary()
            sign = "+" if d["delta"] >= 0 else ""
            temp_s = f"{d['temp']:.1f}°C ({d['batt']}%)" if d["temp"] > 0 else "—"
            return (
                f"Process RAM (PSS): {d['pss']:.1f} MB\n"
                f"Baseline (0 tweaks): {d['baseline']:.1f} MB\n"
                f"Delta from baseline: {sign}{d['delta']:.1f} MB\n"
                f"Java Heap: {d['heap']:.1f} / {d['hmax']:.0f} MB\n"
                f"Battery temp: {temp_s}\n"
                f"Process CPU: {d['cpu']:.1f}%\n"
                f"Status: {tr(d['status_key'])}"
            )

        def _live_mods():
            if not self._mod_metrics:
                return "—"
            ranked = sorted(
                self._mod_metrics.items(),
                key=lambda kv: (kv[1].get("pss_delta", 0.0), kv[1].get("load_ms", 0.0)),
                reverse=True,
            )[:6]
            lines = []
            for tid, met in ranked:
                lines.append(f"• {tid}: +{met.get('pss_delta', 0.0):.1f} MB • {met.get('load_ms', 0.0):.0f} ms")
            return "\n".join(lines)

        def _reset_base():
            d = self._telemetry_summary()
            self.config.set("telemetry_baseline_pss_mb", round(d["pss"], 1))
            self.config.set("telemetry_baseline_temp_c", round(d["temp"], 1))
            self.config.set("telemetry_baseline_ts", int(time.time()))
            self.show_toast(tr("tel_baseline_saved", pss=d["pss"]))
            self._update_telemetry_views()

        sheet = M3SheetBuilder(self, act, tr("tel_title"), tr("tel_sub"))
        sheet.new_group().add_info("", "", live_body_fn=_live_tel)
        sheet.new_group(tr("tel_breakdown")).add_info("", "", live_body_fn=_live_mods)
        sheet.new_group().add_action(
            tr("tel_reset_baseline"),
            "",
            on_click=_reset_base,
            accent=True,
        )
        sheet.add_action(
            tr("menu_status"),
            tr("status_sub"),
            on_click=lambda: (sheet.dismiss(), self._open_status_sheet()),
        )
        sheet.show()

    def _close_drawers(self):
        if self._settings_open:
            self._set_settings_open(False)
        if self._catalog_open:
            self._set_catalog_open(False)

    def _set_settings_open(self, open_: bool):
        sd = self._settings_drawer
        if sd is None:
            return
        open_ = bool(open_)
        if open_ and self._catalog_open:
            self._set_catalog_open(False)
        self._settings_open = open_
        m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
        d = self._anim_ms(240)
        collapsed_y = float(-max(0, int(self._settings_h)))
        target_y = 0.0 if open_ else collapsed_y
        if self._settings_content is not None and open_:
            self._settings_content.setVisibility(View.VISIBLE)
        sd.animate().cancel()
        anim = sd.animate().translationY(target_y).setDuration(d).withLayer()
        if not open_ and self._settings_content is not None:
            sc_ref = self._settings_content
            class _HideSet(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    if not self._settings_open:
                        sc_ref.setVisibility(View.GONE)
            anim.withEndAction(self._keep_shell(_HideSet()))
        anim.start()
        if self._settings_content is not None:
            sc_parent = self._settings_content.getParent()
            if sc_parent is not None:
                sc_parent.animate().cancel()
                sc_parent.animate().alpha(1.0 if open_ else 0.0).setDuration(d).start()
        if self._scrim_view is not None:
            self._scrim_view.setVisibility(View.VISIBLE if (open_ or self._catalog_open) else View.GONE)
            self._scrim_view.animate().alpha(1.0 if (open_ or self._catalog_open) else 0.0).setDuration(d).start()
        if open_ and self._catalog_dock_bg is not None and m3 is not None:
            m3.setMorphTopDockMode(self._catalog_dock_bg, -1.0)

    def _set_catalog_open(self, open_: bool):
        cd = self._catalog_drawer
        if cd is None:
            return
        open_ = bool(open_)
        if open_ and self._settings_open:
            self._set_settings_open(False)
        self._catalog_open = open_
        if self._catalog_content is not None and open_:
            self._catalog_content.setVisibility(View.VISIBLE)
        if open_:
            self._rebuild_catalog_drawer_content()
        m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
        d = self._anim_ms(250)
        target_y = 0.0 if open_ else float(max(0, int(self._cat_collapsed_y)))
        cd.animate().cancel()
        anim = cd.animate().translationY(target_y).setDuration(d).withLayer()
        if not open_ and self._catalog_content is not None:
            cc_ref = self._catalog_content
            class _HideCat(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    if not self._catalog_open:
                        cc_ref.setVisibility(View.GONE)
            anim.withEndAction(self._keep_shell(_HideCat()))
        anim.start()
        if self._catalog_dock_bg is not None and m3 is not None:
            m3.setMorphTopDockMode(self._catalog_dock_bg, 1.0 if open_ else -1.0)
        if self._scrim_view is not None:
            self._scrim_view.setVisibility(View.VISIBLE if (open_ or self._settings_open) else View.GONE)
            self._scrim_view.animate().alpha(1.0 if (open_ or self._settings_open) else 0.0).setDuration(d).start()

    def _toggle_search(self):
        sb = self._search_bar
        if sb is None:
            return
        self._search_open = not self._search_open
        d = self._anim_ms(200)
        sb.animate().cancel()
        if self._search_open:
            sb.setVisibility(View.VISIBLE)
            sb.setAlpha(0.0)
            sb.setTranslationY(float(_dp(18)))
            sb.animate().alpha(1.0).translationY(0.0).setDuration(d).start()
            if self._search_input is not None:
                try:
                    self._search_input.requestFocus()
                except Exception:
                    pass
        else:
            def _hide_sb():
                if not self._search_open:
                    sb.setVisibility(View.GONE)

            class _HideRun(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    _hide_sb()

            sb.animate().alpha(0.0).translationY(float(_dp(18))).setDuration(d).withEndAction(_keep(_HideRun())).start()
            if self._search_query:
                self._search_query = ""
                if self._search_input is not None:
                    try:
                        self._search_input.setText("")
                    except Exception:
                        pass
                self._reload_ui()
                if self._catalog_open:
                    self._rebuild_catalog_drawer_content()

    def _maybe_auto_check_catalog(self):
        try:
            if not self.config.get_bool("cat_auto_check", True):
                return
            now = int(time.time())
            last_ts = self.config.get_int("cat_last_check_ts", 0)
            if (now - last_ts) >= 3600:
                self.config.set("cat_last_check_ts", now)
                self._refresh_catalog(notify=False)
        except Exception as e:
            self._dbg(f"auto_check warn: {e}")

    def _clear_catalog_cache(self):
        try:
            p = os.path.join(self.config.get_store_dir(), "catalog_cache.json")
            if os.path.isfile(p):
                os.remove(p)
            self._catalog_cache = None
            self.show_toast(tr("set_cache_cleared"))
            self._refresh_catalog(notify=False)
        except Exception as e:
            self.show_toast(str(e), is_error=True)

    def _build_settings_drawer_content(self, ctx):
        box = self._settings_content
        if box is None:
            return
        box.removeAllViews()
        o, r, b = self._gh_coords()
        m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")

        def _add_hdr(title_text, top_dp=12):
            gt = TextView(ctx)
            gt.setText(title_text)
            gt.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.6)
            gt.setTypeface(Typeface.DEFAULT_BOLD)
            gt.setTextColor(accent_color())
            gt.setPadding(_dp(10), _dp(top_dp), _dp(10), _dp(5))
            box.addView(gt)

        def _add_group_row(row_view, pos, total):
            lp = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            if pos > 0:
                lp.topMargin = _dp(2.5)
            box.addView(row_view, lp)

        def _action_row(title, sub, on_tap, pos, total, acc=False, dng=False, badge=""):
            row = LinearLayout(ctx)
            row.setOrientation(LinearLayout.HORIZONTAL)
            row.setGravity(Gravity.CENTER_VERTICAL)
            row.setPadding(_dp(15), _dp(11), _dp(14), _dp(11))
            apply_card_shape(self, row, pos, total, ripple=True)
            apply_press_scale(self, row)
            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)
            tv = TextView(ctx)
            tv.setText(title)
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14.3)
            tv.setTypeface(Typeface.DEFAULT_BOLD)
            tv.setTextColor(_i32(0xFFEF5350) if dng else (accent_color() if acc else text_primary()))
            col.addView(tv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            if sub:
                sv = TextView(ctx)
                sv.setText(sub)
                sv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11.7)
                sv.setTextColor(text_secondary())
                col.addView(sv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            row.addView(col, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))
            if badge:
                bc = _i32(0xFFEF5350) if dng else accent_color()
                row.addView(make_pill_badge(ctx, badge, alpha_color(bc, 0x26), bc))
            row.setClickable(True)
            row.setOnClickListener(make_click(lambda _v, f=on_tap: f()))
            _add_group_row(row, pos, total)

        def _switch_row(key, title, sub, default, pos, total, on_change):
            row = LinearLayout(ctx)
            row.setOrientation(LinearLayout.HORIZONTAL)
            row.setGravity(Gravity.CENTER_VERTICAL)
            row.setPadding(_dp(15), _dp(10), _dp(12), _dp(10))
            apply_card_shape(self, row, pos, total, ripple=False)
            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)
            tv = TextView(ctx)
            tv.setText(title)
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14.3)
            tv.setTypeface(Typeface.DEFAULT_BOLD)
            tv.setTextColor(text_primary())
            col.addView(tv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            if sub:
                sv = TextView(ctx)
                sv.setText(sub)
                sv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11.6)
                sv.setTextColor(text_secondary())
                col.addView(sv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            lp_c = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
            lp_c.rightMargin = _dp(8)
            row.addView(col, lp_c)
            val = self.config.get_bool(key, default)

            def _on_t(checked):
                self.config.set(key, bool(checked))
                if on_change is not None:
                    on_change(bool(checked))

            row.addView(make_switch_view(self, ctx, val, _on_t))
            _add_group_row(row, pos, total)

        # ---- Group 1: Telemetry & Load ----
        _add_hdr(tr("set_tel_group"), top_dp=4)
        d = self._telemetry_summary()
        sign = "+" if d["delta"] >= 0 else ""
        temp_s = f"{d['temp']:.1f}°C ({d['batt']}%)" if d["temp"] > 0 else "—"
        top_mods = sorted(
            self._mod_metrics.items(),
            key=lambda kv: (kv[1].get("pss_delta", 0.0), kv[1].get("load_ms", 0.0)),
            reverse=True,
        )[:3]
        lines = [f"RAM {d['pss']:.1f} MB ({sign}{d['delta']:.1f} MB)  •  {temp_s}  •  CPU {d['cpu']:.1f}%"]
        for tid, met in top_mods:
            lines.append(f"• {tid}: +{met.get('pss_delta', 0.0):.1f} MB ({met.get('load_ms', 0.0):.0f} ms)")
        info_card = LinearLayout(ctx)
        info_card.setOrientation(LinearLayout.VERTICAL)
        info_card.setPadding(_dp(15), _dp(11), _dp(15), _dp(11))
        apply_card_shape(self, info_card, 0, 3, ripple=False)
        info_tv = TextView(ctx)
        info_tv.setText("\n".join(lines))
        info_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.2)
        info_tv.setTextColor(text_primary())
        info_card.addView(info_tv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        _add_group_row(info_card, 0, 3)

        def _save_base():
            cur = self._telemetry_summary()
            self.config.set("telemetry_baseline_pss_mb", round(cur["pss"], 1))
            self.config.set("telemetry_baseline_temp_c", round(cur["temp"], 1))
            self.config.set("telemetry_baseline_ts", int(time.time()))
            self.show_toast(tr("tel_baseline_saved", pss=cur["pss"]))
            self._update_telemetry_views()
            self._build_settings_drawer_content(ctx)

        _action_row(tr("tel_reset_baseline"), f"Baseline: {d['baseline']:.1f} MB", _save_base, 1, 3, acc=True)
        _action_row(tr("menu_status"), tr("status_sub"), self._open_status_sheet, 2, 3)

        # ---- Group 2: Interface & Physics ----
        _add_hdr(tr("set_ui_group"))
        sel_card = LinearLayout(ctx)
        sel_card.setOrientation(LinearLayout.VERTICAL)
        sel_card.setPadding(_dp(15), _dp(10), _dp(15), _dp(12))
        apply_card_shape(self, sel_card, 0, 3, ripple=False)
        st = TextView(ctx)
        st.setText(tr("set_anim_title"))
        st.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14.3)
        st.setTypeface(Typeface.DEFAULT_BOLD)
        st.setTextColor(text_primary())
        sel_card.addView(st, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        cur_anim = self.config.get_int("ui_anim_mode", 0)
        anim_labels = [tr("set_anim_expressive"), tr("set_anim_fast"), tr("set_anim_min")]
        if m3 is not None:
            def _on_anim(idx):
                self.config.set("ui_anim_mode", int(idx))
                self._apply_anim_scale()

            class _AnimCb(dynamic_proxy(ValueCallback)):
                def onReceiveValue(inner_self, idx):
                    _on_anim(int(idx))

            lp_sel = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            lp_sel.topMargin = _dp(8)
            sel_card.addView(
                m3.createConnectedSelector(
                    ctx,
                    "",
                    "",
                    jarray(jclass("java.lang.String"))(anim_labels),
                    int(cur_anim),
                    False,
                    self._keep_shell(_AnimCb()),
                ),
                lp_sel,
            )
        _add_group_row(sel_card, 0, 4)

        def _on_elastic(val):
            if m3 is not None and self._catalog_elastic is not None:
                try:
                    m3.setElasticBottomEnabled(self._catalog_elastic, bool(val))
                except Exception:
                    pass

        _switch_row("ui_elastic_end", tr("set_elastic_title"), tr("set_elastic_sub"), True, 1, 4, _on_elastic)
        _switch_row(
            "ui_compact_cards",
            tr("set_compact_title"),
            tr("set_compact_sub"),
            False,
            2,
            4,
            lambda _v: (self._reload_ui(), self._rebuild_catalog_drawer_content() if self._catalog_open else None),
        )
        _ru_ui = get_lang() == "ru"
        _switch_row(
            "ui_toast_overlay",
            "Уведомления поверх окон" if _ru_ui else "Toasts above sheets",
            "Показывать тосты над открытыми окнами твиков" if _ru_ui else "Draw plugin toasts over open bottom sheets",
            True,
            3,
            4,
            None,
        )

        # ---- Group 3: Catalog & Updates ----
        _add_hdr(tr("set_store_group"))
        _switch_row("cat_auto_check", tr("set_auto_check_title"), tr("set_auto_check_sub"), True, 0, 3, None)
        _action_row(tr("set_clear_cache"), tr("set_clear_cache_sub"), self._clear_catalog_cache, 1, 3)
        _action_row(tr("set_check_all"), f"{o}/{r} ({b})", lambda: self._refresh_catalog(notify=True), 2, 3, acc=True)

        # ---- Group 4: Backup, Language & Debug ----
        _add_hdr(tr("set_backup_group"))
        _action_row(tr("btn_backup"), "JSON", self._backup_settings, 0, 5)
        _action_row(tr("btn_restore"), "JSON", self._restore_settings, 1, 5)
        _switch_row("ui_debug_logs", tr("set_debug_title"), tr("set_debug_sub"), False, 2, 5, None)
        _action_row(
            tr("set_lang_title"),
            "System (Русский)" if get_lang_mode() == "sys" else "English",
            lambda: (self._toggle_language(), self._build_settings_drawer_content(ctx)),
            3,
            5,
            badge=("RU" if get_lang() == "ru" else "EN"),
        )
        _action_row(tr("btn_reset"), "", self._reset_settings, 4, 5, dng=True)

        # ---- Group 5: About ----
        _add_hdr(tr("set_about_group"))
        _action_row(tr("menu_open_github"), f"https://github.com/{o}/{r}", lambda: self._open_url(f"https://github.com/{o}/{r}"), 0, 2)
        _action_row("@ylway", f"ylwayTweaks v{PLUGIN_VERSION}", lambda: self._open_url("https://t.me/ylway"), 1, 2, badge=f"v{PLUGIN_VERSION}")

    def _rebuild_catalog_drawer_content(self):
        box = self._catalog_content
        ctx = self._shell_ctx
        if box is None or ctx is None:
            return
        box.removeAllViews()
        installed = self._get_installed()
        cat = self._get_catalog()
        cat_tweaks = [e for e in (cat.get("tweaks") or []) if self._matches_search(e)]
        compact = self.config.get_bool("ui_compact_cards", False)
        if not cat_tweaks:
            tv = TextView(ctx)
            tv.setText(tr("catalog_loading") if self._catalog_fetching else tr("catalog_empty"))
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5)
            tv.setTextColor(text_secondary())
            tv.setGravity(Gravity.CENTER)
            tv.setPadding(_dp(16), _dp(24), _dp(16), _dp(24))
            box.addView(tv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            return
        for sec_id, sec_key in (("bg", "sec_bg"), ("ui", "sec_ui"), ("tools", "sec_tools")):
            group = [e for e in cat_tweaks if e.get("section", "tools") == sec_id]
            if not group:
                continue
            gt = TextView(ctx)
            gt.setText(tr(sec_key))
            gt.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.6)
            gt.setTypeface(Typeface.DEFAULT_BOLD)
            gt.setTextColor(accent_color())
            gt.setPadding(_dp(10), _dp(10), _dp(10), _dp(4))
            box.addView(gt)
            n = len(group)
            for i, entry in enumerate(group):
                tid = str(entry.get("id", ""))
                rver = str(entry.get("version", "0.1"))
                inst_meta = installed.get(tid)
                has_upd = bool(inst_meta and is_newer_version(rver, str(inst_meta.get("version", "0"))))
                busy = tid in self._busy_ids
                card = LinearLayout(ctx)
                card.setOrientation(LinearLayout.HORIZONTAL)
                card.setGravity(Gravity.CENTER_VERTICAL)
                vp = _dp(9 if compact else 12)
                card.setPadding(_dp(14), vp, _dp(12), vp)
                apply_card_shape(self, card, i, n, ripple=False)
                col = LinearLayout(ctx)
                col.setOrientation(LinearLayout.VERTICAL)
                trow = LinearLayout(ctx)
                trow.setOrientation(LinearLayout.HORIZONTAL)
                trow.setGravity(Gravity.CENTER_VERTICAL)
                tv = TextView(ctx)
                tv.setText(self._tweak_title(entry))
                tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14.8)
                tv.setTypeface(Typeface.DEFAULT_BOLD)
                tv.setTextColor(text_primary())
                trow.addView(tv, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
                vb = make_pill_badge(ctx, f"v{rver}", alpha_color(accent_color(), 0x22), accent_color())
                lp_v = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
                lp_v.leftMargin = _dp(6)
                trow.addView(vb, lp_v)
                col.addView(trow, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
                if not compact:
                    dv = TextView(ctx)
                    dv.setText(self._tweak_desc(entry))
                    dv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.0)
                    dv.setTextColor(text_secondary())
                    dv.setMaxLines(2)
                    dv.setEllipsize(TextUtils.TruncateAt.END)
                    lp_d = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                    lp_d.topMargin = _dp(2)
                    col.addView(dv, lp_d)
                lp_c = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
                lp_c.rightMargin = _dp(8)
                card.addView(col, lp_c)
                if busy:
                    btn = make_pill_button(self, ctx, "…", filled=False, on_tap=lambda: None)
                elif has_upd:
                    btn = make_pill_button(self, ctx, tr("btn_update", ver=f"v{rver}"), filled=True, on_tap=lambda e=entry: self._install_or_update(e, True))
                elif inst_meta is not None:
                    btn = make_pill_button(self, ctx, tr("btn_uninstall"), filled=False, danger=True, on_tap=lambda t=tid, m=inst_meta: self._confirm_uninstall(t, m))
                else:
                    btn = make_pill_button(self, ctx, tr("btn_install"), filled=True, on_tap=lambda e=entry: self._install_or_update(e, False))
                card.addView(btn, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
                lp_row = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                if i > 0:
                    lp_row.topMargin = _dp(2.5)
                box.addView(card, lp_row)

    def _attach_main_shell(self, act_frag, root, ab):
        """Dual opposing drawers with pixel-matched 28dp lock-and-key corners:
        - Base: installed listView inside ElasticOverscrollLayout + convex 28dp body
        - Top drawer (_settings_drawer): Settings + telemetry header at bottom (convex bottom 28dp)
        - Bottom drawer (_catalog_drawer): Action Dock (MorphTopDockDrawable -1 concave <-> +1 convex) + Catalog list."""
        try:
            ctx = root.getContext()
            lv = None
            c = act_frag.getClass()
            while c is not None:
                try:
                    f_lv = c.getDeclaredField("listView")
                    f_lv.setAccessible(True)
                    lv = f_lv.get(act_frag)
                    break
                except Exception:
                    c = c.getSuperclass()
            if lv is None:
                return
            m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
            if m3 is None:
                return

            if root.findViewWithTag("ylway_shell_root") is not None:
                return

            self._shell_proxies = []
            self._shell_ctx = ctx
            self._settings_open = False
            self._catalog_open = False
            self._search_open = False
            self._apply_anim_scale()

            bg_col = canvas_bg_color()
            hdr_col = bg_col
            acc = accent_color()
            r28 = _dpf(28.0)
            elastic_bot = self.config.get_bool("ui_elastic_end", True)
            root.setBackgroundColor(_i32(hdr_col))
            try:
                ab.setBackgroundColor(_i32(hdr_col))
                ab.setCastShadows(False)
            except Exception:
                pass

            from org.telegram.messenger import R as TgR

            def _make_tg_icon(res_name, tint_col, size_dp=22):
                iv = ImageView(ctx)
                res_id = getattr(TgR.drawable, res_name, TgR.drawable.ic_ab_other)
                iv.setImageResource(res_id)
                iv.setColorFilter(PorterDuffColorFilter(_i32(tint_col), PorterDuff.Mode.SRC_IN))
                iv.setScaleType(ImageView.ScaleType.FIT_CENTER)
                return iv

            parent_lv = lv.getParent()
            if parent_lv is not None:
                parent_lv.removeView(lv)

            from org.telegram.messenger import AndroidUtilities
            from org.telegram.ui.ActionBar import ActionBar as TgActionBar
            dm = ctx.getResources().getDisplayMetrics()
            screen_h = int(dm.heightPixels)
            sb_h = int(AndroidUtilities.statusBarHeight)
            ab_h = int(TgActionBar.getCurrentActionBarHeight())
            top_bar_h = max(_dp(78), sb_h + ab_h + _dp(2))
            tel_h = _dp(58)
            dock_body_h = _dp(66)
            overlap_px = _dp(28)
            dock_total_h = dock_body_h + overlap_px
            self._dock_body_h = dock_body_h
            self._dock_total_h = dock_total_h

            settings_h = max(_dp(260), screen_h - dock_body_h)
            self._settings_h = max(_dp(180), settings_h - top_bar_h - tel_h)
            cat_h = max(_dp(340), screen_h - top_bar_h)
            self._cat_collapsed_y = max(_dp(180), cat_h - dock_total_h)

            shell = FrameLayout(ctx)
            shell.setTag("ylway_shell_root")
            shell.setBackgroundColor(_i32(hdr_col))

            # ---- Base layer: installed listView inside convex 28dp body ----
            base_col = LinearLayout(ctx)
            base_col.setOrientation(LinearLayout.VERTICAL)
            base_col.setBackgroundColor(_i32(hdr_col))
            base_col.setPadding(0, top_bar_h + tel_h, 0, 0)

            body_shell = LinearLayout(ctx)
            body_shell.setOrientation(LinearLayout.VERTICAL)
            body_shell.setBackgroundColor(_i32(bg_col))

            plugin_ref = self
            lv.setClipToPadding(False)
            m3.enforceListPadding(lv, 0, dock_total_h + _dp(20))

            class _NavCb(dynamic_proxy(ValueCallback)):
                def __init__(self, fn):
                    super().__init__()
                    self._fn = fn

                def onReceiveValue(self, _val):
                    try:
                        run_on_ui_thread(self._fn)
                    except Exception:
                        pass

            class _MainRefreshCb(dynamic_proxy(ValueCallback)):
                def onReceiveValue(inner_self, _val):
                    plugin_ref._update_all_installed_tweaks(from_pull=True)

            elastic = m3.createElasticScrollShell(ctx, lv, True, self._keep_shell(_MainRefreshCb()))
            elastic.setBackgroundColor(_i32(bg_col))
            m3.setElasticTopAction(elastic, tr("overscroll_to_settings"), self._keep_shell(_NavCb(lambda: plugin_ref._set_settings_open(True))))
            m3.setElasticBottomEnabled(elastic, True)
            m3.setElasticBottomAction(elastic, tr("overscroll_catalog"), self._keep_shell(_NavCb(lambda: plugin_ref._set_catalog_open(True))))
            m3.setElasticBottomInset(elastic, dock_body_h)
            body_shell.addView(elastic, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1.0))
            base_col.addView(body_shell, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1.0))
            shell.addView(base_col, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))

            # ---- Scrim overlay ----
            scrim = View(ctx)
            scrim.setBackgroundColor(_i32(0x70000000))
            scrim.setAlpha(0.0)
            scrim.setVisibility(View.GONE)
            scrim.setClickable(True)
            scrim.setOnClickListener(make_click(lambda _v: self._close_drawers()))
            shell.addView(scrim, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))

            # ---- Top Drawer: Settings + Telemetry handle (convex 28dp bottom) ----
            s_drawer = LinearLayout(ctx)
            s_drawer.setOrientation(LinearLayout.VERTICAL)
            s_bg_d = GradientDrawable()
            s_bg_d.setColor(_i32(bg_col))
            s_bg_d.setCornerRadii([0.0, 0.0, 0.0, 0.0, r28, r28, r28, r28])
            s_drawer.setBackground(s_bg_d)
            s_drawer.setClickable(True)

            s_scroll = ScrollView(ctx)
            s_scroll.setVerticalScrollBarEnabled(False)
            s_scroll.setPadding(_dp(12), top_bar_h + _dp(6), _dp(12), _dp(10))
            s_scroll.setAlpha(0.0)
            s_content = LinearLayout(ctx)
            s_content.setOrientation(LinearLayout.VERTICAL)
            s_content.setVisibility(View.GONE)
            s_scroll.addView(s_content, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

            def _refresh_tel_only():
                try:
                    tel_j = plugin_ref.get_java_class("com.ylway.tweaks.YiwayTelemetry")
                    if tel_j is not None:
                        tel_j.forceRefreshAsync(plugin_ref.ctx.get_app_context())
                except Exception:
                    pass
                plugin_ref._update_telemetry_views()

            s_elastic = m3.createElasticScrollShell(ctx, s_scroll, False, None)
            s_elastic.setBackgroundColor(_i32(bg_col))
            m3.setElasticTopInset(s_elastic, top_bar_h)
            m3.setElasticTopAction(s_elastic, tr("overscroll_top_ceiling"), self._keep_shell(_NavCb(_refresh_tel_only)))
            m3.setElasticBottomEnabled(s_elastic, True)
            m3.setElasticBottomAction(s_elastic, tr("overscroll_list"), self._keep_shell(_NavCb(lambda: plugin_ref._set_settings_open(False))))
            s_drawer.addView(s_elastic, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1.0))

            tel_hdr = LinearLayout(ctx)
            tel_hdr.setOrientation(LinearLayout.VERTICAL)
            tel_bg = GradientDrawable()
            tel_bg.setColor(_i32(hdr_col))
            tel_bg.setCornerRadii([0.0, 0.0, 0.0, 0.0, r28, r28, r28, r28])
            tel_hdr.setBackground(tel_bg)
            tel_hdr.setPadding(_dp(18), _dp(8), _dp(16), _dp(10))
            tel_hdr.setClickable(True)
            row1 = LinearLayout(ctx)
            row1.setOrientation(LinearLayout.HORIZONTAL)
            row1.setGravity(Gravity.CENTER_VERTICAL)
            top_tv = TextView(ctx)
            top_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5)
            top_tv.setTypeface(Typeface.DEFAULT_BOLD)
            top_tv.setTextColor(text_primary())
            top_tv.setSingleLine(True)
            top_tv.setEllipsize(TextUtils.TruncateAt.END)
            row1.addView(top_tv, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))
            badge_tv = make_pill_badge(ctx, tr("tel_load_low"), alpha_color(_i32(0xFF66BB6A), 0x26), _i32(0xFF66BB6A))
            badge_tv.setClickable(True)
            badge_tv.setOnClickListener(make_click(lambda _v: self._open_telemetry_sheet()))
            row1.addView(badge_tv, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
            tel_hdr.addView(row1, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            bot_tv = TextView(ctx)
            bot_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11.8)
            bot_tv.setTextColor(text_secondary())
            bot_tv.setSingleLine(True)
            bot_tv.setEllipsize(TextUtils.TruncateAt.END)
            tel_hdr.addView(bot_tv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            s_drawer.addView(tel_hdr, LinearLayout.LayoutParams(MATCH_PARENT, tel_h))
            s_drawer.setTranslationY(float(-self._settings_h))
            shell.addView(s_drawer, FrameLayout.LayoutParams(MATCH_PARENT, settings_h, Gravity.TOP))

            # ---- Bottom Drawer: Action Dock (MorphTopDockDrawable) + Catalog ----
            c_drawer = LinearLayout(ctx)
            c_drawer.setOrientation(LinearLayout.VERTICAL)
            dock_bg = m3.createMorphTopDockDrawable(int(_i32(hdr_col)), 28.0, -1.0)
            c_drawer.setBackground(dock_bg)
            c_drawer.setClickable(True)

            dock_area = LinearLayout(ctx)
            dock_area.setOrientation(LinearLayout.VERTICAL)
            dock_area.setPadding(_dp(16), overlap_px + _dp(2), _dp(14), _dp(10))

            dock_normal = LinearLayout(ctx)
            dock_normal.setOrientation(LinearLayout.HORIZONTAL)
            dock_normal.setGravity(Gravity.CENTER_VERTICAL)
            cat_ic = _make_tg_icon("msg_folders", text_primary(), 20)
            lp_ci = LinearLayout.LayoutParams(_dp(20), _dp(20))
            lp_ci.rightMargin = _dp(8)
            dock_normal.addView(cat_ic, lp_ci)
            cat_lbl = TextView(ctx)
            cat_lbl.setText(tr("dock_catalog"))
            cat_lbl.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15.0)
            cat_lbl.setTypeface(Typeface.DEFAULT_BOLD)
            cat_lbl.setTextColor(text_primary())
            dock_normal.addView(cat_lbl, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
            cat_pill = make_pill_badge(ctx, "0", alpha_color(acc, 0x26), acc)
            lp_cp = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            lp_cp.leftMargin = _dp(8)
            dock_normal.addView(cat_pill, lp_cp)
            dock_normal.addView(View(ctx), LinearLayout.LayoutParams(0, 1, 1.0))

            def _make_icon_btn(res_name, on_tap):
                wrap = FrameLayout(ctx)
                bg_b = GradientDrawable()
                bg_b.setColor(alpha_color(text_secondary(), 0x1E))
                bg_b.setCornerRadius(_dpf(19.0))
                wrap.setBackground(bg_b)
                iv = _make_tg_icon(res_name, text_primary(), 20)
                wrap.addView(iv, FrameLayout.LayoutParams(_dp(20), _dp(20), Gravity.CENTER))
                wrap.setClickable(True)
                apply_press_scale(self, wrap)
                wrap.setOnClickListener(make_click(lambda _v: on_tap()))
                lp_b = LinearLayout.LayoutParams(_dp(38), _dp(38))
                lp_b.leftMargin = _dp(6)
                dock_normal.addView(wrap, lp_b)

            _make_icon_btn("msg_search", self._toggle_search)
            _make_icon_btn("msg_share", lambda: self._open_tweak_sheet("export", self._get_installed().get("export", {})) if "export" in self._get_installed() else self.show_toast(tr("empty_installed_title")))
            dock_area.addView(dock_normal, LinearLayout.LayoutParams(MATCH_PARENT, _dp(44)))

            dock_sel = LinearLayout(ctx)
            dock_sel.setOrientation(LinearLayout.HORIZONTAL)
            dock_sel.setGravity(Gravity.CENTER_VERTICAL)
            dock_sel.setVisibility(View.GONE)
            sel_cnt = TextView(ctx)
            sel_cnt.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5)
            sel_cnt.setTypeface(Typeface.DEFAULT_BOLD)
            sel_cnt.setTextColor(text_primary())
            sel_cnt.setSingleLine(True)
            dock_sel.addView(sel_cnt, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))
            sel_cancel_btn = make_pill_button(self, ctx, tr("btn_cancel"), filled=False, on_tap=self._exit_multiselect)
            dock_sel.addView(sel_cancel_btn, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
            sel_all_btn = make_pill_button(self, ctx, tr("dock_select_all"), filled=False, on_tap=self._select_all_or_clear)
            lp_sa = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            lp_sa.leftMargin = _dp(5)
            dock_sel.addView(sel_all_btn, lp_sa)
            sel_del_btn = make_pill_button(self, ctx, tr("btn_uninstall"), filled=True, danger=True, on_tap=self._confirm_uninstall_selected)
            lp_sd = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            lp_sd.leftMargin = _dp(5)
            dock_sel.addView(sel_del_btn, lp_sd)
            dock_area.addView(dock_sel, LinearLayout.LayoutParams(MATCH_PARENT, _dp(44)))
            c_drawer.addView(dock_area, LinearLayout.LayoutParams(MATCH_PARENT, dock_total_h))

            cat_scroll = ScrollView(ctx)
            cat_scroll.setVerticalScrollBarEnabled(False)
            cat_bg_s = GradientDrawable()
            cat_bg_s.setColor(_i32(bg_col))
            cat_bg_s.setCornerRadii([r28, r28, r28, r28, 0.0, 0.0, 0.0, 0.0])
            cat_scroll.setBackground(cat_bg_s)
            cat_content = LinearLayout(ctx)
            cat_content.setOrientation(LinearLayout.VERTICAL)
            cat_content.setVisibility(View.GONE)
            cat_content.setPadding(_dp(12), _dp(10), _dp(12), _dp(28))
            cat_scroll.addView(cat_content, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

            class _RefreshCb(dynamic_proxy(ValueCallback)):
                def onReceiveValue(inner_self, _val):
                    plugin_ref._refresh_catalog(notify=True, from_pull=True)

            cat_elastic = m3.createElasticScrollShell(ctx, cat_scroll, True, self._keep_shell(_RefreshCb()))
            cat_elastic.setBackgroundColor(_i32(bg_col))
            m3.setElasticTopAction(cat_elastic, tr("overscroll_list"), self._keep_shell(_NavCb(lambda: plugin_ref._set_catalog_open(False))))
            m3.setElasticBottomEnabled(cat_elastic, elastic_bot)
            m3.setElasticBottomAction(cat_elastic, tr("overscroll_end"), None)
            c_drawer.addView(cat_elastic, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1.0))
            c_drawer.setTranslationY(float(self._cat_collapsed_y))
            shell.addView(c_drawer, FrameLayout.LayoutParams(MATCH_PARENT, cat_h, Gravity.BOTTOM))

            # ---- Floating live search bar right ABOVE Action Dock (smooth alpha + translationY) ----
            search_bar = LinearLayout(ctx)
            search_bar.setOrientation(LinearLayout.HORIZONTAL)
            search_bar.setGravity(Gravity.CENTER_VERTICAL)
            search_bar.setPadding(_dp(12), _dp(6), _dp(8), _dp(6))
            sb_bg = GradientDrawable()
            sb_bg.setColor(_i32(hdr_col))
            sb_bg.setCornerRadius(_dpf(22.0))
            search_bar.setBackground(sb_bg)
            search_bar.setElevation(_dpf(6.0))
            search_bar.setVisibility(View.GONE)
            search_bar.setAlpha(0.0)
            search_bar.setTranslationY(float(_dp(18)))

            s_ic = _make_tg_icon("msg_search", text_secondary(), 18)
            lp_si = LinearLayout.LayoutParams(_dp(18), _dp(18))
            lp_si.rightMargin = _dp(8)
            search_bar.addView(s_ic, lp_si)

            search_in = EditText(ctx)
            search_in.setHint(tr("dock_search_hint"))
            search_in.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14.0)
            search_in.setTextColor(text_primary())
            search_in.setHintTextColor(text_secondary())
            search_in.setSingleLine(True)
            search_in.setBackgroundColor(Color.TRANSPARENT)
            search_in.setPadding(0, _dp(6), 0, _dp(6))
            search_bar.addView(search_in, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))

            s_close = FrameLayout(ctx)
            s_close.addView(_make_tg_icon("msg_close", text_secondary(), 18), FrameLayout.LayoutParams(_dp(18), _dp(18), Gravity.CENTER))
            s_close.setClickable(True)
            s_close.setOnClickListener(make_click(lambda _v: self._toggle_search()))
            search_bar.addView(s_close, LinearLayout.LayoutParams(_dp(34), _dp(34)))

            class _SearchWatcher(dynamic_proxy(TextWatcher)):
                def beforeTextChanged(inner_self, s, st, cnt, aft):
                    pass

                def onTextChanged(inner_self, s, st, bef, cnt):
                    plugin_ref._search_query = str(s or "")
                    plugin_ref._reload_ui()
                    if plugin_ref._catalog_open:
                        plugin_ref._rebuild_catalog_drawer_content()

                def afterTextChanged(inner_self, s):
                    pass

            search_in.addTextChangedListener(self._keep_shell(_SearchWatcher()))
            lp_sbar = FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT, Gravity.BOTTOM)
            lp_sbar.leftMargin = _dp(12)
            lp_sbar.rightMargin = _dp(12)
            lp_sbar.bottomMargin = dock_body_h + _dp(10)
            shell.addView(search_bar, lp_sbar)

            # ---- Drag handlers (0 requestLayout during move!) ----
            def _make_drag(is_top):
                def _on_dy(dy):
                    dy = float(dy)
                    if is_top:
                        base = 0.0 if self._settings_open else float(-self._settings_h)
                        ny = max(float(-self._settings_h), min(0.0, base + dy))
                        s_drawer.setTranslationY(ny)
                        p = 1.0 - (abs(ny) / float(max(1, self._settings_h)))
                        s_scroll.setAlpha(p)
                        scrim.setVisibility(View.VISIBLE)
                        scrim.setAlpha(p)
                    else:
                        base = 0.0 if self._catalog_open else float(self._cat_collapsed_y)
                        ny = max(0.0, min(float(self._cat_collapsed_y), base + dy))
                        c_drawer.setTranslationY(ny)
                        p = 1.0 - (ny / float(max(1, self._cat_collapsed_y)))
                        m3.setMorphTopDockMode(dock_bg, -1.0 + 2.0 * p)
                        scrim.setVisibility(View.VISIBLE)
                        scrim.setAlpha(p)

                def _on_rel(vel_y):
                    vy = float(vel_y)
                    if is_top:
                        p = 1.0 - (abs(float(s_drawer.getTranslationY())) / float(max(1, self._settings_h)))
                        open_now = (vy > 450.0) or (vy >= -450.0 and p >= 0.45)
                        self._set_settings_open(open_now)
                    else:
                        p = 1.0 - (float(c_drawer.getTranslationY()) / float(max(1, self._cat_collapsed_y)))
                        open_now = (vy < -450.0) or (vy <= 450.0 and p >= 0.45)
                        self._set_catalog_open(open_now)

                class _DyCb(dynamic_proxy(ValueCallback)):
                    def onReceiveValue(inner_self, v):
                        _on_dy(v)

                class _RelCb(dynamic_proxy(ValueCallback)):
                    def onReceiveValue(inner_self, v):
                        _on_rel(v)

                class _TapRun(dynamic_proxy(JRunnable)):
                    def run(inner_self):
                        if is_top:
                            self._set_settings_open(not self._settings_open)
                        else:
                            if not (self._select_mode or self._selected_ids):
                                self._set_catalog_open(not self._catalog_open)

                return (
                    self._keep_shell(_DyCb()),
                    self._keep_shell(_RelCb()),
                    self._keep_shell(_TapRun()),
                )

            td_dy, td_rel, td_tap = _make_drag(True)
            m3.createDualDrawerHandleTouchTarget(tel_hdr, td_dy, td_rel, td_tap)
            cd_dy, cd_rel, cd_tap = _make_drag(False)
            m3.createDualDrawerHandleTouchTarget(dock_area, cd_dy, cd_rel, cd_tap)

            root.addView(shell, 0, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            try:
                ab.bringToFront()
            except Exception:
                pass

            self._shell_attached = True
            self._active_elastic = elastic
            self._active_list = lv
            self._settings_drawer = s_drawer
            self._settings_content = s_content
            self._catalog_drawer = c_drawer
            self._catalog_dock_bg = dock_bg
            self._catalog_content = cat_content
            self._catalog_elastic = cat_elastic
            self._scrim_view = scrim
            self._dock_normal_row = dock_normal
            self._dock_sel_row = dock_sel
            self._dock_cat_pill = cat_pill
            self._dock_sel_count = sel_cnt
            self._dock_sel_all_btn = sel_all_btn
            self._search_bar = search_bar
            self._search_input = search_in
            self._tel_refs = {"top": top_tv, "bot": bot_tv, "badge": badge_tv}

            self._build_settings_drawer_content(ctx)
            self._update_telemetry_views()
            self._update_dock_state()
            self._start_tel_ticker()
            self._maybe_auto_check_catalog()

            class _ShellAttachListener(dynamic_proxy(View.OnAttachStateChangeListener)):
                def onViewAttachedToWindow(inner_self, _v):
                    pass

                def onViewDetachedFromWindow(inner_self, _v):
                    plugin_ref._stop_tel_ticker()
                    plugin_ref._tel_refs = {}
                    plugin_ref._shell_proxies.clear()
                    plugin_ref._shell_attached = False

            shell.addOnAttachStateChangeListener(self._keep_shell(_ShellAttachListener()))
            run_on_ui_thread(self._reload_ui_sync)
        except Exception as e:
            self._shell_attached = False
            log(f"[ylwayTweaks] _attach_main_shell err: {e}\n{traceback.format_exc()}")

    def handle_internal_deeplink(self, url_str: str):
        """Routes tg://ylway?tab=installed|catalog|settings&tweak=<id>&action=<act>."""
        try:
            u = Uri.parse(str(url_str))
            tab_raw = str(u.getQueryParameter("tab") or "").strip().lower()
            tweak_id = str(u.getQueryParameter("tweak") or "").strip()
            action = str(u.getQueryParameter("action") or "").strip().lower()

            tab_map = {"installed": 0, "0": 0, "catalog": 1, "1": 1, "settings": 2, "2": 2}
            if tab_raw in tab_map:
                self._current_tab = tab_map[tab_raw]
                if self._shell_attached:
                    if self._current_tab == 1:
                        self._set_catalog_open(True)
                    elif self._current_tab == 2:
                        self._set_settings_open(True)
                    else:
                        self._close_drawers()

            # Ensure ylwayTweaks settings fragment is open
            frag = get_last_fragment()
            already_open = False
            if frag is not None and "PluginSettingsActivity" in str(frag.getClass().getName()):
                try:
                    f_p = frag.getClass().getDeclaredField("plugin")
                    f_p.setAccessible(True)
                    po = f_p.get(frag)
                    if po is not None and str(po.getId()) == PLUGIN_ID:
                        already_open = True
                except Exception:
                    pass
            if not already_open and frag is not None:
                from com.exteragram.messenger.plugins.ui import PluginSettingsActivity
                po = PluginsController.getInstance().plugins.get(PLUGIN_ID)
                if po is not None:
                    frag.presentFragment(PluginSettingsActivity(po))

            def _after_open():
                self._reload_ui_sync()
                if tweak_id:
                    installed = self._get_installed()
                    meta = installed.get(tweak_id)
                    if meta and tweak_id in self._loaded_mods:
                        self._open_tweak_sheet(tweak_id, meta)
                elif action == "refresh":
                    self._refresh_catalog(notify=True)
                elif action == "status":
                    self._open_status_sheet()
                elif action == "telemetry":
                    self._open_telemetry_sheet()
                elif action == "multiselect":
                    self._enter_multiselect()
                elif action == "select_all":
                    self._select_all_or_clear()
                elif action == "translate":
                    self._toggle_language()
                elif action == "github":
                    o, r, _ = self._gh_coords()
                    self._open_url(f"https://github.com/{o}/{r}")

            class _AfterOpenRun(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    _after_open()

            after_r = _AfterOpenRun()
            _keep(after_r)
            Handler(Looper.getMainLooper()).postDelayed(after_r, 350 if not already_open else 60)
        except Exception as e:
            log(f"[ylwayTweaks] handle_internal_deeplink err: {e}")

    def _enter_multiselect(self, initial_tid: str = ""):
        self._select_mode = True
        if initial_tid:
            self._selected_ids.add(initial_tid)
        self._update_telemetry_views()
        self._reload_ui()

    def _exit_multiselect(self):
        self._select_mode = False
        self._selected_ids.clear()
        self._update_telemetry_views()
        self._reload_ui()

    def _toggle_select(self, tid: str):
        if tid in self._selected_ids:
            self._selected_ids.discard(tid)
        else:
            self._selected_ids.add(tid)
            self._select_mode = True
        self._update_telemetry_views()
        self._reload_ui()

    def _select_all_or_clear(self):
        installed = self._get_installed()
        if not installed:
            return
        self._select_mode = True
        if len(self._selected_ids) >= len(installed):
            self._selected_ids.clear()
        else:
            self._selected_ids = set(installed.keys())
        self._update_telemetry_views()
        self._reload_ui()

    def _confirm_uninstall_selected(self):
        ids = list(self._selected_ids)
        if not ids:
            return
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return

        def _do():
            store_dir = self.config.get_store_dir()
            removed = 0
            for tid in ids:
                try:
                    self._unload_tweak_module(tid)
                    uninstall_tweak(store_dir, tid)
                    self._module_errors.pop(tid, None)
                    removed += 1
                except Exception as e:
                    log(f"[ylwayTweaks] bulk remove {tid} err: {e}")
            self._installed_cache = None
            self._exit_multiselect()
            self.show_toast(tr("tweak_removed", name=f"{removed} tweaks"))

        nt = self.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
        if nt is not None:
            from java.lang import Runnable as JRunnable

            class _Run(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    run_on_ui_thread(_do)

            r = _Run()
            _keep(r)
            nt.showConfirmDialog(
                act,
                tr("confirm_remove_multi_title", n=len(ids)),
                tr("confirm_remove_multi_msg"),
                tr("btn_uninstall"),
                tr("cancel"),
                True,
                r,
            )
        else:
            _do()

    def _show_native_overflow_menu(self, more_item):
        """Native Telegram/exteraGram ActionBarMenuItem submenu (rebuilt dynamically before opening)."""
        if more_item is None:
            return
        try:
            more_item.removeAllSubItems()
        except Exception:
            try:
                more_item.closeSubMenu()
            except Exception:
                pass
        from org.telegram.messenger import R
        installed = self._get_installed()
        is_sys = (get_lang_mode() == "sys")

        ic_sel = getattr(R.drawable, "msg_select", R.drawable.ic_ab_other)
        ic_del = getattr(R.drawable, "msg_delete", R.drawable.ic_ab_other)
        ic_tr = getattr(R.drawable, "msg_translate", R.drawable.ic_ab_other)
        ic_upd = getattr(R.drawable, "msg_retry", R.drawable.ic_ab_other)
        ic_info = getattr(R.drawable, "msg_info", R.drawable.ic_ab_other)
        ic_link = getattr(R.drawable, "msg_link", R.drawable.ic_ab_other)

        entries = []
        if self._current_tab == 0 and installed:
            all_sel = (len(self._selected_ids) >= len(installed))
            entries.append((9801, ic_sel, tr("menu_deselect_all") if all_sel else tr("menu_select_all"), "select_all", False))
            if self._selected_ids:
                entries.append((9802, ic_del, tr("menu_remove_selected", n=len(self._selected_ids)), "remove_sel", True))
        entries.append((9803, ic_tr, tr("menu_english") if is_sys else tr("menu_translate"), "translate", False))
        entries.append((9804, ic_upd, tr("menu_check_updates"), "refresh", False))
        entries.append((9805, ic_info, tr("menu_status"), "status", False))
        entries.append((9806, ic_link, tr("menu_open_github"), "github", False))

        def _dispatch(action_key: str):
            try:
                more_item.closeSubMenu()
            except Exception:
                pass
            if action_key == "select_all":
                self._select_all_or_clear()
            elif action_key == "remove_sel":
                self._confirm_uninstall_selected()
            elif action_key == "translate":
                self._toggle_language()
            elif action_key == "refresh":
                self._refresh_catalog(notify=True)
            elif action_key == "status":
                self._open_status_sheet()
            elif action_key == "github":
                o, r, _ = self._gh_coords()
                self._open_url(f"https://github.com/{o}/{r}")

        for iid, icon_res, label, act_key, is_danger in entries:
            sub = more_item.addSubItem(iid, icon_res, label)
            if sub is not None:
                if is_danger:
                    try:
                        sub.setColors(_i32(0xFFEF5350), _i32(0xFFEF5350))
                    except Exception:
                        pass
                sub.setOnClickListener(make_click(lambda _v, k=act_key: _dispatch(k)))

        try:
            more_item.toggleSubMenu()
        except Exception as e:
            log(f"[ylwayTweaks] toggleSubMenu warn: {e}")

    def _show_overflow_menu(self, anchor_view):
        if self._more_menu_item is not None:
            self._show_native_overflow_menu(self._more_menu_item)

    def _toggle_language(self):
        nxt = "en" if get_lang_mode() == "sys" else "sys"
        self.config.set("ui_lang_mode", nxt)
        self._sync_lang()
        self._reload_ui()

    def _refresh_catalog(self, notify: bool = True, from_pull: bool = False):
        if self._catalog_fetching:
            return
        self._catalog_fetching = True
        o, r, b = self._gh_coords()
        store_dir = self.config.get_store_dir()

        def _finish_spinner():
            m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
            if m3 is not None:
                for el in (self._catalog_elastic, self._active_elastic):
                    if el is not None:
                        try:
                            m3.finishElasticRefresh(el)
                        except Exception:
                            pass

        def _bg():
            try:
                cat = fetch_catalog(store_dir, o, r, b)
                self._catalog_cache = cat
                self.config.set("cat_last_check_ts", int(time.time()))
                n = len(cat.get("tweaks") or [])
                upd = check_updates_summary(store_dir, cat)
                if notify:
                    if upd["total_updates"] > 0:
                        msg = tr("gh_update_found", n=upd["total_updates"])
                    else:
                        msg = tr("catalog_updated", n=n)
                    self.show_toast(msg)
                self._reload_ui()
                if self._catalog_open:
                    run_on_ui_thread(self._rebuild_catalog_drawer_content)
                run_on_ui_thread(self._update_dock_state)
            except Exception as e:
                if notify:
                    self.show_toast(tr("gh_err", err=str(e)[:60]), is_error=True)
            finally:
                self._catalog_fetching = False
                run_on_ui_thread(_finish_spinner)

        threading.Thread(target=_bg, daemon=True).start()

    def _update_all_installed_tweaks(self, from_pull: bool = True):
        if getattr(self, "_bulk_updating", False):
            return
        self._bulk_updating = True
        o, r, b = self._gh_coords()
        store_dir = self.config.get_store_dir()

        def _finish_spinner():
            m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
            if m3 is not None and self._active_elastic is not None:
                try:
                    m3.finishElasticRefresh(self._active_elastic)
                except Exception:
                    pass

        def _bg():
            ok_count = 0
            err_count = 0
            try:
                cat = fetch_catalog(store_dir, o, r, b)
                self._catalog_cache = cat
                self.config.set("cat_last_check_ts", int(time.time()))
                installed = load_installed(store_dir)
                cat_map = {str(e.get("id", "")): e for e in (cat.get("tweaks") or [])}
                to_update = []
                for tid, inst_meta in installed.items():
                    entry = cat_map.get(tid)
                    if entry is None:
                        continue
                    rv = str(entry.get("version", "0"))
                    lv = str(inst_meta.get("version", "0"))
                    if is_newer_version(rv, lv):
                        to_update.append((tid, entry))
                if not to_update:
                    self.show_toast(tr("upd_all_none"))
                    return
                self.show_toast(tr("upd_all_progress", n=len(to_update)))
                for tid, entry in to_update:
                    try:
                        log(f"[ylwayTweaks] bulk update {tid} -> v{entry.get('version', '?')}")
                        if tid in self._loaded_mods:
                            self._unload_tweak_module(tid)
                        meta = install_tweak_from_github(store_dir, o, r, b, entry)
                        self._load_tweak_module(tid, meta)
                        ok_count += 1
                    except Exception as te:
                        err_count += 1
                        log(f"[ylwayTweaks] bulk update {tid} err: {te}")
                self._installed_cache = None
                self._reload_ui()
                run_on_ui_thread(self._update_telemetry_views)
                run_on_ui_thread(self._update_dock_state)
                if self._catalog_content is not None:
                    run_on_ui_thread(self._rebuild_catalog_drawer_content)
                if err_count > 0:
                    self.show_toast(tr("upd_all_done_err", k=ok_count, e=err_count), is_error=True)
                else:
                    self.show_toast(tr("upd_all_done", k=ok_count))
            except Exception as e:
                log(f"[ylwayTweaks] bulk update err: {e}")
                self.show_toast(tr("gh_err", err=str(e)[:60]), is_error=True)
            finally:
                self._bulk_updating = False
                run_on_ui_thread(_finish_spinner)

        threading.Thread(target=_bg, daemon=True).start()

    def _install_or_update(self, entry: dict, is_update: bool = False):
        tid = str(entry.get("id", ""))
        if not tid or tid in self._busy_ids:
            return
        self._busy_ids.add(tid)
        self._reload_ui()
        o, r, b = self._gh_coords()
        store_dir = self.config.get_store_dir()

        def _bg():
            try:
                if tid in self._loaded_mods:
                    self._unload_tweak_module(tid)
                meta = install_tweak_from_github(store_dir, o, r, b, entry)
                self._installed_cache = None
                self._load_tweak_module(tid, meta)
                name = self._tweak_title(meta)
                ver = meta["version"]
                msg = tr("tweak_updated", name=name, ver=ver) if is_update else tr("tweak_installed", name=name, ver=ver)
                self.show_toast(msg)
            except Exception as e:
                log(f"[ylwayTweaks] install {tid} err: {e}\n{traceback.format_exc()}")
                self.show_toast(tr("tweak_err", name=tid, err=str(e)[:60]), is_error=True)
            finally:
                self._busy_ids.discard(tid)
                self._reload_ui()
                if self._catalog_open:
                    run_on_ui_thread(self._rebuild_catalog_drawer_content)
                run_on_ui_thread(self._update_dock_state)

        threading.Thread(target=_bg, daemon=True).start()

    def _confirm_uninstall(self, tid: str, meta: dict):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        name = self._tweak_title(meta)

        def _do():
            try:
                self._unload_tweak_module(tid)
                uninstall_tweak(self.config.get_store_dir(), tid)
                self._installed_cache = None
                self._module_errors.pop(tid, None)
                self.show_toast(tr("tweak_removed", name=name))
                self._reload_ui()
                if self._catalog_open:
                    run_on_ui_thread(self._rebuild_catalog_drawer_content)
                run_on_ui_thread(self._update_dock_state)
            except Exception as e:
                self.show_toast(str(e), is_error=True)

        nt = self.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
        if nt is not None:
            from java.lang import Runnable as JRunnable

            class _Run(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    run_on_ui_thread(_do)

            r = _Run()
            _keep(r)
            nt.showConfirmDialog(
                act, tr("confirm_remove_title", name=name), tr("confirm_remove_msg", name=name),
                tr("btn_uninstall"), tr("cancel"), True, r,
            )
        else:
            _do()

    def _toggle_module(self, tid: str, checked: bool):
        pair = self._loaded_mods.get(tid)
        if pair is None:
            return
        mod, mctx = pair
        self.config.set(mod.ENABLED_KEY, bool(checked))
        try:
            if checked:
                mod.enable(mctx)
                self._module_errors.pop(tid, None)
            else:
                mod.disable(mctx)
            self.show_toast(tr("applied"))
            self._reload_ui()
        except Exception as e:
            self._module_errors[tid] = str(e)
            self.show_toast(tr("error_mod", name=tid, err=str(e)[:60]), is_error=True)

    def _open_tweak_sheet(self, tid: str, meta: dict):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        pair = self._loaded_mods.get(tid)
        if pair is None:
            return
        mod, mctx = pair
        ver = meta.get("version", "0.2")
        sheet = M3SheetBuilder(
            self,
            act,
            self._tweak_title(meta),
            self._tweak_desc(meta),
            version=ver,
            toggle_key=mod.ENABLED_KEY,
            toggle_default=self.config.get_bool(mod.ENABLED_KEY, True),
            on_toggle=lambda v: self._toggle_module(tid, v),
        )
        try:
            mod.build_settings(mctx, sheet)
        except Exception as e:
            log(f"[ylwayTweaks] build_settings {tid} err: {e}\n{traceback.format_exc()}")
            sheet.new_group().add_info("Error", str(e))

        sheet.new_group()
        sheet.add_action(
            tr("btn_uninstall"),
            f"{self._tweak_title(meta)} v{ver}",
            on_click=lambda: (sheet.dismiss(), self._confirm_uninstall(tid, meta)),
            danger=True,
        )
        sheet.show()

    def _open_status_sheet(self):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        svc = self.get_java_class("com.ylway.tweaks.YiwayServiceManager")
        dl = self.get_java_class("com.ylway.tweaks.YiwayDownloadController")
        bridge = self.get_java_class("com.ylway.tweaks.YiwayDexBridge")
        app_ctx = self.ctx.get_app_context()

        def _live_lines():
            doze = bool(bridge.isIgnoringBatteryOptimizations(app_ctx)) if (bridge and app_ctx) else False
            eng = bool(svc.isEngineRunning()) if svc else False
            up = str(svc.getFormattedUptime()) if svc else "—"
            ping_age = int(svc.getLastPingAgeSec()) if svc else -1
            ad = int(dl.getActiveDownloadCount()) if dl else 0
            to = int(svc.getTimeoutCount()) if svc else 0
            kl = int(svc.getUnexpectedKillCount()) if svc else 0
            return (
                f"Loader: v{PLUGIN_VERSION} (@ylway)\n"
                f"Tweaks: {len(self._loaded_mods)} installed • {len(self._module_errors)} errors\n"
                f"Doze whitelist: {'OK' if doze else 'NO (restricted!)'}\n"
                f"Background engine: {'ON' if eng else 'OFF'}\n"
                f"Uptime: {up}\n"
                f"Last ping: {f'{ping_age}s ago' if ping_age >= 0 else '—'}\n"
                f"Active downloads: {ad}\n"
                f"FGS timeouts / kills: {to} / {kl}"
            )

        doze_now = bool(bridge.isIgnoringBatteryOptimizations(app_ctx)) if (bridge and app_ctx) else False
        sheet = M3SheetBuilder(self, act, tr("status_title"), tr("status_sub"))
        sheet.new_group().add_info("", "", live_body_fn=_live_lines)
        if not doze_now and bridge and app_ctx:
            sheet.new_group().add_action(
                tr("btn_battery"),
                "Set exteraGram → Unrestricted",
                on_click=lambda: bridge.openBatteryOptimizationSettings(app_ctx),
                badge="Doze!",
                danger=True,
            )
        sheet.show()

    def _backup_settings(self):
        try:
            d = self.config.get_data_dir()
            ts = time.strftime("%Y%m%d_%H%M%S")
            fname = f"ylway_backup_{ts}.json"
            out = os.path.join(d, fname)
            payload = self.config.dump_all()
            payload["_installed"] = load_installed(self.config.get_store_dir())
            raw = json.dumps(payload, ensure_ascii=False, indent=2)
            with open(out, "w", encoding="utf-8") as f:
                f.write(raw)
            frag = get_last_fragment()
            act = frag.getParentActivity() if frag else None
            # Also save a user-accessible copy & open share sheet so backups aren't trapped in private storage!
            nt = self.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
            if act is not None and nt is not None:
                try:
                    ext = act.getExternalFilesDir(None)
                    if ext is not None:
                        exp_dir = os.path.join(str(ext.getAbsolutePath()), "ylway_exports")
                        os.makedirs(exp_dir, exist_ok=True)
                        ext_out = os.path.join(exp_dir, fname)
                        with open(ext_out, "w", encoding="utf-8") as f:
                            f.write(raw)
                        out = ext_out
                except Exception:
                    pass
                try:
                    nt.shareFile(act, out, "application/json", fname)
                except Exception:
                    pass
            self.show_toast(tr("backup_created", path=fname))
        except Exception as e:
            self.show_toast(str(e), is_error=True)

    def _restore_settings(self):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        nt = self.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
        if nt is not None:
            from android.webkit import ValueCallback

            def _on_picked(path_str):
                p = str(path_str or "").strip()
                if not p:
                    return
                try:
                    raw = str(nt.readFileUtf8(p))
                    data = json.loads(raw)
                    n = self.config.load_all(data)
                    self._sync_lang()
                    self.show_toast(tr("backup_restored", n=n, path=os.path.basename(p)))
                    self._reload_ui()
                    if self._catalog_open:
                        run_on_ui_thread(self._rebuild_catalog_drawer_content)
                    run_on_ui_thread(self._update_dock_state)
                except Exception as e:
                    self.show_toast(str(e), is_error=True)

            class _Cb(dynamic_proxy(ValueCallback)):
                def onReceiveValue(inner_self, val):
                    _on_picked(val)

            cb = _Cb()
            _keep(cb)
            dst = os.path.join(self.config.get_data_dir(), "picked_restore.json")
            # Use */* because many Android file managers gray out application/json!
            if bool(nt.openSystemFilePicker(act, "*/*", dst, cb)):
                return
        # Fallback: pick from local ylwayTweaks_data/
        d = self.config.get_data_dir()
        files = sorted(
            (f for f in os.listdir(d) if f.endswith(".json") and ("backup" in f or "settings" in f)),
            reverse=True,
        )
        if not files:
            self.show_toast(tr("backup_none"))
            return
        if nt is not None:
            from android.webkit import ValueCallback

            class _PickCb(dynamic_proxy(ValueCallback)):
                def onReceiveValue(inner_self, idx):
                    fp = os.path.join(d, files[int(idx)])
                    try:
                        with open(fp, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        n = self.config.load_all(data)
                        self._sync_lang()
                        self.show_toast(tr("backup_restored", n=n, path=os.path.basename(fp)))
                        self._reload_ui()
                        if self._catalog_open:
                            run_on_ui_thread(self._rebuild_catalog_drawer_content)
                        run_on_ui_thread(self._update_dock_state)
                    except Exception as e:
                        self.show_toast(str(e), is_error=True)

            pcb = _PickCb()
            _keep(pcb)
            nt.showPickerDialog(act, tr("btn_restore"), jarray(jclass("java.lang.String"))(files), tr("cancel"), pcb)

    def _reset_settings(self):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return

        def _do():
            self.config.reset_all()
            self._sync_lang()
            self.show_toast(tr("reset_done"))
            self._reload_ui()

        nt = self.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
        if nt is not None:
            from java.lang import Runnable as JRunnable

            class _Run(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    run_on_ui_thread(_do)

            r = _Run()
            _keep(r)
            nt.showConfirmDialog(act, tr("btn_reset"), tr("reset_confirm"), tr("ok"), tr("cancel"), True, r)
        else:
            _do()

    def _switch_tab(self, idx: int):
        idx = int(idx)
        self._current_tab = idx
        if idx != 0 and (self._select_mode or self._selected_ids):
            self._select_mode = False
            self._selected_ids.clear()
        if self._shell_attached:
            if idx == 1:
                if not load_cached_catalog(self.config.get_store_dir()).get("tweaks"):
                    self._refresh_catalog(notify=False)
                self._set_catalog_open(True)
            elif idx == 2:
                self._set_settings_open(True)
            else:
                self._close_drawers()
        self._update_telemetry_views()

    def _make_installed_card(self, tid: str, meta: dict, cat_map: dict, pos: int, total: int):
        is_sel_mode = self._select_mode or bool(self._selected_ids)
        is_selected = tid in self._selected_ids

        def _create(ctx, _rp, _ad, _lv):
            outer = FrameLayout(ctx)
            outer.setPadding(_dp(12), _dp(2 if pos > 0 else 1), _dp(12), _dp(2 if pos < total - 1 else 4))

            card = LinearLayout(ctx)
            card.setOrientation(LinearLayout.HORIZONTAL)
            card.setGravity(Gravity.CENTER_VERTICAL)
            compact = self.config.get_bool("ui_compact_cards", False)
            vp = _dp(9 if compact else 13)
            card.setPadding(_dp(16), vp, _dp(14), vp)
            card.setClickable(True)
            card.setLongClickable(True)
            apply_card_shape(self, card, pos, total, ripple=True)
            if is_selected:
                try:
                    r_o = _dpf(20.0)
                    r_i = _dpf(6.0)
                    rt = r_o if pos <= 0 else r_i
                    rb = r_o if (total <= 1 or pos >= total - 1) else r_i
                    sel_bg = GradientDrawable()
                    sel_bg.setColor(alpha_color(accent_color(), 0x2E))
                    sel_bg.setCornerRadii([rt, rt, rt, rt, rb, rb, rb, rb])
                    card.setBackground(sel_bg)
                except Exception:
                    pass
            apply_press_scale(self, card)

            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)

            trow = LinearLayout(ctx)
            trow.setOrientation(LinearLayout.HORIZONTAL)
            trow.setGravity(Gravity.CENTER_VERTICAL)

            tv = TextView(ctx)
            tv.setText(self._tweak_title(meta))
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15.5)
            tv.setTypeface(Typeface.DEFAULT_BOLD)
            tv.setTextColor(text_primary())
            tv.setSingleLine(True)
            tv.setEllipsize(TextUtils.TruncateAt.END)
            trow.addView(tv, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))

            ver = str(meta.get("version", "0.1"))
            vbadge = make_pill_badge(ctx, f"v{ver}", alpha_color(text_secondary(), 0x22), text_secondary())
            lp_v = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            lp_v.leftMargin = _dp(6)
            trow.addView(vbadge, lp_v)

            pair = self._loaded_mods.get(tid)
            if pair is not None:
                try:
                    sb = pair[0].get_status_badge(pair[1]) or ""
                    if sb:
                        warn = "!" in sb or "Doze" in sb or "Err" in sb
                        bc = _i32(0xFFFF7043) if warn else accent_color()
                        bv = make_pill_badge(ctx, sb, alpha_color(bc, 0x26), bc)
                        lp_b = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
                        lp_b.leftMargin = _dp(5)
                        trow.addView(bv, lp_b)
                except Exception:
                    pass

            col.addView(trow, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

            if not compact:
                dv = TextView(ctx)
                dv.setText(self._tweak_desc(meta))
                dv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.4)
                dv.setTextColor(text_secondary())
                dv.setMaxLines(2)
                dv.setEllipsize(TextUtils.TruncateAt.END)
                lp_d = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                lp_d.topMargin = _dp(2.5)
                col.addView(dv, lp_d)

            cat_entry = cat_map.get(tid)
            if cat_entry and is_newer_version(str(cat_entry.get("version", "0")), ver):
                rv = str(cat_entry.get("version"))
                urow = LinearLayout(ctx)
                urow.setOrientation(LinearLayout.HORIZONTAL)
                ubtn = make_pill_button(
                    self, ctx, "…" if tid in self._busy_ids else tr("btn_update", ver=f"v{rv}"),
                    filled=True, on_tap=lambda e=cat_entry: self._install_or_update(e, is_update=True),
                )
                urow.addView(ubtn, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
                lp_u = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                lp_u.topMargin = _dp(8)
                col.addView(urow, lp_u)

            lp_c = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
            lp_c.rightMargin = _dp(12)
            card.addView(col, lp_c)

            if is_sel_mode:
                card.setOnClickListener(make_click(lambda _v, t=tid: self._toggle_select(t)))
            else:
                enabled = self.config.get_bool(pair[0].ENABLED_KEY, True) if pair else False
                sw = make_switch_view(self, ctx, enabled, lambda checked, t=tid: self._toggle_module(t, checked))
                card.addView(sw)
                card.setOnClickListener(make_click(lambda _v, t=tid, m=meta: self._open_tweak_sheet(t, m)))

            class _LongSel(dynamic_proxy(View.OnLongClickListener)):
                def onLongClick(inner_self, v):
                    try:
                        v.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                    except Exception:
                        pass
                    self._enter_multiselect(tid)
                    return True

            lc = _LongSel()
            _keep(lc)
            card.setOnLongClickListener(lc)
            outer.addView(card, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            outer.setLayoutParams(LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            return outer

        return make_custom_row(_create)

    def _make_catalog_card(self, entry: dict, installed: dict, pos: int, total: int):
        tid = str(entry.get("id", ""))
        rver = str(entry.get("version", "0.1"))
        inst_meta = installed.get(tid)
        has_upd = bool(inst_meta and is_newer_version(rver, str(inst_meta.get("version", "0"))))
        busy = tid in self._busy_ids

        def _create(ctx, _rp, _ad, _lv):
            outer = FrameLayout(ctx)
            outer.setPadding(_dp(12), _dp(2 if pos > 0 else 1), _dp(12), _dp(2 if pos < total - 1 else 4))

            card = LinearLayout(ctx)
            card.setOrientation(LinearLayout.HORIZONTAL)
            card.setGravity(Gravity.CENTER_VERTICAL)
            compact = self.config.get_bool("ui_compact_cards", False)
            vp = _dp(9 if compact else 13)
            card.setPadding(_dp(16), vp, _dp(14), vp)
            apply_card_shape(self, card, pos, total, ripple=False)

            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)

            trow = LinearLayout(ctx)
            trow.setOrientation(LinearLayout.HORIZONTAL)
            trow.setGravity(Gravity.CENTER_VERTICAL)
            tv = TextView(ctx)
            tv.setText(self._tweak_title(entry))
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15.5)
            tv.setTypeface(Typeface.DEFAULT_BOLD)
            tv.setTextColor(text_primary())
            trow.addView(tv, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
            vb = make_pill_badge(ctx, f"v{rver}", alpha_color(accent_color(), 0x22), accent_color())
            lp_v = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            lp_v.leftMargin = _dp(6)
            trow.addView(vb, lp_v)
            col.addView(trow, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

            dv = TextView(ctx)
            dv.setText(self._tweak_desc(entry))
            dv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.4)
            dv.setTextColor(text_secondary())
            dv.setMaxLines(2)
            dv.setEllipsize(TextUtils.TruncateAt.END)
            lp_d = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            lp_d.topMargin = _dp(2.5)
            col.addView(dv, lp_d)

            lp_c = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
            lp_c.rightMargin = _dp(10)
            card.addView(col, lp_c)

            if busy:
                btn = make_pill_button(self, ctx, "…", filled=False, on_tap=lambda: None)
            elif has_upd:
                btn = make_pill_button(self, ctx, tr("btn_update", ver=f"v{rver}"), filled=True, on_tap=lambda e=entry: self._install_or_update(e, True))
            elif inst_meta is not None:
                btn = make_pill_button(self, ctx, tr("btn_uninstall"), filled=False, danger=True, on_tap=lambda t=tid, m=inst_meta: self._confirm_uninstall(t, m))
            else:
                btn = make_pill_button(self, ctx, tr("btn_install"), filled=True, on_tap=lambda e=entry: self._install_or_update(e, False))
            card.addView(btn, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
            outer.addView(card, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            outer.setLayoutParams(LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            return outer

        return make_custom_row(_create)

    def _make_action_card(self, title: str, sub: str, on_tap, pos: int, total: int, accent: bool = False, danger: bool = False, badge: str = ""):
        def _create(ctx, _rp, _ad, _lv):
            outer = FrameLayout(ctx)
            outer.setPadding(_dp(12), _dp(2 if pos > 0 else 1), _dp(12), _dp(2 if pos < total - 1 else 4))
            row = LinearLayout(ctx)
            row.setOrientation(LinearLayout.HORIZONTAL)
            row.setGravity(Gravity.CENTER_VERTICAL)
            row.setPadding(_dp(16), _dp(14), _dp(16), _dp(14))
            apply_card_shape(self, row, pos, total, ripple=True)
            apply_press_scale(self, row)

            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)
            tv = TextView(ctx)
            tv.setText(title)
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15.2)
            tv.setTypeface(Typeface.DEFAULT_BOLD)
            tv.setTextColor(_i32(0xFFEF5350) if danger else (accent_color() if accent else text_primary()))
            col.addView(tv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            if sub:
                sv = TextView(ctx)
                sv.setText(sub)
                sv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.2)
                sv.setTextColor(text_secondary())
                lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                lp_s.topMargin = _dp(2)
                col.addView(sv, lp_s)
            row.addView(col, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))

            if badge:
                bc = _i32(0xFFEF5350) if danger else accent_color()
                row.addView(make_pill_badge(ctx, badge, alpha_color(bc, 0x26), bc))
            else:
                ch = TextView(ctx)
                ch.setText("›")
                ch.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 20)
                ch.setTextColor(text_secondary())
                row.addView(ch)
            row.setClickable(True)
            row.setOnClickListener(make_click(lambda _v: on_tap()))
            outer.addView(row, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            outer.setLayoutParams(LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            return outer

        return make_custom_row(_create)

    def create_settings(self):
        self._sync_lang()
        installed = self._get_installed()
        cat = self._get_catalog()
        cat_tweaks = cat.get("tweaks") or []
        cat_map = {str(e.get("id", "")): e for e in cat_tweaks}

        active_n = sum(
            1 for tid, (mod, _mc) in self._loaded_mods.items()
            if self.config.get_bool(mod.ENABLED_KEY, True)
        )

        items = []
        if not self._shell_attached and not self._header_hook_ok:
            items.append(make_hero_header(
                self, PLUGIN_VERSION, len(installed), active_n,
                on_menu_fallback=self._show_overflow_menu,
            ))

        # Main listView ALWAYS renders Installed tweaks (Catalog & Settings live in opposing drawers!)
        filtered = {t: m for t, m in installed.items() if self._matches_search(m)}
        if not installed:
            items.append(self._make_action_card(
                tr("empty_installed_title"),
                tr("empty_installed_desc"),
                lambda: self._switch_tab(1),
                0, 1, accent=True, badge=tr("btn_open_catalog"),
            ))
        elif not filtered:
            items.append(self._make_action_card(
                tr("catalog_empty"),
                self._search_query,
                self._toggle_search,
                0, 1,
            ))
        else:
            for sec_id, sec_key in (("bg", "sec_bg"), ("ui", "sec_ui"), ("tools", "sec_tools")):
                group = [(t, m) for t, m in filtered.items() if m.get("section", "tools") == sec_id]
                if not group:
                    continue
                items.append(make_section_header(tr(sec_key)))
                n = len(group)
                for i, (t, m) in enumerate(group):
                    items.append(self._make_installed_card(t, m, cat_map, i, n))

        return items


plugin = YiwayTweaksPlugin()

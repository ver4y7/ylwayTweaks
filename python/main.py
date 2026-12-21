# -*- coding: utf-8 -*-
"""
ylwayTweaks Store Loader v0.3 (@ylway)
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
from android.graphics import Color, Typeface
from android.graphics.drawable import GradientDrawable
from android.net import Uri
from android.os import Handler, Looper
from android.text import TextUtils
from android.util import TypedValue
from android.view import Gravity, HapticFeedbackConstants, View
from android.webkit import ValueCallback
from android.widget import FrameLayout, LinearLayout, TextView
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
from ui.bulletin import BulletinHelper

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
    accent_color,
    alpha_color,
    apply_card_shape,
    apply_press_scale,
    canvas_bg_color,
    contrast_on,
    make_click,
    make_custom_row,
    make_hero_header,
    make_morph_checkbox,
    make_nav_bar,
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
__description__ = "ylwayTweaks v0.3 — modular M3 Expressive tweak store & loader for exteraGram 13.4.6+ (@ylway)."
__author__ = "@ylway"
__version__ = "0.3"
__app_version__ = ">=12.10.6"
__sdk_version__ = ">=1.4.4.3"

_PROXY_KEEP = []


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
        self._current_tab = 0        # 0=Installed, 1=Catalog, 2=Settings
        self._busy_ids = set()
        self._selected_ids = set()
        self._select_mode = False
        self._header_hook = None
        self._header_hook_ok = False
        self._url_hooks = []
        self._catalog_fetching = False
        self._shell_attached = False
        self._active_elastic = None
        self._active_bnav = None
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
        svc = self.get_java_class("com.ylway.tweaks.YiwayServiceManager")
        if svc is not None:
            try:
                svc.setRussian(get_lang() == "ru")
            except Exception:
                pass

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
                    return fn(pair[1], account, params)
                except Exception as e:
                    log(f"[ylwayTweaks] send_message forward warn: {e}")
        return None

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
            BulletinHelper.show_error(str(e), get_last_fragment())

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
                    top_tv.setText(tr("multiselect_hint", n=sel_n))
                else:
                    top_tv.setText(tr("brand_sub", ver=PLUGIN_VERSION, installed=len(installed), active=active_n))
            if badge_tv is not None:
                if sel_n > 0 or self._select_mode:
                    bc = _i32(accent_color())
                    badge_tv.setText(tr("btn_cancel"))
                else:
                    bc = _i32(info["status_color"])
                    badge_tv.setText(tr(info["status_key"]))
                badge_tv.setTextColor(bc)
                gd = badge_tv.getBackground()
                if gd is not None:
                    gd.setColor(alpha_color(bc, 0x26))
            if bot_tv is not None:
                sign = "+" if info["delta"] >= 0 else ""
                temp_s = f"{info['temp']:.1f}°C" if info["temp"] > 0 else "—"
                bot_tv.setText(
                    f"RAM {info['pss']:.0f} MB ({sign}{info['delta']:.0f} MB)  •  {temp_s}  •  CPU {info['cpu']:.1f}%"
                )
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

        self._tel_runnable = _TelTick()
        _PROXY_KEEP.append(self._tel_runnable)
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

    def _attach_main_shell(self, act_frag, root, ab):
        """Transforms ETG's PluginSettingsActivity view into unified M3 Expressive geometry:
        flat telemetry header -> gradient -> convex 28dp body (with elastic overscroll & pull-to-refresh) -> pinned bottom nav bar."""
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

            hdr_col = surface_color()
            bg_col = canvas_bg_color()
            root.setBackgroundColor(_i32(hdr_col))

            # Avoid double-wrapping on recreate
            old_shell = root.findViewWithTag("ylway_shell_root")
            if old_shell is not None:
                return

            parent_lv = lv.getParent()
            if parent_lv is not None:
                parent_lv.removeView(lv)

            from org.telegram.messenger import AndroidUtilities
            from org.telegram.ui.ActionBar import ActionBar as TgActionBar
            sb_h = int(AndroidUtilities.statusBarHeight)
            ab_h = int(TgActionBar.getCurrentActionBarHeight())
            top_pad = max(_dp(78), sb_h + ab_h + _dp(2))

            shell = LinearLayout(ctx)
            shell.setOrientation(LinearLayout.VERTICAL)
            shell.setTag("ylway_shell_root")
            shell.setBackgroundColor(_i32(hdr_col))

            # Flat top telemetry header (NO bottom corners, NO duplicate ylwayTweaks title!)
            tel_hdr = LinearLayout(ctx)
            tel_hdr.setOrientation(LinearLayout.VERTICAL)
            tel_hdr.setBackgroundColor(_i32(hdr_col))
            tel_hdr.setPadding(_dp(18), top_pad, _dp(16), _dp(10))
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

            def _on_badge_tap(_v):
                if self._select_mode or self._selected_ids:
                    self._exit_multiselect()
                else:
                    self._open_telemetry_sheet()

            badge_tv.setOnClickListener(make_click(_on_badge_tap))
            row1.addView(badge_tv, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
            tel_hdr.addView(row1, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

            bot_tv = TextView(ctx)
            bot_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.0)
            bot_tv.setTextColor(text_secondary())
            bot_tv.setSingleLine(True)
            bot_tv.setEllipsize(TextUtils.TruncateAt.END)
            lp_bt = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            lp_bt.topMargin = _dp(3)
            tel_hdr.addView(bot_tv, lp_bt)

            tel_hdr.setOnClickListener(make_click(lambda _v: self._open_telemetry_sheet()))
            shell.addView(tel_hdr, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

            # Smooth gradient transition into convex 28dp body container
            shell.addView(m3.createGradientFade(ctx, int(_i32(hdr_col)), 10.0, True))

            body_shell = LinearLayout(ctx)
            body_shell.setOrientation(LinearLayout.VERTICAL)
            r28 = _dpf(28.0)
            bs_bg = GradientDrawable()
            bs_bg.setColor(_i32(bg_col))
            bs_bg.setCornerRadii([r28, r28, r28, r28, 0.0, 0.0, 0.0, 0.0])
            body_shell.setBackground(bs_bg)

            # Give listView generous top/bottom padding via pure Java (ZERO Python JNI on layout/scroll!)
            nav_h_px = _dp(78)
            want_top = _dp(6)
            want_bot = nav_h_px + _dp(28)
            lv.setClipToPadding(False)
            m3.enforceListPadding(lv, want_top, want_bot)

            plugin_ref = self

            class _RefreshCb(dynamic_proxy(ValueCallback)):
                def onReceiveValue(inner_self, _val):
                    plugin_ref._refresh_catalog(notify=True, from_pull=True)

            rcb = _RefreshCb()
            _PROXY_KEEP.append(rcb)
            elastic = m3.createElasticScrollShell(ctx, lv, bool(self._current_tab == 1), rcb)
            m3.setElasticBottomInset(elastic, nav_h_px)
            body_shell.addView(elastic, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1.0))
            shell.addView(body_shell, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1.0))

            root.addView(shell, 0, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))

            # Pinned M3 Expressive Bottom Navigation Bar with CONVEX 28dp TOP corners
            class _NavCb(dynamic_proxy(ValueCallback)):
                def onReceiveValue(inner_self, idx):
                    plugin_ref._switch_tab(int(idx))

            ncb = _NavCb()
            _PROXY_KEEP.append(ncb)
            lbls = jarray(jclass("java.lang.String"))([tr("tab_installed"), tr("tab_catalog"), tr("tab_settings")])
            glyphs = jarray(jclass("java.lang.String"))(["▦", "◈", "⚙"])
            bnav = m3.createBottomNavBar(ctx, lbls, glyphs, int(self._current_tab), ncb)
            bnav_lp = FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT, Gravity.BOTTOM)
            root.addView(bnav, bnav_lp)

            try:
                ab.bringToFront()
            except Exception:
                pass
            try:
                bnav.bringToFront()
            except Exception:
                pass

            self._shell_attached = True
            self._active_elastic = elastic
            self._active_bnav = bnav
            self._active_list = lv
            self._tel_refs = {"top": top_tv, "bot": bot_tv, "badge": badge_tv}
            self._update_telemetry_views()
            self._start_tel_ticker()
            # Ensure settings list drops inline header/nav rows now that pinned shell is active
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
                if self._active_bnav is not None:
                    m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
                    if m3 is not None:
                        m3.setBottomNavSelected(self._active_bnav, int(self._current_tab))
                if self._active_elastic is not None:
                    m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
                    if m3 is not None:
                        m3.setElasticTopEnabled(self._active_elastic, bool(self._current_tab == 1))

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
                    installed = load_installed(self.config.get_store_dir())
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

            Handler(Looper.getMainLooper()).postDelayed(_after_open, 350 if not already_open else 60)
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
        installed = load_installed(self.config.get_store_dir())
        if not installed:
            return
        if len(self._selected_ids) >= len(installed):
            self._exit_multiselect()
        else:
            self._select_mode = True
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
            self._exit_multiselect()
            BulletinHelper.show_success(tr("tweak_removed", name=f"{removed} tweaks"), get_last_fragment())

        nt = self.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
        if nt is not None:
            from java.lang import Runnable as JRunnable

            class _Run(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    run_on_ui_thread(_do)

            r = _Run()
            _PROXY_KEEP.append(r)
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
            if self._active_elastic is not None:
                m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
                if m3 is not None:
                    try:
                        m3.finishElasticRefresh(self._active_elastic)
                    except Exception:
                        pass

        def _bg():
            try:
                cat = fetch_catalog(store_dir, o, r, b)
                self._catalog_cache = cat
                n = len(cat.get("tweaks") or [])
                upd = check_updates_summary(store_dir, cat)
                if notify:
                    if upd["total_updates"] > 0:
                        msg = tr("gh_update_found", n=upd["total_updates"])
                    else:
                        msg = tr("catalog_updated", n=n)
                    run_on_ui_thread(lambda: BulletinHelper.show_success(msg, get_last_fragment()))
                self._reload_ui()
            except Exception as e:
                if notify:
                    run_on_ui_thread(lambda: BulletinHelper.show_error(tr("gh_err", err=str(e)[:60]), get_last_fragment()))
            finally:
                self._catalog_fetching = False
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
                run_on_ui_thread(lambda: BulletinHelper.show_success(msg, get_last_fragment()))
            except Exception as e:
                log(f"[ylwayTweaks] install {tid} err: {e}\n{traceback.format_exc()}")
                run_on_ui_thread(lambda: BulletinHelper.show_error(tr("tweak_err", name=tid, err=str(e)[:60]), get_last_fragment()))
            finally:
                self._busy_ids.discard(tid)
                self._reload_ui()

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
                BulletinHelper.show_success(tr("tweak_removed", name=name), get_last_fragment())
                self._reload_ui()
            except Exception as e:
                BulletinHelper.show_error(str(e), get_last_fragment())

        nt = self.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
        if nt is not None:
            from java.lang import Runnable as JRunnable

            class _Run(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    run_on_ui_thread(_do)

            r = _Run()
            _PROXY_KEEP.append(r)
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
            BulletinHelper.show_success(tr("backup_created", path=fname), frag)
        except Exception as e:
            BulletinHelper.show_error(str(e), get_last_fragment())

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
                    run_on_ui_thread(lambda: BulletinHelper.show_success(tr("backup_restored", n=n, path=os.path.basename(p)), get_last_fragment()))
                    self._reload_ui()
                except Exception as e:
                    run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))

            class _Cb(dynamic_proxy(ValueCallback)):
                def onReceiveValue(inner_self, val):
                    _on_picked(val)

            cb = _Cb()
            _PROXY_KEEP.append(cb)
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
            BulletinHelper.show_info(tr("backup_none"), frag)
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
                        BulletinHelper.show_success(tr("backup_restored", n=n, path=os.path.basename(fp)), get_last_fragment())
                        self._reload_ui()
                    except Exception as e:
                        BulletinHelper.show_error(str(e), get_last_fragment())

            pcb = _PickCb()
            _PROXY_KEEP.append(pcb)
            nt.showPickerDialog(act, tr("btn_restore"), jarray(jclass("java.lang.String"))(files), tr("cancel"), pcb)

    def _reset_settings(self):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return

        def _do():
            self.config.reset_all()
            self._sync_lang()
            BulletinHelper.show_success(tr("reset_done"), get_last_fragment())
            self._reload_ui()

        nt = self.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
        if nt is not None:
            from java.lang import Runnable as JRunnable

            class _Run(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    run_on_ui_thread(_do)

            r = _Run()
            _PROXY_KEEP.append(r)
            nt.showConfirmDialog(act, tr("btn_reset"), tr("reset_confirm"), tr("ok"), tr("cancel"), True, r)
        else:
            _do()

    def _switch_tab(self, idx: int):
        idx = int(idx)
        if idx == self._current_tab:
            return
        direction = 1 if idx > self._current_tab else -1
        self._current_tab = idx
        if idx != 0 and (self._select_mode or self._selected_ids):
            self._select_mode = False
            self._selected_ids.clear()
        m3 = self.get_java_class("com.ylway.tweaks.YiwayM3eUi")
        if m3 is not None:
            if self._active_bnav is not None:
                try:
                    m3.setBottomNavSelected(self._active_bnav, idx)
                except Exception:
                    pass
            if self._active_elastic is not None:
                try:
                    m3.setElasticTopEnabled(self._active_elastic, bool(idx == 1))
                except Exception:
                    pass
        if idx == 1 and not load_cached_catalog(self.config.get_store_dir()).get("tweaks"):
            self._refresh_catalog(notify=False)
        self._update_telemetry_views()
        self._reload_ui()
        # Smooth M3 Expressive slide + fade transition when switching tabs!
        try:
            lv = self._active_list
            if lv is None:
                frag = get_last_fragment()
                lv = frag.getListView() if (frag is not None and hasattr(frag, "getListView")) else None
            if lv is not None:
                lv.animate().cancel()
                lv.setAlpha(0.35)
                lv.setTranslationX(_dp(18 * direction))
                lv.animate().alpha(1.0).translationX(0.0).setDuration(240).start()
        except Exception:
            pass

    def _make_installed_card(self, tid: str, meta: dict, cat_map: dict, pos: int, total: int):
        is_sel_mode = self._select_mode or bool(self._selected_ids)
        is_selected = tid in self._selected_ids

        def _create(ctx, _rp, _ad, _lv):
            outer = FrameLayout(ctx)
            outer.setPadding(_dp(12), _dp(2 if pos > 0 else 1), _dp(12), _dp(2 if pos < total - 1 else 4))

            card = LinearLayout(ctx)
            card.setOrientation(LinearLayout.HORIZONTAL)
            card.setGravity(Gravity.CENTER_VERTICAL)
            card.setPadding(_dp(16), _dp(13), _dp(14), _dp(13))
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
                    sel_bg.setColor(alpha_color(accent_color(), 0x26))
                    sel_bg.setCornerRadii([rt, rt, rt, rt, rb, rb, rb, rb])
                    sel_bg.setStroke(_dp(1.2), accent_color())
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
                cb = make_morph_checkbox(self, ctx, is_selected, lambda _v, t=tid: self._toggle_select(t))
                card.addView(cb)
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
            _PROXY_KEEP.append(lc)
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
            card.setPadding(_dp(16), _dp(13), _dp(14), _dp(13))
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
        store_dir = self.config.get_store_dir()
        installed = self._get_installed()
        cat = self._get_catalog()
        cat_tweaks = cat.get("tweaks") or []
        cat_map = {str(e.get("id", "")): e for e in cat_tweaks}

        active_n = sum(
            1 for tid, (mod, _mc) in self._loaded_mods.items()
            if self.config.get_bool(mod.ENABLED_KEY, True)
        )

        items = []
        if not self._shell_attached:
            items.append(make_hero_header(
                self, PLUGIN_VERSION, len(installed), active_n,
                on_menu_fallback=(None if self._header_hook_ok else self._show_overflow_menu),
            ))
            items.append(make_nav_bar(
                self,
                [tr("tab_installed"), tr("tab_catalog"), tr("tab_settings")],
                self._current_tab,
                self._switch_tab,
            ))

        # ---- TAB 0: INSTALLED ----
        if self._current_tab == 0:
            if not installed:
                items.append(self._make_action_card(
                    tr("empty_installed_title"),
                    tr("empty_installed_desc"),
                    lambda: self._switch_tab(1),
                    0, 1, accent=True, badge=tr("btn_open_catalog"),
                ))
            else:
                for sec_id, sec_key in (("bg", "sec_bg"), ("ui", "sec_ui"), ("tools", "sec_tools")):
                    group = [(t, m) for t, m in installed.items() if m.get("section", "tools") == sec_id]
                    if not group:
                        continue
                    items.append(make_section_header(tr(sec_key)))
                    n = len(group)
                    for i, (t, m) in enumerate(group):
                        items.append(self._make_installed_card(t, m, cat_map, i, n))

        # ---- TAB 1: CATALOG ----
        elif self._current_tab == 1:
            upd = check_updates_summary(store_dir, cat) if cat else {"loader_has_update": False}
            if upd.get("loader_has_update"):
                rv = upd["loader_remote"]
                items.append(self._make_action_card(
                    tr("loader_update_title", ver=rv),
                    tr("loader_update_desc", cur=PLUGIN_VERSION),
                    lambda u=upd["loader_url"]: self._open_url(u),
                    0, 1, accent=True, badge=f"v{rv}",
                ))
            if not cat_tweaks:
                items.append(self._make_action_card(
                    tr("catalog_loading") if self._catalog_fetching else tr("catalog_empty"),
                    "",
                    lambda: self._refresh_catalog(notify=True),
                    0, 1,
                ))
            else:
                for sec_id, sec_key in (("bg", "sec_bg"), ("ui", "sec_ui"), ("tools", "sec_tools")):
                    group = [e for e in cat_tweaks if e.get("section", "tools") == sec_id]
                    if not group:
                        continue
                    items.append(make_section_header(tr(sec_key)))
                    n = len(group)
                    for i, e in enumerate(group):
                        items.append(self._make_catalog_card(e, installed, i, n))

        # ---- TAB 2: SETTINGS ----
        else:
            o, r, b = self._gh_coords()
            items.append(make_section_header(tr("set_lang_group")))
            items.append(self._make_action_card(
                tr("set_lang_title"),
                "System (Русский)" if get_lang_mode() == "sys" else "English",
                self._toggle_language,
                0, 1, badge=("RU" if get_lang() == "ru" else "EN"),
            ))
            items.append(make_section_header(tr("set_store_group")))
            items.append(self._make_action_card(
                tr("set_check_all"), f"{o}/{r} ({b})",
                lambda: self._refresh_catalog(notify=True), 0, 2, accent=True,
            ))
            items.append(self._make_action_card(
                tr("menu_open_github"), f"https://github.com/{o}/{r}",
                lambda: self._open_url(f"https://github.com/{o}/{r}"), 1, 2,
            ))
            items.append(make_section_header(tr("set_backup_group")))
            items.append(self._make_action_card(
                tr("btn_backup"), "Save settings & installed list (JSON)",
                self._backup_settings, 0, 2,
            ))
            items.append(self._make_action_card(
                tr("btn_restore"), "Restore saved backup (JSON)",
                self._restore_settings, 1, 2,
            ))
            items.append(make_section_header(tr("set_danger_group")))
            items.append(self._make_action_card(
                tr("menu_status"), tr("status_sub"),
                self._open_status_sheet, 0, 2,
            ))
            items.append(self._make_action_card(
                tr("btn_reset"), "",
                self._reset_settings, 1, 2, danger=True,
            ))

        return items


plugin = YiwayTweaksPlugin()

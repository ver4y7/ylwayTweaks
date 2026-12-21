# -*- coding: utf-8 -*-
"""
ylwayTweaks Store Loader v0.1 (@ylway)
- ZERO bundled local tweaks: downloads tweaks from github.com/ver4y7/ylwayTweaks
- Transparent hero header (no card background) + 3-dots ActionBar menu (Translate, Updates, Status, GitHub)
- 3-button MD3 nav bar: Installed | Catalog | Settings
- Clean 28dp rounded BottomSheets with floating semi-transparent handle + live 1s ticker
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
from android.net import Uri
from android.text import TextUtils
from android.util import TypedValue
from android.view import Gravity, View
from android.widget import FrameLayout, LinearLayout, TextView
from android_utils import log, run_on_ui_thread
from base_plugin import AppEvent, BasePlugin, MethodHook
from client_utils import get_last_fragment
from com.exteragram.messenger.plugins import PluginsController
from dalvik.system import DexClassLoader, InMemoryDexClassLoader
from java import dynamic_proxy, jarray, jboolean, jclass, jdouble, jfloat, jint, jlong
from java.io import File as JFile
from java.lang import Boolean as JBoolean, Class as JClass, Object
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
    _i32,
    accent_color,
    alpha_color,
    apply_card_shape,
    apply_press_scale,
    make_click,
    make_custom_row,
    make_hero_header,
    make_nav_bar,
    make_pill_badge,
    make_pill_button,
    make_section_header,
    make_switch_view,
    text_primary,
    text_secondary,
)

__id__ = "ylwayTweaks"
__name__ = "ylwayTweaks"
__description__ = "ylwayTweaks v0.1 — modular MD3 tweak store for exteraGram 13.4.6+ (@ylway)."
__author__ = "@ylway"
__version__ = "0.1"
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


class _ActionBarMenuHook(MethodHook):
    """Replaces ETG's standalone translate/reset buttons with Telegram's native themed 3-dots popup menu."""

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
            for fname in ("translateItem", "resetItem"):
                try:
                    f = act_frag.getClass().getDeclaredField(fname)
                    f.setAccessible(True)
                    item = f.get(act_frag)
                    if item is not None:
                        item.setVisibility(View.GONE)
                except Exception:
                    pass
            f_ab = None
            c = act_frag.getClass()
            while c is not None:
                try:
                    f_ab = c.getDeclaredField("actionBar")
                    f_ab.setAccessible(True)
                    break
                except Exception:
                    c = c.getSuperclass()
            if f_ab is None:
                return
            ab = f_ab.get(act_frag)
            if ab is None:
                return
            menu = ab.createMenu()
            if menu is None or menu.getItem(9701) is not None:
                return
            from org.telegram.messenger import R
            from org.telegram.ui.ActionBar import ActionBar
            more = menu.addItem(9701, R.drawable.ic_ab_other)
            more.setContentDescription("Menu")
            is_sys = (get_lang_mode() == "sys")
            ic_tr = getattr(R.drawable, "msg_translate", R.drawable.ic_ab_other)
            ic_upd = getattr(R.drawable, "msg_retry", R.drawable.ic_ab_other)
            ic_info = getattr(R.drawable, "msg_info", R.drawable.ic_ab_other)
            ic_link = getattr(R.drawable, "msg_link", R.drawable.ic_ab_other)
            more.addSubItem(9711, ic_tr, tr("menu_english") if is_sys else tr("menu_translate"))
            more.addSubItem(9712, ic_upd, tr("menu_check_updates"))
            more.addSubItem(9713, ic_info, tr("menu_status"))
            more.addSubItem(9714, ic_link, tr("menu_open_github"))

            plugin_ref = self.plugin

            def _handle_id(iid: int):
                if iid == 9711:
                    plugin_ref._toggle_language()
                elif iid == 9712:
                    plugin_ref._refresh_catalog(notify=True)
                elif iid == 9713:
                    plugin_ref._open_status_sheet()
                elif iid == 9714:
                    o, r, _ = plugin_ref._gh_coords()
                    plugin_ref._open_url(f"https://github.com/{o}/{r}")

            from org.telegram.ui.ActionBar import ActionBarMenuItem

            class _Delegate(dynamic_proxy(ActionBarMenuItem.ActionBarMenuItemDelegate)):
                def onItemClick(inner_self, item_id):
                    try:
                        _handle_id(int(item_id))
                    except Exception as e:
                        log(f"[ylwayTweaks] subitem err: {e}")

            d = _Delegate()
            _PROXY_KEEP.append(d)
            more.setDelegate(d)
        except Exception as e:
            log(f"[ylwayTweaks] header menu hook warn: {e}")


class _HideTranslateHook(MethodHook):
    """Keeps ETG's standalone translate button hidden on ylwayTweaks (it lives inside ⋮ menu)."""

    def after_hooked_method(self, param):
        try:
            act_frag = param.thisObject
            f_plug = act_frag.getClass().getDeclaredField("plugin")
            f_plug.setAccessible(True)
            p_obj = f_plug.get(act_frag)
            if p_obj is None or str(p_obj.getId()) != PLUGIN_ID:
                return
            f = act_frag.getClass().getDeclaredField("translateItem")
            f.setAccessible(True)
            item = f.get(act_frag)
            if item is not None:
                item.setVisibility(View.GONE)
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
        self._current_tab = 0        # 0=Installed, 1=Catalog, 2=Settings
        self._busy_ids = set()
        self._header_hook = None
        self._header_hook_ok = False
        self._catalog_fetching = False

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
            return mod
        except Exception as e:
            self._module_errors[tid] = str(e)
            log(f"[ylwayTweaks] load tweak {tid} err: {e}\n{traceback.format_exc()}")
            return None

    def _unload_tweak_module(self, tid: str):
        pair = self._loaded_mods.pop(tid, None)
        if pair is None:
            return
        mod, mctx = pair
        try:
            mod.on_unload(mctx)
        except Exception as e:
            log(f"[ylwayTweaks] unload tweak {tid} err: {e}")

    def on_plugin_load(self):
        self._dex_cl = self.load_bundled_dex("classes.dex")
        self._sync_lang()
        self._install_header_menu_hook()

        store_dir = self.config.get_store_dir()
        installed = load_installed(store_dir)
        for tid, meta in installed.items():
            self._load_tweak_module(tid, meta)
        self.log(f"ylwayTweaks v{PLUGIN_VERSION} store loader ready ({len(self._loaded_mods)} installed)")

    def on_plugin_unload(self):
        for tid in list(self._loaded_mods.keys()):
            self._unload_tweak_module(tid)
        if self._header_hook is not None:
            try:
                self.unhook_method(self._header_hook)
            except Exception:
                pass
            self._header_hook = None
        self._java_cache.clear()
        self._sub_dex_cache.clear()
        self._dex_cl = None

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

    def _show_overflow_menu(self, anchor_view):
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        from android.widget import PopupMenu
        pm = PopupMenu(act, anchor_view)
        menu = pm.getMenu()
        is_sys = (get_lang_mode() == "sys")
        menu.add(0, 1, 0, tr("menu_english") if is_sys else tr("menu_translate"))
        menu.add(0, 2, 1, tr("menu_check_updates"))
        menu.add(0, 3, 2, tr("menu_status"))
        menu.add(0, 4, 3, tr("menu_open_github"))

        class _ItemClick(dynamic_proxy(PopupMenu.OnMenuItemClickListener)):
            def onMenuItemClick(inner_self, item):
                iid = int(item.getItemId())
                if iid == 1:
                    self._toggle_language()
                elif iid == 2:
                    self._refresh_catalog(notify=True)
                elif iid == 3:
                    self._open_status_sheet()
                elif iid == 4:
                    o, r, _ = self._gh_coords()
                    self._open_url(f"https://github.com/{o}/{r}")
                return True

        listener = _ItemClick()
        _PROXY_KEEP.append(listener)
        pm.setOnMenuItemClickListener(listener)
        pm.show()

    def _toggle_language(self):
        nxt = "en" if get_lang_mode() == "sys" else "sys"
        self.config.set("ui_lang_mode", nxt)
        self._sync_lang()
        self._reload_ui()

    def _refresh_catalog(self, notify: bool = True):
        if self._catalog_fetching:
            return
        self._catalog_fetching = True
        o, r, b = self._gh_coords()
        store_dir = self.config.get_store_dir()

        def _bg():
            try:
                cat = fetch_catalog(store_dir, o, r, b)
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
            BulletinHelper.show_success(tr("applied"), get_last_fragment())
            self._reload_ui()
        except Exception as e:
            self._module_errors[tid] = str(e)
            BulletinHelper.show_error(tr("error_mod", name=tid, err=str(e)[:60]), get_last_fragment())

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
        if idx == 1 and not load_cached_catalog(self.config.get_store_dir()).get("tweaks"):
            self._refresh_catalog(notify=False)
        self._reload_ui()
        # Smooth M3 Expressive slide + fade transition when switching tabs!
        try:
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
        def _create(ctx, _rp, _ad, _lv):
            outer = FrameLayout(ctx)
            outer.setPadding(_dp(12), _dp(2 if pos > 0 else 1), _dp(12), _dp(2 if pos < total - 1 else 4))

            card = LinearLayout(ctx)
            card.setOrientation(LinearLayout.HORIZONTAL)
            card.setGravity(Gravity.CENTER_VERTICAL)
            card.setPadding(_dp(16), _dp(13), _dp(14), _dp(13))
            card.setClickable(True)
            apply_card_shape(self, card, pos, total, ripple=True)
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

            enabled = self.config.get_bool(pair[0].ENABLED_KEY, True) if pair else False
            sw = make_switch_view(self, ctx, enabled, lambda checked, t=tid: self._toggle_module(t, checked))
            card.addView(sw)
            card.setOnClickListener(make_click(lambda _v, t=tid, m=meta: self._open_tweak_sheet(t, m)))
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
        installed = load_installed(store_dir)
        cat = load_cached_catalog(store_dir)
        cat_tweaks = cat.get("tweaks") or []
        cat_map = {str(e.get("id", "")): e for e in cat_tweaks}

        active_n = sum(
            1 for tid, (mod, _mc) in self._loaded_mods.items()
            if self.config.get_bool(mod.ENABLED_KEY, True)
        )

        items = [
            make_hero_header(
                self, PLUGIN_VERSION, len(installed), active_n,
                on_menu_fallback=(None if self._header_hook_ok else self._show_overflow_menu),
            ),
            make_nav_bar(
                self,
                [tr("tab_installed"), tr("tab_catalog"), tr("tab_settings")],
                self._current_tab,
                self._switch_tab,
            ),
        ]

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
            items.append(self._make_action_card(
                tr("btn_refresh"),
                f"github.com/{self._gh_coords()[0]}/{self._gh_coords()[1]}",
                lambda: self._refresh_catalog(notify=True),
                0, 1, accent=True,
                badge="…" if self._catalog_fetching else f"{len(cat_tweaks)}",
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

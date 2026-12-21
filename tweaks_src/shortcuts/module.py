# -*- coding: utf-8 -*-
"""
Shortcuts v0.3 — full port of @nonPlugins Shortcuts v1.3.2 into ylwayTweaks.
- In-app MenuItemData shortcuts: DRAWER_MENU, CHAT_ACTION_MENU, MESSAGE_CONTEXT_MENU, PROFILE_ACTION_MENU
- All 3 action types: toggle_plugin, open_settings (with sub_fragment), operate_setting (switch/selector/input/button)
- 19 preset icons + custom drawable name lookup
- tg://shortcuts?... deeplink handler (called by loader's Browser.openUrl hook) + shareable link generator
- Zero Android home-screen ShortcutManager code.
"""
import json
import threading
import traceback
import urllib.parse

from android.net import Uri
from android.webkit import ValueCallback
from android_utils import log, run_on_ui_thread
from base_plugin import MenuItemData, MenuItemType
from client_utils import get_last_fragment
from com.exteragram.messenger.plugins import PluginsController
from com.exteragram.messenger.plugins.ui import PluginSettingsActivity, PluginsActivity
from java import dynamic_proxy, jarray, jclass
from org.telegram.messenger import AndroidUtilities, ApplicationLoader
from ui.bulletin import BulletinHelper

MOD_ID = "shortcuts"
ENABLED_KEY = "mod_shortcuts_enabled"
SECTION = "tools"
TITLE_KEY = "t_shortcuts_title"
DESC_KEY = "t_shortcuts_desc"

STORE_KEY = "shortcuts_v2_json"
LOCATION_KEYS = ("drawer", "chat", "message", "profile")
_LOC_TYPES = {
    "drawer": MenuItemType.DRAWER_MENU,
    "chat": MenuItemType.CHAT_ACTION_MENU,
    "message": MenuItemType.MESSAGE_CONTEXT_MENU,
    "profile": MenuItemType.PROFILE_ACTION_MENU,
}

PRESET_ICONS = [
    ("media_settings", "Settings", "Настройки"),
    ("msg_settings", "Gear", "Шестерёнка"),
    ("msg_folders", "Folders", "Папки"),
    ("menu_privacy", "Privacy", "Приватность"),
    ("msg_notifications", "Notifications", "Уведомления"),
    ("msg_secret", "Lock", "Замок"),
    ("msg_theme", "Theme", "Тема"),
    ("msg_language", "Language", "Язык"),
    ("media_share", "Share", "Поделиться"),
    ("msg_stats", "Stats", "Статистика"),
    ("msg_info", "Info", "Инфо"),
    ("msg_work", "Work", "Работа"),
    ("msg_channel", "Channel", "Канал"),
    ("msg_bot", "Bot", "Бот"),
    ("msg_openprofile", "Profile", "Профиль"),
    ("msg_palette", "Palette", "Палитра"),
    ("msg_customize", "Customize", "Кастомизация"),
    ("msg_media", "Data & storage", "Данные и память"),
    ("msg_autodelete", "Auto-delete", "Автоудаление"),
]
_PRESET_SET = {k for k, _, _ in PRESET_ICONS}

_menu_ids = []
_REFS = []


def _ctrl():
    return PluginsController.getInstance()


def _is_ru(ctx):
    try:
        return ctx.get_lang() == "ru"
    except Exception:
        return False


def _loc_name(loc: str, ru: bool) -> str:
    m = {
        "drawer": ("Боковое меню" if ru else "Side menu"),
        "chat": ("Меню чата" if ru else "Chat menu"),
        "message": ("Меню сообщения" if ru else "Message menu"),
        "profile": ("Меню профиля" if ru else "Profile menu"),
    }
    return m.get(loc, loc)


def _sc_locations(sc: dict):
    locs = sc.get("locations")
    if isinstance(locs, (list, tuple)):
        out = [x for x in locs if x in LOCATION_KEYS]
        if out:
            return out
    loc = sc.get("location", "drawer")
    if loc == "both":
        return ["drawer", "chat"]
    return [loc] if loc in LOCATION_KEYS else ["drawer"]


def _loc_summary(sc: dict, ru: bool) -> str:
    return " + ".join(_loc_name(l, ru) for l in _sc_locations(sc))


def _plugin_exists(pid: str) -> bool:
    try:
        return _ctrl().plugins.get(pid) is not None
    except Exception:
        return False


def _plugin_name(pid: str) -> str:
    try:
        p = _ctrl().plugins.get(pid)
        if p and p.getName():
            return str(p.getName())
    except Exception:
        pass
    return pid


def _plugin_ids():
    try:
        out = [str(k) for k in _ctrl().plugins.keySet().toArray()]
        out.sort(key=lambda x: _plugin_name(x).lower())
        return out
    except Exception:
        return []


def _icon_exists(icon_key: str) -> bool:
    k = str(icon_key or "").strip()
    if not k or "/" in k or " " in k:
        return False
    if k in _PRESET_SET:
        return True
    try:
        app = ApplicationLoader.applicationContext
        return int(app.getResources().getIdentifier(k, "drawable", app.getPackageName())) != 0
    except Exception:
        return False


def _to_py_list(seq):
    if seq is None:
        return []
    try:
        return list(seq)
    except Exception:
        pass
    try:
        return list(seq.toArray())
    except Exception:
        pass
    try:
        return [seq.get(i) for i in range(int(seq.size()))]
    except Exception:
        return []


def _get_item_attr(it, *names):
    if it is None:
        return None
    if isinstance(it, dict):
        for n in names:
            if n in it and it[n] is not None:
                return it[n]
        return None
    for n in names:
        v = getattr(it, n, None)
        if v is not None:
            return v
    return None


def _get_item_type(it) -> str:
    if isinstance(it, dict):
        return str(it.get("type", "")).lower()
    t = getattr(it, "type", None)
    if isinstance(t, str):
        return t.lower()
    cn = it.__class__.__name__.lower()
    for cand in ("switch", "selector", "input", "edittext", "edit_text", "text", "header", "divider", "button"):
        if cand in cn:
            return "input" if "edit" in cand else cand
    return str(t or "").lower()


def _get_item_key(it):
    v = _get_item_attr(it, "key", "setting_key", "getKey")
    if callable(v):
        try:
            v = v()
        except Exception:
            v = None
    return str(v) if v is not None else None


def _get_item_alias(it):
    v = _get_item_attr(it, "linkAlias", "link_alias", "alias", "getLinkAlias")
    if callable(v):
        try:
            v = v()
        except Exception:
            v = None
    return str(v) if v is not None else None


def _get_item_text(it) -> str:
    for n in ("text", "title", "hint", "subtext", "getText", "getTitle"):
        v = _get_item_attr(it, n)
        if v is not None:
            if callable(v):
                try:
                    v = v()
                except Exception:
                    continue
            if v is not None:
                return str(v)
    return ""


def _get_item_cb(it):
    return _get_item_attr(it, "createSubFragmentCallback", "create_sub_fragment", "createSubFragment", "subFragmentCallback")


def _get_item_click_cb(it):
    return _get_item_attr(it, "onClickCallback", "on_click", "onClick")


def _invoke_cb(cb, arg=None):
    if cb is None:
        return None
    if callable(cb):
        try:
            return cb() if arg is None else cb(arg)
        except TypeError:
            try:
                return cb(None) if arg is None else cb()
            except Exception:
                return None
        except Exception:
            return None
    for m in ("call", "run", "invoke", "create", "createSubFragment", "onClick", "apply"):
        if hasattr(cb, m):
            fn = getattr(cb, m)
            try:
                return fn() if arg is None else fn(arg)
            except TypeError:
                try:
                    return fn(None) if arg is None else fn()
                except Exception:
                    pass
            except Exception:
                pass
    return None


def _norm(v) -> str:
    return " ".join(str(v or "").strip().lower().split())


def _get_settings_list(pid: str, ensure_loaded: bool = False):
    c = _ctrl()
    try:
        p = c.plugins.get(pid)
        if p is not None:
            for fn_name in ("create_settings", "createSettings", "get_settings_list", "getSettingsList"):
                if hasattr(p, fn_name):
                    fn = getattr(p, fn_name)
                    if callable(fn):
                        res = fn()
                        if res is not None:
                            return res
    except Exception:
        pass
    try:
        res = c.getPluginSettingsList(pid)
        if res is not None:
            return res
    except Exception:
        pass
    if ensure_loaded:
        try:
            c.loadPluginSettings(pid)
            return c.getPluginSettingsList(pid)
        except Exception:
            pass
    return None


def _collect_sub_fragments(pid: str, ensure_loaded: bool = False):
    out = []
    seen = set()
    root = _get_settings_list(pid, ensure_loaded=ensure_loaded)
    if not root:
        return out

    def _walk(defs, prefix, label, depth):
        if defs is None or depth > 6:
            return
        for idx, it in enumerate(_to_py_list(defs)):
            cb = _get_item_cb(it)
            if not cb:
                continue
            k = _get_item_key(it)
            al = _get_item_alias(it)
            tx = _get_item_text(it) or str(k or "")
            full_lbl = f"{label} / {tx}" if (label and tx) else (tx or label)
            seg = al or k or f"sub_{depth}_{idx}_{_norm(tx) or 'item'}"
            full_key = f"{prefix}:{seg}" if prefix else seg
            if full_key in seen:
                continue
            seen.add(full_key)
            out.append({"key": full_key, "text": full_lbl, "alias": al})
            sub = _invoke_cb(cb)
            if sub is not None:
                _walk(sub, full_key, full_lbl, depth + 1)

    _walk(root, "", "", 0)
    return out


def _collect_settings(pid: str, ensure_loaded: bool = False):
    out = []
    seen = set()
    root = _get_settings_list(pid, ensure_loaded=ensure_loaded)
    if not root:
        return out

    def _walk(defs, prefix, label, depth):
        if defs is None or depth > 6:
            return
        for idx, it in enumerate(_to_py_list(defs)):
            tp = _get_item_type(it)
            k = _get_item_key(it)
            al = _get_item_alias(it)
            tx = _get_item_text(it) or str(k or "")
            full_lbl = f"{label} / {tx}" if (label and tx) else (tx or label)
            click_cb = _get_item_click_cb(it)
            if k and (tp in ("switch", "selector", "input", "edittext", "edit_text") or tp not in ("text", "header", "divider", "button", "action")):
                fk = f"{prefix}:{k}" if prefix else k
                ok = f"{prefix}:{al or k}" if prefix else (al or k)
                raw_items = _get_item_attr(it, "items", "options", "getItems", "getOptions")
                if callable(raw_items):
                    try:
                        raw_items = raw_items()
                    except Exception:
                        raw_items = []
                out.append({
                    "type": "selector" if tp == "selector" else ("switch" if tp == "switch" else "input"),
                    "key": fk, "value_key": k, "open_key": ok, "text": full_lbl,
                    "items": [str(x) for x in _to_py_list(raw_items)],
                })
                continue
            if click_cb is not None or tp in ("button", "action"):
                bk = k or al or f"btn_{depth}_{idx}_{_norm(tx) or 'item'}"
                fk = f"{prefix}:{bk}" if prefix else bk
                out.append({"type": "button", "key": fk, "value_key": bk, "open_key": fk, "text": full_lbl, "items": []})
                continue
            cb = _get_item_cb(it)
            if cb:
                seg = al or k or f"sub_{depth}_{idx}_{_norm(tx) or 'item'}"
                np = f"{prefix}:{seg}" if prefix else seg
                if np not in seen:
                    seen.add(np)
                    sub = _invoke_cb(cb)
                    if sub is not None:
                        _walk(sub, np, full_lbl, depth + 1)

    _walk(root, "", "", 0)
    return out


def _setting_value_key(sc: dict) -> str:
    vk = sc.get("setting_value_key")
    if vk:
        return str(vk)
    sk = str(sc.get("setting_key") or "")
    return sk.split(":")[-1] if ":" in sk else sk


def _find_setting_item(pid: str, sc: dict):
    target_key = str(sc.get("setting_key") or "")
    val_key = _setting_value_key(sc)
    seen = set()

    def _walk(defs, prefix, depth):
        if defs is None or depth > 6:
            return None
        for idx, it in enumerate(_to_py_list(defs)):
            k = _get_item_key(it)
            al = _get_item_alias(it)
            tp = _get_item_type(it)
            tx = _get_item_text(it) or str(k or "")
            is_btn = _get_item_click_cb(it) is not None or tp in ("button", "action")
            dk = k or ((al or f"btn_{depth}_{idx}_{_norm(tx) or 'item'}") if is_btn else None)
            if dk:
                fk = f"{prefix}:{dk}" if prefix else dk
                if fk == target_key or (not prefix and dk == val_key) or (al and al in (val_key, target_key)):
                    return it
            cb = _get_item_cb(it)
            if cb:
                seg = al or k or f"sub_{depth}_{idx}_{_norm(tx) or 'item'}"
                np = f"{prefix}:{seg}" if prefix else seg
                if np not in seen:
                    seen.add(np)
                    sub = _invoke_cb(cb)
                    if sub is not None:
                        found = _walk(sub, np, depth + 1)
                        if found is not None:
                            return found
        return None

    return _walk(_get_settings_list(pid, ensure_loaded=False), "", 0)


def _find_sub_fragment_item(pid: str, sub_key: str):
    seen = set()

    def _walk(defs, prefix, depth):
        if defs is None or depth > 6:
            return None
        for idx, it in enumerate(_to_py_list(defs)):
            cb = _get_item_cb(it)
            if not cb:
                continue
            k = _get_item_key(it)
            al = _get_item_alias(it)
            tx = _get_item_text(it) or str(k or "")
            seg = al or k or f"sub_{depth}_{idx}_{_norm(tx) or 'item'}"
            fk = f"{prefix}:{seg}" if prefix else seg
            if fk == sub_key or (al and al == sub_key):
                return it
            if fk not in seen:
                seen.add(fk)
                sub = _invoke_cb(cb)
                if sub is not None:
                    found = _walk(sub, fk, depth + 1)
                    if found is not None:
                        return found
        return None

    return _walk(_get_settings_list(pid, ensure_loaded=False), "", 0)


def _trigger_on_change(pid: str, sc: dict, value):
    try:
        it = _find_setting_item(pid, sc)
        cb = getattr(it, "onChangeCallback", getattr(it, "on_change", getattr(it, "onChange", None)))
        if cb is not None:
            _invoke_cb(cb, value)
    except Exception as e:
        log(f"[ylwayTweaks:shortcuts] on_change warn: {e}")


def _load_shortcuts(ctx) -> list:
    data = ctx.config.get_json(STORE_KEY, [])
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict)]


def _save_shortcuts(ctx, sc_list: list):
    ctx.config.set_json(STORE_KEY, sc_list)


def _sc_label(sc: dict) -> str:
    if sc.get("label"):
        return str(sc["label"])[:50]
    pid = sc.get("plugin_id", "?")
    nm = _plugin_name(pid)
    tp = sc.get("type", "toggle_plugin")
    if tp == "open_settings":
        return f"Settings: {nm}"[:50]
    if tp == "operate_setting":
        sk = str(sc.get("setting_key") or "").split(":")[-1]
        return f"{nm}: {sk}"[:50]
    return f"Toggle: {nm}"[:50]


def _generate_deeplink(sc: dict) -> str:
    tp = str(sc.get("type") or "toggle_plugin")
    locs = _sc_locations(sc)
    params = {
        "type": tp,
        "plugin_id": str(sc.get("plugin_id") or ""),
        "label": str(sc.get("label") or "")[:50],
        "icon": str(sc.get("icon") or "media_settings"),
        "location": locs[0],
        "locations": ",".join(locs),
    }
    if tp == "open_settings" and sc.get("sub_fragment"):
        params["sub_fragment"] = str(sc["sub_fragment"])
    elif tp == "operate_setting":
        sk = str(sc.get("setting_key") or "")
        if sk:
            params["setting_key"] = sk
        vk = str(sc.get("setting_value_key") or "")
        if vk and vk != sk:
            params["setting_value_key"] = vk
        ok = str(sc.get("setting_open_key") or "")
        if ok and ok != sk:
            params["setting_open_key"] = ok
        params["setting_type"] = str(sc.get("setting_type") or "switch")
        if sc.get("setting_items"):
            params["setting_items"] = json.dumps([str(x) for x in sc["setting_items"]], ensure_ascii=False)
    return "tg://shortcuts?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def _clear_menu_items(ctx):
    for mid in list(_menu_ids):
        try:
            ctx.plugin.remove_menu_item(mid)
        except Exception:
            pass
    _menu_ids.clear()


def _register_menus(ctx):
    _clear_menu_items(ctx)
    if not ctx.config.get_bool(ENABLED_KEY, False):
        return
    items = _load_shortcuts(ctx)
    for i, sc in enumerate(items):
        label = _sc_label(sc)
        icon = str(sc.get("icon") or "media_settings")
        if not _icon_exists(icon):
            icon = "media_settings"
        prio = max(1, 100 - i)
        for loc in _sc_locations(sc):
            mt = _LOC_TYPES.get(loc)
            if mt is None:
                continue
            try:
                mid = ctx.plugin.add_menu_item(MenuItemData(
                    menu_type=mt,
                    text=label,
                    icon=icon,
                    priority=prio,
                    on_click=lambda _mc, s=sc: _exec_shortcut(ctx, s),
                ))
                if mid:
                    _menu_ids.append(mid)
            except Exception as e:
                log(f"[ylwayTweaks:shortcuts] add_menu_item warn: {e}")


def _exec_shortcut(ctx, sc: dict):
    ru = _is_ru(ctx)
    pid = str(sc.get("plugin_id") or "")
    tp = str(sc.get("type") or "toggle_plugin")
    if pid == "ylwayTweaks":
        sub = str(sc.get("sub_fragment") or "").strip()
        if sub.startswith("tg://"):
            ctx.plugin.handle_internal_deeplink(sub)
        else:
            ctx.plugin.handle_internal_deeplink(f"tg://ylway?tweak={sub}" if sub else "tg://ylway?tab=installed")
        return
    if not _plugin_exists(pid):
        run_on_ui_thread(lambda: BulletinHelper.show_error(f"{pid}: {'не найден' if ru else 'not found'}", get_last_fragment()))
        return
    if tp == "toggle_plugin":
        def _bg():
            try:
                p = _ctrl().plugins.get(pid)
                nxt = not bool(p.isEnabled())
                _ctrl().setPluginEnabled(pid, nxt, None)
                run_on_ui_thread(lambda: BulletinHelper.show_success(f"{_plugin_name(pid)}: {'ON' if nxt else 'OFF'}", get_last_fragment()))
            except Exception as e:
                run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))
        threading.Thread(target=_bg, daemon=True).start()
    elif tp == "open_settings":
        sub_k = str(sc.get("sub_fragment") or "")
        def _ui():
            try:
                frag = get_last_fragment()
                if not frag:
                    return
                c = _ctrl()
                p = c.plugins.get(pid)
                if not p:
                    return
                if not p.isEnabled():
                    BulletinHelper.show_info(f"{p.getName()}: {'включи плагин' if ru else 'enable plugin first'}", frag)
                    frag.presentFragment(PluginsActivity())
                    return
                try:
                    c.loadPluginSettings(pid)
                except Exception:
                    pass
                eng = c.getPluginEngine(pid)
                if sub_k:
                    it = _find_sub_fragment_item(pid, sub_k)
                    cb = _get_item_cb(it) if it else None
                    tx = _get_item_text(it) if it else sub_k
                    if cb is not None:
                        frag.presentFragment(PluginSettingsActivity(p, str(tx), None, cb))
                        return
                    if eng:
                        try:
                            eng.openPluginSetting(pid, sub_k, frag)
                            return
                        except Exception:
                            pass
                    frag.presentFragment(PluginSettingsActivity(p, sub_k))
                else:
                    if eng:
                        try:
                            eng.openPluginSettings(pid, frag)
                            return
                        except Exception:
                            pass
                    frag.presentFragment(PluginSettingsActivity(p))
            except Exception as e:
                log(f"[ylwayTweaks:shortcuts] open_settings err: {e}")
        run_on_ui_thread(_ui)
    elif tp == "operate_setting":
        def _bg():
            try:
                stype = str(sc.get("setting_type") or "switch")
                vk = _setting_value_key(sc)
                if stype == "switch":
                    cur = bool(_ctrl().getPluginSettingBoolean(pid, vk, False))
                    nxt = not cur
                    _ctrl().setPluginSetting(pid, vk, nxt)
                    _trigger_on_change(pid, sc, nxt)
                    run_on_ui_thread(lambda: BulletinHelper.show_success(f"{_plugin_name(pid)}: {'ON' if nxt else 'OFF'}", get_last_fragment()))
                elif stype == "selector":
                    s_items = sc.get("setting_items") or []
                    if not s_items:
                        for s in _collect_settings(pid, ensure_loaded=True):
                            if s["value_key"] == vk:
                                s_items = s.get("items") or []
                                break
                    _show_selector(ctx, pid, vk, _sc_label(sc), s_items, sc)
                elif stype == "input":
                    _show_input(ctx, pid, vk, _sc_label(sc), sc)
                elif stype in ("button", "action"):
                    it = _find_setting_item(pid, sc)
                    cb = _get_item_click_cb(it) if it else None
                    if cb is not None:
                        run_on_ui_thread(lambda: _invoke_cb(cb))
                        run_on_ui_thread(lambda: BulletinHelper.show_success(f"{_plugin_name(pid)}: {_sc_label(sc)}", get_last_fragment()))
            except Exception as e:
                run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))
        threading.Thread(target=_bg, daemon=True).start()


def _show_selector(ctx, pid: str, key: str, title: str, items: list, sc: dict):
    def _ui():
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
        if act is None or nt is None or not items:
            return
        labels = [str(x) for x in items]

        class _Cb(dynamic_proxy(ValueCallback)):
            def onReceiveValue(self, idx):
                i = int(idx)
                _ctrl().setPluginSetting(pid, key, i)
                _trigger_on_change(pid, sc, i)
                BulletinHelper.show_success(f"{_plugin_name(pid)}: {labels[i]}", get_last_fragment())

        cb = _Cb()
        _REFS.append(cb)
        nt.showPickerDialog(act, title, jarray(jclass("java.lang.String"))(labels), ctx.tr("cancel"), cb)
    run_on_ui_thread(_ui)


def _show_input(ctx, pid: str, key: str, title: str, sc: dict):
    def _ui():
        frag = get_last_fragment()
        act = frag.getParentActivity() if frag else None
        if act is None:
            return
        from android.widget import EditText, FrameLayout
        from org.telegram.ui.ActionBar import AlertDialog as TgAD
        try:
            cur = str(_ctrl().getPluginSettingString(pid, key, "") or "")
        except Exception:
            cur = ""
        et = EditText(act)
        et.setText(cur)
        wrap = FrameLayout(act)
        wrap.setPadding(AndroidUtilities.dp(20), AndroidUtilities.dp(8), AndroidUtilities.dp(20), AndroidUtilities.dp(4))
        wrap.addView(et)

        class _Save(dynamic_proxy(TgAD.OnButtonClickListener)):
            def onClick(self, d, _w):
                val = str(et.getText().toString())
                _ctrl().setPluginSetting(pid, key, val)
                _trigger_on_change(pid, sc, val)
                BulletinHelper.show_success(f"{_plugin_name(pid)}: {val}", get_last_fragment())

        sv = _Save()
        _REFS.append(sv)
        b = TgAD.Builder(act)
        b.setTitle(title)
        b.setView(wrap)
        b.setPositiveButton(ctx.tr("ok"), sv)
        b.setNegativeButton(ctx.tr("cancel"), None)
        b.show()
    run_on_ui_thread(_ui)


def handle_deeplink(ctx, url_str: str):
    """Handles tg://shortcuts?... deeplink via confirmation dialog (Create/Update/Run now)."""
    def _ui():
        ru = _is_ru(ctx)
        try:
            u = Uri.parse(str(url_str))
            pid = str(u.getQueryParameter("plugin_id") or "").strip()
            if not pid:
                BulletinHelper.show_error("Неправильная ссылка" if ru else "Invalid shortcut link", get_last_fragment())
                return
            tp = str(u.getQueryParameter("type") or "toggle_plugin").strip()
            if tp not in ("toggle_plugin", "open_settings", "operate_setting"):
                tp = "toggle_plugin"
            label = str(u.getQueryParameter("label") or "").strip()[:50]
            icon = str(u.getQueryParameter("icon") or "media_settings").strip() or "media_settings"
            locs_q = str(u.getQueryParameter("locations") or "").strip()
            locs = [x.strip() for x in locs_q.split(",") if x.strip() in LOCATION_KEYS] if locs_q else []
            if not locs:
                loc_s = str(u.getQueryParameter("location") or "drawer").strip()
                locs = [loc_s] if loc_s in LOCATION_KEYS else ["drawer"]
            sc = {"type": tp, "plugin_id": pid, "location": locs[0], "locations": locs, "label": label, "icon": icon}
            if tp == "open_settings":
                sf = str(u.getQueryParameter("sub_fragment") or "").strip()
                if sf and sf != "root":
                    sc["sub_fragment"] = sf
            elif tp == "operate_setting":
                sk = str(u.getQueryParameter("setting_key") or "").strip()
                if sk:
                    sc["setting_key"] = sk
                    sc["setting_value_key"] = str(u.getQueryParameter("setting_value_key") or sk).strip()
                    sc["setting_open_key"] = str(u.getQueryParameter("setting_open_key") or sk).strip()
                st = str(u.getQueryParameter("setting_type") or "switch").strip()
                sc["setting_type"] = st if st in ("switch", "selector", "input", "button") else "switch"
                si = u.getQueryParameter("setting_items")
                if si:
                    try:
                        parsed = json.loads(str(si))
                        if isinstance(parsed, list):
                            sc["setting_items"] = [str(x) for x in parsed]
                    except Exception:
                        sc["setting_items"] = [x.strip() for x in str(si).split(",") if x.strip()]

            frag = get_last_fragment()
            act = frag.getParentActivity() if frag else None
            if act is None:
                return
            items = _load_shortcuts(ctx)
            match_idx = next((
                i for i, x in enumerate(items)
                if x.get("plugin_id") == pid and x.get("type") == tp
                and x.get("sub_fragment", "") == sc.get("sub_fragment", "")
                and x.get("setting_key", "") == sc.get("setting_key", "")
            ), None)
            from org.telegram.ui.ActionBar import AlertDialog as TgAD
            msg = "\n".join([
                "Добавить этот ярлык?" if ru else "Add this shortcut?",
                f"{_sc_label(sc)} [{pid}]",
                f"{'Место' if ru else 'Location'}: {_loc_summary(sc, ru)}",
            ])

            class _Save(dynamic_proxy(TgAD.OnButtonClickListener)):
                def onClick(self, _d, _w):
                    cur = _load_shortcuts(ctx)
                    if match_idx is not None and 0 <= match_idx < len(cur):
                        cur[match_idx] = sc
                    else:
                        cur.append(sc)
                    _save_shortcuts(ctx, cur)
                    _register_menus(ctx)
                    BulletinHelper.show_success(("Ярлык сохранён" if ru else "Shortcut saved") + f": {_sc_label(sc)}", get_last_fragment())

            class _Run(dynamic_proxy(TgAD.OnButtonClickListener)):
                def onClick(self, _d, _w):
                    _exec_shortcut(ctx, sc)

            sv, rn = _Save(), _Run()
            _REFS.extend([sv, rn])
            b = TgAD.Builder(act)
            b.setTitle("Ярлыки" if ru else "Shortcuts")
            b.setMessage(msg)
            b.setPositiveButton(("Обновить" if ru else "Update") if match_idx is not None else ("Создать" if ru else "Create"), sv)
            b.setNeutralButton("Запустить" if ru else "Run", rn)
            b.setNegativeButton(ctx.tr("cancel"), None)
            b.show()
        except Exception as e:
            log(f"[ylwayTweaks:shortcuts] handle_deeplink err: {e}\n{traceback.format_exc()}")
    run_on_ui_thread(_ui)


def _open_shortcut_actions(ctx, idx: int, sheet_parent=None):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    items = _load_shortcuts(ctx)
    if act is None or not (0 <= idx < len(items)):
        return
    sc = items[idx]
    ru = _is_ru(ctx)
    from ylway_pkg.ui_m3 import M3SheetBuilder
    s = M3SheetBuilder(ctx.plugin, act, _sc_label(sc), f"{sc.get('plugin_id', '')} • {_loc_summary(sc, ru)}")
    s.new_group()
    s.add_action("Запустить" if ru else "Open / Run", "", on_click=lambda: (s.dismiss(), _exec_shortcut(ctx, sc)), accent=True)
    s.add_action(
        "Поделиться ссылкой (tg://shortcuts)" if ru else "Share link (tg://shortcuts)",
        "",
        on_click=lambda: (AndroidUtilities.addToClipboard(_generate_deeplink(sc)), BulletinHelper.show_success("Ссылка скопирована" if ru else "Link copied", get_last_fragment())),
    )
    s.add_action(
        "Удалить ярлык" if ru else "Delete shortcut",
        "",
        on_click=lambda: (
            items.pop(idx),
            _save_shortcuts(ctx, items),
            _register_menus(ctx),
            s.dismiss(),
            BulletinHelper.show_success("Ярлык удалён" if ru else "Shortcut deleted", get_last_fragment()),
        ),
        danger=True,
    )
    s.show()


def _open_add_wizard(ctx, sheet_parent=None):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = _is_ru(ctx)
    pids = _plugin_ids()
    if not pids:
        BulletinHelper.show_info("Нет плагинов" if ru else "No plugins found", frag)
        return

    state = {
        "pid_idx": 0,
        "type_idx": 1,  # default: open_settings
        "loc_drawer": True,
        "loc_chat": False,
        "loc_message": False,
        "loc_profile": False,
        "icon_idx": 0,
        "label": _plugin_name(pids[0]),
    }

    from ylway_pkg.ui_m3 import M3SheetBuilder
    w = M3SheetBuilder(ctx.plugin, act, "Новый ярлык" if ru else "New Shortcut", "Меню внутри exteraGram" if ru else "In-app exteraGram menu")
    w.new_group("Где показывать" if ru else "Location")
    for lk in LOCATION_KEYS:
        def _mk(k=lk):
            w.add_switch(f"__sc_tmp_{k}", _loc_name(k, ru), "", default=(k == "drawer"), on_change=lambda v, key=k: state.__setitem__(f"loc_{key}", bool(v)))
        _mk()

    w.new_group("Действие" if ru else "Action")
    w.add_selector(
        "__sc_tmp_pid",
        "Плагин" if ru else "Plugin",
        [_plugin_name(p) for p in pids],
        default=0,
        on_change=lambda i: (state.__setitem__("pid_idx", int(i)), state.__setitem__("label", _plugin_name(pids[int(i)]))),
    )
    w.add_selector(
        "__sc_tmp_type",
        "Что делать" if ru else "Action type",
        [
            "Вкл/выкл плагин" if ru else "Toggle on/off",
            "Открыть настройки" if ru else "Open settings",
            "Настройка (switch/selector/input)" if ru else "Operate setting",
        ],
        default=1,
        on_change=lambda i: state.__setitem__("type_idx", int(i)),
    )
    w.add_selector(
        "__sc_tmp_icon",
        "Иконка" if ru else "Icon",
        [ru_n if ru else en_n for _k, en_n, ru_n in PRESET_ICONS],
        default=0,
        on_change=lambda i: state.__setitem__("icon_idx", int(i)),
    )
    w.add_input("__sc_tmp_label", "Название (необязательно)" if ru else "Custom label (optional)", default="", on_change=lambda v: state.__setitem__("label", str(v).strip()))

    def _finalize():
        locs = [lk for lk in LOCATION_KEYS if state.get(f"loc_{lk}")]
        if not locs:
            BulletinHelper.show_error("Выбери хотя бы одно место" if ru else "Pick at least one location", get_last_fragment())
            return
        pid = pids[max(0, min(len(pids) - 1, state["pid_idx"]))]
        tp = ("toggle_plugin", "open_settings", "operate_setting")[max(0, min(2, state["type_idx"]))]
        icon = PRESET_ICONS[max(0, min(len(PRESET_ICONS) - 1, state["icon_idx"]))][0]
        label = (state.get("label") or _plugin_name(pid))[:50]
        sc = {"type": tp, "plugin_id": pid, "location": locs[0], "locations": locs, "label": label, "icon": icon}

        if tp == "operate_setting":
            settings = _collect_settings(pid, ensure_loaded=True)
            if not settings:
                BulletinHelper.show_error("У плагина нет настроек" if ru else "No settings found", get_last_fragment())
                return
            nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
            labels = [s["text"] for s in settings]

            class _PickS(dynamic_proxy(ValueCallback)):
                def onReceiveValue(self, idx):
                    st = settings[int(idx)]
                    sc["setting_key"] = st["key"]
                    sc["setting_value_key"] = st["value_key"]
                    sc["setting_open_key"] = st["open_key"]
                    sc["setting_type"] = st["type"]
                    if st.get("items"):
                        sc["setting_items"] = st["items"]
                    cur = _load_shortcuts(ctx)
                    cur.append(sc)
                    _save_shortcuts(ctx, cur)
                    _register_menus(ctx)
                    w.dismiss()
                    BulletinHelper.show_success(("Ярлык создан" if ru else "Shortcut created") + f": {_sc_label(sc)}", get_last_fragment())

            cb = _PickS()
            _REFS.append(cb)
            nt.showPickerDialog(act, "Выбери настройку" if ru else "Pick a setting", jarray(jclass("java.lang.String"))(labels), ctx.tr("cancel"), cb)
            return

        cur = _load_shortcuts(ctx)
        cur.append(sc)
        _save_shortcuts(ctx, cur)
        _register_menus(ctx)
        w.dismiss()
        BulletinHelper.show_success(("Ярлык создан" if ru else "Shortcut created") + f": {_sc_label(sc)}", get_last_fragment())

    w.new_group()
    w.add_action("Создать ярлык" if ru else "Create shortcut", "", on_click=_finalize, accent=True)
    w.show()


def get_status_badge(ctx) -> str:
    n = len(_load_shortcuts(ctx))
    return f"{n}" if n else ""


def enable(ctx):
    _register_menus(ctx)


def disable(ctx):
    _clear_menu_items(ctx)


def on_unload(ctx):
    _clear_menu_items(ctx)


def build_settings(ctx, sheet):
    ru = _is_ru(ctx)
    items = _load_shortcuts(ctx)
    sheet.new_group("Мои ярлыки (в меню exteraGram)" if ru else "In-app Menu Shortcuts")
    if items:
        for i, sc in enumerate(items):
            sheet.add_action(
                _sc_label(sc),
                f"{sc.get('plugin_id', '')} • {_loc_summary(sc, ru)}",
                on_click=lambda idx=i: _open_shortcut_actions(ctx, idx, sheet),
            )
    else:
        sheet.add_info(
            "Пока пусто" if ru else "Empty",
            "Добавляй ярлыки на любые плагины и их настройки в боковое меню, меню чата, сообщения или профиля."
            if ru else
            "Add shortcuts for any plugin or setting into drawer, chat, message, or profile menus.",
        )
    sheet.new_group()
    sheet.add_action(
        "Добавить ярлык" if ru else "Add shortcut",
        "Поддержка toggle / settings / operate + tg://shortcuts" if ru else "Supports toggle / settings / operate + tg://shortcuts",
        on_click=lambda: _open_add_wizard(ctx, sheet),
        accent=True,
    )
    sheet.add_action(
        "Быстрая ссылка: Каталог ylwayTweaks" if ru else "Quick link: ylwayTweaks Catalog",
        "tg://ylway?tab=catalog",
        on_click=lambda: (AndroidUtilities.addToClipboard("tg://ylway?tab=catalog"), BulletinHelper.show_success("Ссылка скопирована" if ru else "Link copied", get_last_fragment())),
    )

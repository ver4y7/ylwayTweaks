# -*- coding: utf-8 -*-
"""
Plugin Export v0.2 — M3 Expressive batch/single exporter (.ypkg) & chat trigger.
- Optical split button (left primary action + right morphing chevron expanding 2 toggles)
- Plugin avatars on left + M3 Expressive morphing checkboxes on right
- Rounded header (down 28dp + gradient fade) & rounded footer (up 28dp + gradient fade)
- Drag header downward to dismiss; floating handle pill outside card
- Chat trigger word (configurable, default 'export') sends .ypkg directly into the chat from external cache
"""
import hashlib
import json
import os
import shutil
import time
import xml.etree.ElementTree as ET
import zipfile

from android.graphics import Color, Outline, PorterDuff, PorterDuffColorFilter, Typeface
from android.graphics.drawable import GradientDrawable
from android.util import TypedValue
from android.view import Gravity, View, ViewOutlineProvider
from android.webkit import ValueCallback
from android.widget import FrameLayout, ImageView, LinearLayout, ScrollView, TextView
from android_utils import log, run_on_ui_thread
from base_plugin import HookResult, HookStrategy, MethodHook
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue, send_document
from com.exteragram.messenger.plugins import PluginsController
from com.exteragram.messenger.utils.chats import ChatUtils
from java import dynamic_proxy
from java.lang import Boolean as JBoolean, Runnable as JRunnable
from org.telegram.messenger import ApplicationLoader, MediaDataController, R, UserConfig
from org.telegram.ui.Components import BackupImageView
from ui.bulletin import BulletinHelper

from ylway_pkg.ui_m3 import (
    MATCH_PARENT,
    WRAP_CONTENT,
    _dp,
    _dpf,
    _i32,
    _keep,
    accent_color,
    alpha_color,
    apply_card_shape,
    canvas_bg_color,
    make_click,
    make_split_button,
    make_switch_view,
    present_clean_sheet,
    surface_color,
    text_primary,
    text_secondary,
)

MOD_ID = "export"
ENABLED_KEY = "mod_export_enabled"
SECTION = "tools"
TITLE_KEY = "t_export_title"
DESC_KEY = "t_export_desc"

_REFS = []
_FILE_HOOKS = []


def _get_dirs():
    ctx = ApplicationLoader.applicationContext
    files_dir = str(ctx.getFilesDir().getAbsolutePath())
    plugins_dir = os.path.join(files_dir, "plugins")
    prefs_path = os.path.join(os.path.dirname(files_dir), "shared_prefs", "plugin_settings.xml")
    ext_dir = ctx.getExternalCacheDir() or ctx.getExternalFilesDir(None)
    export_dir = os.path.join(str(ext_dir.getAbsolutePath()) if ext_dir else "/sdcard", "ylway_exports")
    os.makedirs(export_dir, exist_ok=True)
    return files_dir, plugins_dir, prefs_path, export_dir


def _load_plugin_meta_map():
    meta = {}
    try:
        ctrl = PluginsController.getInstance()
        pmap = getattr(ctrl, "plugins", None)
        if pmap is not None:
            it = pmap.entrySet().iterator()
            while it.hasNext():
                e = it.next()
                k = str(e.getKey() or "")
                p = e.getValue()
                if not k or p is None:
                    continue
                try:
                    info = {
                        "name": str(p.getName() or k),
                        "version": str(p.getVersion() or ""),
                        "author": str(p.getAuthor() or ""),
                        "pack": str(p.getPack() or "") if p.getPack() is not None else "",
                        "index": int(p.getIndex()),
                    }
                    meta[k] = info
                    meta[k.lower()] = info
                except Exception:
                    pass
    except Exception as ex:
        log(f"[ylwayTweaks:export] meta map warn: {ex}")
    return meta


def _discover_plugins():
    _, plugins_dir, _, _ = _get_dirs()
    found = {}
    if not os.path.isdir(plugins_dir):
        return []
    for name in os.listdir(plugins_dir):
        full = os.path.join(plugins_dir, name)
        if not os.path.isfile(full) or name.startswith("."):
            continue
        low = name.lower()
        if low.endswith(".py"):
            pid = name[:-3]
            found.setdefault(pid, {"id": pid, "kind": "py", "paths": []})["paths"].append(full)
        elif low.endswith(".plugin"):
            pid = name[:-7]
            found.setdefault(pid, {"id": pid, "kind": "plugin", "paths": []})["paths"].append(full)
        elif low.endswith(".eaf"):
            pid = name[:-4]
            found.setdefault(pid, {"id": pid, "kind": "eaf", "paths": []})["paths"].append(full)
    elyx_dir = os.path.join(plugins_dir, "ElyxPlugins")
    if os.path.isdir(elyx_dir):
        for name in os.listdir(elyx_dir):
            if name == "archives":
                continue
            full = os.path.join(elyx_dir, name)
            if os.path.isdir(full):
                entry = found.setdefault(name, {"id": name, "kind": "elyx", "paths": []})
                entry["kind"] = "elyx"
                entry["paths"].append(full)
                arch = os.path.join(elyx_dir, "archives", f"{name}.elyx")
                if os.path.isfile(arch):
                    entry["paths"].append(arch)
    meta_map = _load_plugin_meta_map()
    for pid, entry in found.items():
        m = meta_map.get(pid) or meta_map.get(pid.lower())
        if m:
            entry.update(m)
        else:
            entry.setdefault("name", pid)
            entry.setdefault("version", "")
            entry.setdefault("author", "")
            entry.setdefault("pack", "")
            entry.setdefault("index", -1)
    return sorted(found.values(), key=lambda x: str(x.get("name") or x["id"]).lower())


def _extract_settings(prefs_path: str, pid: str) -> dict:
    out = {}
    if not os.path.isfile(prefs_path):
        return out
    try:
        root = ET.parse(prefs_path).getroot()
        en_key = f"plugin_enabled_{pid}"
        prefix = f"plugin_setting_{pid}_"
        for elem in root:
            k = elem.attrib.get("name", "")
            if k == en_key or k.startswith(prefix):
                out[k] = {"tag": elem.tag, "value": elem.attrib.get("value"), "text": elem.text}
    except Exception:
        pass
    return out


def _add_path(zf, path: str, arc_base: str, checksums: dict):
    if os.path.isfile(path):
        data = open(path, "rb").read()
        zf.writestr(arc_base, data)
        checksums[arc_base] = hashlib.sha256(data).hexdigest()
    elif os.path.isdir(path):
        for r, _, files in os.walk(path):
            for fn in files:
                if fn.endswith(".pyc") or fn.startswith(".temp"):
                    continue
                fp = os.path.join(r, fn)
                rel = os.path.relpath(fp, path).replace("\\", "/")
                arc = f"{arc_base}/{rel}"
                data = open(fp, "rb").read()
                zf.writestr(arc, data)
                checksums[arc] = hashlib.sha256(data).hexdigest()


def _export_batch_ypkg(ctx, items: list, inc_settings: bool, inc_data: bool) -> str:
    """Packs 1 or many plugins into a single .ypkg archive in external cache (ready for Share or Telegram upload!)."""
    files_dir, plugins_dir, prefs_path, export_dir = _get_dirs()
    ts = time.strftime("%Y%m%d_%H%M%S")
    if len(items) == 1:
        fname = f"{items[0]['id']}_{ts}.ypkg"
    else:
        fname = f"ylway_backup_{len(items)}plugins_{ts}.ypkg"
    out_path = os.path.join(export_dir, fname)
    checksums = {}
    manifest = {
        "schema": 2,
        "format": "ypkg",
        "exported_at": int(time.time()),
        "plugins": [],
        "settings": {},
        "sha256": checksums,
    }
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in items:
            pid = item["id"]
            manifest["plugins"].append({"id": pid, "kind": item["kind"]})
            if inc_settings:
                manifest["settings"].update(_extract_settings(prefs_path, pid))
            for p in item["paths"]:
                rel = os.path.relpath(p, plugins_dir).replace("\\", "/")
                _add_path(zf, p, f"plugins/{rel}", checksums)
            if inc_data:
                pid_l = pid.lower()
                for base in (files_dir, os.path.join(plugins_dir, "cache")):
                    if not os.path.isdir(base):
                        continue
                    for nm in os.listdir(base):
                        nl = nm.lower()
                        if nl == pid_l or nl.startswith(pid_l + "_") or nl.startswith(pid_l + "."):
                            ep = os.path.join(base, nm)
                            rel = os.path.relpath(ep, os.path.dirname(files_dir)).replace("\\", "/")
                            _add_path(zf, ep, f"data/{rel}", checksums)
        zf.writestr("ypkg_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
    return out_path


def _import_file(fp: str) -> str:
    files_dir, plugins_dir, _, _ = _get_dirs()
    app_root = os.path.dirname(files_dir)
    if not zipfile.is_zipfile(fp):
        dst = os.path.join(plugins_dir, os.path.basename(fp))
        shutil.copyfile(fp, dst)
        return os.path.basename(dst)
    with zipfile.ZipFile(fp, "r") as zf:
        names = zf.namelist()
        mf = next((n for n in ("ypkg_manifest.json", "ylway_manifest.json", "yiway_manifest.json") if n in names), None)
        if mf is None:
            dst = os.path.join(plugins_dir, "ElyxPlugins", "archives", os.path.basename(fp))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(fp, dst)
            return os.path.basename(dst)
        manifest = json.loads(zf.read(mf).decode("utf-8"))
        checksums = manifest.get("sha256", {})
        restored = 0
        for name in names:
            if name == mf or name.endswith("/") or ".." in name.split("/"):
                continue
            data = zf.read(name)
            exp = checksums.get(name)
            if exp and hashlib.sha256(data).hexdigest().lower() != exp.lower():
                raise ValueError(f"checksum mismatch: {name}")
            if name.startswith("plugins/"):
                dst = os.path.join(plugins_dir, name[len("plugins/"):])
            elif name.startswith("data/"):
                dst = os.path.join(app_root, name[len("data/"):])
            else:
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, "wb").write(data)
            restored += 1
        return f"{restored} files restored"


def _apply_selectable_card(ctx, row, pos: int, total: int, is_selected: bool):
    if not is_selected:
        apply_card_shape(ctx.plugin, row, pos, total, ripple=True)
        return
    fill = _i32(alpha_color(accent_color(), 0x2E))
    apply_card_shape(ctx.plugin, row, pos, total, ripple=True, bg_override=fill)


def _native_fallback_icon(act, size_dp: int = 40):
    box = FrameLayout(act)
    bg = GradientDrawable()
    bg.setShape(GradientDrawable.RECTANGLE)
    bg.setCornerRadius(_dpf(12.0))
    bg.setColor(_i32(alpha_color(accent_color(), 0x1A)))
    box.setBackground(bg)
    iv = ImageView(act)
    res_id = 0
    for nm in ("msg_plugins", "msg_folders", "msg_file"):
        try:
            res_id = int(getattr(R.drawable, nm))
            if res_id:
                break
        except Exception:
            pass
    if res_id:
        iv.setImageResource(res_id)
        iv.setColorFilter(PorterDuffColorFilter(_i32(accent_color()), PorterDuff.Mode.SRC_IN))
    iv.setScaleType(ImageView.ScaleType.CENTER_INSIDE)
    lp_iv = FrameLayout.LayoutParams(_dp(22), _dp(22), Gravity.CENTER)
    box.addView(iv, lp_iv)
    box.setLayoutParams(LinearLayout.LayoutParams(_dp(size_dp), _dp(size_dp)))
    return box


def _make_plugin_icon(act, item: dict, size_dp: int = 40):
    pack = str(item.get("pack") or "")
    idx = int(item.get("index", -1))
    if pack and idx >= 0:
        try:
            biv = BackupImageView(act)
            biv.setRoundRadius(_dp(12))
            biv.getImageReceiver().setAutoRepeat(1)
            MediaDataController.getInstance(int(UserConfig.selectedAccount)).setPlaceholderImageByIndex(
                biv, pack, idx, "100_100"
            )
            biv.setLayoutParams(LinearLayout.LayoutParams(_dp(size_dp), _dp(size_dp)))
            return biv
        except Exception as ex:
            log(f"[ylwayTweaks:export] plugin icon warn ({item.get('id')}): {ex}")
    return _native_fallback_icon(act, size_dp)


def _open_export_sheet(ctx, peer_id=None):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = ctx.get_lang() == "ru"
    items = _discover_plugins()
    if not items:
        ctx.plugin.show_toast("Плагины не найдены" if ru else "No plugins found")
        return

    selected = {it["id"]: False for it in items}
    inc_settings = [ctx.config.get_bool("export_include_settings", True)]
    inc_data = [ctx.config.get_bool("export_include_data", True)]
    sheet_ref = [None]

    bg_col = canvas_bg_color()
    cap_col = surface_color()
    r28 = _dpf(28.0)

    root = LinearLayout(act)
    root.setOrientation(LinearLayout.VERTICAL)
    root.setBackgroundColor(_i32(bg_col))

    # Unified gray header with subtle bottom round
    hdr = LinearLayout(act)
    hdr.setOrientation(LinearLayout.VERTICAL)
    hdr.setPadding(_dp(20), _dp(16), _dp(16), _dp(12))
    h_bg = GradientDrawable()
    h_bg.setColor(_i32(bg_col))
    h_bg.setCornerRadii([r28, r28, r28, r28, 0.0, 0.0, 0.0, 0.0])
    hdr.setBackground(h_bg)

    h_row = LinearLayout(act)
    h_row.setOrientation(LinearLayout.HORIZONTAL)
    h_row.setGravity(Gravity.CENTER_VERTICAL)

    h_title = TextView(act)
    h_title.setText("Экспорт плагинов" if ru else "Export plugins")
    h_title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 19.5)
    h_title.setTypeface(Typeface.DEFAULT_BOLD)
    h_title.setTextColor(text_primary())
    h_row.addView(h_title, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))

    sel_all_tv = TextView(act)
    sel_all_tv.setText("Выбрать все" if ru else "Select all")
    sel_all_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.0)
    sel_all_tv.setTypeface(Typeface.DEFAULT_BOLD)
    sel_all_tv.setTextColor(_i32(accent_color()))
    sel_all_tv.setPadding(_dp(10), _dp(6), _dp(10), _dp(6))
    sel_all_tv.setClickable(True)
    h_row.addView(sel_all_tv, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
    hdr.addView(h_row, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    h_sub = TextView(act)
    h_sub.setText(
        ("Отправка в текущий чат (.ypkg)" if peer_id else "Выбери один или несколько плагинов (.ypkg)")
        if ru else
        ("Send to this chat (.ypkg)" if peer_id else "Select one or multiple plugins (.ypkg)")
    )
    h_sub.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.2)
    h_sub.setTextColor(text_secondary())
    lp_hs = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
    lp_hs.topMargin = _dp(2)
    hdr.addView(h_sub, lp_hs)
    root.addView(hdr, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    m3 = ctx.plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi")

    # Scrollable plugin list with real Telegram icons + accent-only selection!
    scroll = ScrollView(act)
    scroll.setVerticalScrollBarEnabled(False)
    list_box = LinearLayout(act)
    list_box.setOrientation(LinearLayout.VERTICAL)
    list_box.setPadding(_dp(12), _dp(4), _dp(12), _dp(8))

    total = len(items)
    rows_map = {}

    def _sel_count():
        return sum(1 for v in selected.values() if v)

    def _sync_sel_all_label():
        n = _sel_count()
        all_on = (total > 0 and n == total)
        sel_all_tv.setText(("Снять все" if all_on else "Выбрать все") if ru else ("Clear all" if all_on else "Select all"))

    def _toggle_row(p: str, row_v, pos_i: int):
        new_val = not bool(selected.get(p))
        selected[p] = new_val
        _apply_selectable_card(ctx, row_v, pos_i, total, new_val)
        _sync_sel_all_label()

    def _on_sel_all():
        target_val = (_sel_count() != total)
        for idx_i, it_i in enumerate(items):
            pid_i = it_i["id"]
            selected[pid_i] = target_val
            rv_i = rows_map.get(pid_i)
            if rv_i is not None:
                _apply_selectable_card(ctx, rv_i, idx_i, total, target_val)
        _sync_sel_all_label()

    sel_all_tv.setOnClickListener(make_click(lambda _v: _on_sel_all()))

    for i, it in enumerate(items):
        pid = it["id"]
        row = LinearLayout(act)
        row.setOrientation(LinearLayout.HORIZONTAL)
        row.setGravity(Gravity.CENTER_VERTICAL)
        row.setPadding(_dp(12), _dp(10), _dp(14), _dp(10))
        _apply_selectable_card(ctx, row, i, total, False)
        rows_map[pid] = row

        av = _make_plugin_icon(act, it, 40)
        row.addView(av)

        col = LinearLayout(act)
        col.setOrientation(LinearLayout.VERTICAL)
        nm = TextView(act)
        nm.setText(str(it.get("name") or pid))
        nm.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
        nm.setTypeface(Typeface.DEFAULT_BOLD)
        nm.setTextColor(text_primary())
        col.addView(nm)
        sub_parts = []
        if it.get("version"):
            sub_parts.append(f"v{it['version']}")
        sub_parts.append(f".{it['kind']}")
        if it.get("author"):
            sub_parts.append(str(it["author"]))
        sub = TextView(act)
        sub.setText(" • ".join(sub_parts))
        sub.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11.8)
        sub.setTextColor(text_secondary())
        col.addView(sub)
        lp_c = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
        lp_c.leftMargin = _dp(12)
        row.addView(col, lp_c)

        row.setClickable(True)
        row.setOnClickListener(make_click(lambda _v, p=pid, rv=row, pos_i=i: _toggle_row(p, rv, pos_i)))

        lp_r = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        if i > 0:
            lp_r.topMargin = _dp(2.5)
        list_box.addView(row, lp_r)

    scroll.addView(list_box, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
    root.addView(scroll, LinearLayout.LayoutParams(MATCH_PARENT, _dp(300)))

    # Rounded-top footer (28dp outer + gradient fade!) with optical split button
    if m3 is not None:
        try:
            root.addView(m3.createGradientFade(act, int(_i32(cap_col)), 10.0, False))
        except Exception:
            pass

    footer = LinearLayout(act)
    footer.setOrientation(LinearLayout.VERTICAL)
    footer.setPadding(_dp(14), _dp(12), _dp(14), _dp(16))
    f_bg = GradientDrawable()
    f_bg.setColor(_i32(cap_col))
    f_bg.setCornerRadii([r28, r28, r28, r28, 0.0, 0.0, 0.0, 0.0])
    footer.setBackground(f_bg)

    # Expandable 2 toggles panel (hidden until chevron clicked!)
    opts_box = LinearLayout(act)
    opts_box.setOrientation(LinearLayout.VERTICAL)
    opts_box.setVisibility(View.GONE)
    opts_box.setPadding(_dp(4), _dp(0), _dp(4), _dp(10))

    def _mk_opt(label: str, init_val: bool, setter):
        r = LinearLayout(act)
        r.setOrientation(LinearLayout.HORIZONTAL)
        r.setGravity(Gravity.CENTER_VERTICAL)
        r.setPadding(_dp(10), _dp(6), _dp(6), _dp(6))
        tv = TextView(act)
        tv.setText(label)
        tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.8)
        tv.setTypeface(Typeface.DEFAULT_BOLD)
        tv.setTextColor(text_primary())
        r.addView(tv, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))
        sw = make_switch_view(ctx.plugin, act, init_val, setter)
        r.addView(sw)
        r.setClickable(True)
        r.setOnClickListener(make_click(lambda _v: sw.performClick()))
        return r

    opts_box.addView(_mk_opt("Настройки плагинов" if ru else "Plugin settings", inc_settings[0], lambda v: inc_settings.__setitem__(0, bool(v))))
    opts_box.addView(_mk_opt("Информация и данные плагинов" if ru else "Plugin info & data", inc_data[0], lambda v: inc_data.__setitem__(0, bool(v))))
    footer.addView(opts_box, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    def _do_export():
        chosen = [it for it in items if selected.get(it["id"])]
        if not chosen:
            ctx.plugin.show_toast("Выбери хотя бы 1 плагин" if ru else "Pick at least 1 plugin")
            return
        if sheet_ref[0] is not None:
            sheet_ref[0].dismiss()
        ctx.plugin.show_toast("Упаковка .ypkg…" if ru else "Packing .ypkg…")

        def _bg():
            try:
                out = _export_batch_ypkg(ctx, chosen, inc_settings[0], inc_data[0])
                nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
                if peer_id is not None:
                    try:
                        send_document(peer_id, out, caption=f"{os.path.basename(out)} ({len(chosen)})")
                        ctx.plugin.show_toast(f"Отправлено: {os.path.basename(out)}" if ru else f"Sent: {os.path.basename(out)}")
                        return
                    except Exception as se:
                        log(f"[ylwayTweaks:export] send_document fallback to share: {se}")
                ctx.plugin.show_toast(f"OK: {os.path.basename(out)}")
                if nt:
                    run_on_ui_thread(lambda: nt.shareFile(act, out, "*/*", os.path.basename(out)))
            except Exception as e:
                ctx.plugin.show_toast(str(e), is_error=True)
        run_on_queue(_bg, GLOBAL_QUEUE, 0)

    def _toggle_opts(open_it: bool):
        if open_it:
            opts_box.setAlpha(0.0)
            opts_box.setVisibility(View.VISIBLE)
            opts_box.animate().alpha(1.0).setDuration(200).start()
        else:
            opts_box.setVisibility(View.GONE)

    btn_lbl = ("Отправить .ypkg" if peer_id else "Поделиться .ypkg") if ru else ("Send .ypkg" if peer_id else "Share .ypkg")
    split = make_split_button(ctx.plugin, act, btn_lbl, _do_export, _toggle_opts)
    footer.addView(split, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
    root.addView(footer, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    sheet_ref[0] = present_clean_sheet(ctx.plugin, act, root, bg_col)
    if m3 is not None and sheet_ref[0] is not None:
        try:
            outer_root = root.getParent()
            if outer_root is not None:
                class _HdrDis(dynamic_proxy(JRunnable)):
                    def run(inner_self):
                        sheet_ref[0].dismiss()
                m3.attachHandleDragToDismiss(hdr, outer_root, _keep(_HdrDis()))
        except Exception:
            pass


def _inspect_archive(fp: str):
    info = {"kind": "raw", "plugins": [], "settings_count": 0, "has_data": False, "file_name": os.path.basename(fp)}
    if not zipfile.is_zipfile(fp):
        return info
    with zipfile.ZipFile(fp, "r") as zf:
        names = zf.namelist()
        mf = next((n for n in ("ypkg_manifest.json", "ylway_manifest.json", "yiway_manifest.json") if n in names), None)
        if mf is None:
            info["kind"] = "elyx"
            return info
        manifest = json.loads(zf.read(mf).decode("utf-8"))
        info["kind"] = "ypkg"
        info["plugins"] = list(manifest.get("plugins") or [])
        info["settings_count"] = len(manifest.get("settings") or {})
        info["has_data"] = any(n.startswith("data/") for n in names)
    return info


def _import_selective(fp: str, selected_ids: set, inc_settings: bool, inc_data: bool) -> str:
    files_dir, plugins_dir, prefs_path, _ = _get_dirs()
    app_root = os.path.dirname(files_dir)
    if not zipfile.is_zipfile(fp):
        dst = os.path.join(plugins_dir, os.path.basename(fp))
        shutil.copyfile(fp, dst)
        return os.path.basename(dst)
    with zipfile.ZipFile(fp, "r") as zf:
        names = zf.namelist()
        mf = next((n for n in ("ypkg_manifest.json", "ylway_manifest.json", "yiway_manifest.json") if n in names), None)
        if mf is None:
            dst = os.path.join(plugins_dir, "ElyxPlugins", "archives", os.path.basename(fp))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(fp, dst)
            return os.path.basename(dst)
        manifest = json.loads(zf.read(mf).decode("utf-8"))
        checksums = manifest.get("sha256", {})
        sel_low = {s.lower() for s in selected_ids}
        restored = 0
        for name in names:
            if name == mf or name.endswith("/") or ".." in name.split("/"):
                continue
            if name.startswith("plugins/"):
                rel = name[len("plugins/"):]
                if sel_low:
                    parts = rel.split("/")
                    base = parts[1] if (len(parts) > 1 and parts[0] == "ElyxPlugins" and parts[1] != "archives") else (
                        parts[2] if (len(parts) > 2 and parts[0] == "ElyxPlugins" and parts[1] == "archives") else parts[0]
                    )
                    stem = os.path.splitext(base)[0].lower()
                    if stem not in sel_low and base.lower() not in sel_low:
                        continue
                dst = os.path.join(plugins_dir, rel)
            elif name.startswith("data/"):
                if not inc_data:
                    continue
                rel = name[len("data/"):]
                dst = os.path.join(app_root, rel)
            else:
                continue
            data = zf.read(name)
            exp = checksums.get(name)
            if exp and hashlib.sha256(data).hexdigest().lower() != exp.lower():
                raise ValueError(f"checksum mismatch: {name}")
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, "wb").write(data)
            restored += 1
        if inc_settings and manifest.get("settings") and os.path.isfile(prefs_path):
            try:
                tree = ET.parse(prefs_path)
                root = tree.getroot()
                existing = {el.attrib.get("name", ""): el for el in root}
                changed = False
                for k, meta in manifest["settings"].items():
                    if sel_low:
                        matched = any(k == f"plugin_enabled_{p}" or k.lower().startswith(f"plugin_setting_{p}_") for p in sel_low)
                        if not matched:
                            continue
                    if k in existing:
                        root.remove(existing[k])
                    el = ET.SubElement(root, meta.get("tag") or "string", {"name": k})
                    if meta.get("value") is not None:
                        el.attrib["value"] = str(meta["value"])
                    if meta.get("text") is not None:
                        el.text = str(meta["text"])
                    changed = True
                if changed:
                    tree.write(prefs_path, encoding="utf-8", xml_declaration=True)
            except Exception as se:
                log(f"[ylwayTweaks:export] restore settings warn: {se}")
        return f"{restored} файлов"


def _open_import_sheet(ctx, file_path: str, file_name: str = ""):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None or not file_path or not os.path.isfile(file_path):
        return
    ru = ctx.get_lang() == "ru"
    try:
        info = _inspect_archive(file_path)
    except Exception as e:
        BulletinHelper.show_error(str(e), frag)
        return

    disp_name = file_name or info["file_name"]
    plugins = info["plugins"]
    selected = {str(p.get("id", "")): True for p in plugins if p.get("id")}
    inc_settings = [info["settings_count"] > 0]
    inc_data = [bool(info["has_data"])]
    sheet_ref = [None]

    bg_col = canvas_bg_color()
    cap_col = surface_color()
    r28 = _dpf(28.0)

    root = LinearLayout(act)
    root.setOrientation(LinearLayout.VERTICAL)
    root.setBackgroundColor(_i32(bg_col))

    hdr = LinearLayout(act)
    hdr.setOrientation(LinearLayout.VERTICAL)
    hdr.setPadding(_dp(20), _dp(16), _dp(20), _dp(12))
    h_bg = GradientDrawable()
    h_bg.setColor(_i32(bg_col))
    h_bg.setCornerRadii([r28, r28, r28, r28, 0.0, 0.0, 0.0, 0.0])
    hdr.setBackground(h_bg)

    h_title = TextView(act)
    h_title.setText("Импорт пакета (.ypkg)" if ru else "Import package (.ypkg)")
    h_title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 19)
    h_title.setTypeface(Typeface.DEFAULT_BOLD)
    h_title.setTextColor(text_primary())
    hdr.addView(h_title)

    h_sub = TextView(act)
    sub_text = disp_name
    if info["kind"] == "ypkg":
        sub_text += f" • {len(plugins)} " + ("плагинов" if ru else "plugins")
    h_sub.setText(sub_text)
    h_sub.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.2)
    h_sub.setTextColor(text_secondary())
    lp_hs = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
    lp_hs.topMargin = _dp(2)
    hdr.addView(h_sub, lp_hs)
    root.addView(hdr, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    m3 = ctx.plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi")
    if m3 is not None:
        try:
            root.addView(m3.createGradientFade(act, int(_i32(cap_col)), 10.0, True))
        except Exception:
            pass

    scroll = ScrollView(act)
    scroll.setVerticalScrollBarEnabled(False)
    list_box = LinearLayout(act)
    list_box.setOrientation(LinearLayout.VERTICAL)
    list_box.setPadding(_dp(12), _dp(4), _dp(12), _dp(4))

    total = len(plugins)
    meta_map = _load_plugin_meta_map()

    def _toggle_imp(pid: str, rv, pos_i: int):
        new_v = not bool(selected.get(pid))
        selected[pid] = new_v
        _apply_selectable_card(ctx, rv, pos_i, total, new_v)

    if plugins:
        for i, p in enumerate(plugins):
            pid = str(p.get("id") or "")
            kind = str(p.get("kind") or "py")
            m = meta_map.get(pid) or meta_map.get(pid.lower()) or {}
            it = {"id": pid, "pack": m.get("pack", ""), "index": m.get("index", -1)}
            row = LinearLayout(act)
            row.setOrientation(LinearLayout.HORIZONTAL)
            row.setGravity(Gravity.CENTER_VERTICAL)
            row.setPadding(_dp(12), _dp(10), _dp(14), _dp(10))
            _apply_selectable_card(ctx, row, i, total, True)

            row.addView(_make_plugin_icon(act, it, 40))

            col = LinearLayout(act)
            col.setOrientation(LinearLayout.VERTICAL)
            nm = TextView(act)
            nm.setText(str(m.get("name") or pid))
            nm.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
            nm.setTypeface(Typeface.DEFAULT_BOLD)
            nm.setTextColor(text_primary())
            col.addView(nm)
            sub = TextView(act)
            sub.setText(f".{kind}")
            sub.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11.8)
            sub.setTextColor(text_secondary())
            col.addView(sub)
            lp_c = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
            lp_c.leftMargin = _dp(12)
            row.addView(col, lp_c)

            row.setClickable(True)
            row.setOnClickListener(make_click(lambda _v, _pid=pid, _rv=row, _i=i: _toggle_imp(_pid, _rv, _i)))
            lp_r = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            if i > 0:
                lp_r.topMargin = _dp(2.5)
            list_box.addView(row, lp_r)
    else:
        row = LinearLayout(act)
        row.setOrientation(LinearLayout.HORIZONTAL)
        row.setGravity(Gravity.CENTER_VERTICAL)
        row.setPadding(_dp(14), _dp(12), _dp(14), _dp(12))
        apply_card_shape(ctx.plugin, row, 0, 1, ripple=False)
        row.addView(_native_fallback_icon(act, 36))
        tv = TextView(act)
        tv.setText(disp_name)
        tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14.5)
        tv.setTypeface(Typeface.DEFAULT_BOLD)
        tv.setTextColor(text_primary())
        lp_tv = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
        lp_tv.leftMargin = _dp(12)
        row.addView(tv, lp_tv)
        list_box.addView(row, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    scroll.addView(list_box, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
    list_h = _dp(min(260, max(96, (len(plugins) or 1) * 64 + 12)))
    root.addView(scroll, LinearLayout.LayoutParams(MATCH_PARENT, list_h))

    if m3 is not None:
        try:
            root.addView(m3.createGradientFade(act, int(_i32(cap_col)), 10.0, False))
        except Exception:
            pass

    footer = LinearLayout(act)
    footer.setOrientation(LinearLayout.VERTICAL)
    footer.setPadding(_dp(14), _dp(12), _dp(14), _dp(16))
    f_bg = GradientDrawable()
    f_bg.setColor(_i32(cap_col))
    f_bg.setCornerRadii([r28, r28, r28, r28, 0.0, 0.0, 0.0, 0.0])
    footer.setBackground(f_bg)

    imp_opts_box = LinearLayout(act)
    imp_opts_box.setOrientation(LinearLayout.VERTICAL)
    imp_opts_box.setVisibility(View.GONE)
    imp_opts_box.setPadding(_dp(4), _dp(0), _dp(4), _dp(10))

    def _mk_imp_opt(label: str, init_val: bool, setter):
        r = LinearLayout(act)
        r.setOrientation(LinearLayout.HORIZONTAL)
        r.setGravity(Gravity.CENTER_VERTICAL)
        r.setPadding(_dp(10), _dp(6), _dp(6), _dp(6))
        tv = TextView(act)
        tv.setText(label)
        tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.8)
        tv.setTypeface(Typeface.DEFAULT_BOLD)
        tv.setTextColor(text_primary())
        r.addView(tv, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))
        sw = make_switch_view(ctx.plugin, act, init_val, setter)
        r.addView(sw)
        r.setClickable(True)
        r.setOnClickListener(make_click(lambda _v: sw.performClick()))
        return r

    imp_opts_box.addView(_mk_imp_opt(
        (f"Настройки плагинов ({info['settings_count']})" if ru else f"Plugin settings ({info['settings_count']})"),
        inc_settings[0],
        lambda v: inc_settings.__setitem__(0, bool(v)),
    ))
    imp_opts_box.addView(_mk_imp_opt(
        ("Информация и данные плагинов" if ru else "Plugin info & data"),
        inc_data[0],
        lambda v: inc_data.__setitem__(0, bool(v)),
    ))
    footer.addView(imp_opts_box, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    def _do_import():
        sel_ids = {k for k, v in selected.items() if v}
        if plugins and not sel_ids:
            ctx.plugin.show_toast("Выбери хотя бы 1 плагин" if ru else "Pick at least 1 plugin")
            return
        if sheet_ref[0] is not None:
            sheet_ref[0].dismiss()

        def _bg():
            try:
                res = _import_selective(file_path, sel_ids, inc_settings[0], inc_data[0])
                ctx.plugin.show_toast(
                    f"Импортировано: {res}. Перезапусти клиент" if ru else f"Imported: {res}. Restart app"
                )
            except Exception as ex:
                ctx.plugin.show_toast(str(ex), is_error=True)

        run_on_queue(_bg, GLOBAL_QUEUE, 0)

    def _toggle_imp_opts(open_it: bool):
        if open_it:
            imp_opts_box.setAlpha(0.0)
            imp_opts_box.setVisibility(View.VISIBLE)
            imp_opts_box.animate().alpha(1.0).setDuration(200).start()
        else:
            imp_opts_box.setVisibility(View.GONE)

    imp_lbl = "Импортировать" if ru else "Import"
    imp_split = make_split_button(ctx.plugin, act, imp_lbl, _do_import, _toggle_imp_opts)
    footer.addView(imp_split, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
    root.addView(footer, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    sheet_ref[0] = present_clean_sheet(ctx.plugin, act, root, bg_col)
    if m3 is not None and sheet_ref[0] is not None:
        try:
            outer_root = root.getParent()
            if outer_root is not None:
                class _ImpDis(dynamic_proxy(JRunnable)):
                    def run(inner_self):
                        sheet_ref[0].dismiss()
                m3.attachHandleDragToDismiss(hdr, outer_root, _keep(_ImpDis()))
        except Exception:
            pass


def _open_import_picker(ctx):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
    if act is None or nt is None:
        return
    _, _, _, export_dir = _get_dirs()
    dst = os.path.join(export_dir, f"picked_{int(time.time())}.ypkg")

    class _Pick(dynamic_proxy(ValueCallback)):
        def onReceiveValue(self, path_str):
            p = str(path_str or "").strip()
            if not p:
                return

            def _bg():
                try:
                    info = _import_file(p)
                    run_on_ui_thread(lambda: ctx.plugin.show_toast(f"Импортировано: {info}"))
                except Exception as e:
                    run_on_ui_thread(lambda: ctx.plugin.show_toast(str(e), is_error=True))
            run_on_queue(_bg, GLOBAL_QUEUE, 0)

    cb = _Pick()
    _REFS.append(cb)
    nt.openSystemFilePicker(act, "*/*", dst, cb)


def _send_ypkg_direct(ctx, account, peer_id):
    ru = ctx.get_lang() == "ru"
    items = _discover_plugins()
    if not items:
        run_on_ui_thread(lambda: BulletinHelper.show_error(
            "Плагины не найдены" if ru else "No plugins found", get_last_fragment()
        ))
        return
    inc_settings = ctx.config.get_bool("export_include_settings", True)
    inc_data = ctx.config.get_bool("export_include_data", True)
    run_on_ui_thread(lambda: BulletinHelper.show_info(
        "Упаковка .ypkg…" if ru else "Packing .ypkg…", get_last_fragment()
    ))

    def _bg():
        try:
            out = _export_batch_ypkg(ctx, items, inc_settings, inc_data)
            bn = os.path.basename(out)
            send_document(int(peer_id), out, caption=f"{bn} ({len(items)})", account=int(account) if account is not None else None)
            run_on_ui_thread(lambda: BulletinHelper.show_success(
                (f"Отправлено: {bn}" if ru else f"Sent: {bn}"), get_last_fragment()
            ))
        except Exception as e:
            log(f"[ylwayTweaks:export] direct send err: {e}")
            run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))

    run_on_queue(_bg, GLOBAL_QUEUE, 0)


def _is_ypkg_name(name: str) -> bool:
    low = str(name or "").strip().lower()
    return low.endswith(".ypkg") or low.endswith(".ylwaypkg")


def _install_file_open_hook(ctx):
    if _FILE_HOOKS:
        return
    try:
        from java.lang import Class as JClass
        cls = JClass.forName("com.exteragram.messenger.ExteraFileHandler")
        if cls is None:
            log("[ylwayTweaks:export] ExteraFileHandler class not found")
            return

        class _FileOpenHook(MethodHook):
            def before_hooked_method(self, param):
                try:
                    args = param.args
                    if args is None or len(args) < 2:
                        return
                    file_name = ""
                    path = ""
                    if len(args) == 2:
                        msg_obj = args[1]
                        if msg_obj is None:
                            return
                        file_name = str(msg_obj.getDocumentName() or "")
                        if not _is_ypkg_name(file_name):
                            return
                        p = ChatUtils.getInstance().getPathToMessage(msg_obj)
                        path = str(p or "")
                    elif len(args) >= 3:
                        fobj = args[1]
                        file_name = str(args[2] or "")
                        if not _is_ypkg_name(file_name):
                            return
                        if fobj is not None:
                            path = str(fobj.getAbsolutePath() or "")
                    if not path or not os.path.isfile(path):
                        return
                    log(f"[ylwayTweaks:export] intercepting open: {file_name} -> {path}")
                    run_on_ui_thread(lambda _p=path, _fn=file_name: _open_import_sheet(ctx, _p, _fn))
                    param.setResult(JBoolean.TRUE)
                except Exception as ex:
                    log(f"[ylwayTweaks:export] file hook err: {ex}")

        hook = _keep(_FileOpenHook())
        for m in cls.getDeclaredMethods():
            if str(m.getName()) == "open":
                m.setAccessible(True)
                res = ctx.plugin.hook_method(m, hook)
                if res is not None:
                    _FILE_HOOKS.append(res)
        log(f"[ylwayTweaks:export] ExteraFileHandler.open hooked ({len(_FILE_HOOKS)})")
    except Exception as ex:
        log(f"[ylwayTweaks:export] ExteraFileHandler hook warn: {ex}")


def _remove_file_open_hook(ctx):
    for h in list(_FILE_HOOKS):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _FILE_HOOKS.clear()


def on_send_message_hook(ctx, account, params):
    if not ctx.config.get_bool(ENABLED_KEY, True):
        return HookResult()
    try:
        raw_msg = getattr(params, "message", None)
        if raw_msg is None:
            return HookResult()
        msg = str(raw_msg).strip().lower()
        trigger = str(ctx.config.get("export_trigger_word", "export") or "export").strip().lower()
        if trigger and msg == trigger:
            peer_id = getattr(params, "peer", None)
            log(f"[ylwayTweaks:export] trigger '{trigger}' matched for peer={peer_id} acc={account}")
            run_on_ui_thread(lambda _pid=peer_id: _open_export_sheet(ctx, peer_id=_pid))
            return HookResult(strategy=HookStrategy.CANCEL)
    except Exception as ex:
        log(f"[ylwayTweaks:export] send_message_hook err: {ex}")
    return HookResult()


def get_status_badge(ctx) -> str:
    return "YPKG"


def enable(ctx):
    try:
        ctx.plugin.add_on_send_message_hook()
        log("[ylwayTweaks:export] add_on_send_message_hook registered")
    except Exception as ex:
        log(f"[ylwayTweaks:export] add_on_send_message_hook warn: {ex}")
    _install_file_open_hook(ctx)


def disable(ctx):
    _remove_file_open_hook(ctx)


def on_unload(ctx):
    _remove_file_open_hook(ctx)


def build_settings(ctx, sheet):
    ru = ctx.get_lang() == "ru"
    sheet.new_group("Экспорт .ypkg" if ru else "Export (.ypkg)")
    sheet.add_input(
        "export_trigger_word",
        "Кодовое слово в чате" if ru else "Chat trigger word",
        default="export",
    )
    sheet.add_action(
        "Выбрать и поделиться (.ypkg)" if ru else "Pick & share (.ypkg)",
        "Один плагин или пакетный бэкап всех сразу" if ru else "Single plugin or batch backup in one .ypkg",
        on_click=lambda: _open_export_sheet(ctx, peer_id=None),
        accent=True,
    )
    sheet.add_action(
        "Импортировать файл (проводник)" if ru else "Import file (picker)",
        "Открывает проводник для .ypkg / .ylwaypkg / .elyx / .plugin" if ru else "Opens system file picker for .ypkg / .elyx / .plugin",
        on_click=lambda: _open_import_picker(ctx),
    )

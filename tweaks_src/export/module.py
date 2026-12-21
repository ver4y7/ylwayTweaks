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

from android.graphics import Color, Typeface
from android.graphics.drawable import GradientDrawable
from android.util import TypedValue
from android.view import Gravity, View
from android.webkit import ValueCallback
from android.widget import FrameLayout, LinearLayout, ScrollView, TextView
from android_utils import log, run_on_ui_thread
from base_plugin import HookResult, HookStrategy
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue, send_document
from java import dynamic_proxy
from java.lang import Runnable as JRunnable
from org.telegram.messenger import ApplicationLoader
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
    apply_press_scale,
    canvas_bg_color,
    contrast_on,
    make_click,
    make_morph_checkbox,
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


def _get_dirs():
    ctx = ApplicationLoader.applicationContext
    files_dir = str(ctx.getFilesDir().getAbsolutePath())
    plugins_dir = os.path.join(files_dir, "plugins")
    prefs_path = os.path.join(os.path.dirname(files_dir), "shared_prefs", "plugin_settings.xml")
    ext_dir = ctx.getExternalCacheDir() or ctx.getExternalFilesDir(None)
    export_dir = os.path.join(str(ext_dir.getAbsolutePath()) if ext_dir else "/sdcard", "ylway_exports")
    os.makedirs(export_dir, exist_ok=True)
    return files_dir, plugins_dir, prefs_path, export_dir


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
    return sorted(found.values(), key=lambda x: x["id"].lower())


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


def _make_avatar(act, pid: str, color_idx: int):
    palette = (0xFF5C6BC0, 0xFF26A69A, 0xFFEF5350, 0xFFAB47BC, 0xFF29B6F6, 0xFFFFA726, 0xFF66BB6A)
    bg_col = _i32(palette[color_idx % len(palette)])
    av = TextView(act)
    initials = (pid[:2] if len(pid) >= 2 else pid).upper()
    av.setText(initials)
    av.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5)
    av.setTypeface(Typeface.DEFAULT_BOLD)
    av.setTextColor(_i32(0xFFFFFFFF))
    av.setGravity(Gravity.CENTER)
    gd = GradientDrawable()
    gd.setShape(GradientDrawable.OVAL)
    gd.setColor(bg_col)
    av.setBackground(gd)
    av.setLayoutParams(LinearLayout.LayoutParams(_dp(38), _dp(38)))
    return av


def _open_export_sheet(ctx, peer_id=None):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = ctx.get_lang() == "ru"
    items = _discover_plugins()
    if not items:
        BulletinHelper.show_info("Плагины не найдены" if ru else "No plugins found", frag)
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

    # Rounded-bottom header (28dp outer + gradient below!)
    hdr = LinearLayout(act)
    hdr.setOrientation(LinearLayout.VERTICAL)
    hdr.setPadding(_dp(20), _dp(16), _dp(20), _dp(12))
    h_bg = GradientDrawable()
    h_bg.setColor(_i32(cap_col))
    h_bg.setCornerRadii([r28, r28, r28, r28, r28, r28, r28, r28])
    hdr.setBackground(h_bg)

    h_title = TextView(act)
    h_title.setText("Экспорт плагинов (.ypkg)" if ru else "Export plugins (.ypkg)")
    h_title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 19)
    h_title.setTypeface(Typeface.DEFAULT_BOLD)
    h_title.setTextColor(text_primary())
    hdr.addView(h_title)

    h_sub = TextView(act)
    h_sub.setText(
        ("Отправка в текущий чат" if peer_id else "Выбери один или несколько плагинов")
        if ru else
        ("Send to this chat" if peer_id else "Select one or multiple plugins")
    )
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

    # Scrollable plugin list with avatars + M3 Expressive morphing checkboxes!
    scroll = ScrollView(act)
    scroll.setVerticalScrollBarEnabled(False)
    list_box = LinearLayout(act)
    list_box.setOrientation(LinearLayout.VERTICAL)
    list_box.setPadding(_dp(12), _dp(4), _dp(12), _dp(4))

    total = len(items)
    for i, it in enumerate(items):
        pid = it["id"]
        row = LinearLayout(act)
        row.setOrientation(LinearLayout.HORIZONTAL)
        row.setGravity(Gravity.CENTER_VERTICAL)
        row.setPadding(_dp(12), _dp(10), _dp(14), _dp(10))
        apply_card_shape(ctx.plugin, row, i, total, ripple=True)

        av = _make_avatar(act, pid, i)
        row.addView(av)

        col = LinearLayout(act)
        col.setOrientation(LinearLayout.VERTICAL)
        nm = TextView(act)
        nm.setText(pid)
        nm.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
        nm.setTypeface(Typeface.DEFAULT_BOLD)
        nm.setTextColor(text_primary())
        col.addView(nm)
        sub = TextView(act)
        sub.setText(f".{it['kind']}")
        sub.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11.8)
        sub.setTextColor(text_secondary())
        col.addView(sub)
        lp_c = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
        lp_c.leftMargin = _dp(12)
        lp_c.rightMargin = _dp(10)
        row.addView(col, lp_c)

        cb = make_morph_checkbox(ctx.plugin, act, False, lambda v, p=pid: selected.__setitem__(p, bool(v)))
        row.addView(cb)
        row.setClickable(True)
        row.setOnClickListener(make_click(lambda _v, c=cb: c.performClick()))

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

    opts_box.addView(_mk_opt("Включить настройки" if ru else "Include settings", inc_settings[0], lambda v: inc_settings.__setitem__(0, bool(v))))
    opts_box.addView(_mk_opt("Включить данные и папки" if ru else "Include data & folders", inc_data[0], lambda v: inc_data.__setitem__(0, bool(v))))
    footer.addView(opts_box, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    def _do_export():
        chosen = [it for it in items if selected.get(it["id"])]
        if not chosen:
            BulletinHelper.show_info("Выбери хотя бы 1 плагин" if ru else "Pick at least 1 plugin", get_last_fragment())
            return
        if sheet_ref[0] is not None:
            sheet_ref[0].dismiss()
        BulletinHelper.show_info("Упаковка .ypkg…" if ru else "Packing .ypkg…", get_last_fragment())

        def _bg():
            try:
                out = _export_batch_ypkg(ctx, chosen, inc_settings[0], inc_data[0])
                nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
                if peer_id is not None:
                    try:
                        send_document(peer_id, out, caption=f"{os.path.basename(out)} ({len(chosen)})")
                        run_on_ui_thread(lambda: BulletinHelper.show_success(f"Отправлено: {os.path.basename(out)}" if ru else f"Sent: {os.path.basename(out)}", get_last_fragment()))
                        return
                    except Exception as se:
                        log(f"[ylwayTweaks:export] send_document fallback to share: {se}")
                run_on_ui_thread(lambda: (
                    BulletinHelper.show_success(f"OK: {os.path.basename(out)}", get_last_fragment()),
                    nt.shareFile(act, out, "*/*", os.path.basename(out)) if nt else None,
                ))
            except Exception as e:
                run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))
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
                    run_on_ui_thread(lambda: BulletinHelper.show_success(f"Импортировано: {info}", get_last_fragment()))
                except Exception as e:
                    run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))
            run_on_queue(_bg, GLOBAL_QUEUE, 0)

    cb = _Pick()
    _REFS.append(cb)
    nt.openSystemFilePicker(act, "*/*", dst, cb)


def on_send_message_hook(ctx, account, params):
    if not ctx.config.get_bool(ENABLED_KEY, True):
        return None
    try:
        msg = str(getattr(params, "message", "") or "").strip().lower()
        trigger = str(ctx.config.get("export_trigger_word", "export") or "export").strip().lower()
        if trigger and msg == trigger:
            peer_id = getattr(params, "peer", None)
            run_on_ui_thread(lambda: _open_export_sheet(ctx, peer_id=peer_id))
            return HookResult(strategy=HookStrategy.CANCEL)
    except Exception:
        pass
    return None


def get_status_badge(ctx) -> str:
    return "YPKG"


def enable(ctx):
    try:
        ctx.plugin.add_on_send_message_hook()
    except Exception:
        pass


def disable(ctx):
    pass


def on_unload(ctx):
    pass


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

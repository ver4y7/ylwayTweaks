# -*- coding: utf-8 -*-
"""
Plugin Export v0.1 (uses native YiwayNativeTweaks Share Sheet & System File Picker!).
Exports .plugin, .elyx, .eaf, or full .ylwaypkg ZIP bundles (settings + data + folders + SHA-256).
"""
import hashlib
import json
import os
import shutil
import time
import xml.etree.ElementTree as ET
import zipfile

from android.webkit import ValueCallback
from android_utils import log, run_on_ui_thread
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue
from java import dynamic_proxy, jarray, jclass
from org.telegram.messenger import ApplicationLoader
from ui.bulletin import BulletinHelper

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
    ext_dir = ctx.getExternalFilesDir(None)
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
                fp = os.path.join(r, fn)
                rel = os.path.relpath(fp, path).replace("\\", "/")
                arc = f"{arc_base}/{rel}"
                data = open(fp, "rb").read()
                zf.writestr(arc, data)
                checksums[arc] = hashlib.sha256(data).hexdigest()


def _export_plugin(ctx, item: dict, bundle_mode: bool) -> str:
    files_dir, plugins_dir, prefs_path, export_dir = _get_dirs()
    pid = item["id"]
    ts = time.strftime("%Y%m%d_%H%M%S")
    if not bundle_mode:
        primary = item["paths"][0]
        if item["kind"] == "elyx":
            arch = next((p for p in item["paths"] if p.endswith(".elyx")), None)
            out_path = os.path.join(export_dir, f"{pid}_{ts}.elyx")
            if arch:
                shutil.copyfile(arch, out_path)
            else:
                with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    _add_path(zf, primary, pid, {})
        else:
            ext = ".eaf" if item["kind"] == "eaf" else ".plugin"
            out_path = os.path.join(export_dir, f"{pid}_{ts}{ext}")
            shutil.copyfile(primary, out_path)
        return out_path

    out_path = os.path.join(export_dir, f"{pid}_{ts}.ylwaypkg")
    checksums = {}
    inc_s = ctx.config.get_bool("export_include_settings", True)
    inc_d = ctx.config.get_bool("export_include_data", True)
    inc_f = ctx.config.get_bool("export_include_folders", True)
    manifest = {
        "schema": 1, "plugin_id": pid, "kind": item["kind"], "exported_at": int(time.time()),
        "settings": _extract_settings(prefs_path, pid) if inc_s else {}, "sha256": checksums,
    }
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in item["paths"]:
            rel = os.path.relpath(p, plugins_dir).replace("\\", "/")
            _add_path(zf, p, f"plugins/{rel}", checksums)
        if inc_d or inc_f:
            pid_l = pid.lower()
            for base in (files_dir, os.path.join(plugins_dir, "cache")):
                if not os.path.isdir(base):
                    continue
                for nm in os.listdir(base):
                    nl = nm.lower()
                    if nl == pid_l or nl.startswith(pid_l + "_") or nl.startswith(pid_l + "."):
                        ep = os.path.join(base, nm)
                        if os.path.isdir(ep) and not inc_f:
                            continue
                        if os.path.isfile(ep) and not inc_d:
                            continue
                        rel = os.path.relpath(ep, os.path.dirname(files_dir)).replace("\\", "/")
                        _add_path(zf, ep, f"data/{rel}", checksums)
        zf.writestr("ylway_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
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
        mf = "ylway_manifest.json" if "ylway_manifest.json" in names else ("yiway_manifest.json" if "yiway_manifest.json" in names else None)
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
        return f"{manifest.get('plugin_id', 'plugin')} ({restored} files)"


def _open_export_picker(ctx, bundle_mode: bool):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
    if act is None or nt is None:
        return
    ru = ctx.get_lang() == "ru"
    items = _discover_plugins()
    if not items:
        BulletinHelper.show_info("Плагины не найдены" if ru else "No plugins found", frag)
        return
    labels = [f"{it['id']} [{it['kind']}]" for it in items]

    class _Pick(dynamic_proxy(ValueCallback)):
        def onReceiveValue(self, idx):
            chosen = items[int(idx)]

            def _bg():
                try:
                    out = _export_plugin(ctx, chosen, bundle_mode)
                    run_on_ui_thread(lambda: (
                        BulletinHelper.show_success(f"OK: {os.path.basename(out)}", get_last_fragment()),
                        nt.shareFile(act, out, "*/*", os.path.basename(out)),
                    ))
                except Exception as e:
                    run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))
            run_on_queue(_bg, GLOBAL_QUEUE, 0)

    cb = _Pick()
    _REFS.append(cb)
    nt.showPickerDialog(act, "Экспорт и отправка" if ru else "Export & share", jarray(jclass("java.lang.String"))(labels), ctx.tr("cancel"), cb)


def _open_import_picker(ctx):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
    if act is None or nt is None:
        return
    _, _, _, export_dir = _get_dirs()
    dst = os.path.join(export_dir, f"picked_{int(time.time())}.ylwaypkg")

    class _Pick(dynamic_proxy(ValueCallback)):
        def onReceiveValue(self, path_str):
            p = str(path_str or "").strip()
            if not p:
                return

            def _bg():
                try:
                    info = _import_file(p)
                    run_on_ui_thread(lambda: BulletinHelper.show_success(f"Imported: {info}", get_last_fragment()))
                except Exception as e:
                    run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))
            run_on_queue(_bg, GLOBAL_QUEUE, 0)

    cb = _Pick()
    _REFS.append(cb)
    nt.openSystemFilePicker(act, "*/*", dst, cb)


def get_status_badge(ctx) -> str:
    return "ZIP"


def enable(ctx):
    pass


def disable(ctx):
    pass


def on_unload(ctx):
    pass


def build_settings(ctx, sheet):
    ru = ctx.get_lang() == "ru"
    sheet.new_group("Режим экспорта" if ru else "Export Mode")
    sheet.add_selector("export_default_format", "Формат" if ru else "Format", ["Файл", ".ylwaypkg"] if ru else ["Single file", ".ylwaypkg"], default=1)
    sheet.add_switch("export_include_settings", "Настройки плагина" if ru else "Include settings", default=True)
    sheet.add_switch("export_include_data", "Файлы данных" if ru else "Include data files", default=True)
    sheet.add_switch("export_include_folders", "Внутренние папки" if ru else "Include internal folders", default=True)
    sheet.new_group("Действия" if ru else "Actions")
    sheet.add_action("Экспорт и поделиться (.plugin/.elyx/.eaf)" if ru else "Export & share single file", on_click=lambda: _open_export_picker(ctx, False), accent=True)
    sheet.add_action("Полный бэкап и поделиться (.ylwaypkg)" if ru else "Export & share full bundle (.ylwaypkg)", on_click=lambda: _open_export_picker(ctx, True), accent=True)
    sheet.add_action("Импортировать файл (проводник)" if ru else "Import file (file picker)", on_click=lambda: _open_import_picker(ctx))

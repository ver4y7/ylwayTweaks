# -*- coding: utf-8 -*-
"""
Plugin Export (upgraded Cactus Export replacement — zero remote GitHub DEX!).
Supports:
- Exporting .plugin, .elyx, and .eaf plugins
- Full bundle (.ylwaypkg ZIP) with:
  * plugin source / directory / archive
  * exact shared_prefs/plugin_settings.xml keys belonging to that plugin
  * plugin data directories (ElyxPlugins/<id>, cache/<id>*, plugin_data/<id>*, etc.)
  * SHA-256 integrity manifest
- Safe local import of .ylwaypkg, .yiwaypkg (legacy), .plugin, .elyx, .eaf
"""
import hashlib
import json
import os
import shutil
import time
import xml.etree.ElementTree as ET
import zipfile

from android.app import AlertDialog as AndroidAlertDialog
from android.content import DialogInterface
from android_utils import log, run_on_ui_thread
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue, send_document
from com.exteragram.messenger.plugins import PluginsController
from java import dynamic_proxy, jarray
from org.telegram.messenger import ApplicationLoader
from ui.bulletin import BulletinHelper

from ..i18n import get_lang, tr

MOD_ID = "export"
ENABLED_KEY = "mod_export_enabled"
SECTION = "tools"
TITLE_KEY = "t_export_title"
DESC_KEY = "t_export_desc"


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
    found = {}  # id -> {"id": id, "kind": "py"|"elyx"|"eaf", "paths": [...]}
    if not os.path.isdir(plugins_dir):
        return []

    for name in os.listdir(plugins_dir):
        full = os.path.join(plugins_dir, name)
        if not os.path.isfile(full) or name.startswith(".temp_") or name.startswith("."):
            continue
        lower = name.lower()
        if lower.endswith(".py"):
            pid = name[:-3]
            found.setdefault(pid, {"id": pid, "kind": "py", "paths": []})["paths"].append(full)
        elif lower.endswith(".plugin"):
            pid = name[:-7]
            found.setdefault(pid, {"id": pid, "kind": "plugin", "paths": []})["paths"].append(full)
        elif lower.endswith(".eaf"):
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


def _extract_plugin_settings(prefs_path: str, pid: str) -> dict:
    out = {}
    if not os.path.isfile(prefs_path):
        return out
    try:
        tree = ET.parse(prefs_path)
        root = tree.getroot()
        en_key = f"plugin_enabled_{pid}"
        prefix = f"plugin_setting_{pid}_"
        for elem in root:
            k = elem.attrib.get("name", "")
            if k == en_key or k.startswith(prefix):
                out[k] = {"tag": elem.tag, "value": elem.attrib.get("value"), "text": elem.text}
    except Exception as e:
        log(f"[ylwayTweaks:export] prefs read warn: {e}")
    return out


def _find_related_data_paths(files_dir: str, plugins_dir: str, pid: str):
    """Finds internal folders/files used by this plugin (safe exact/prefix match)."""
    extra = []
    pid_l = pid.lower()
    # Direct folders in files/ matching plugin id (e.g. uisettings_plugin, re_extera_cache)
    for base in (files_dir, os.path.join(plugins_dir, "cache")):
        if not os.path.isdir(base):
            continue
        for name in os.listdir(base):
            nl = name.lower()
            if nl == pid_l or nl.startswith(pid_l + "_") or nl.startswith(pid_l + "."):
                full = os.path.join(base, name)
                if full not in extra:
                    extra.append(full)
    # Matching shared_prefs xml files (e.g. quanta_config.xml -> <pid>_*.xml)
    prefs_dir = os.path.join(os.path.dirname(files_dir), "shared_prefs")
    if os.path.isdir(prefs_dir):
        for name in os.listdir(prefs_dir):
            nl = name.lower()
            if nl.endswith(".xml") and (nl == f"{pid_l}.xml" or nl.startswith(f"{pid_l}_")):
                extra.append(os.path.join(prefs_dir, name))
    return extra


def _add_path_to_zip(zf: zipfile.ZipFile, src_path: str, arc_prefix: str, checksums: dict):
    if os.path.isfile(src_path):
        data = open(src_path, "rb").read()
        zf.writestr(arc_prefix, data)
        checksums[arc_prefix] = hashlib.sha256(data).hexdigest()
    elif os.path.isdir(src_path):
        for root, _, files in os.walk(src_path):
            if "__pycache__" in root:
                continue
            for fn in files:
                fp = os.path.join(root, fn)
                rel = os.path.relpath(fp, src_path).replace("\\", "/")
                arc = f"{arc_prefix}/{rel}"
                try:
                    data = open(fp, "rb").read()
                    zf.writestr(arc, data)
                    checksums[arc] = hashlib.sha256(data).hexdigest()
                except Exception:
                    pass


def export_plugin(ctx, item: dict, bundle_mode: bool = True, send_to_saved: bool = False):
    files_dir, plugins_dir, prefs_path, export_dir = _get_dirs()
    pid = item["id"]
    ts = time.strftime("%Y%m%d_%H%M%S")
    inc_settings = ctx.config.get_bool("export_include_settings", True)
    inc_data = ctx.config.get_bool("export_include_data", True)
    inc_folders = ctx.config.get_bool("export_include_folders", True)

    if not bundle_mode:
        # Export native single file (.plugin / .elyx / .eaf)
        primary = item["paths"][0]
        if item["kind"] == "elyx":
            arch_cand = next((p for p in item["paths"] if p.endswith(".elyx")), None)
            if arch_cand:
                out_path = os.path.join(export_dir, f"{pid}_{ts}.elyx")
                shutil.copyfile(arch_cand, out_path)
            else:
                out_path = os.path.join(export_dir, f"{pid}_{ts}.elyx")
                with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    _add_path_to_zip(zf, primary, pid, {})
        else:
            ext = ".eaf" if item["kind"] == "eaf" else ".plugin"
            out_path = os.path.join(export_dir, f"{pid}_{ts}{ext}")
            shutil.copyfile(primary, out_path)
    else:
        out_path = os.path.join(export_dir, f"{pid}_{ts}.ylwaypkg")
        checksums = {}
        manifest = {
            "schema": 1,
            "plugin_id": pid,
            "kind": item["kind"],
            "exported_at": int(time.time()),
            "include_settings": inc_settings,
            "include_data": inc_data,
            "include_folders": inc_folders,
            "settings": _extract_plugin_settings(prefs_path, pid) if inc_settings else {},
            "extras": [],
            "sha256": checksums,
        }
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in item["paths"]:
                rel = os.path.relpath(p, plugins_dir).replace("\\", "/")
                _add_path_to_zip(zf, p, f"plugins/{rel}", checksums)
            if inc_data or inc_folders:
                for ep in _find_related_data_paths(files_dir, plugins_dir, pid):
                    is_dir = os.path.isdir(ep)
                    if is_dir and not inc_folders:
                        continue
                    if (not is_dir) and not inc_data:
                        continue
                    rel = os.path.relpath(ep, os.path.dirname(files_dir)).replace("\\", "/")
                    _add_path_to_zip(zf, ep, f"data/{rel}", checksums)
                    manifest["extras"].append(rel)
            zf.writestr("ylway_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

    if send_to_saved:
        try:
            me = ApplicationLoader.applicationContext
            from org.telegram.messenger import UserConfig
            my_id = int(UserConfig.getInstance(UserConfig.selectedAccount).getClientUserId())
            send_document(my_id, out_path, caption=f"ylwayTweaks export: {pid}")
        except Exception as e:
            log(f"[ylwayTweaks:export] send_document warn: {e}")
    return out_path


def import_bundle(ctx, pkg_path: str) -> str:
    files_dir, plugins_dir, _, _ = _get_dirs()
    app_data_root = os.path.dirname(files_dir)
    if not os.path.isfile(pkg_path):
        raise FileNotFoundError(pkg_path)

    with zipfile.ZipFile(pkg_path, "r") as zf:
        names = zf.namelist()
        manifest_name = "ylway_manifest.json" if "ylway_manifest.json" in names else ("yiway_manifest.json" if "yiway_manifest.json" in names else None)
        if manifest_name is None:
            # Plain .elyx fallback copy
            dst = os.path.join(plugins_dir, "ElyxPlugins", "archives", os.path.basename(pkg_path))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(pkg_path, dst)
            return f"archive -> {dst}"
        manifest = json.loads(zf.read(manifest_name).decode("utf-8"))
        pid = manifest.get("plugin_id", "unknown")
        checksums = manifest.get("sha256", {})
        restored = 0
        for name in names:
            if name == manifest_name or name.endswith("/"):
                continue
            # Path traversal guard
            if ".." in name.split("/"):
                continue
            data = zf.read(name)
            exp = checksums.get(name)
            if exp and hashlib.sha256(data).hexdigest().lower() != exp.lower():
                raise ValueError(f"checksum mismatch: {name}")
            if name.startswith("plugins/"):
                rel = name[len("plugins/"):]
                dst = os.path.join(plugins_dir, rel)
            elif name.startswith("data/"):
                rel = name[len("data/"):]
                dst = os.path.join(app_data_root, rel)
            else:
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as out:
                out.write(data)
            restored += 1
        return f"{pid} ({restored} files)"


def _open_export_picker(ctx, bundle_mode: bool):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = get_lang() == "ru"
    items = _discover_plugins()
    if not items:
        BulletinHelper.show_info("Плагины не найдены" if ru else "No plugins found", frag)
        return
    labels = [f"{it['id']} [{it['kind']}]" for it in items]

    class _Pick(dynamic_proxy(DialogInterface.OnClickListener)):
        def onClick(self, d, which):
            chosen = items[int(which)]
            def _bg():
                try:
                    out = export_plugin(ctx, chosen, bundle_mode=bundle_mode, send_to_saved=False)
                    msg = tr("export_done", path=os.path.basename(out))
                    run_on_ui_thread(lambda: BulletinHelper.show_success(msg, get_last_fragment()))
                except Exception as e:
                    run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))
            run_on_queue(_bg, GLOBAL_QUEUE, 0)

    b = AndroidAlertDialog.Builder(act)
    b.setTitle("Выбери плагин для экспорта" if ru else "Select plugin to export")
    b.setItems(jarray("java.lang.CharSequence")(labels), _Pick())
    b.setNegativeButton(tr("cancel"), None)
    b.show()


def _open_import_picker(ctx):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = get_lang() == "ru"
    _, _, _, export_dir = _get_dirs()
    files = sorted(f for f in os.listdir(export_dir) if f.endswith((".ylwaypkg", ".yiwaypkg", ".elyx", ".plugin", ".eaf")))
    if not files:
        BulletinHelper.show_info(
            (f"В папке ylway_exports пусто" if ru else "No archives in ylway_exports"),
            frag,
        )
        return

    class _Pick(dynamic_proxy(DialogInterface.OnClickListener)):
        def onClick(self, d, which):
            fp = os.path.join(export_dir, files[int(which)])
            def _bg():
                try:
                    info = import_bundle(ctx, fp)
                    run_on_ui_thread(lambda: BulletinHelper.show_success(f"OK: {info}", get_last_fragment()))
                except Exception as e:
                    run_on_ui_thread(lambda: BulletinHelper.show_error(str(e), get_last_fragment()))
            run_on_queue(_bg, GLOBAL_QUEUE, 0)

    b = AndroidAlertDialog.Builder(act)
    b.setTitle("Импорт архива" if ru else "Import archive")
    b.setItems(jarray("java.lang.CharSequence")(files), _Pick())
    b.setNegativeButton(tr("cancel"), None)
    b.show()


def get_status_badge(ctx) -> str:
    return "ZIP"


def enable(ctx):
    pass


def disable(ctx):
    pass


def on_unload(ctx):
    pass


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    _, _, _, export_dir = _get_dirs()
    sheet.new_group("Режим экспорта" if ru else "Export Mode")
    sheet.add_selector(
        "export_default_format",
        "Формат по умолчанию" if ru else "Default format",
        ["Файл (.plugin/.elyx/.eaf)", "Полный бэкап (.ylwaypkg)"] if ru else ["Single file", "Full bundle (.ylwaypkg)"],
        default=1,
    )
    sheet.add_switch(
        "export_include_settings",
        "Включать настройки плагина" if ru else "Include plugin settings",
        "Ключи из plugin_settings.xml" if ru else "Keys from plugin_settings.xml",
        default=True,
    )
    sheet.add_switch(
        "export_include_data",
        "Включать файлы данных и кэш" if ru else "Include data files & prefs",
        "Отдельные shared_prefs и базы данных" if ru else "Matching shared_prefs & DB files",
        default=True,
    )
    sheet.add_switch(
        "export_include_folders",
        "Включать внутренние папки" if ru else "Include internal folders",
        "Папки плагина внутри files/ и cache/" if ru else "Folders inside files/ & cache/",
        default=True,
    )
    sheet.new_group("Действия" if ru else "Actions")
    sheet.add_action(
        "Экспорт файла (.plugin/.elyx/.eaf)" if ru else "Export single file",
        f"Папка: {os.path.basename(export_dir)}",
        on_click=lambda: _open_export_picker(ctx, bundle_mode=False),
        accent=True,
    )
    sheet.add_action(
        "Экспорт с настройками и папками" if ru else "Export with settings & folders",
        "Создаёт .ylwaypkg с SHA-256 проверкой" if ru else "Creates .ylwaypkg with SHA-256 manifest",
        on_click=lambda: _open_export_picker(ctx, bundle_mode=True),
        accent=True,
    )
    sheet.add_action(
        "Импортировать архив" if ru else "Import archive",
        "Из ylway_exports" if ru else "From ylway_exports folder",
        on_click=lambda: _open_import_picker(ctx),
    )

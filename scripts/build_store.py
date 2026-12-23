#!/usr/bin/env python3
"""
Builds downloadable tweak packages for the ylwayTweaks GitHub Store:
- Packages all 14 unified tweaks into store/tweaks/<id>.zip
- Bundles pillstack.dex into pill.zip, msl.dex into zwy.zip, and assets/gpp/ into photo.zip
- Computes SHA-256 checksums & writes catalog.json (version 0.1)
"""
import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_TWEAKS = ROOT / "tweaks_src"
OLD_MODS = ROOT / "python" / "modules"
OUT_STORE = ROOT / "store" / "tweaks"
CATALOG = ROOT / "catalog.json"

STORE_VERSION = "0.4"
OWNER = "ver4y7"
REPO = "ylwayTweaks"
BRANCH = "main"

TWEAK_VERSIONS = {
    "background": "0.3",
    "badge": "0.5",
    "export": "0.4",
    "photo": "0.2",
    "pill": "0.5",
    "marquee": "0.2",
    "messages": "0.3",
    "names": "0.2",
    "stickers": "0.2",
    "zwy": "0.3",
    "bot_login": "0.1",
    "shortcuts": "0.4",
    "player": "0.5",
    "translate": "0.4",
}

# (id, section, title_en, title_ru, desc_en, desc_ru, old_file_if_wrapped, key_prefix_map, extra_assets)
SPECS = [
    ("background", "bg", "Background", "Фон",
     "Unified Async keep-alive, Foreground Service & plugin hibernation",
     "Объединяет Async, Foreground Service и гибернацию плагинов",
     None, None, []),
    ("download", "bg", "Download", "Загрузка",
     "Keeps active downloads running when leaving chats or minimizing",
     "Не отменяет активные загрузки при выходе из чата и сворачивании",
     None, None, []),
    ("badge", "ui", "Badge", "Значок",
     "Cherrygram badges, Epic tiers, Custom $50 badges & 3D showcase",
     "Значки Cherrygram, Epic-уровни, Custom $50 бейджи и 3D-окно",
     None, None, []),
    ("photo", "ui", "Photo", "Фото",
     "HiRez HD 4080px + Google Photo Picker in attachment menu",
     "HiRez HD 4080px + Google Photo Picker в меню вложений",
     "mod_photo.py", {}, ["gpp"]),
    ("pill", "ui", "Pill", "Таблетка",
     "Moves Pill Stack from search bar into the main header",
     "Перенос Pill Stack из поиска в шапку главного экрана",
     "mod_pill.py", {}, ["pillstack.dex"]),
    ("marquee", "ui", "Marquee", "Бегущая строка",
     "Smooth scrolling text for long titles and profile names",
     "Плавная прокрутка длинных заголовков и имён",
     "mod_marquee.py", {}, []),
    ("tdesktop", "ui", "TDesktop", "TDesktop",
     "TDesktop-style last seen (with native ETG 13.4.6 toggle)",
     "Время захода в стиле TDesktop (плюс встроенный тумблер ETG)",
     "mod_tdesktop.py", {}, []),
    ("zwy", "ui", "Zwy Tweaks", "Zwy Твики",
     "CompactPlugins + Material 3 settings list (zero ZwyLib)",
     "CompactPlugins + Material 3 список настроек без ZwyLib",
     "mod_zwy.py", {}, ["msl.dex"]),
    ("export", "tools", "Plugin Export", "Экспорт плагинов",
     "Export/share .plugin, .elyx, .eaf & .ylwaypkg; import via file picker",
     "Экспорт и отправка .plugin, .elyx, .eaf и .ylwaypkg; импорт через проводник",
     None, None, []),
    ("shortcuts", "tools", "Shortcuts", "Ярлыки",
     "In-app plugin shortcuts for menus & tg://shortcuts links",
     "Ярлыки на плагины в меню exteraGram и ссылки tg://shortcuts",
     None, None, []),
    ("stickers", "tools", "Anonymous Stickers", "Анонимные стикеры",
     "Sends stickers without linking to the source sticker pack",
     "Отправка стикеров без привязки к исходному стикерпаку",
     "mod_anon_stickers.py", {"mod_anon_stickers_enabled": "mod_stickers_enabled", 'MOD_ID = "anon_stickers"': 'MOD_ID = "stickers"'}, []),
    ("names", "tools", "Local Names", "Локальные имена",
     "Custom local display names for contacts, groups & channels",
     "Локальные имена контактов, групп и каналов",
     "mod_local_name.py", {"mod_local_name_enabled": "mod_names_enabled", 'MOD_ID = "local_name"': 'MOD_ID = "names"'}, []),
    ("messages", "tools", "Message Editor", "Редактор сообщений",
     "Local message editing, timestamps & local deletion",
     "Локальное изменение текста, времени и удаление сообщений",
     "mod_msg_editor.py", {"mod_msg_editor_enabled": "mod_messages_enabled", 'MOD_ID = "msg_editor"': 'MOD_ID = "messages"'}, []),
    ("security", "tools", "Security", "Безопасность",
     "Phishing & tracker protection (lazy mmap index / Lite mode)",
     "Защита от фишинга и трекеров (ленивый mmap-индекс / Lite)",
     "mod_link_guard.py", {"mod_link_guard_enabled": "mod_security_enabled", 'MOD_ID = "link_guard"': 'MOD_ID = "security"'}, []),
    ("bot_login", "tools", "Bot Login", "Bot Login",
     "Log in to bot accounts using their API token (native DEX)",
     "Вход в аккаунт бота по API-токену (нативный DEX)",
     None, None, ["botlogin.dex"]),
    ("player", "ui", "Vanilla Player", "Vanilla Player",
     "Forces default Telegram music player everywhere in exteraGram 13.4.6",
     "Включает стандартный плеер Telegram везде в exteraGram 13.4.6",
     None, None, []),
    ("translate", "tools", "PSTranslate", "PSTranslate",
     "Auto-translate plugin settings (Bing + Google with cache)",
     "Автоперевод настроек плагинов (Bing + Google с кэшем)",
     None, None, ["pst_core.py"]),
]


def _adapt_legacy_module(src_path: Path, replacements: dict) -> str:
    txt = src_path.read_text(encoding="utf-8")
    # Convert relative loader imports to absolute ylway_pkg imports for dynamically loaded modules
    txt = txt.replace("from ..i18n import", "from ylway_pkg.i18n import")
    txt = txt.replace("from ..ui_m3 import", "from ylway_pkg.ui_m3 import")
    txt = txt.replace("from ..config import", "from ylway_pkg.config import")
    # Replace get_lang() call sites cleanly with ctx.get_lang() fallback not needed since ylway_pkg.i18n works
    # Also ensure bundled gpp path checks mod_dir first!
    if src_path.name == "mod_photo.py":
        txt = txt.replace(
            'def _gpp_dir():\n    try:',
            'def _gpp_dir(ctx=None):\n    try:\n        if ctx is not None and getattr(ctx, "mod_dir", ""):\n            cand = os.path.join(ctx.mod_dir, "gpp")\n            if os.path.isfile(os.path.join(cand, "main.py")):\n                return cand',
        )
        txt = txt.replace("_gpp_dir()", "_gpp_dir(ctx)")
    for k, v in (replacements or {}).items():
        txt = txt.replace(k, v)
    return txt


def _zip_write_bytes(zf: zipfile.ZipFile, arcname: str, data: bytes):
    zi = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o644 << 16
    zf.writestr(zi, data)


def main():
    if OUT_STORE.exists():
        shutil.rmtree(OUT_STORE)
    OUT_STORE.mkdir(parents=True)

    tweaks_meta = []
    for tid, section, t_en, t_ru, d_en, d_ru, old_file, repl, extras in SPECS:
        zip_path = OUT_STORE / f"{tid}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if old_file is None:
                mod_py = SRC_TWEAKS / tid / "module.py"
                if not mod_py.is_file():
                    raise FileNotFoundError(mod_py)
                _zip_write_bytes(zf, "module.py", mod_py.read_bytes())
            else:
                legacy_py = OLD_MODS / old_file
                if not legacy_py.is_file():
                    raise FileNotFoundError(legacy_py)
                adapted = _adapt_legacy_module(legacy_py, repl or {})
                _zip_write_bytes(zf, "module.py", adapted.encode("utf-8"))

            for ex in extras:
                if ex.endswith(".dex"):
                    dex_file = ROOT / "assets" / "dex" / ex
                    if dex_file.is_file():
                        _zip_write_bytes(zf, ex, dex_file.read_bytes())
                elif ex.endswith(".py"):
                    py_file = SRC_TWEAKS / tid / ex
                    if py_file.is_file():
                        _zip_write_bytes(zf, ex, py_file.read_bytes())
                elif ex == "gpp":
                    gpp_root = ROOT / "assets" / "gpp"
                    if gpp_root.is_dir():
                        for f in sorted(gpp_root.rglob("*")):
                            if f.is_file() and "__pycache__" not in f.parts:
                                rel = f.relative_to(gpp_root).as_posix()
                                _zip_write_bytes(zf, f"gpp/{rel}", f.read_bytes())

        raw = zip_path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        tweaks_meta.append({
            "id": tid,
            "version": TWEAK_VERSIONS.get(tid, "0.1"),
            "section": section,
            "title": t_en,
            "title_ru": t_ru,
            "desc": d_en,
            "desc_ru": d_ru,
            "package": f"store/tweaks/{tid}.zip",
            "size_bytes": len(raw),
            "sha256": sha,
        })
        print(f"  PACKED {tid}.zip ({len(raw)/1024:.1f} KB, sha256={sha[:12]}…)")

    catalog = {
        "schema": 3,
        "plugin_id": "ylwayTweaks",
        "author": "@ylway",
        "version": STORE_VERSION,
        "target_etg": "13.4.6",
        "repo": {"provider": "github", "owner": OWNER, "name": REPO, "branch": BRANCH},
        "loader": {
            "version": STORE_VERSION,
            "asset": "ylwayTweaks.elyx",
            "url": f"https://github.com/{OWNER}/{REPO}/releases/latest",
        },
        "tweaks": tweaks_meta,
    }
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"STORE READY: {len(tweaks_meta)} tweaks -> {CATALOG}")


if __name__ == "__main__":
    main()

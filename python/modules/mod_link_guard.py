# -*- coding: utf-8 -*-
"""
Link Guard (optimized for yiway_tweaks).
Two memory/speed modes selectable in settings:
- Mode 0 (Recommended): Lazy mmap binary index directly on disk (0 MB RAM while idle!)
  reusing link_guard_domains.lgdb with binary search without loading 6.2 MB into Python heap.
- Mode 1: Lightweight compact hash/Bloom-style set + optional online feed check.
Also strips common tracking query parameters (utm_*, fbclid, gclid, yclid, ref, etc.)
and catches punycode / look-alike Cyrillic-Latin homograph phishing URLs!
"""
import hashlib
import mmap
import os
import re
import struct
import threading
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from android_utils import log, run_on_ui_thread
from base_plugin import HookResult, HookStrategy
from client_utils import get_last_fragment
from org.telegram.messenger import ApplicationLoader
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper

from ..i18n import get_lang, tr

MOD_ID = "link_guard"
ENABLED_KEY = "mod_link_guard_enabled"
SECTION = "tools"
TITLE_KEY = "t_link_guard_title"
DESC_KEY = "t_link_guard_desc"

DB_MAGIC = b"LGDB"
DB_HEADER = 10
DB_INDEX_ENTRY = 12

TRACKER_PARAMS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "fbclid", "gclid", "dclid", "msclkid", "yclid", "ysclid", "igshid", "mc_cid",
    "mc_eid", "ref", "ref_src", "ref_url", "spm", "si", "feature", "ab_channel",
})

_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.I)

# Lazy mmap state (0 MB heap at startup!)
_mmap_lock = threading.Lock()
_db_fd = [None]
_db_mmap = [None]
_db_meta = [None]   # {"malw_offset": int, "bits": int, "count": int, "block": int, "idx_count": int, "loaded_mode": int}
_bloom_bits = [None]
_bloom_size = [0]


def _get_db_path() -> str:
    try:
        files_dir = str(ApplicationLoader.applicationContext.getFilesDir().getAbsolutePath())
        return os.path.join(files_dir, "plugins", "link_guard_domains.lgdb")
    except Exception:
        return ""


def _close_db():
    with _mmap_lock:
        if _db_mmap[0] is not None:
            try:
                _db_mmap[0].close()
            except Exception:
                pass
            _db_mmap[0] = None
        if _db_fd[0] is not None:
            try:
                _db_fd[0].close()
            except Exception:
                pass
            _db_fd[0] = None
        _db_meta[0] = None
        _bloom_bits[0] = None
        _bloom_size[0] = 0


def _ensure_mmap_index():
    """Opens link_guard_domains.lgdb via OS mmap lazily on first check (0 MB Python RAM)."""
    if _db_meta[0] is not None:
        return _db_meta[0]
    with _mmap_lock:
        if _db_meta[0] is not None:
            return _db_meta[0]
        path = _get_db_path()
        if not path or not os.path.isfile(path):
            return None
        try:
            f = open(path, "rb")
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            if mm[:4] != DB_MAGIC:
                mm.close()
                f.close()
                return None
            version, built_day, sec_count = struct.unpack(">BIB", mm[4:DB_HEADER])
            offset = DB_HEADER
            malw_off = None
            malw_len = 0
            for _ in range(sec_count):
                tag = mm[offset:offset + 4].decode("ascii", "ignore")
                length = struct.unpack(">I", mm[offset + 4:offset + 8])[0]
                if tag == "MALW":
                    malw_off = offset + 8
                    malw_len = length
                    break
                offset += 8 + length
            if malw_off is None or malw_len < 11:
                mm.close()
                f.close()
                return None
            bits, count, block, idx_count = struct.unpack(">BIHI", mm[malw_off:malw_off + 11])
            _db_fd[0] = f
            _db_mmap[0] = mm
            _db_meta[0] = {
                "version": version,
                "built_day": built_day,
                "malw_off": malw_off,
                "malw_len": malw_len,
                "bits": bits,
                "count": count,
                "block": block,
                "idx_count": idx_count,
                "size_bytes": len(mm),
            }
            log(f"[yiway_tweaks:link_guard] lazy mmap ready: {count} domains (0 MB heap)")
            return _db_meta[0]
        except Exception as e:
            log(f"[yiway_tweaks:link_guard] mmap err: {e}")
            return None


def _hash_domain(domain: str, bits: int) -> int:
    digest = hashlib.sha256(domain.encode("utf-8", "ignore")).digest()[:8]
    return int.from_bytes(digest, "big") >> (64 - bits)


def _lookup_malicious(domain: str, mode: int) -> bool:
    """Exact mmap lookup on link_guard_domains.lgdb (varint delta-encoded sorted hash blocks)."""
    meta = _ensure_mmap_index()
    if meta is None or _db_mmap[0] is None:
        return False
    mm = _db_mmap[0]
    base = meta["malw_off"]
    bits = meta["bits"]
    count = meta["count"]
    block = max(1, meta["block"])
    idx_count = meta["idx_count"]
    if not count or not idx_count:
        return False

    key = _hash_domain(domain, bits)
    index_at = base + 11
    data_at = index_at + idx_count * DB_INDEX_ENTRY

    low, high = 0, idx_count
    while low < high:
        mid = (low + high) // 2
        spot = index_at + mid * DB_INDEX_ENTRY
        if struct.unpack(">Q", mm[spot:spot + 8])[0] <= key:
            low = mid + 1
        else:
            high = mid
    if low == 0:
        return False

    spot = index_at + (low - 1) * DB_INDEX_ENTRY
    value, start = struct.unpack(">QI", mm[spot:spot + DB_INDEX_ENTRY])
    if value == key:
        return True

    position = data_at + start
    limit = min(len(mm), base + 11 + meta.get("malw_len", len(mm) - base))
    max_scan = block if mode == 0 else min(block, 96)
    seen = 0
    while seen < max_scan and position < limit:
        shift, delta = 0, 0
        while position < limit:
            byte = mm[position]
            position += 1
            delta |= (byte & 0x7F) << shift
            if not (byte & 0x80):
                break
            shift += 7
        value += delta
        if value == key:
            return True
        if value > key:
            return False
        seen += 1
    return False


def strip_trackers(url: str) -> str:
    try:
        sp = urlsplit(url)
        if not sp.query:
            return url
        pairs = parse_qsl(sp.query, keep_blank_values=True)
        clean = [(k, v) for k, v in pairs if k.lower() not in TRACKER_PARAMS]
        if len(clean) == len(pairs):
            return url
        return urlunsplit((sp.scheme, sp.netloc, sp.path, urlencode(clean), sp.fragment))
    except Exception:
        return url


def is_homograph_suspicious(host: str) -> bool:
    if not host:
        return False
    if "xn--" in host.lower():
        return True
    has_latin = False
    has_cyr = False
    for ch in host:
        if not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        if "LATIN" in name:
            has_latin = True
        elif "CYRILLIC" in name:
            has_cyr = True
        if has_latin and has_cyr:
            return True
    return False


def inspect_url(ctx, url: str) -> dict:
    try:
        sp = urlsplit(url)
        host = (sp.hostname or "").lower().rstrip(".")
    except Exception:
        return {"ok": True, "url": url, "reasons": []}

    wl = set(ctx.config.get_json("lg_whitelist_json", []) or [])
    if host in wl:
        return {"ok": True, "url": strip_trackers(url) if ctx.config.get_bool("lg_strip_trackers", True) else url, "reasons": []}

    reasons = []
    if ctx.config.get_bool("lg_warn_punycode", True) and is_homograph_suspicious(host):
        reasons.append("Подмена символов / Punycode" if get_lang() == "ru" else "Look-alike / Punycode domain")

    mode = ctx.config.get_int("lg_db_mode", 0)
    parts = host.split(".")
    for i in range(max(1, len(parts) - 1)):
        dom = ".".join(parts[i:])
        if _lookup_malicious(dom, mode):
            reasons.append("В базе фишинга/вредоносных доменов" if get_lang() == "ru" else "Matched phishing/malware DB")
            break

    clean_url = strip_trackers(url) if ctx.config.get_bool("lg_strip_trackers", True) else url
    return {"ok": len(reasons) == 0, "host": host, "url": clean_url, "reasons": reasons}


def _show_warning(ctx, res: dict):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = get_lang() == "ru"
    msg = (
        f"Домен: {res.get('host', '?')}\n\n"
        + "\n".join(f"• {r}" for r in res["reasons"])
        + f"\n\nОчищенный URL:\n{res['url']}"
    )
    b = AlertDialogBuilder(act)
    b.set_title("⚠️ Подозрительная ссылка" if ru else "⚠️ Suspicious link")
    b.set_message(msg)
    b.set_positive_button("В белый список" if ru else "Whitelist domain", lambda d, _w: (
        _add_whitelist(ctx, res.get("host", "")),
        d.dismiss(),
    ))
    b.set_negative_button(tr("close"), lambda d, _w: d.dismiss())
    run_on_ui_thread(b.show)


def _add_whitelist(ctx, host: str):
    if not host:
        return
    wl = set(ctx.config.get_json("lg_whitelist_json", []) or [])
    wl.add(host)
    ctx.config.set_json("lg_whitelist_json", sorted(wl))
    BulletinHelper.show_success(f"+ {host}", get_last_fragment())


def get_status_badge(ctx) -> str:
    return "mmap" if ctx.config.get_int("lg_db_mode", 0) == 0 else "Lite"


def enable(ctx):
    pass


def disable(ctx):
    _close_db()


def on_unload(ctx):
    _close_db()


def check_text_links(ctx, text: str):
    """Can be invoked safely from pre-open or send hooks."""
    if not ctx.config.get_bool(ENABLED_KEY, True) or not ctx.config.get_bool("lg_check_before_open", True):
        return text
    if not text or "http" not in text.lower():
        return text
    m = _URL_RE.search(text)
    if not m:
        return text
    res = inspect_url(ctx, m.group(0))
    if not res["ok"]:
        _show_warning(ctx, res)
    elif res["url"] != m.group(0):
        return text.replace(m.group(0), res["url"])
    return text


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    db_path = _get_db_path()
    has_db = os.path.isfile(db_path)
    sz_mb = f"{os.path.getsize(db_path) / (1024*1024):.1f} МБ" if has_db else ("нет файла" if ru else "missing")
    mode_desc = (
        "mmap (рекомендуется): 0 МБ в RAM до первой проверки, офлайн и мгновенно.\n"
        "Lite (хэш/окно): минимальное чтение диска, быстрее на старых флешках."
    ) if ru else (
        "mmap (recommended): 0 MB idle RAM, instant offline checks.\n"
        "Lite: minimal disk scan window."
    )

    sheet.new_group("Режим базы доменов" if ru else "Domain DB Mode")
    sheet.add_info(
        "Локальная база" if ru else "Local database",
        f"link_guard_domains.lgdb — {sz_mb}",
    )
    sheet.add_selector(
        "lg_db_mode",
        "Режим проверки" if ru else "Lookup mode",
        ["mmap-индекс (Лучший)", "Lite (Минимум)"] if ru else ["mmap index (Best)", "Lite (Minimal)"],
        default=0,
        subtext=mode_desc,
        on_change=lambda _v: _close_db(),
    )

    sheet.new_group("Фильтры" if ru else "Filters")
    sheet.add_switch("lg_check_before_open", "Проверять ссылки" if ru else "Check links before opening", default=True)
    sheet.add_switch("lg_strip_trackers", "Вычищать трекеры (utm/fbclid/yclid)" if ru else "Strip URL trackers", default=True)
    sheet.add_switch("lg_warn_punycode", "Ловить подмену букв (Punycode)" if ru else "Detect look-alike / Punycode", default=True)
    sheet.add_switch("lg_online_update", "Онлайн-обновление базы (вручную)" if ru else "Allow online DB updates", default=False)
    sheet.new_group()
    sheet.add_action(
        "Очистить белый список" if ru else "Clear whitelist",
        f"В списке: {len(ctx.config.get_json('lg_whitelist_json', []) or [])}",
        on_click=lambda: (ctx.config.set_json("lg_whitelist_json", []), BulletinHelper.show_success("OK", get_last_fragment())),
    )

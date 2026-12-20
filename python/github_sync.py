# -*- coding: utf-8 -*-
"""
GitHub Store client for ylwayTweaks (default: ver4y7/ylwayTweaks).
- Fetches and caches catalog.json
- Downloads individual tweak .zip packages from store/tweaks/<id>.zip
- Verifies SHA-256 checksum before extraction (path-traversal safe!)
- Manages installed.json & uninstall cleanly
"""
import hashlib
import json
import os
import shutil
import time
import urllib.request
import zipfile

from .config import (
    DEFAULT_GH_BRANCH,
    DEFAULT_GH_OWNER,
    DEFAULT_GH_REPO,
    PLUGIN_VERSION,
    is_newer_version,
)

UA = "ylwayTweaks/0.1"


def _raw_base(owner: str, repo: str, branch: str) -> str:
    o = (owner or DEFAULT_GH_OWNER).strip()
    r = (repo or DEFAULT_GH_REPO).strip()
    b = (branch or DEFAULT_GH_BRANCH).strip()
    return f"https://raw.githubusercontent.com/{o}/{r}/{b}"


def _catalog_cache_path(store_dir: str) -> str:
    return os.path.join(store_dir, "catalog_cache.json")


def _installed_path(store_dir: str) -> str:
    return os.path.join(store_dir, "installed.json")


def load_cached_catalog(store_dir: str) -> dict:
    p = _catalog_cache_path(store_dir)
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_cached_catalog(store_dir: str, cat: dict):
    try:
        os.makedirs(store_dir, exist_ok=True)
        tmp = _catalog_cache_path(store_dir) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cat, f, ensure_ascii=False, indent=2)
        os.replace(tmp, _catalog_cache_path(store_dir))
    except Exception:
        pass


def load_installed(store_dir: str) -> dict:
    p = _installed_path(store_dir)
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_installed(store_dir: str, data: dict):
    try:
        os.makedirs(store_dir, exist_ok=True)
        tmp = _installed_path(store_dir) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, _installed_path(store_dir))
    except Exception:
        pass


def fetch_catalog(store_dir: str, owner: str, repo: str, branch: str = "main", timeout: int = 12) -> dict:
    ts = int(time.time())
    url = f"{_raw_base(owner, repo, branch)}/catalog.json?t={ts}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        cat = json.loads(resp.read().decode("utf-8"))
    if isinstance(cat, dict):
        save_cached_catalog(store_dir, cat)
    return cat


def verify_sha256(data: bytes, expected_hex: str) -> bool:
    if not expected_hex:
        return True
    return hashlib.sha256(data).hexdigest().lower() == expected_hex.strip().lower()


def install_tweak_from_github(store_dir: str, owner: str, repo: str, branch: str, entry: dict, timeout: int = 25) -> dict:
    tid = str(entry.get("id", "")).strip()
    if not tid or "/" in tid or ".." in tid:
        raise ValueError(f"invalid tweak id: {tid}")
    rel_pkg = str(entry.get("package", f"store/tweaks/{tid}.zip")).lstrip("/")
    url = entry.get("url") or f"{_raw_base(owner, repo, branch)}/{rel_pkg}?t={int(time.time())}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    expected_sha = str(entry.get("sha256", "")).strip()
    if not verify_sha256(raw, expected_sha):
        # Cached catalog may hold a stale SHA-256 after a store rebuild: refresh catalog & retry once!
        try:
            fresh_cat = fetch_catalog(store_dir, owner, repo, branch, timeout=timeout)
            fresh_entry = next((e for e in (fresh_cat.get("tweaks") or []) if str(e.get("id", "")) == tid), None)
            if fresh_entry is not None:
                fresh_rel = str(fresh_entry.get("package", rel_pkg)).lstrip("/")
                fresh_url = fresh_entry.get("url") or f"{_raw_base(owner, repo, branch)}/{fresh_rel}?t={int(time.time())}"
                req2 = urllib.request.Request(fresh_url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
                with urllib.request.urlopen(req2, timeout=timeout) as resp2:
                    raw = resp2.read()
                expected_sha = str(fresh_entry.get("sha256", "")).strip()
                entry = fresh_entry
        except Exception:
            pass
    if not verify_sha256(raw, expected_sha):
        raise ValueError("SHA-256 checksum mismatch (try Refresh Catalog)")

    tweaks_root = os.path.join(store_dir, "tweaks")
    os.makedirs(tweaks_root, exist_ok=True)
    tmp_zip = os.path.join(store_dir, f".{tid}.zip.tmp")
    target_dir = os.path.join(tweaks_root, tid)
    staging_dir = os.path.join(tweaks_root, f".{tid}.staging")

    try:
        with open(tmp_zip, "wb") as f:
            f.write(raw)
        if os.path.isdir(staging_dir):
            shutil.rmtree(staging_dir)
        os.makedirs(staging_dir, exist_ok=True)
        with zipfile.ZipFile(tmp_zip, "r") as zf:
            for member in zf.namelist():
                if not member or member.endswith("/"):
                    continue
                norm = member.replace("\\", "/").lstrip("/")
                if ".." in norm.split("/"):
                    continue
                dst = os.path.join(staging_dir, norm)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with zf.open(member) as src, open(dst, "wb") as out:
                    shutil.copyfileobj(src, out)

        if not os.path.isfile(os.path.join(staging_dir, "module.py")):
            raise ValueError("package missing module.py")

        if os.path.isdir(target_dir):
            shutil.rmtree(target_dir)
        os.replace(staging_dir, target_dir)
    finally:
        if os.path.isfile(tmp_zip):
            try:
                os.remove(tmp_zip)
            except Exception:
                pass
        if os.path.isdir(staging_dir):
            try:
                shutil.rmtree(staging_dir)
            except Exception:
                pass

    installed = load_installed(store_dir)
    meta = {
        "id": tid,
        "version": str(entry.get("version", "0.1")),
        "section": str(entry.get("section", "tools")),
        "title": str(entry.get("title", tid)),
        "title_ru": str(entry.get("title_ru", entry.get("title", tid))),
        "desc": str(entry.get("desc", "")),
        "desc_ru": str(entry.get("desc_ru", entry.get("desc", ""))),
        "sha256": expected_sha,
        "size_bytes": len(raw),
        "installed_at": int(time.time()),
    }
    installed[tid] = meta
    save_installed(store_dir, installed)
    return meta


def uninstall_tweak(store_dir: str, tid: str):
    target_dir = os.path.join(store_dir, "tweaks", tid)
    if os.path.isdir(target_dir):
        shutil.rmtree(target_dir, ignore_errors=True)
    installed = load_installed(store_dir)
    if tid in installed:
        installed.pop(tid, None)
        save_installed(store_dir, installed)


def check_updates_summary(store_dir: str, cat: dict) -> dict:
    installed = load_installed(store_dir)
    loader_info = cat.get("loader", {}) if isinstance(cat, dict) else {}
    remote_loader = str(loader_info.get("version", PLUGIN_VERSION))
    loader_has_update = is_newer_version(remote_loader, PLUGIN_VERSION)

    tweak_updates = []
    for entry in (cat.get("tweaks") or []):
        tid = str(entry.get("id", ""))
        if tid in installed:
            lv = str(installed[tid].get("version", "0.0"))
            rv = str(entry.get("version", "0.0"))
            if is_newer_version(rv, lv):
                tweak_updates.append((tid, lv, rv))

    return {
        "loader_has_update": loader_has_update,
        "loader_remote": remote_loader,
        "loader_url": str(loader_info.get("url", f"https://github.com/{DEFAULT_GH_OWNER}/{DEFAULT_GH_REPO}/releases")),
        "tweak_updates": tweak_updates,
        "total_updates": len(tweak_updates) + (1 if loader_has_update else 0),
    }

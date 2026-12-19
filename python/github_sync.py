# -*- coding: utf-8 -*-
"""
Optional GitHub catalog & update checker for yiway_tweaks.
Local-first: never blocks startup or makes network requests unless user clicks Check Updates
or explicitly enables GitHub mode with a configured owner/repo.
"""
import hashlib
import json
import urllib.request

from .config import PLUGIN_VERSION


def _parse_ver(v: str):
    parts = []
    for x in str(v or "0").split("."):
        digits = "".join(ch for ch in x if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def fetch_catalog(owner: str, repo: str, branch: str = "main", timeout: int = 10) -> dict:
    owner = (owner or "").strip()
    repo = (repo or "yiway_tweaks").strip()
    if not owner:
        raise ValueError("empty_owner")
    url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/catalog.json"
    req = urllib.request.Request(url, headers={"User-Agent": "yiway_tweaks/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_for_updates(owner: str, repo: str, branch: str = "main") -> dict:
    cat = fetch_catalog(owner, repo, branch)
    remote_ver = str(cat.get("version", PLUGIN_VERSION))
    has_update = _parse_ver(remote_ver) > _parse_ver(PLUGIN_VERSION)
    return {
        "has_update": has_update,
        "local_version": PLUGIN_VERSION,
        "remote_version": remote_ver,
        "catalog": cat,
    }


def verify_sha256(data: bytes, expected_hex: str) -> bool:
    if not expected_hex:
        return True
    return hashlib.sha256(data).hexdigest().lower() == expected_hex.strip().lower()

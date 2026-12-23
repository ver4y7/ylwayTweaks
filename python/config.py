# -*- coding: utf-8 -*-
"""Unified configuration store and defaults for ylwayTweaks Loader (v0.1)."""
import json
import os
import time

PLUGIN_ID = "ylwayTweaks"
PLUGIN_VERSION = "0.4"
DEFAULT_GH_OWNER = "ver4y7"
DEFAULT_GH_REPO = "ylwayTweaks"
DEFAULT_GH_BRANCH = "main"


def parse_version(v: str):
    """
    Compares versions as integer segments so:
      0.1 < 0.2 < ... < 0.9 < 0.10 < 0.11
    (Never treats 0.10 as 0.1 or wraps 0.10 into 1.0!)
    """
    s = str(v or "0").strip().lstrip("vV")
    parts = []
    for p in s.split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 2:
        parts.append(0)
    return tuple(parts)


def is_newer_version(remote: str, local: str) -> bool:
    rp = list(parse_version(remote))
    lp = list(parse_version(local))
    n = max(len(rp), len(lp))
    rp.extend([0] * (n - len(rp)))
    lp.extend([0] * (n - len(lp)))
    return tuple(rp) > tuple(lp)


DEFAULTS = {
    # Loader & UI language: "en" (default English) or "sys" (system/exteraGram language, e.g. Russian)
    "ui_lang_mode": "en",
    "ui_anim_mode": 0,               # 0=Expressive, 1=Fast, 2=Minimal
    "ui_elastic_end": True,
    "ui_compact_cards": False,
    "ui_toast_overlay": True,
    "cat_auto_check": True,
    "cat_last_check_ts": 0,
    "ui_debug_logs": False,
    "gh_owner": DEFAULT_GH_OWNER,
    "gh_repo": DEFAULT_GH_REPO,
    "gh_branch": DEFAULT_GH_BRANCH,

    # Per-tweak enabled flags (active once installed from Store)
    "mod_background_enabled": True,
    "mod_download_enabled": True,
    "mod_badge_enabled": True,
    "mod_photo_enabled": True,
    "mod_pill_enabled": False,
    "mod_marquee_enabled": False,
    "mod_tdesktop_enabled": True,
    "mod_zwy_enabled": True,
    "mod_export_enabled": True,
    "mod_shortcuts_enabled": False,
    "mod_stickers_enabled": True,
    "mod_names_enabled": True,
    "mod_messages_enabled": True,
    "mod_security_enabled": True,
    "mod_bot_login_enabled": False,
    "mod_player_enabled": True,
    "mod_translate_enabled": False,
    "player_hide_card": True,
    "player_separate_styles": True,
    "player_force_telegram": True,
    "pill_pos_x_pct": 50,
    "pill_pos_y_pct": 8,

    # Background (unified: Async + Foreground Service + Exterium Hibernation)
    "bg_mode": 3,                    # 0=Ping, 1=Hook, 2=Service, 3=Hybrid
    "bg_auto_start": True,
    "bg_no_pause": True,
    "bg_keep_screen_off": True,
    "bg_net_watchdog": True,
    "bg_wake_pulse": True,
    "bg_ping_interval_idx": 1,       # [60, 120, 180, 300]
    "bg_trim_mem": True,
    "bg_trim_delay_idx": 2,          # [30, 45, 60, 120]
    "bg_trim_rss_mb": 900,
    "bg_fgs_enabled": True,
    "bg_track_uptime": True,
    "bg_live_notif": True,
    "bg_stop_btn": True,
    "bg_hibernation_enabled": False,
    "bg_hib_delay_idx": 2,           # [0, 15, 30, 60, 120]
    "bg_hib_skip_dl": True,
    "bg_hib_excluded_ids": "",
    "bg_hib_frozen_json": "{}",
    "bg_hib_frozen_flag": False,

    # Download (DKTA v2)
    "dl_keep_priority": True,
    "dl_ignore_previews": True,
    "dl_respect_cancel": True,
    "dl_min_size_idx": 1,            # [0, 1MB, 5MB, 15MB]

    # Badge (Cherry Badges v2)
    "badge_show_dual_icons": True,
    "badge_preserve_custom": True,
    "badge_3d_sheet": True,
    "badge_profile_counter": True,
    "badge_refresh_hours": 2,

    # Plugin Export
    "export_default_format": 1,      # 0=single, 1=bundle (.ypkg)
    "export_trigger_word": "export",
    "export_include_settings": True,
    "export_include_data": True,
    "export_include_folders": True,

    # Photo
    "photo_hirez_enabled": True,
    "photo_hirez_px": 4080,
    "photo_gpp_enabled": True,

    # Marquee
    "marquee_chat_header": True,
    "marquee_profile_name": True,
    "marquee_screen_title": True,
    "marquee_settings_row": False,

    # Local Names
    "local_name_users_json": "{}",
    "local_name_chats_json": "{}",

    # Pill
    "pill_hide_title": False,
    "pill_expanded_only": False,
    "pill_align_right": False,
    "pill_offset_dp": 0,
    "pill_offset_top_dp": 0,
    "pill_offset_right_dp": 0,

    # TDesktop
    "tdesktop_use_native": True,
    "tdesktop_custom_fmt": False,

    # Zwy Tweaks
    "zwy_compact_enabled": True,
    "zwy_compact_auto_collapse": True,
    "zwy_msl_enabled": False,
    "zwy_msl_style": 1,
    "zwy_msl_reorder": False,
    "zwy_debloat_prem": False,
    "zwy_debloat_stars": False,
    "zwy_debloat_ton": False,
    "zwy_debloat_wallet": False,
    "zwy_debloat_biz": False,
    "zwy_debloat_gift": False,
    "zwy_debloat_help": False,

    # Security (Link Guard)
    "sec_db_mode": 0,                # 0=lazy mmap, 1=lite
    "sec_check_before_open": True,
    "sec_strip_trackers": True,
    "sec_warn_punycode": True,
    "sec_whitelist_json": "[]",

    # Telemetry baseline (captured when 0 tweaks active or before loading tweaks)
    "telemetry_baseline_pss_mb": 0.0,
    "telemetry_baseline_temp_c": 0.0,
    "telemetry_baseline_ts": 0,
}


class ConfigStore:
    def __init__(self, plugin):
        self.plugin = plugin

    def get(self, key: str, default=None):
        if default is None:
            default = DEFAULTS.get(key)
        try:
            val = self.plugin.get_setting(key, default)
            return default if val is None else val
        except Exception:
            return default

    def get_bool(self, key: str, default=None) -> bool:
        val = self.get(key, default)
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            return val.lower() in ("1", "true", "yes", "on")
        return bool(val)

    def get_int(self, key: str, default=None) -> int:
        try:
            return int(self.get(key, default))
        except Exception:
            return int(default if default is not None else DEFAULTS.get(key, 0))

    def get_str(self, key: str, default=None) -> str:
        val = self.get(key, default)
        return "" if val is None else str(val)

    def set(self, key: str, value):
        try:
            self.plugin.set_setting(key, value)
        except Exception:
            pass

    def get_json(self, key: str, fallback):
        raw = self.get_str(key, "")
        if not raw:
            return fallback
        try:
            return json.loads(raw)
        except Exception:
            return fallback

    def set_json(self, key: str, obj):
        self.set(key, json.dumps(obj, ensure_ascii=False))

    def dump_all(self) -> dict:
        out = {"_meta": {"plugin_id": PLUGIN_ID, "version": PLUGIN_VERSION, "ts": int(time.time())}}
        for k, d in DEFAULTS.items():
            out[k] = self.get(k, d)
        return out

    def load_all(self, data: dict) -> int:
        if not isinstance(data, dict):
            return 0
        count = 0
        for k in DEFAULTS:
            if k in data:
                self.set(k, data[k])
                count += 1
        return count

    def reset_all(self):
        for k, d in DEFAULTS.items():
            self.set(k, d)

    def get_data_dir(self) -> str:
        try:
            from org.telegram.messenger import ApplicationLoader
            ctx = ApplicationLoader.applicationContext
            d = os.path.join(str(ctx.getFilesDir().getAbsolutePath()), "ylwayTweaks_data")
            os.makedirs(d, exist_ok=True)
            return d
        except Exception:
            d = "/sdcard/ylwayTweaks_data"
            try:
                os.makedirs(d, exist_ok=True)
            except Exception:
                pass
            return d

    def get_store_dir(self) -> str:
        try:
            from org.telegram.messenger import ApplicationLoader
            ctx = ApplicationLoader.applicationContext
            d = os.path.join(str(ctx.getFilesDir().getAbsolutePath()), "ylwayTweaks_store")
            os.makedirs(os.path.join(d, "tweaks"), exist_ok=True)
            return d
        except Exception:
            d = "/sdcard/ylwayTweaks_store"
            try:
                os.makedirs(os.path.join(d, "tweaks"), exist_ok=True)
            except Exception:
                pass
            return d

# -*- coding: utf-8 -*-
"""Unified configuration store and defaults for yiway_tweaks."""
import json
import os
import time

PLUGIN_ID = "yiway_tweaks"
PLUGIN_VERSION = "1.0.0"

DEFAULTS = {
    # Module master toggles
    "mod_async_enabled": True,
    "mod_dkta_enabled": True,
    "mod_fservice_enabled": True,
    "mod_exterium_enabled": False,
    "mod_cherry_enabled": True,
    "mod_export_enabled": True,
    "mod_shortcuts_enabled": False,
    "mod_anon_stickers_enabled": True,
    "mod_marquee_enabled": False,
    "mod_photo_enabled": True,
    "mod_local_name_enabled": True,
    "mod_msg_editor_enabled": True,
    "mod_pill_enabled": False,
    "mod_tdesktop_enabled": True,
    "mod_zwy_enabled": True,
    "mod_link_guard_enabled": True,

    # Async / Foreground Service
    "async_mode": 3,                 # 0=Ping, 1=Hook, 2=Service, 3=Hybrid
    "async_auto_start": True,
    "async_no_pause": True,
    "async_keep_screen_off": True,
    "async_net_watchdog": True,
    "async_wake_pulse": True,
    "async_ping_interval_idx": 1,    # [60, 120, 180, 300]
    "async_trim_mem": True,
    "async_trim_delay_idx": 2,       # [30, 45, 60, 120]
    "async_trim_rss_mb": 900,
    "fservice_track_uptime": True,
    "fservice_live_notif": True,
    "fservice_stop_btn": True,
    "fservice_pill_active": False,

    # DKTA v2
    "dkta_keep_priority": True,
    "dkta_ignore_previews": True,
    "dkta_respect_cancel": True,
    "dkta_min_size_idx": 1,          # [0, 1MB, 5MB, 15MB]

    # Exterium Reborn
    "exterium_delay_idx": 2,         # [0, 15, 30, 60, 120]
    "exterium_skip_dl": True,
    "exterium_excluded_ids": "",
    "exterium_frozen_json": "{}",
    "exterium_frozen_flag": False,

    # Cherry Badges v2
    "cherry_show_dual_icons": True,
    "cherry_preserve_custom": True,
    "cherry_3d_sheet": True,
    "cherry_profile_counter": True,
    "cherry_refresh_hours": 2,

    # Plugin Export
    "export_default_format": 0,      # 0=auto(.plugin/.elyx/.eaf), 1=bundle(.yiwaypkg zip)
    "export_include_settings": True,
    "export_include_data": True,
    "export_include_folders": True,

    # Photo (HiRez + Google Photo Picker)
    "photo_hirez_enabled": True,
    "photo_hirez_px": 4080,
    "photo_gpp_enabled": True,

    # Marquee
    "marquee_chat_header": True,
    "marquee_profile_name": True,
    "marquee_screen_title": True,
    "marquee_settings_row": False,

    # Local Name
    "local_name_users_json": "{}",
    "local_name_chats_json": "{}",

    # Pill Stack to Header
    "pill_hide_title": False,
    "pill_expanded_only": False,
    "pill_align_right": False,
    "pill_offset_dp": 0,
    "pill_offset_top_dp": 0,
    "pill_offset_right_dp": 0,

    # TDesktop (relative last seen)
    "tdesktop_use_native": True,
    "tdesktop_custom_fmt": False,

    # Zwy Tweaks (CompactPlugins + MaterialSettingsList)
    "zwy_compact_enabled": True,
    "zwy_compact_auto_collapse": True,
    "zwy_msl_enabled": False,
    "zwy_msl_style": 1,              # 0=classic, 1=M3
    "zwy_msl_reorder": False,
    "zwy_debloat_prem": False,
    "zwy_debloat_stars": False,
    "zwy_debloat_ton": False,
    "zwy_debloat_wallet": False,
    "zwy_debloat_biz": False,
    "zwy_debloat_gift": False,
    "zwy_debloat_help": False,

    # Link Guard
    "lg_db_mode": 0,                 # 0=lazy mmap binary index (recommended), 1=lightweight bloom/hash
    "lg_check_before_open": True,
    "lg_strip_trackers": True,
    "lg_warn_punycode": True,
    "lg_online_update": False,
    "lg_whitelist_json": "[]",

    # GitHub Sync
    "gh_mode": 0,                    # 0=local, 1=github
    "gh_owner": "",
    "gh_repo": "yiway_tweaks",
    "gh_branch": "main",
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

    def load_all(self, data: dict):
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
            d = os.path.join(str(ctx.getFilesDir().getAbsolutePath()), "yiway_tweaks_data")
            os.makedirs(d, exist_ok=True)
            return d
        except Exception:
            return "/sdcard/yiway_tweaks"

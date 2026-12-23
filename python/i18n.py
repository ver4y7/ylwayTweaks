# -*- coding: utf-8 -*-
"""
Localization bridge for ylwayTweaks (v0.1).
Default mode is English ('en').
When translated ('sys'), uses exteraGram / system language (currently Russian / English).
Proper nouns stay English in ALL locales: ylwayTweaks, @ylway, exteraGram, Cherrygram, Custom, Epic.
"""
from java.util import Locale

_lang_mode_override = ["en"]


def set_lang_mode(mode: str):
    """mode = 'en' (English default) or 'sys' (system/exteraGram language)."""
    _lang_mode_override[0] = "sys" if str(mode) == "sys" else "en"


def get_lang_mode() -> str:
    return _lang_mode_override[0]


def _detect_system_lang() -> str:
    try:
        from org.telegram.messenger import LocaleController
        info = LocaleController.getInstance().getCurrentLocaleInfo()
        code = str(info.pluralLangCode or info.shortName or "").lower()
        if code.startswith(("ru", "uk", "be")):
            return "ru"
        if code.startswith("en"):
            return "en"
    except Exception:
        pass
    try:
        sys_lang = str(Locale.getDefault().getLanguage() or "").lower()
        if sys_lang.startswith(("ru", "uk", "be")):
            return "ru"
    except Exception:
        pass
    return "en"


def get_lang() -> str:
    if _lang_mode_override[0] == "sys":
        return _detect_system_lang()
    return "en"


STRINGS = {
    "en": {
        "brand_sub": "v{ver} • {installed} installed • {active} active",
        "tab_installed": "Installed",
        "tab_catalog": "Catalog",
        "tab_settings": "Settings",
        "sec_bg": "Background & Performance",
        "sec_ui": "UI & Badges",
        "sec_tools": "Tools & Security",

        # Menu / Actions
        "menu_translate": "Translate (System language)",
        "menu_english": "Switch to English",
        "menu_check_updates": "Check updates",
        "menu_status": "Live Status",
        "menu_open_github": "Open GitHub",
        "menu_select_all": "Select all",
        "menu_deselect_all": "Deselect all",
        "menu_remove_selected": "Remove selected ({n})",
        "multiselect_hint": "Selected: {n}",
        "confirm_remove_multi_title": "Remove {n} tweaks?",
        "confirm_remove_multi_msg": "Unload and delete selected tweaks? You can reinstall them anytime from Catalog.",
        "tel_title": "Load & Telemetry",
        "tel_sub": "RAM delta from baseline • device heating • per-tweak impact",
        "tel_load_low": "Low",
        "tel_load_med": "Medium",
        "tel_load_high": "High",
        "tel_reset_baseline": "Save current RAM as baseline",
        "tel_baseline_saved": "Baseline updated: {pss:.0f} MB",
        "tel_breakdown": "Heaviest modules",
        "btn_install": "Install",
        "btn_update": "Update {ver}",
        "btn_uninstall": "Remove",
        "btn_installed": "Installed",
        "btn_open_catalog": "Open Catalog",
        "btn_refresh": "Refresh Catalog",
        "btn_restore": "Restore backup",
        "btn_backup": "Create backup",
        "btn_reset": "Reset all settings",
        "btn_battery": "Battery settings",
        "btn_cancel": "Cancel",

        # Empty / Store states
        "empty_installed_title": "No tweaks installed yet",
        "empty_installed_desc": "Open Catalog to download tweaks from github.com/ver4y7/ylwayTweaks.",
        "catalog_loading": "Loading catalog from GitHub…",
        "catalog_empty": "Catalog cache is empty. Tap Refresh Catalog to load from GitHub.",
        "catalog_updated": "Catalog updated ({n} tweaks)",
        "loader_update_title": "Loader update available: v{ver}",
        "loader_update_desc": "Tap to open GitHub Releases (current: v{cur}).",
        "tweak_installed": "Installed {name} v{ver}",
        "tweak_updated": "Updated {name} to v{ver}",
        "tweak_removed": "Removed {name}",
        "tweak_err": "{name}: {err}",
        "confirm_remove_title": "Remove {name}?",
        "confirm_remove_msg": "Unload and delete {name} from this device? You can reinstall it anytime from Catalog.",
        "backup_created": "Backup saved: {path}",
        "backup_restored": "Restored {n} settings from {path}",
        "backup_none": "No backups found yet.",

        # General
        "saved": "Saved",
        "applied": "Applied",
        "error_mod": "Tweak {name} error: {err}",
        "close": "Close",
        "ok": "OK",
        "cancel": "Cancel",
        "enable_tweak": "Enable tweak",
        "reset_done": "Settings reset",
        "reset_confirm": "Reset all ylwayTweaks loader and tweak settings to defaults?",
        "status_title": "Live Status",
        "status_sub": "Updates every second • exteraGram 13.4.6",

        # Settings tab
        "set_lang_group": "Language",
        "set_lang_title": "Interface language",
        "set_lang_opts": ["English", "System language"],
        "set_store_group": "GitHub Store",
        "set_owner": "GitHub owner",
        "set_repo": "Repository",
        "set_branch": "Branch",
        "set_check_all": "Check for updates",
        "set_backup_group": "Backup & Restore",
        "set_danger_group": "Maintenance",

        # Tweak names & descriptions (English defaults!)
        "t_background_title": "Background",
        "t_background_desc": "Unified Async keep-alive, Foreground Service & plugin hibernation",
        "t_download_title": "Download",
        "t_download_desc": "Keeps active downloads running when leaving chats or minimizing",
        "t_badge_title": "Badge",
        "t_badge_desc": "Cherrygram badges, Epic tiers, $50 custom badges & 3D showcase",
        "t_photo_title": "Photo",
        "t_photo_desc": "HiRez HD 4080px + Google Photo Picker in attachment menu",
        "t_pill_title": "Pill",
        "t_pill_desc": "Moves Pill Stack from search bar into the main header",
        "t_marquee_title": "Marquee",
        "t_marquee_desc": "Smooth scrolling text for long titles and profile names",
        "t_tdesktop_title": "TDesktop",
        "t_tdesktop_desc": "TDesktop-style last seen (with native ETG 13.4.6 toggle)",
        "t_zwy_title": "Zwy Tweaks",
        "t_zwy_desc": "CompactPlugins + Material 3 settings list (zero ZwyLib)",
        "t_export_title": "Plugin Export",
        "t_export_desc": "Export & import .plugin, .elyx, .eaf and .ylwaypkg bundles",
        "t_shortcuts_title": "Shortcuts",
        "t_shortcuts_desc": "In-app plugin shortcuts for menus & tg://shortcuts links",
        "t_stickers_title": "Anonymous Stickers",
        "t_stickers_desc": "Sends stickers without linking to the source sticker pack",
        "t_names_title": "Local Names",
        "t_names_desc": "Custom local display names for contacts, groups & channels",
        "t_messages_title": "Message Editor",
        "t_messages_desc": "Local message editing, timestamps & local deletion",
        "t_security_title": "Security",
        "t_security_desc": "Phishing & tracker protection (lazy mmap index / Lite mode)",
        "t_bot_login_title": "Bot Login",
        "t_bot_login_desc": "Log in to bot accounts using their API token (native DEX)",
        "t_player_title": "Vanilla Player",
        "t_player_desc": "Forces default Telegram music player everywhere in exteraGram 13.4.6",
        "t_translate_title": "PSTranslate",
        "t_translate_desc": "Auto-translate plugin settings (Bing + Google with cache)",

        # Badge sheet strings (brand/tier words always English!)
        "cb_arrow_label": "Arrow",
        "cb_custom_label": "Custom",
        "cb_etg_dev_label": "Dev",
        "cb_cherry_std_label": "Standard",
        "cb_cherry_epic_label": "Epic",
        "cb_cherry_dev_label": "Dev",
        "cb_supports_both": "{name} supports:\nexteraGram & Cherrygram",
        "cb_supports_cherry": "{name} supports Cherrygram",
        "cb_supports_etg": "{name} supports exteraGram",
        "cb_perks_btn": "Supporters receive",
        "cb_how_to_get": "How to get",
        "cb_donate": "Donate",
        "cb_details": "Details",
        "cb_perks_body": (
            "exteraGram\n"
            "• Arrow badge next to your name (#{etg_num})\n"
            "• Supports exteraGram development\n\n"
            "Cherrygram\n"
            "• {cherry_tier} badge (#{cherry_num})\n"
            "• Cherrygram donor perks"
        ),
        "cb_howto_body": (
            "Custom exteraGram badge is granted for supporting $50+.\n"
            "Cherrygram Epic badge is granted for Cherrygram marketplace support.\n"
            "Both badges stay visible together without hiding custom icons."
        ),
        "cb_howto_custom_only": (
            "Custom exteraGram badge is granted for supporting $50+.\n"
            "Supporters can pick any animated emoji and caption."
        ),
        "gh_up_to_date": "Up to date (v{ver})",
        "gh_update_found": "Updates available: {n}",
        "gh_err": "GitHub error: {err}",
        "dock_catalog": "Catalog",
        "dock_updates": "+{n} upd",
        "dock_search_hint": "Search tweaks…",
        "dock_select_all": "All",
        "dock_clear_all": "None",
        "set_ui_group": "Interface & Physics",
        "set_anim_title": "Animations",
        "set_anim_expressive": "Expressive",
        "set_anim_fast": "Fast",
        "set_anim_min": "Minimal",
        "set_elastic_title": "Elastic overscroll (End)",
        "set_elastic_sub": "Springy bottom End pill when scrolling past the list",
        "set_compact_title": "Compact cards",
        "set_compact_sub": "Hide descriptions & tighten card spacing",
        "set_auto_check_title": "Auto-check updates",
        "set_auto_check_sub": "Silently refresh catalog at most once per hour",
        "set_clear_cache": "Clear catalog cache",
        "set_clear_cache_sub": "Delete catalog_cache.json and reload from GitHub",
        "set_cache_cleared": "Catalog cache cleared",
        "set_debug_title": "Verbose logs (Debug)",
        "set_debug_sub": "Print detailed module diagnostics to Logcat",
        "set_tel_group": "Telemetry & Load",
        "set_about_group": "About",
        "overscroll_catalog": "Catalog",
        "overscroll_to_settings": "To Settings",
        "overscroll_list": "List",
        "overscroll_end": "End",
        "overscroll_top_ceiling": "@ylway",
        "upd_all_none": "All tweaks are up to date",
        "upd_all_loader": "All tweaks are up to date (loader v{ver} available)",
        "upd_all_progress": "Updating tweaks ({n})…",
        "upd_all_done": "Updated tweaks: {k}",
        "upd_all_done_err": "Updated: {k}, errors: {e}",
    },
    "ru": {
        "brand_sub": "v{ver} • Установлено: {installed} • Активно: {active}",
        "tab_installed": "Установленные",
        "tab_catalog": "Каталог",
        "tab_settings": "Настройки",
        "sec_bg": "Фон и производительность",
        "sec_ui": "Интерфейс и значки",
        "sec_tools": "Инструменты и защита",

        "menu_translate": "Перевести (язык системы)",
        "menu_english": "English (оригинал)",
        "menu_check_updates": "Проверить обновления",
        "menu_status": "Живой статус",
        "menu_open_github": "Открыть GitHub",
        "menu_select_all": "Выбрать все",
        "menu_deselect_all": "Снять все",
        "menu_remove_selected": "Удалить выбранное ({n})",
        "multiselect_hint": "Выбрано: {n}",
        "confirm_remove_multi_title": "Удалить твики ({n})?",
        "confirm_remove_multi_msg": "Выгрузить и удалить выбранные твики? Их можно в любой момент снова скачать из каталога.",
        "tel_title": "Нагрузка и телеметрия",
        "tel_sub": "Дельта RAM от базы • нагрев устройства • вклад модулей",
        "tel_load_low": "Низкая",
        "tel_load_med": "Средняя",
        "tel_load_high": "Высокая",
        "tel_reset_baseline": "Зафиксировать текущую RAM как базу",
        "tel_baseline_saved": "База обновлена: {pss:.0f} МБ",
        "tel_breakdown": "Наибольший вклад",
        "btn_install": "Скачать",
        "btn_update": "Обновить {ver}",
        "btn_uninstall": "Удалить",
        "btn_installed": "Установлен",
        "btn_open_catalog": "Открыть каталог",
        "btn_refresh": "Обновить каталог",
        "btn_restore": "Восстановить бэкап",
        "btn_backup": "Создать бэкап",
        "btn_reset": "Сбросить все настройки",
        "btn_battery": "Настройки батареи",
        "btn_cancel": "Отмена",

        "empty_installed_title": "Твики пока не установлены",
        "empty_installed_desc": "Открой «Каталог», чтобы скачать твики с github.com/ver4y7/ylwayTweaks.",
        "catalog_loading": "Загрузка каталога с GitHub…",
        "catalog_empty": "Кэш каталога пуст. Нажми «Обновить каталог».",
        "catalog_updated": "Каталог обновлён (твиков: {n})",
        "loader_update_title": "Доступно обновление лоадера: v{ver}",
        "loader_update_desc": "Нажми, чтобы открыть GitHub Releases (сейчас: v{cur}).",
        "tweak_installed": "Установлен {name} v{ver}",
        "tweak_updated": "Обновлён {name} до v{ver}",
        "tweak_removed": "Удалён {name}",
        "tweak_err": "{name}: {err}",
        "confirm_remove_title": "Удалить {name}?",
        "confirm_remove_msg": "Выгрузить и удалить {name} с телефона? Его можно в любой момент снова скачать из каталога.",
        "backup_created": "Бэкап сохранён: {path}",
        "backup_restored": "Восстановлено настроек ({n}) из {path}",
        "backup_none": "Бэкапов пока нет.",

        "saved": "Сохранено",
        "applied": "Применено",
        "error_mod": "Ошибка {name}: {err}",
        "close": "Закрыть",
        "ok": "ОК",
        "cancel": "Отмена",
        "enable_tweak": "Включить твик",
        "reset_done": "Настройки сброшены",
        "reset_confirm": "Сбросить все настройки ylwayTweaks и твиков по умолчанию?",
        "status_title": "Живой статус",
        "status_sub": "Обновление каждую секунду • exteraGram 13.4.6",

        "set_lang_group": "Язык",
        "set_lang_title": "Язык интерфейса",
        "set_lang_opts": ["English", "Язык системы"],
        "set_store_group": "GitHub Store",
        "set_owner": "Владелец GitHub",
        "set_repo": "Репозиторий",
        "set_branch": "Ветка",
        "set_check_all": "Проверить обновления",
        "set_backup_group": "Бэкап и восстановление",
        "set_danger_group": "Обслуживание",

        # Translated Russian names (proper brands stay English!)
        "t_background_title": "Фон",
        "t_background_desc": "Объединяет Async, Foreground Service и гибернацию плагинов",
        "t_download_title": "Загрузка",
        "t_download_desc": "Не отменяет активные загрузки при выходе из чата и сворачивании",
        "t_badge_title": "Значок",
        "t_badge_desc": "Значки Cherrygram, Epic-уровни, Custom $50 бейджи и 3D-окно",
        "t_photo_title": "Фото",
        "t_photo_desc": "HiRez HD 4080px + Google Photo Picker в меню вложений",
        "t_pill_title": "Таблетка",
        "t_pill_desc": "Перенос Pill Stack из поиска в шапку главного экрана",
        "t_marquee_title": "Бегущая строка",
        "t_marquee_desc": "Плавная прокрутка длинных заголовков и имён",
        "t_tdesktop_title": "TDesktop",
        "t_tdesktop_desc": "Время захода в стиле TDesktop (плюс встроенный тумблер ETG)",
        "t_zwy_title": "Zwy Твики",
        "t_zwy_desc": "CompactPlugins + Material 3 список настроек без ZwyLib",
        "t_export_title": "Экспорт плагинов",
        "t_export_desc": "Экспорт и импорт .plugin, .elyx, .eaf и .ylwaypkg архивов",
        "t_shortcuts_title": "Ярлыки",
        "t_shortcuts_desc": "Ярлыки на плагины в меню exteraGram и ссылки tg://shortcuts",
        "t_stickers_title": "Анонимные стикеры",
        "t_stickers_desc": "Отправка стикеров без привязки к исходному стикерпаку",
        "t_names_title": "Локальные имена",
        "t_names_desc": "Локальные имена контактов, групп и каналов",
        "t_messages_title": "Редактор сообщений",
        "t_messages_desc": "Локальное изменение текста, времени и удаление сообщений",
        "t_security_title": "Безопасность",
        "t_security_desc": "Защита от фишинга и трекеров (ленивый mmap-индекс / Lite)",
        "t_bot_login_title": "Bot Login",
        "t_bot_login_desc": "Вход в аккаунт бота по API-токену (нативный DEX)",
        "t_player_title": "Vanilla Player",
        "t_player_desc": "Включает стандартный плеер Telegram везде в exteraGram 13.4.6",
        "t_translate_title": "PSTranslate",
        "t_translate_desc": "Автоперевод настроек плагинов (Bing + Google с кэшем)",

        # Badge sheet strings: Custom, Epic, exteraGram & Cherrygram stay English per spec!
        "cb_arrow_label": "Стрелка",
        "cb_custom_label": "Custom",
        "cb_etg_dev_label": "Dev",
        "cb_cherry_std_label": "Classic",
        "cb_cherry_epic_label": "Epic",
        "cb_cherry_dev_label": "Dev",
        "cb_supports_both": "{name} поддерживает:\nexteraGram & Cherrygram",
        "cb_supports_cherry": "{name} поддерживает Cherrygram",
        "cb_supports_etg": "{name} поддерживает exteraGram",
        "cb_perks_btn": "Поддержавшие получают",
        "cb_how_to_get": "Как получить",
        "cb_donate": "Сделать пожертвование",
        "cb_details": "Подробнее",
        "cb_perks_body": (
            "exteraGram\n"
            "• Значок стрелки рядом с именем (#{etg_num})\n"
            "• Поддержка разработки exteraGram\n\n"
            "Cherrygram\n"
            "• Значок {cherry_tier} (#{cherry_num})\n"
            "• Бонусы донатеров Cherrygram"
        ),
        "cb_howto_body": (
            "Custom бейдж exteraGram выдаётся за поддержку от $50.\n"
            "Epic бейдж Cherrygram — за поддержку маркетплейса Cherrygram.\n"
            "Оба бейджа отображаются вместе без скрытия кастомной иконки."
        ),
        "cb_howto_custom_only": (
            "Custom бейдж exteraGram выдаётся за поддержку от $50.\n"
            "Можно выбрать любой анимированный эмодзи и подпись."
        ),
        "gh_up_to_date": "Актуальная версия (v{ver})",
        "gh_update_found": "Есть обновления: {n}",
        "gh_err": "Ошибка GitHub: {err}",
        "dock_catalog": "Каталог",
        "dock_updates": "+{n} обновл.",
        "dock_search_hint": "Поиск твиков…",
        "dock_select_all": "Все",
        "dock_clear_all": "Снять",
        "set_ui_group": "Интерфейс и физика",
        "set_anim_title": "Анимации",
        "set_anim_expressive": "Expressive",
        "set_anim_fast": "Быстрые",
        "set_anim_min": "Минимум",
        "set_elastic_title": "Упругий overscroll (End)",
        "set_elastic_sub": "Нижняя плашка End при прокрутке ниже списка",
        "set_compact_title": "Компактные карточки",
        "set_compact_sub": "Скрыть описания и уменьшить отступы",
        "set_auto_check_title": "Автопроверка обновлений",
        "set_auto_check_sub": "Тихо обновлять каталог не чаще раза в час",
        "set_clear_cache": "Очистить кэш каталога",
        "set_clear_cache_sub": "Удалить catalog_cache.json и загрузить с GitHub",
        "set_cache_cleared": "Кэш каталога очищен",
        "set_debug_title": "Подробные логи (Debug)",
        "set_debug_sub": "Детальная диагностика модулей в Logcat",
        "set_tel_group": "Телеметрия и нагрузка",
        "set_about_group": "О плагине",
        "overscroll_catalog": "Каталог",
        "overscroll_to_settings": "К настройкам",
        "overscroll_list": "Список",
        "overscroll_end": "End",
        "overscroll_top_ceiling": "@ylway",
        "upd_all_none": "Все твики актуальны",
        "upd_all_loader": "Все твики актуальны (доступен лоадер v{ver})",
        "upd_all_progress": "Обновляю твики ({n})…",
        "upd_all_done": "Обновлено твиков: {k}",
        "upd_all_done_err": "Обновлено: {k}, ошибок: {e}",
    },
}


def tr(key: str, **kwargs) -> str:
    lang = get_lang()
    tbl = STRINGS.get(lang, STRINGS["en"])
    val = tbl.get(key, STRINGS["en"].get(key, key))
    if isinstance(val, str) and kwargs:
        try:
            return val.format(**kwargs)
        except Exception:
            return val
    return val

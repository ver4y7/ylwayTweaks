# -*- coding: utf-8 -*-
"""
Localization bridge for yiway_tweaks.
Uses exteraGram's LocaleController current language with clean fallback.
Brand name 'yiway_tweaks' and author '@ylway' stay untouched in all locales.
"""
from java.util import Locale


def get_lang() -> str:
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


STRINGS = {
    "ru": {
        "brand_sub": "Версия {ver} • Включено твиков: {on}/{total} • ETG 13.4.6",
        "btn_diag": "Диагностика",
        "btn_github": "GitHub / Обновления",
        "btn_backup": "Бэкап настроек",
        "btn_reset": "Сбросить настройки",
        "sec_bg": "Фон и производительность",
        "sec_ui": "Интерфейс и значки",
        "sec_tools": "Инструменты и защита",
        "saved": "Сохранено",
        "applied": "Применено мгновенно",
        "error_mod": "Ошибка твика {name}: {err}",
        "close": "Закрыть",
        "ok": "ОК",
        "cancel": "Отмена",
        "open_settings": "Открыть настройки",
        "export_done": "Экспортировано: {path}",
        "reset_done": "Настройки сброшены",
        "restart_hint": "Перезапусти exteraGram для полного применения хука",

        # Tweak cards (title + description)
        "t_async_title": "Async (Фоновый движок)",
        "t_async_desc": "Не даёт системе и Doze рвать сокеты, умная очистка RAM без System.gc()",
        "t_dkta_title": "Don't kill the download",
        "t_dkta_desc": "Не отменяет загрузку файлов при выходе из чата и сворачивании",
        "t_fservice_title": "Foreground Service",
        "t_fservice_desc": "Удержание процесса уведомлением на Android 8–16, аптайм и стоп загрузок",
        "t_exterium_title": "Exterium Reborn",
        "t_exterium_desc": "Безопасная гибернация плагинов в фоне с защитой от крашей",
        "t_cherry_title": "Cherry Badges",
        "t_cherry_desc": "Значки Cherrygram + уровни, 3D-окно, кастом $50 бейджи и счётчик в профиле",
        "t_export_title": "Плагин экспорт",
        "t_export_desc": "Экспорт/импорт .plugin, .elyx и .eaf вместе с настройками и данными папок",
        "t_shortcuts_title": "Ярлыки",
        "t_shortcuts_desc": "Быстрые ярлыки на рабочий стол для плагинов и их функций",
        "t_anon_title": "Анонимус стикерс",
        "t_anon_desc": "Отправка стикеров без привязки к исходному стикерпаку",
        "t_marquee_title": "Эффект marquee",
        "t_marquee_desc": "Плавная бегущая строка для длинных заголовков и имён",
        "t_photo_title": "Фото",
        "t_photo_desc": "HiRez HD 4080px + Google Photo Picker в меню вложений (ленивая загрузка)",
        "t_local_name_title": "Локал нейм",
        "t_local_name_desc": "Локальные имена контактов, групп и каналов (только на твоём устройстве)",
        "t_msg_editor_title": "МСГ эдитор",
        "t_msg_editor_desc": "Локальное редактирование текста, времени и удаление сообщений",
        "t_pill_title": "Пилл",
        "t_pill_desc": "Перенос Pill Stack из строки поиска в шапку главного экрана",
        "t_tdesktop_title": "ТDesktop",
        "t_tdesktop_desc": "Время захода в стиле TDesktop (плюс встроенный тумблер ETG 13.4.6)",
        "t_zwy_title": "Zwy Tweaks",
        "t_zwy_desc": "CompactPlugins + Material 3 список настроек без зависимости от ZwyLib",
        "t_link_guard_title": "Link Guard",
        "t_link_guard_desc": "Проверка ссылок на фишинг и трекеры (ленивый mmap-индекс / Блум-фильтр)",

        # Cherry Badges sheet strings
        "cb_arrow_label": "Стрелка",
        "cb_cherry_label": "Вишня",
        "cb_cherry_epic_label": "Вишня (Epic)",
        "cb_cherry_dev_label": "Cherry Dev",
        "cb_custom_label": "Кастом",
        "cb_supports_both": "{name} поддерживает:\nэкстераграм и чериграм",
        "cb_supports_cherry": "{name} поддерживает:\nCherrygram",
        "cb_supports_etg": "{name} поддерживает:\nexteraGram",
        "cb_perks_btn": "Поддержавшие получают",
        "cb_how_to_get": "Как получить",
        "cb_donate": "Сделать пожертвование",
        "cb_details": "Подробнее",
        "cb_perks_title": "Что получают поддержавшие",
        "cb_perks_body": (
            "exteraGram:\n"
            "• Уникальная стрелка рядом с именем и номер #{etg_num}\n"
            "• Поддержка разработки клиента\n\n"
            "Cherrygram:\n"
            "• Значок вишни ({cherry_tier}) и номер #{cherry_num}\n"
            "• Доступ к бонусам донатеров Cherrygram"
        ),
        "cb_howto_body": (
            "Кастомный бейдж exteraGram выдаётся за поддержку от $50.\n"
            "Значок Cherrygram — за поддержку проекта Cherrygram.\n"
            "В yiway_tweaks оба бейджа отображаются вместе без потери кастомной иконки."
        ),

        # GitHub / repo page
        "gh_title": "GitHub и обновления",
        "gh_mode": "Источник модулей",
        "gh_mode_opts": ["Локально (встроено)", "GitHub репозиторий"],
        "gh_repo_owner": "Владелец GitHub (логин)",
        "gh_repo_name": "Имя репозитория",
        "gh_check_btn": "Проверить обновления",
        "gh_not_configured": "Укажи логин GitHub в настройках (пока работает локальный режим).",
        "gh_up_to_date": "У тебя актуальная версия ({ver})",
        "gh_update_found": "Доступна новая версия: {ver}!",
        "gh_err": "Ошибка проверки: {err}",
    },
    "en": {
        "brand_sub": "Version {ver} • Active tweaks: {on}/{total} • ETG 13.4.6",
        "btn_diag": "Diagnostics",
        "btn_github": "GitHub / Updates",
        "btn_backup": "Backup settings",
        "btn_reset": "Reset settings",
        "sec_bg": "Background & Performance",
        "sec_ui": "UI & Badges",
        "sec_tools": "Tools & Security",
        "saved": "Saved",
        "applied": "Applied instantly",
        "error_mod": "Tweak {name} error: {err}",
        "close": "Close",
        "ok": "OK",
        "cancel": "Cancel",
        "open_settings": "Open settings",
        "export_done": "Exported: {path}",
        "reset_done": "Settings reset",
        "restart_hint": "Restart exteraGram to fully apply this hook",

        "t_async_title": "Async (Background Engine)",
        "t_async_desc": "Keeps sockets alive through Doze, gentle RAM trim without System.gc()",
        "t_dkta_title": "Don't kill the download",
        "t_dkta_desc": "Continues file downloads when leaving chats or minimizing",
        "t_fservice_title": "Foreground Service",
        "t_fservice_desc": "Android 8–16 ongoing notification, uptime counter & stop downloads",
        "t_exterium_title": "Exterium Reborn",
        "t_exterium_desc": "Safe background plugin hibernation with crash recovery",
        "t_cherry_title": "Cherry Badges",
        "t_cherry_desc": "Cherrygram badges + tiers, 3D sheet, $50 custom badges & profile counter",
        "t_export_title": "Plugin Export",
        "t_export_desc": "Export/import .plugin, .elyx & .eaf including settings and data folders",
        "t_shortcuts_title": "Shortcuts",
        "t_shortcuts_desc": "Home screen shortcuts for plugins and their settings",
        "t_anon_title": "Anonymous Stickers",
        "t_anon_desc": "Sends stickers without linking to the source sticker pack",
        "t_marquee_title": "Marquee Effect",
        "t_marquee_desc": "Smooth scrolling text for long titles and profile names",
        "t_photo_title": "Photo",
        "t_photo_desc": "HiRez HD 4080px + lazy Google Photo Picker in attachment menu",
        "t_local_name_title": "Local Name",
        "t_local_name_desc": "Local display names for contacts, groups, and channels",
        "t_msg_editor_title": "MSG Editor",
        "t_msg_editor_desc": "Local message text, timestamp editing, and local delete",
        "t_pill_title": "Pill",
        "t_pill_desc": "Moves Pill Stack from search bar into main header",
        "t_tdesktop_title": "TDesktop",
        "t_tdesktop_desc": "TDesktop-style last seen (with native ETG 13.4.6 toggle)",
        "t_zwy_title": "Zwy Tweaks",
        "t_zwy_desc": "CompactPlugins + Material 3 settings list without ZwyLib dependency",
        "t_link_guard_title": "Link Guard",
        "t_link_guard_desc": "Phishing & tracker link protection (lazy mmap index / Bloom filter)",

        "cb_arrow_label": "Arrow",
        "cb_cherry_label": "Cherry",
        "cb_cherry_epic_label": "Cherry (Epic)",
        "cb_cherry_dev_label": "Cherry Dev",
        "cb_custom_label": "Custom",
        "cb_supports_both": "{name} supports:\nexteraGram and Cherrygram",
        "cb_supports_cherry": "{name} supports:\nCherrygram",
        "cb_supports_etg": "{name} supports:\nexteraGram",
        "cb_perks_btn": "Supporters receive",
        "cb_how_to_get": "How to get",
        "cb_donate": "Make a donation",
        "cb_details": "Details",
        "cb_perks_title": "Supporter perks",
        "cb_perks_body": (
            "exteraGram:\n"
            "• Unique supporter arrow next to name (#{etg_num})\n"
            "• Supports exteraGram development\n\n"
            "Cherrygram:\n"
            "• Cherry badge ({cherry_tier}) #{cherry_num}\n"
            "• Cherrygram donor perks"
        ),
        "cb_howto_body": (
            "Custom exteraGram badge is granted for supporting $50+.\n"
            "Cherrygram badge is granted for supporting Cherrygram.\n"
            "yiway_tweaks keeps both badges visible without losing custom icons."
        ),

        "gh_title": "GitHub & Updates",
        "gh_mode": "Module source",
        "gh_mode_opts": ["Local (bundled)", "GitHub repository"],
        "gh_repo_owner": "GitHub owner (username)",
        "gh_repo_name": "Repository name",
        "gh_check_btn": "Check updates",
        "gh_not_configured": "Set your GitHub username first (running in local mode).",
        "gh_up_to_date": "You are up to date ({ver})",
        "gh_update_found": "New version available: {ver}!",
        "gh_err": "Check failed: {err}",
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

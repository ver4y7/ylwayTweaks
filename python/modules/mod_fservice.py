# -*- coding: utf-8 -*-
"""Foreground Service tweak sharing YiwayServiceManager (no duplicate notifications!)."""
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue
from ui.alert import AlertDialogBuilder

from ..i18n import get_lang, tr
from . import mod_async

MOD_ID = "fservice"
ENABLED_KEY = "mod_fservice_enabled"
SECTION = "bg"
TITLE_KEY = "t_fservice_title"
DESC_KEY = "t_fservice_desc"


def get_status_badge(ctx) -> str:
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    if svc is None or not ctx.config.get_bool(ENABLED_KEY, True):
        return ""
    try:
        if bool(svc.isEngineRunning()):
            return str(svc.getFormattedUptime())[:5]
    except Exception:
        pass
    return ""


def enable(ctx):
    svc = mod_async.sync_config(ctx)
    if svc is not None:
        run_on_queue(lambda: svc.startEngine(ctx.get_app_context()), GLOBAL_QUEUE, 1500)


def disable(ctx):
    mod_async.sync_config(ctx)


def on_unload(ctx):
    pass


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
    _sync = lambda _v=None: mod_async.sync_config(ctx)

    uptime_str = str(svc.getFormattedUptime()) if svc else "—"
    timeouts = int(svc.getTimeoutCount()) if svc else 0
    kills = int(svc.getUnexpectedKillCount()) if svc else 0

    sheet.new_group("Уведомление и аптайм" if ru else "Notification & Uptime")
    sheet.add_info(
        "Текущий статус" if ru else "Live status",
        (f"Аптайм: {uptime_str}\nFGS таймаутов (API 35+): {timeouts}\nНеожиданных остановок: {kills}")
        if ru else
        (f"Uptime: {uptime_str}\nFGS timeouts (API 35+): {timeouts}\nUnexpected stops: {kills}")
    )
    sheet.add_switch(
        "fservice_track_uptime",
        "Считать аптайм сервиса" if ru else "Track service uptime",
        default=True,
        on_change=_sync,
    )
    sheet.add_switch(
        "fservice_live_notif",
        "Живой статус в уведомлении" if ru else "Live status in notification",
        "Показывает загрузки и время работы" if ru else "Shows active downloads and uptime",
        default=True,
        on_change=_sync,
    )
    sheet.add_switch(
        "fservice_stop_btn",
        "Кнопка «Стоп загрузки» в шторке" if ru else "'Stop downloads' button in shade",
        default=True,
        on_change=_sync,
    )
    sheet.new_group("Общий движок" if ru else "Shared Engine")
    sheet.add_info(
        "Без дублей" if ru else "Zero duplicates",
        "Использует единый сервис вместе с Async — в шторке всегда максимум одно уведомление."
        if ru else
        "Shares the same foreground service with Async — at most one notification ever.",
    )

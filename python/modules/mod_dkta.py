# -*- coding: utf-8 -*-
"""Don't kill the download (DKTA v2) powered by YiwayDownloadController."""
from android_utils import log, run_on_ui_thread
from base_plugin import MenuItemData, MenuItemType, MethodHook
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue
from hook_utils import find_class
from ui.bulletin import BulletinHelper

from ..i18n import get_lang

MOD_ID = "dkta"
ENABLED_KEY = "mod_dkta_enabled"
SECTION = "bg"
TITLE_KEY = "t_dkta_title"
DESC_KEY = "t_dkta_desc"

MIN_SIZES = [0, 1024 * 1024, 5 * 1024 * 1024, 15 * 1024 * 1024]

_hooks = []
_menu_ids = []


class _PriorityHook(MethodHook):
    def __init__(self, ctrl):
        self.ctrl = ctrl

    def before_hooked_method(self, param):
        try:
            if self.ctrl.shouldBlockPriorityChange(param.args):
                param.setResult(None)
        except Exception:
            pass


class _CancelLoadHook(MethodHook):
    def __init__(self, ctrl):
        self.ctrl = ctrl

    def before_hooked_method(self, param):
        try:
            self.ctrl.onCancelLoadFileEnter()
        except Exception:
            pass

    def after_hooked_method(self, param):
        try:
            self.ctrl.onCancelLoadFileExit()
        except Exception:
            pass


class _CancelOpHook(MethodHook):
    def __init__(self, ctrl):
        self.ctrl = ctrl

    def before_hooked_method(self, param):
        try:
            if self.ctrl.shouldBlockCancel(param.thisObject):
                param.setResult(None)
        except Exception:
            pass


def _sync_cfg(ctx):
    ctrl = ctx.get_java_class("com.ylway.tweaks.YiwayDownloadController")
    if ctrl is None:
        return None
    idx = max(0, min(len(MIN_SIZES) - 1, ctx.config.get_int("dkta_min_size_idx", 1)))
    ctrl.configure(
        ctx.config.get_bool(ENABLED_KEY, True),
        ctx.config.get_bool("dkta_keep_priority", True),
        ctx.config.get_bool("dkta_ignore_previews", True),
        ctx.config.get_bool("dkta_respect_cancel", True),
        int(MIN_SIZES[idx]),
    )
    return ctrl


def _stop_all(ctx):
    ctrl = ctx.get_java_class("com.ylway.tweaks.YiwayDownloadController")
    if ctrl is None:
        return
    def _run():
        n = int(ctrl.forceCancelAllDownloads())
        svc = ctx.get_java_class("com.ylway.tweaks.YiwayServiceManager")
        if svc is not None:
            svc.refreshNotification(True)
        ru = get_lang() == "ru"
        msg = (f"Остановлено загрузок: {n}" if n > 0 else "Активных загрузок нет") if ru else (
            f"Stopped downloads: {n}" if n > 0 else "No active downloads"
        )
        run_on_ui_thread(lambda: BulletinHelper.show_info(msg, get_last_fragment()))
    run_on_queue(_run, GLOBAL_QUEUE, 0)


def get_status_badge(ctx) -> str:
    return ""


def enable(ctx):
    ctrl = _sync_cfg(ctx)
    if ctrl is None:
        return
    if not _hooks:
        fl = find_class("org.telegram.messenger.FileLoader")
        fo = find_class("org.telegram.messenger.FileLoadOperation")
        if fl:
            for mn, hk in (("changePriority", _PriorityHook(ctrl)), ("cancelLoadFile", _CancelLoadHook(ctrl))):
                r = ctx.plugin.hook_all_methods(fl, mn, hk)
                if r:
                    _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
        if fo:
            r = ctx.plugin.hook_all_methods(fo, "cancel", _CancelOpHook(ctrl))
            if r:
                _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    if not _menu_ids:
        ru = get_lang() == "ru"
        label = "Стоп все загрузки" if ru else "Stop all downloads"
        for enum_name, mid in (("CHAT_ACTION_MENU", "yiway_stop_dl_chat"), ("DRAWER_MENU", "yiway_stop_dl_drawer")):
            mt = getattr(MenuItemType, enum_name, None)
            if mt is None:
                continue
            try:
                ctx.plugin.add_menu_item(MenuItemData(menu_type=mt, text=label, on_click=lambda _c: _stop_all(ctx), item_id=mid, icon="msg_cancel"))
                _menu_ids.append(mid)
            except Exception as e:
                log(f"[yiway_tweaks:dkta] menu warn: {e}")


def disable(ctx):
    _sync_cfg(ctx)
    for mid in list(_menu_ids):
        try:
            ctx.plugin.remove_menu_item(mid)
        except Exception:
            pass
    _menu_ids.clear()


def on_unload(ctx):
    disable(ctx)
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    _sync = lambda _v=None: _sync_cfg(ctx)

    sheet.new_group("Защита загрузок" if ru else "Download Protection")
    sheet.add_switch(
        "dkta_keep_priority",
        "Удерживать приоритет" if ru else "Keep priority",
        "Не понижает приоритет активных файлов в фоне" if ru else "Prevents lowering priority in background",
        default=True,
        on_change=_sync,
    )
    sheet.add_switch(
        "dkta_ignore_previews",
        "Умный фильтр превью и стикеров" if ru else "Smart preview filter",
        "Разрешает отменять миниатюры и стикеры при скролле" if ru else "Lets thumbnails & stickers cancel normally",
        default=True,
        on_change=_sync,
    )
    sheet.add_switch(
        "dkta_respect_cancel",
        "Уважать ручную отмену" if ru else "Respect manual cancel",
        "Пропускает отмену, если ты нажал крестик" if ru else "Allows cancelling when you tap X",
        default=True,
        on_change=_sync,
    )
    sheet.add_selector(
        "dkta_min_size_idx",
        "Защищать файлы крупнее" if ru else "Protect files larger than",
        ["Все", "> 1 МБ", "> 5 МБ", "> 15 МБ"] if ru else ["All", "> 1 MB", "> 5 MB", "> 15 MB"],
        default=1,
        on_change=_sync,
    )
    sheet.new_group()
    sheet.add_action(
        "Остановить все загрузки" if ru else "Stop all downloads",
        "Принудительно сбрасывает активные и зависшие загрузки" if ru else "Force-cancels all active downloads",
        on_click=lambda: _stop_all(ctx),
        danger=True,
    )

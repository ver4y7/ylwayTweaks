# -*- coding: utf-8 -*-
"""
Download (DKTA v2) powered by YiwayDownloadController.
v0.1 for ylwayTweaks Store.
"""
from android_utils import log, run_on_ui_thread
from base_plugin import MenuItemData, MenuItemType, MethodHook
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue
from hook_utils import find_class
from ui.bulletin import BulletinHelper

MOD_ID = "download"
ENABLED_KEY = "mod_download_enabled"
SECTION = "bg"
TITLE_KEY = "t_download_title"
DESC_KEY = "t_download_desc"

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
    idx = max(0, min(len(MIN_SIZES) - 1, ctx.config.get_int("dl_min_size_idx", 1)))
    ctrl.configure(
        ctx.config.get_bool(ENABLED_KEY, True),
        ctx.config.get_bool("dl_keep_priority", True),
        ctx.config.get_bool("dl_ignore_previews", True),
        ctx.config.get_bool("dl_respect_cancel", True),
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
        ru = ctx.get_lang() == "ru"
        msg = (f"Остановлено загрузок: {n}" if n > 0 else "Активных загрузок нет") if ru else (
            f"Stopped downloads: {n}" if n > 0 else "No active downloads"
        )
        run_on_ui_thread(lambda: BulletinHelper.show_info(msg, get_last_fragment()))
    run_on_queue(_run, GLOBAL_QUEUE, 0)


def get_status_badge(ctx) -> str:
    ctrl = ctx.get_java_class("com.ylway.tweaks.YiwayDownloadController")
    if ctrl is None or not ctx.config.get_bool(ENABLED_KEY, True):
        return ""
    try:
        n = int(ctrl.getActiveDownloadCount())
        return str(n) if n > 0 else ""
    except Exception:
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
        ru = ctx.get_lang() == "ru"
        label = "Стоп все загрузки" if ru else "Stop all downloads"
        for enum_name, mid in (("CHAT_ACTION_MENU", "ylway_stop_dl_chat"), ("DRAWER_MENU", "ylway_stop_dl_drawer")):
            mt = getattr(MenuItemType, enum_name, None)
            if mt is None:
                continue
            try:
                ctx.plugin.add_menu_item(MenuItemData(menu_type=mt, text=label, on_click=lambda _c: _stop_all(ctx), item_id=mid, icon="msg_cancel"))
                _menu_ids.append(mid)
            except Exception as e:
                log(f"[ylwayTweaks:download] menu warn: {e}")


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
    ru = ctx.get_lang() == "ru"
    ctrl = ctx.get_java_class("com.ylway.tweaks.YiwayDownloadController")
    _sync = lambda _v=None: _sync_cfg(ctx)

    sheet.new_group("Защита загрузок" if ru else "Download Protection")
    sheet.add_info(
        "",
        "",
        live_body_fn=lambda: (
            (f"Активных загрузок: {int(ctrl.getActiveDownloadCount())}" if ru else f"Active downloads: {int(ctrl.getActiveDownloadCount())}")
            if ctrl else "—"
        ),
    )
    sheet.add_switch("dl_keep_priority", "Удерживать приоритет" if ru else "Keep priority", "Не понижает приоритет в фоне" if ru else "Prevents lowering priority in background", default=True, on_change=_sync)
    sheet.add_switch("dl_ignore_previews", "Фильтр превью и стикеров" if ru else "Smart preview filter", "Разрешает отменять миниатюры при скролле" if ru else "Lets thumbnails cancel normally", default=True, on_change=_sync)
    sheet.add_switch("dl_respect_cancel", "Уважать ручную отмену" if ru else "Respect manual cancel", "Пропускает отмену по крестику" if ru else "Allows cancelling when you tap X", default=True, on_change=_sync)
    sheet.add_selector("dl_min_size_idx", "Защищать файлы крупнее" if ru else "Protect files larger than", ["Все", "> 1 МБ", "> 5 МБ", "> 15 МБ"] if ru else ["All", "> 1 MB", "> 5 MB", "> 15 MB"], default=1, on_change=_sync)

    sheet.new_group()
    sheet.add_action(
        "Остановить все загрузки" if ru else "Stop all downloads",
        "Принудительно сбрасывает активные загрузки" if ru else "Force-cancels all active downloads",
        on_click=lambda: _stop_all(ctx),
        danger=True,
    )

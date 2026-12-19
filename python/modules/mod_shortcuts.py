# -*- coding: utf-8 -*-
"""Ярлыки (Shortcuts — создание ярлыков на рабочий стол для плагинов и их настроек)."""
from android.app import AlertDialog as AndroidAlertDialog
from android.content import DialogInterface, Intent
from android.content.pm import ShortcutInfo, ShortcutManager
from android.graphics.drawable import Icon
from android.net import Uri
from android.os import Build
from android_utils import log
from client_utils import get_last_fragment
from com.exteragram.messenger.plugins import PluginsController
from java import dynamic_proxy, jarray
from org.telegram.messenger import ApplicationLoader, R
from ui.bulletin import BulletinHelper

from ..i18n import get_lang, tr

MOD_ID = "shortcuts"
ENABLED_KEY = "mod_shortcuts_enabled"
SECTION = "tools"
TITLE_KEY = "t_shortcuts_title"
DESC_KEY = "t_shortcuts_desc"


def _pin_shortcut(pid: str, title: str):
    if Build.VERSION.SDK_INT < 26:
        return False
    try:
        ctx = ApplicationLoader.applicationContext
        sm = ctx.getSystemService(ShortcutManager)
        if sm is None or not sm.isRequestPinShortcutSupported():
            return False
        intent = Intent(Intent.ACTION_VIEW, Uri.parse(f"tg://exteragram/plugins?id={pid}"))
        intent.setPackage(ctx.getPackageName())
        icon = Icon.createWithResource(ctx, R.mipmap.ic_launcher)
        info = ShortcutInfo.Builder(ctx, f"yiway_sc_{pid}").setShortLabel(title[:24]).setLongLabel(title).setIcon(icon).setIntent(intent).build()
        return bool(sm.requestPinShortcut(info, None))
    except Exception as e:
        log(f"[yiway_tweaks:shortcuts] pin err: {e}")
        return False


def _open_plugin_picker(ctx):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = get_lang() == "ru"
    try:
        ctrl = PluginsController.getInstance()
        pmap = ctrl.plugins
        keys = pmap.keySet().toArray()
        items = []
        for k in keys:
            pid = str(k)
            p_obj = pmap.get(k)
            name = str(p_obj.getName()) if (p_obj and hasattr(p_obj, "getName")) else pid
            items.append((pid, name))
        items.sort(key=lambda x: x[1].lower())
        labels = [f"{name} ({pid})" for pid, name in items]

        class _Pick(dynamic_proxy(DialogInterface.OnClickListener)):
            def onClick(self, d, which):
                pid, name = items[int(which)]
                ok = _pin_shortcut(pid, name)
                if ok:
                    BulletinHelper.show_success(f"Ярлык: {name}" if ru else f"Pinned: {name}", frag)
                else:
                    BulletinHelper.show_error("Лаунчер не поддержал ярлык" if ru else "Shortcut not supported", frag)

        b = AndroidAlertDialog.Builder(act)
        b.setTitle("Создать ярлык" if ru else "Create shortcut")
        b.setItems(jarray("java.lang.CharSequence")(labels), _Pick())
        b.setNegativeButton(tr("cancel"), None)
        b.show()
    except Exception as e:
        log(f"[yiway_tweaks:shortcuts] picker err: {e}")


def get_status_badge(ctx) -> str:
    return ""


def enable(ctx):
    pass


def disable(ctx):
    pass


def on_unload(ctx):
    pass


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    sheet.new_group("Ярлыки на рабочий стол" if ru else "Home Screen Shortcuts")
    sheet.add_action(
        "Добавить ярлык плагина" if ru else "Pin plugin shortcut",
        "Создаёт иконку для быстрого входа в настройки плагина" if ru else "Pins a shortcut to open plugin settings directly",
        on_click=lambda: _open_plugin_picker(ctx),
        accent=True,
    )
    sheet.add_action(
        "Ярлык на yiway_tweaks" if ru else "Pin yiway_tweaks shortcut",
        on_click=lambda: _pin_shortcut("yiway_tweaks", "yiway_tweaks"),
    )

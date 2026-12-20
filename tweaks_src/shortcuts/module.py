# -*- coding: utf-8 -*-
"""
Shortcuts (native ShortcutManager via YiwayNativeTweaks DEX).
v0.1 for ylwayTweaks Store.
"""
from android.webkit import ValueCallback
from android_utils import log
from client_utils import get_last_fragment
from com.exteragram.messenger.plugins import PluginsController
from java import dynamic_proxy, jarray, jclass
from org.telegram.messenger import ApplicationLoader
from ui.bulletin import BulletinHelper

MOD_ID = "shortcuts"
ENABLED_KEY = "mod_shortcuts_enabled"
SECTION = "tools"
TITLE_KEY = "t_shortcuts_title"
DESC_KEY = "t_shortcuts_desc"

_REFS = []


def _pin(ctx, pid: str, name: str):
    frag = get_last_fragment()
    nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
    app = ApplicationLoader.applicationContext
    ru = ctx.get_lang() == "ru"
    if nt is None or app is None:
        return
    ok = bool(nt.pinPluginShortcut(app, str(pid), str(name)))
    if ok:
        BulletinHelper.show_success(f"Ярлык: {name}" if ru else f"Pinned: {name}", frag)
    else:
        BulletinHelper.show_error("Лаунчер не поддержал ярлык" if ru else "Launcher rejected shortcut", frag)


def _open_plugin_picker(ctx):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    nt = ctx.get_java_class("com.ylway.tweaks.YiwayNativeTweaks")
    if act is None or nt is None:
        return
    ru = ctx.get_lang() == "ru"
    try:
        pmap = PluginsController.getInstance().plugins
        items = []
        for k in pmap.keySet().toArray():
            pid = str(k)
            p_obj = pmap.get(k)
            name = str(p_obj.getName()) if (p_obj and hasattr(p_obj, "getName")) else pid
            items.append((pid, name))
        items.sort(key=lambda x: x[1].lower())
        labels = [f"{name} ({pid})" for pid, name in items]

        class _Pick(dynamic_proxy(ValueCallback)):
            def onReceiveValue(self, idx):
                pid, name = items[int(idx)]
                _pin(ctx, pid, name)

        cb = _Pick()
        _REFS.append(cb)
        nt.showPickerDialog(
            act,
            "Создать ярлык" if ru else "Create shortcut",
            jarray(jclass("java.lang.String"))(labels),
            ctx.tr("cancel"),
            cb,
        )
    except Exception as e:
        log(f"[ylwayTweaks:shortcuts] picker err: {e}")


def get_status_badge(ctx) -> str:
    return ""


def enable(ctx):
    pass


def disable(ctx):
    pass


def on_unload(ctx):
    pass


def build_settings(ctx, sheet):
    ru = ctx.get_lang() == "ru"
    sheet.new_group("Ярлыки на рабочий стол" if ru else "Home Screen Shortcuts")
    sheet.add_action(
        "Добавить ярлык плагина" if ru else "Pin plugin shortcut",
        "Создаёт иконку для быстрого входа в настройки плагина" if ru else "Pins a shortcut to open plugin settings directly",
        on_click=lambda: _open_plugin_picker(ctx),
        accent=True,
    )
    sheet.add_action(
        "Ярлык на ylwayTweaks" if ru else "Pin ylwayTweaks shortcut",
        on_click=lambda: _pin(ctx, "ylwayTweaks", "ylwayTweaks"),
    )

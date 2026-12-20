# -*- coding: utf-8 -*-
"""
Bot Login — native DEX tweak (BotLoginCore from botlogin.dex).
v0.1 for ylwayTweaks Store.
"""
from android_utils import log, run_on_ui_thread
from client_utils import get_last_fragment
from ui.bulletin import BulletinHelper

MOD_ID = "bot_login"
ENABLED_KEY = "mod_bot_login_enabled"
SECTION = "tools"
TITLE_KEY = "t_bot_login_title"
DESC_KEY = "t_bot_login_desc"

ENTRY_CLASS = "com.extera.plugins.botlogin.BotLoginCore"

# Keep Class reference reachable after unload() — ART/JIT can retain trampolines into DEX code.
_cls = [None]
_loaded = [False]


def _invoke_core(method_name: str, *args):
    entry = _cls[0]
    if entry is None:
        raise RuntimeError("BotLoginCore class is not loaded")
    matches = []
    for method in entry.getDeclaredMethods():
        if str(method.getName()) != method_name or len(method.getParameterTypes()) != len(args):
            continue
        method.setAccessible(True)
        matches.append(method)
    if len(matches) != 1:
        raise RuntimeError(f"core method lookup failed: {method_name}/{len(args)} (found {len(matches)})")
    return matches[0].invoke(None, *args)


def _ensure_loaded(ctx) -> bool:
    if _loaded[0] and _cls[0] is not None:
        return True
    try:
        if _cls[0] is None:
            cl = ctx.load_bundled_dex("botlogin.dex")
            if cl is None:
                log("[ylwayTweaks:bot_login] botlogin.dex loader returned None")
                return False
            _cls[0] = cl.loadClass(ENTRY_CLASS)
        _invoke_core("load")
        _loaded[0] = True
        log("[ylwayTweaks:bot_login] BotLoginCore loaded (native DEX)")
        return True
    except Exception as e:
        try:
            if _cls[0] is not None:
                _invoke_core("unload")
        except Exception:
            pass
        _loaded[0] = False
        log(f"[ylwayTweaks:bot_login] load err: {e}")
        return False


def _open_bot_login(ctx):
    ru = ctx.get_lang() == "ru"
    if not _ensure_loaded(ctx):
        run_on_ui_thread(lambda: BulletinHelper.show_error(
            "Не удалось загрузить Bot Login DEX" if ru else "Failed to load Bot Login DEX"
        ))
        return
    frag = get_last_fragment()
    if frag is None:
        run_on_ui_thread(lambda: BulletinHelper.show_error(
            "Нет активного экрана для входа" if ru else "No active screen to open Bot Login"
        ))
        return
    try:
        _invoke_core("openBotLogin", frag)
    except Exception as e:
        log(f"[ylwayTweaks:bot_login] openBotLogin err: {e}")
        run_on_ui_thread(lambda: BulletinHelper.show_error(f"Bot Login: {e}", frag))


def get_status_badge(ctx) -> str:
    return "DEX" if _loaded[0] else ""


def enable(ctx):
    _ensure_loaded(ctx)


def disable(ctx):
    if _cls[0] is not None and _loaded[0]:
        try:
            _invoke_core("unload")
        except Exception as e:
            log(f"[ylwayTweaks:bot_login] unload err: {e}")
    _loaded[0] = False


def on_unload(ctx):
    disable(ctx)


def build_settings(ctx, sheet):
    ru = ctx.get_lang() == "ru"
    sheet.new_group("Вход в бота" if ru else "Bot Authentication")
    sheet.add_action(
        "Войти как бот" if ru else "Log in as bot",
        "Открывает диалог входа по API-токену от @BotFather" if ru else "Opens bot token sign-in dialog (@BotFather token)",
        on_click=lambda: _open_bot_login(ctx),
        accent=True,
    )
    sheet.add_info(
        "Также доступно на экране входа: нажмите ⋮ и выберите «Log in as bot». Нативный модуль (botlogin.dex)."
        if ru
        else "Also available on the login screen: tap ⋮ and choose \"Log in as bot\". Native DEX module (botlogin.dex)."
    )

# -*- coding: utf-8 -*-
"""Анонимус стикерс — отправка стикеров без привязки к исходному стикерпаку."""
from android_utils import log
from base_plugin import MethodHook
from hook_utils import find_class
from org.telegram.tgnet import TLRPC

from ..i18n import get_lang

MOD_ID = "anon_stickers"
ENABLED_KEY = "mod_anon_stickers_enabled"
SECTION = "tools"
TITLE_KEY = "t_anon_title"
DESC_KEY = "t_anon_desc"

_hooks = []


def _strip_stickerset_attrs(document):
    if document is None or not hasattr(document, "attributes") or document.attributes is None:
        return False
    attrs = document.attributes
    removed = False
    try:
        i = attrs.size() - 1
        while i >= 0:
            a = attrs.get(i)
            cname = a.getClass().getSimpleName() if a else ""
            if "Sticker" in cname and hasattr(a, "stickerset"):
                # Detach source stickerset reference safely
                a.stickerset = TLRPC.TL_inputStickerSetEmpty()
                removed = True
            i -= 1
    except Exception:
        pass
    return removed


class _SendHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        try:
            if not param.args:
                return
            p = param.args[0]
            doc = getattr(p, "document", None)
            if doc is not None:
                _strip_stickerset_attrs(doc)
        except Exception:
            pass


def get_status_badge(ctx) -> str:
    return ""


def enable(ctx):
    if _hooks:
        return
    try:
        sh = find_class("org.telegram.messenger.SendMessagesHelper")
        if sh:
            for m in sh.getClass().getDeclaredMethods():
                if m.getName() == "sendMessage" and len(m.getParameterTypes()) == 1:
                    m.setAccessible(True)
                    _hooks.append(ctx.plugin.hook_method(m, _SendHook(ctx)))
    except Exception as e:
        log(f"[yiway_tweaks:anon_stickers] hook warn: {e}")


def disable(ctx):
    pass


def on_unload(ctx):
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    sheet.new_group("Анонимус стикерс" if ru else "Anonymous Stickers")
    sheet.add_info(
        "Как работает" if ru else "How it works",
        "При отправке стикера ссылка на исходный стикерпак заменяется на пустую, поэтому другие пользователи не увидят источник."
        if ru else
        "Replaces the source sticker pack reference with an empty one on send.",
    )

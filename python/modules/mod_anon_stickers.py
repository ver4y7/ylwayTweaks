# -*- coding: utf-8 -*-
"""Анонимус стикерс — отправка стикеров без привязки к исходному стикерпаку (полный порт)."""
import time

from android_utils import log
from base_plugin import MethodHook
from hook_utils import get_private_field
from java.io import File
from java.lang import Class as JClass
from org.telegram.messenger import FileLoader, MessageObject, UserConfig
from org.telegram.tgnet import TLRPC

from ylway_pkg.i18n import get_lang

MOD_ID = "anon_stickers"
ENABLED_KEY = "mod_anon_stickers_enabled"
SECTION = "tools"
TITLE_KEY = "t_anon_title"
DESC_KEY = "t_anon_desc"

_hooks = []
_download_request_times = {}
_notify_times = {}


def _get_sticker_attribute(document):
    attrs = getattr(document, "attributes", None)
    if attrs is None:
        return None
    try:
        for i in range(attrs.size()):
            attr = attrs.get(i)
            if isinstance(attr, TLRPC.TL_documentAttributeSticker):
                return attr
    except Exception:
        try:
            for attr in attrs:
                if isinstance(attr, TLRPC.TL_documentAttributeSticker):
                    return attr
        except Exception:
            return None
    return None


def _looks_like_sticker(document) -> bool:
    try:
        return bool(
            MessageObject.isStickerDocument(document)
            or MessageObject.isAnimatedStickerDocument(document, True)
            or MessageObject.isVideoSticker(document)
        )
    except Exception:
        mime_type = str(getattr(document, "mime_type", "") or "")
        return mime_type in ("image/webp", "application/x-tgsticker", "video/webm")


def _is_already_anonymous_upload(document, send_params) -> bool:
    try:
        if int(getattr(document, "access_hash", 0) or 0) != 0:
            return False
        if not getattr(send_params, "path", None):
            return False
        attr = _get_sticker_attribute(document)
        sticker_set = getattr(attr, "stickerset", None) if attr is not None else None
        return sticker_set is None or isinstance(sticker_set, TLRPC.TL_inputStickerSetEmpty)
    except Exception:
        return False


def _find_existing_sticker_file(account: int, document):
    file_loader = FileLoader.getInstance(int(account))
    candidates = []
    for force_cache in (False, True):
        try:
            fobj = file_loader.getPathToAttach(document, force_cache)
            if fobj is not None:
                candidates.append(fobj)
        except Exception:
            pass
    try:
        local_path = getattr(document, "localPath", None)
        if local_path:
            candidates.append(File(str(local_path)))
    except Exception:
        pass
    for fobj in candidates:
        try:
            if fobj is not None and fobj.exists() and fobj.length() > 0:
                return fobj
        except Exception:
            pass
    return None


def _request_download_if_needed(account: int, document, parent_object):
    try:
        doc_id = int(getattr(document, "id", 0) or 0)
        now = time.time()
        if now - float(_download_request_times.get(doc_id, 0) or 0) < 2.0:
            return
        _download_request_times[doc_id] = now
        FileLoader.getInstance(int(account)).loadFile(document, parent_object, FileLoader.PRIORITY_HIGH, 0)
    except Exception as e:
        log(f"[ylwayTweaks:anon_stickers] download request warn: {e}")


def _default_file_name(mime_type: str) -> str:
    if mime_type == "application/x-tgsticker":
        return "sticker.tgs"
    if mime_type == "video/webm":
        return "sticker.webm"
    return "sticker.webp"


def _anonymous_sticker_attribute(source_attr):
    attr = TLRPC.TL_documentAttributeSticker()
    try:
        attr.flags = int(getattr(source_attr, "flags", 0) or 0)
    except Exception:
        attr.flags = 0
    try:
        attr.alt = str(getattr(source_attr, "alt", "") or "")
    except Exception:
        attr.alt = ""
    try:
        attr.mask = bool(getattr(source_attr, "mask", False))
    except Exception:
        attr.mask = False
    try:
        attr.mask_coords = getattr(source_attr, "mask_coords", None)
    except Exception:
        pass
    attr.stickerset = TLRPC.TL_inputStickerSetEmpty()
    return attr


def _copy_safe_thumbs(source, target):
    copied = False
    try:
        thumbs = getattr(source, "thumbs", None)
        if thumbs is not None:
            for i in range(thumbs.size()):
                thumb = thumbs.get(i)
                if isinstance(thumb, TLRPC.TL_photoStrippedSize):
                    target.thumbs.add(thumb)
                    copied = True
    except Exception:
        copied = False
    if copied:
        try:
            target.flags = int(getattr(target, "flags", 0) or 0) | 1
        except Exception:
            pass


def _copy_attributes_without_pack(source, target):
    attrs = getattr(source, "attributes", None)
    if attrs is None:
        return
    has_filename = False
    try:
        iterable = [attrs.get(i) for i in range(attrs.size())]
    except Exception:
        iterable = list(attrs)
    for attr in iterable:
        if isinstance(attr, TLRPC.TL_documentAttributeSticker):
            target.attributes.add(_anonymous_sticker_attribute(attr))
        else:
            if isinstance(attr, TLRPC.TL_documentAttributeFilename):
                has_filename = True
            target.attributes.add(attr)
    if not has_filename:
        fn_attr = TLRPC.TL_documentAttributeFilename()
        fn_attr.file_name = _default_file_name(str(getattr(source, "mime_type", "") or ""))
        target.attributes.add(fn_attr)


def _clone_document_for_upload(document, local_file):
    new_doc = TLRPC.TL_document()
    new_doc.flags = 0
    new_doc.id = 0
    new_doc.access_hash = 0
    new_doc.file_reference = bytearray()
    new_doc.date = int(time.time())
    new_doc.mime_type = str(getattr(document, "mime_type", "") or "")
    try:
        new_doc.size = local_file.length()
    except Exception:
        new_doc.size = int(getattr(document, "size", 0) or 0)
    new_doc.dc_id = 0
    try:
        new_doc.localPath = local_file.getAbsolutePath()
    except Exception:
        pass
    _copy_safe_thumbs(document, new_doc)
    _copy_attributes_without_pack(document, new_doc)
    return new_doc


def _strip_runtime_pack_hints(send_params):
    try:
        setattr(send_params, "updateStickersOrder", False)
    except Exception:
        pass
    try:
        setattr(send_params, "parentObject", None)
    except Exception:
        pass
    try:
        params = getattr(send_params, "params", None)
        if params is not None:
            params.remove("query")
    except Exception:
        pass


def _resolve_account(send_helper) -> int:
    for fn in ("currentAccount",):
        try:
            v = get_private_field(send_helper, fn)
            if v is not None:
                return int(v)
        except Exception:
            pass
        try:
            v = getattr(send_helper, fn)
            if v is not None:
                return int(v)
        except Exception:
            pass
    try:
        return int(UserConfig.selectedAccount)
    except Exception:
        return 0


def _notify_once(ctx, doc_id: int, text: str, is_error: bool = False):
    now = time.time()
    if now - float(_notify_times.get(doc_id, 0) or 0) < 1.5:
        return
    _notify_times[doc_id] = now
    try:
        ctx.plugin.show_toast(text, is_error=is_error)
    except Exception:
        log(f"[ylwayTweaks:anon_stickers] {text}")


def _prepare_anonymous_sticker(ctx, send_params, send_helper):
    document = getattr(send_params, "document", None)
    if document is None:
        return None
    if _get_sticker_attribute(document) is None or not _looks_like_sticker(document):
        return None
    if _is_already_anonymous_upload(document, send_params):
        _strip_runtime_pack_hints(send_params)
        return None

    account = _resolve_account(send_helper)
    local_file = _find_existing_sticker_file(account, document)
    ru = get_lang() == "ru"
    if local_file is None:
        _request_download_if_needed(account, document, getattr(send_params, "parentObject", None))
        _notify_once(
            ctx,
            int(getattr(document, "id", 0) or 0),
            "Стикер скачивается, нажми на него ещё раз после загрузки" if ru else "Sticker is downloading, tap it again once ready",
            is_error=False,
        )
        return "cancel"

    try:
        anon_doc = _clone_document_for_upload(document, local_file)
        setattr(send_params, "document", anon_doc)
        setattr(send_params, "path", local_file.getAbsolutePath())
        _strip_runtime_pack_hints(send_params)
        log(f"[ylwayTweaks:anon_stickers] anonymized sticker id={getattr(document, 'id', 0)} -> re-upload {local_file.getName()}")
        return None
    except Exception as e:
        log(f"[ylwayTweaks:anon_stickers] anonymize failed: {e}")
        _notify_once(
            ctx,
            int(getattr(document, "id", 0) or 0),
            "Не удалось обезличить стикер. Отправка отменена." if ru else "Failed to anonymize sticker. Send cancelled.",
            is_error=True,
        )
        return "cancel"


class _SendHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        try:
            if not param.args or len(param.args) == 0:
                return
            send_params = param.args[0]
            if send_params is None or not hasattr(send_params, "document"):
                return
            res = _prepare_anonymous_sticker(self.ctx, send_params, param.thisObject)
            if res == "cancel":
                param.setResult(None)
        except Exception as e:
            log(f"[ylwayTweaks:anon_stickers] send hook err: {e}")


class _RecentHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        try:
            if not param.args or len(param.args) < 5:
                return
            if int(param.args[0]) != 0 or bool(param.args[4]):
                return
            doc = param.args[2]
            if doc is None:
                return
            attr = _get_sticker_attribute(doc)
            if attr is None:
                return
            ss = getattr(attr, "stickerset", None)
            if ss is None or isinstance(ss, TLRPC.TL_inputStickerSetEmpty):
                parent_obj = param.args[1]
                cname = parent_obj.getClass().getSimpleName() if parent_obj else ""
                if "message" in str(cname).lower():
                    param.setResult(None)
        except Exception as e:
            log(f"[ylwayTweaks:anon_stickers] recent hook err: {e}")


def get_status_badge(ctx) -> str:
    return "ON" if _hooks else ""


def enable(ctx):
    if _hooks:
        return
    try:
        sh = JClass.forName("org.telegram.messenger.SendMessagesHelper")
        hook_send = _SendHook(ctx)
        cnt_s = 0
        for m in sh.getDeclaredMethods():
            if str(m.getName()) == "sendMessage":
                m.setAccessible(True)
                h = ctx.plugin.hook_method(m, hook_send)
                if h is not None:
                    _hooks.append(h)
                    cnt_s += 1
        log(f"[ylwayTweaks:anon_stickers] sendMessage hooked ({cnt_s})")
    except Exception as e:
        log(f"[ylwayTweaks:anon_stickers] sendMessage hook warn: {e}")

    try:
        mdc = JClass.forName("org.telegram.messenger.MediaDataController")
        hook_rec = _RecentHook(ctx)
        cnt_r = 0
        for m in mdc.getDeclaredMethods():
            if str(m.getName()) == "addRecentSticker":
                m.setAccessible(True)
                h = ctx.plugin.hook_method(m, hook_rec)
                if h is not None:
                    _hooks.append(h)
                    cnt_r += 1
        log(f"[ylwayTweaks:anon_stickers] addRecentSticker hooked ({cnt_r})")
    except Exception as e:
        log(f"[ylwayTweaks:anon_stickers] recent hook warn: {e}")


def disable(ctx):
    pass


def on_unload(ctx):
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()
    _download_request_times.clear()
    _notify_times.clear()


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    sheet.new_group("Анонимус стикерс" if ru else "Anonymous Stickers")
    sheet.add_info(
        "Как работает" if ru else "How it works",
        "При отправке стикер перезагружается как новый документ с id=0, access_hash=0 и пустым stickerset — получатель не сможет открыть исходный стикерпак."
        if ru else
        "Re-uploads the sticker as a fresh document (id=0, access_hash=0, empty stickerset) so the source pack cannot be opened.",
    )

# -*- coding: utf-8 -*-
"""МСГ эдитор (Local Editor+ — local message text, timestamp & local delete)."""
from datetime import datetime

from android.widget import EditText, LinearLayout
from android_utils import log, run_on_ui_thread
from base_plugin import HookResult, HookStrategy, MenuItemData, MenuItemType, MethodHook
from client_utils import get_last_fragment, get_messages_controller
from hook_utils import find_class
from java.lang import Boolean, Integer
from java.util import ArrayList
from org.telegram.messenger import AndroidUtilities, MessageObject
from org.telegram.ui import ChatActivity
from org.telegram.ui.ActionBar import Theme
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper

from ..i18n import get_lang, tr

MOD_ID = "msg_editor"
ENABLED_KEY = "mod_msg_editor_enabled"
SECTION = "tools"
TITLE_KEY = "t_msg_editor_title"
DESC_KEY = "t_msg_editor_desc"

_edited = {}
_local_del_flag = [False]
_hooks = []
_menu_ids = []


def _ensure_cell_hook(ctx):
    if _hooks:
        return
    try:
        from java.lang import Class as JClass
        cmc_cls = JClass.forName("org.telegram.ui.Cells.ChatMessageCell")
        if cmc_cls is not None:
            for m in cmc_cls.getDeclaredMethods():
                if m.getName() == "setMessageContent":
                    pts = m.getParameterTypes()
                    if len(pts) >= 4 and "MessageObject" in pts[0].getName():
                        m.setAccessible(True)
                        _hooks.append(ctx.plugin.hook_method(m, _CellHook(ctx), priority=100))
    except Exception as e:
        log(f"[ylwayTweaks:msg_editor] lazy cell hook warn: {e}")


def _remove_cell_hooks(ctx):
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def _apply_text(msg, text: str):
    if msg.isMediaEmpty():
        msg.applyNewText(text)
    else:
        msg.caption = text
        if msg.messageOwner:
            msg.messageOwner.message = text


class _CellHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True) or not _edited:
            return
        try:
            msg = param.args[0]
            if msg is None:
                return
            key = (int(msg.getId()), int(msg.getDialogId()))
            data = _edited.get(key)
            if not data:
                return
            if "text" in data:
                _apply_text(msg, data["text"])
            if "time" in data:
                msg.messageOwner.date = int(data["time"])
            msg.forceUpdate = True
        except Exception:
            pass


def _handle_edit(ctx, context):
    msg = context.get("message") if isinstance(context, dict) else None
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if msg is None or act is None:
        return
    ru = get_lang() == "ru"
    is_media = not msg.isMediaEmpty()

    layout = LinearLayout(act)
    layout.setOrientation(LinearLayout.VERTICAL)
    p = AndroidUtilities.dp(20)
    layout.setPadding(p, AndroidUtilities.dp(10), p, AndroidUtilities.dp(6))

    text_et = EditText(act)
    cur_text = (str(msg.caption) if msg.caption else "") if is_media else (str(msg.messageText) if msg.messageText else "")
    text_et.setText(cur_text)
    text_et.setHint(("Подпись" if is_media else "Текст") if ru else ("Caption" if is_media else "Text"))
    text_et.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
    text_et.setHintTextColor(Theme.getColor(Theme.key_dialogTextHint))
    layout.addView(text_et)

    time_et = EditText(act)
    cur_ts = int(msg.messageOwner.date)
    time_et.setText(datetime.fromtimestamp(cur_ts).strftime("%H:%M:%S"))
    time_et.setHint("HH:MM:SS")
    time_et.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
    time_et.setHintTextColor(Theme.getColor(Theme.key_dialogTextHint))
    layout.addView(time_et)

    def _save(d, _w):
        try:
            new_text = str(text_et.getText().toString())
            new_t_str = str(time_et.getText().toString()).strip()
            orig_dt = datetime.fromtimestamp(cur_ts)
            t_obj = datetime.strptime(new_t_str, "%H:%M:%S").time()
            new_ts = int(orig_dt.replace(hour=t_obj.hour, minute=t_obj.minute, second=t_obj.second).timestamp())
            key = (int(msg.getId()), int(msg.getDialogId()))
            _edited[key] = {"text": new_text, "time": new_ts}
            _ensure_cell_hook(ctx)
            _apply_text(msg, new_text)
            msg.messageOwner.date = new_ts
            msg.forceUpdate = True
            f = get_last_fragment()
            if isinstance(f, ChatActivity):
                ad = f.getChatListView().getAdapter()
                if ad:
                    ad.notifyDataSetChanged()
            d.dismiss()
        except ValueError:
            BulletinHelper.show_error("Неверный формат времени (HH:MM:SS)" if ru else "Invalid time (HH:MM:SS)", frag)
        except Exception as e:
            log(f"[ylwayTweaks:messages] save err: {e}")

    def _show_dlg():
        try:
            from java import dynamic_proxy, jclass
            from org.telegram.ui.ActionBar import AlertDialog
            b = AlertDialog.Builder(act)
            b.setTitle("МСГ эдитор" if ru else "MSG Editor")
            b.setView(layout)
            btn_cls = jclass("org.telegram.ui.ActionBar.AlertDialog$OnButtonClickListener")

            class _Pos(dynamic_proxy(btn_cls)):
                def onClick(self, dlg, which):
                    _save(dlg, which)

            class _Neg(dynamic_proxy(btn_cls)):
                def onClick(self, dlg, which):
                    try:
                        dlg.dismiss()
                    except Exception:
                        pass

            b.setPositiveButton(tr("ok"), _Pos())
            b.setNegativeButton(tr("cancel"), _Neg())
            b.show()
        except Exception as e:
            log(f"[ylwayTweaks:messages] dialog err: {e}")
            BulletinHelper.show_error(f"MSG Editor: {e}", frag)

    run_on_ui_thread(_show_dlg)


def _handle_local_del(context):
    msg = context.get("message") if isinstance(context, dict) else None
    if msg is None:
        return
    try:
        ids = ArrayList()
        ids.add(Integer(int(msg.getId())))
        _local_del_flag[0] = True
        get_messages_controller().deleteMessages(ids, None, None, msg.getDialogId(), 0, False, 0)
    except Exception:
        _local_del_flag[0] = False


def on_pre_request(request_name: str):
    if request_name == "TL_messages_deleteMessages" and _local_del_flag[0]:
        _local_del_flag[0] = False
        return HookResult(strategy=HookStrategy.CANCEL)
    return None


def get_status_badge(ctx) -> str:
    return str(len(_edited)) if _edited else ""


def enable(ctx):
    try:
        ctx.plugin.add_hook("TL_messages_deleteMessages")
    except Exception:
        pass
    if _edited:
        _ensure_cell_hook(ctx)
    if not _menu_ids:
        ru = get_lang() == "ru"
        for mid, txt, ico, fn in (
            ("yiway_msg_edit", "Лок. ред." if ru else "Local edit", "msg_edit", lambda c: _handle_edit(ctx, c)),
            ("yiway_msg_del", "Лок. уд." if ru else "Local delete", "msg_delete", _handle_local_del),
        ):
            try:
                ctx.plugin.add_menu_item(MenuItemData(menu_type=MenuItemType.MESSAGE_CONTEXT_MENU, text=txt, on_click=fn, item_id=mid, icon=ico))
                _menu_ids.append(mid)
            except Exception:
                pass


def disable(ctx):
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
    _edited.clear()


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    sheet.new_group("МСГ эдитор" if ru else "MSG Editor")
    sheet.add_info(
        "Как использовать" if ru else "How to use",
        "Нажми на сообщение → выбери «Лок. ред.» или «Лок. уд.».\nВсе правки хранятся только локально."
        if ru else
        "Tap any message → choose 'Local edit' or 'Local delete'. Changes are local only.",
    )
    sheet.add_action(
        "Сбросить все локальные правки" if ru else "Reset all local edits",
        f"Изменено сообщений: {len(_edited)}" if ru else f"Edited messages: {len(_edited)}",
        on_click=lambda: (_edited.clear(), _remove_cell_hooks(ctx), BulletinHelper.show_success(tr("reset_done"), get_last_fragment())),
        danger=True,
    )

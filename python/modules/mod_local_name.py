# -*- coding: utf-8 -*-
"""
Локал нейм (local contact/chat display name overrides — device-only).
Performance-optimized:
- In-memory dict caches (ZERO SharedPreferences / JSON parsing inside getUser/getChat!)
- Hooks MessagesController.getUser / getChat ONLY when at least one override exists!
"""
from android.widget import EditText, LinearLayout
from android_utils import log, run_on_ui_thread
from base_plugin import MenuItemData, MenuItemType, MethodHook
from client_utils import get_last_fragment
from hook_utils import find_class
from org.telegram.messenger import AndroidUtilities
from org.telegram.ui.ActionBar import Theme
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper

from ..i18n import get_lang, tr

MOD_ID = "local_name"
ENABLED_KEY = "mod_local_name_enabled"
SECTION = "tools"
TITLE_KEY = "t_local_name_title"
DESC_KEY = "t_local_name_desc"

_hooks = []
_menu_ids = []
_users_cache = {}
_chats_cache = {}
_cache_loaded = [False]


def _load_cache(ctx):
    if _cache_loaded[0]:
        return
    raw_u = ctx.config.get_json("local_name_users_json", {}) or {}
    raw_c = ctx.config.get_json("local_name_chats_json", {}) or {}
    _users_cache.clear()
    _chats_cache.clear()
    for k, v in raw_u.items():
        try:
            _users_cache[int(k)] = v
        except Exception:
            pass
    for k, v in raw_c.items():
        try:
            _chats_cache[int(k)] = v
        except Exception:
            pass
    _cache_loaded[0] = True


def _save_cache(ctx):
    ctx.config.set_json("local_name_users_json", {str(k): v for k, v in _users_cache.items()})
    ctx.config.set_json("local_name_chats_json", {str(k): v for k, v in _chats_cache.items()})


def _apply_user(user):
    if user is None or not _users_cache:
        return
    entry = _users_cache.get(int(user.id))
    if not entry:
        return
    fn = entry.get("first_name")
    if fn:
        user.first_name = fn
    ln = entry.get("last_name")
    if ln is not None:
        user.last_name = ln


def _apply_chat(chat):
    if chat is None or not _chats_cache:
        return
    entry = _chats_cache.get(int(chat.id))
    if entry and entry.get("title"):
        chat.title = entry["title"]


class _GetUserHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if _users_cache:
            try:
                _apply_user(param.getResult())
            except Exception:
                pass


class _GetChatHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if _chats_cache:
            try:
                _apply_chat(param.getResult())
            except Exception:
                pass


def _ensure_hooks(ctx):
    if _hooks or (not _users_cache and not _chats_cache):
        return
    mc = find_class("org.telegram.messenger.MessagesController")
    if mc:
        for mn, hk in (("getUser", _GetUserHook(ctx)), ("getChat", _GetChatHook(ctx))):
            r = ctx.plugin.hook_all_methods(mc, mn, hk)
            if r:
                _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])


def _remove_hooks(ctx):
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def _open_editor(ctx, context):
    _load_cache(ctx)
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    user = context.get("user") if isinstance(context, dict) else None
    chat = context.get("chat") if isinstance(context, dict) else None
    if user is None and chat is None:
        BulletinHelper.show_info("Открой чат или профиль" if get_lang() == "ru" else "Open a chat or profile", frag)
        return
    ru = get_lang() == "ru"
    box = LinearLayout(act)
    box.setOrientation(LinearLayout.VERTICAL)
    p = AndroidUtilities.dp(20)
    box.setPadding(p, AndroidUtilities.dp(10), p, AndroidUtilities.dp(6))

    et1 = EditText(act)
    et1.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
    et1.setHintTextColor(Theme.getColor(Theme.key_dialogTextHint))
    if user is not None:
        et1.setHint("Имя" if ru else "First name")
        et1.setText(str(user.first_name or ""))
        box.addView(et1)
        et2 = EditText(act)
        et2.setTextColor(Theme.getColor(Theme.key_dialogTextBlack))
        et2.setHintTextColor(Theme.getColor(Theme.key_dialogTextHint))
        et2.setHint("Фамилия" if ru else "Last name")
        et2.setText(str(user.last_name or ""))
        box.addView(et2)
    else:
        et1.setHint("Название" if ru else "Title")
        et1.setText(str(chat.title or ""))
        box.addView(et1)
        et2 = None

    def _save(d, _w):
        if user is not None:
            _users_cache[int(user.id)] = {
                "first_name": str(et1.getText().toString()).strip(),
                "last_name": str(et2.getText().toString()).strip(),
            }
            _save_cache(ctx)
            _apply_user(user)
        else:
            _chats_cache[int(chat.id)] = {"title": str(et1.getText().toString()).strip()}
            _save_cache(ctx)
            _apply_chat(chat)
        _ensure_hooks(ctx)
        BulletinHelper.show_success(tr("saved"), frag)
        d.dismiss()

    def _clear(d, _w):
        if user is not None:
            _users_cache.pop(int(user.id), None)
        else:
            _chats_cache.pop(int(chat.id), None)
        _save_cache(ctx)
        if not _users_cache and not _chats_cache:
            _remove_hooks(ctx)
        BulletinHelper.show_info(tr("reset_done"), frag)
        d.dismiss()

    b = AlertDialogBuilder(act)
    b.set_title("Локал нейм" if ru else "Local name")
    b.set_view(box)
    b.set_positive_button(tr("ok"), _save)
    b.set_neutral_button("Сброс" if ru else "Reset", _clear)
    b.set_negative_button(tr("cancel"), lambda d, _w: d.dismiss())
    run_on_ui_thread(b.show)


def get_status_badge(ctx) -> str:
    _load_cache(ctx)
    tot = len(_users_cache) + len(_chats_cache)
    return str(tot) if tot > 0 else ""


def enable(ctx):
    _load_cache(ctx)
    _ensure_hooks(ctx)
    if not _menu_ids:
        ru = get_lang() == "ru"
        label = "Локал нейм" if ru else "Local name"
        for enum_name, mid in (("PROFILE_ACTION_MENU", "yiway_ln_profile"), ("CHAT_ACTION_MENU", "yiway_ln_chat")):
            mt = getattr(MenuItemType, enum_name, None)
            if mt is None:
                continue
            try:
                ctx.plugin.add_menu_item(MenuItemData(menu_type=mt, text=label, on_click=lambda c: _open_editor(ctx, c), item_id=mid, icon="msg_edit"))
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
    _remove_hooks(ctx)


def on_unload(ctx):
    disable(ctx)


def build_settings(ctx, sheet):
    _load_cache(ctx)
    ru = get_lang() == "ru"
    sheet.new_group("Локальные имена" if ru else "Local Overrides")
    sheet.add_info(
        "Сохранено" if ru else "Saved",
        (f"Контактов: {len(_users_cache)}\nЧатов/каналов: {len(_chats_cache)}\nМеняется через меню ⋮ в профиле или чате.\nХуки активируются только при наличии правок (0% нагрузки в простое).")
        if ru else
        (f"Users: {len(_users_cache)}\nChats/channels: {len(_chats_cache)}\nEdit via ⋮ menu in profile or chat.\nHooks stay dormant until an override exists."),
    )
    sheet.add_action(
        "Очистить все локальные имена" if ru else "Clear all overrides",
        on_click=lambda: (
            _users_cache.clear(),
            _chats_cache.clear(),
            _save_cache(ctx),
            _remove_hooks(ctx),
            BulletinHelper.show_success(tr("reset_done"), get_last_fragment()),
        ),
        danger=True,
    )

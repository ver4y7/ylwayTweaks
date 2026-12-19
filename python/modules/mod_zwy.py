# -*- coding: utf-8 -*-
"""
Zwy Tweaks (merges CompactPlugins + MaterialSettingsList — ZERO ZwyLib dependency!).
New extras:
- Expand-all / collapse-all descriptions helper
- Lazy-loaded msl.dex (zero startup cost when MaterialSettingsList is off)
- Uses exteraGram 13.4.6's PluginCell fields safely with reflection
"""
from java import dynamic_proxy, jclass
from java.lang import System
from java.lang.ref import WeakReference
from android.animation import ValueAnimator
from android.graphics import PorterDuff, PorterDuffColorFilter
from android.view import Gravity, View, ViewGroup
from android.widget import ImageView
from android_utils import OnClickListener, log, run_on_ui_thread
from base_plugin import MethodHook
from client_utils import get_last_fragment
from hook_utils import find_class, get_private_field
from org.telegram.messenger import AndroidUtilities, R
from org.telegram.ui.ActionBar import Theme
from org.telegram.ui.Components import CubicBezierInterpolator, LayoutHelper
from ui.bulletin import BulletinHelper

from ..i18n import get_lang

MOD_ID = "zwy"
ENABLED_KEY = "mod_zwy_enabled"
SECTION = "ui"
TITLE_KEY = "t_zwy_title"
DESC_KEY = "t_zwy_desc"

PLUGIN_CELL_CLASS = "com.exteragram.messenger.plugins.ui.components.PluginCell"
TOGGLE_TAG = "yiway_zwy_compact_toggle"
ANIM_MS = 280
WRAP_CONTENT = -2

_expanded_ids = set()
_animators = {}
_hooks = []
_msl_loader = [None]
_msl_core = [None]
_msl_sync = [None]


class _AnimUpd(dynamic_proxy(ValueAnimator.AnimatorUpdateListener)):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def onAnimationUpdate(self, anim):
        try:
            self.fn(float(anim.getAnimatedValue()))
        except Exception:
            pass


def _get_collapsible(cell):
    out = []
    for fname in ("descriptionView", "requirementsLayout"):
        try:
            v = get_private_field(cell, fname)
            if v is not None:
                if fname == "descriptionView" and not str(v.getText() or "").strip():
                    continue
                if fname == "requirementsLayout" and v.getChildCount() == 0:
                    continue
                out.append(v)
        except Exception:
            pass
    return out


def _set_progress(views, heights, p: float):
    margin = AndroidUtilities.dp(12)
    for i, v in enumerate(views):
        lp = v.getLayoutParams()
        if p <= 0.001 or p >= 0.999:
            v.setVisibility(View.VISIBLE if p >= 0.999 else View.GONE)
            v.setAlpha(1.0)
            lp.height = WRAP_CONTENT
            lp.topMargin = margin
        else:
            v.setVisibility(View.VISIBLE)
            v.setAlpha(max(0.0, (p - 0.35) / 0.65))
            lp.height = int(heights[i] * p)
            lp.topMargin = int(margin * p)
        v.setLayoutParams(lp)


def _measure(views):
    parent = views[0].getParent()
    w = max(1, parent.getWidth() - parent.getPaddingLeft() - parent.getPaddingRight())
    ws = View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY)
    hs = View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED)
    res = []
    for v in views:
        v.measure(ws, hs)
        res.append(v.getMeasuredHeight())
    return res


def _toggle_cell(cell):
    plugin_obj = get_private_field(cell, "plugin")
    views = _get_collapsible(cell)
    if plugin_obj is None or not views:
        return
    pid = str(plugin_obj.getId())
    expand = pid not in _expanded_ids
    if expand:
        _expanded_ids.add(pid)
    else:
        _expanded_ids.discard(pid)

    cid = System.identityHashCode(cell)
    old = _animators.pop(cid, None)
    start = float(old.getAnimatedValue()) if (old and old.isRunning()) else (0.0 if expand else 1.0)
    if old and old.isRunning():
        old.cancel()
    heights = _measure(views)
    anim = ValueAnimator.ofFloat(start, 1.0 if expand else 0.0)
    anim.setDuration(ANIM_MS)
    anim.setInterpolator(CubicBezierInterpolator.EASE_OUT_QUINT)
    anim.addUpdateListener(_AnimUpd(lambda p: _set_progress(views, heights, p)))
    _animators[cid] = anim
    anim.start()

    btn = cell.findViewWithTag(TOGGLE_TAG)
    if btn is not None:
        btn.animate().rotation(180.0 if expand else 0.0).setDuration(ANIM_MS).setInterpolator(CubicBezierInterpolator.EASE_OUT_QUINT).start()


def _attach_compact_button(cell):
    try:
        plugin_obj = get_private_field(cell, "plugin")
        if plugin_obj is None:
            return
        if plugin_obj.hasError() or plugin_obj.isNotResponding():
            return
        views = _get_collapsible(cell)
        existing = cell.findViewWithTag(TOGGLE_TAG)
        pid = str(plugin_obj.getId())
        is_exp = pid in _expanded_ids

        if existing is None and views:
            header = get_private_field(cell, "headerLayout")
            if header is None:
                return
            btn = ImageView(cell.getContext())
            btn.setTag(TOGGLE_TAG)
            btn.setScaleType(ImageView.ScaleType.CENTER)
            btn.setImageResource(R.drawable.msg_arrow_down)
            col = Theme.getColor(Theme.key_windowBackgroundWhiteGrayIcon)
            btn.setColorFilter(PorterDuffColorFilter(col, PorterDuff.Mode.SRC_IN))
            btn.setOnClickListener(OnClickListener(lambda _v, c=cell: _toggle_cell(c)))
            header.addView(btn, LayoutHelper.createLinear(28, 28, Gravity.CENTER_VERTICAL, 2, 0, 2, 0))
            existing = btn

        if existing is not None:
            existing.setVisibility(View.VISIBLE if views else View.GONE)
            existing.setRotation(180.0 if is_exp else 0.0)

        for v in views:
            v.setVisibility(View.VISIBLE if is_exp else View.GONE)
            v.setAlpha(1.0)
    except Exception:
        pass


class _PluginCellSetHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        if not self.ctx.config.get_bool("zwy_compact_enabled", True):
            return
        _attach_compact_button(param.thisObject)


def _sync_msl_settings(ctx):
    sync = _msl_sync[0]
    if sync is None:
        return
    cfg = ctx.config
    mapping = {
        "setReorderSettingsList": cfg.get_bool("zwy_msl_reorder", False),
        "setListStyle": cfg.get_int("zwy_msl_style", 1),
        "setDebloatTgPrem": cfg.get_bool("zwy_debloat_prem", False),
        "setDebloatTgStars": cfg.get_bool("zwy_debloat_stars", False),
        "setDebloatMyTon": cfg.get_bool("zwy_debloat_ton", False),
        "setDebloatWallet": cfg.get_bool("zwy_debloat_wallet", False),
        "setDebloatTgBusiness": cfg.get_bool("zwy_debloat_biz", False),
        "setDebloatSendGift": cfg.get_bool("zwy_debloat_gift", False),
        "setDebloatHelpSection": cfg.get_bool("zwy_debloat_help", False),
    }
    for mname, val in mapping.items():
        try:
            for m in sync.getDeclaredMethods():
                if m.getName() == mname and len(m.getParameterTypes()) == 1:
                    m.setAccessible(True)
                    m.invoke(None, val)
                    break
        except Exception:
            pass


def _load_msl(ctx):
    if _msl_core[0] is not None:
        _sync_msl_settings(ctx)
        return True
    try:
        cl = ctx.load_bundled_dex("msl.dex")
        if cl is None:
            return False
        _msl_loader[0] = cl
        core = cl.loadClass("org.zwylair.msldex.PluginCore")
        core.getDeclaredMethod("init", jclass("android.content.Context")).invoke(None, ctx.get_app_context())
        _msl_core[0] = core
        _msl_sync[0] = cl.loadClass("org.zwylair.msldex.SettingsSyncManager")
        _sync_msl_settings(ctx)
        log("[yiway_tweaks:zwy] MaterialSettingsList DEX loaded (no ZwyLib!)")
        return True
    except Exception as e:
        log(f"[yiway_tweaks:zwy] MSL DEX load warn: {e}")
        return False


def _unload_msl():
    core = _msl_core[0]
    if core is not None:
        try:
            core.getDeclaredMethod("unload").invoke(None)
        except Exception:
            pass
    _msl_core[0] = None
    _msl_sync[0] = None
    _msl_loader[0] = None


def get_status_badge(ctx) -> str:
    parts = []
    if ctx.config.get_bool("zwy_compact_enabled", True):
        parts.append("Compact")
    if ctx.config.get_bool("zwy_msl_enabled", False):
        parts.append("M3")
    return "+".join(parts)


def enable(ctx):
    if ctx.config.get_bool("zwy_compact_enabled", True) and not _hooks:
        pc_cls = find_class(PLUGIN_CELL_CLASS)
        if pc_cls:
            r = ctx.plugin.hook_all_methods(pc_cls, "set", _PluginCellSetHook(ctx))
            if r:
                _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    if ctx.config.get_bool("zwy_msl_enabled", False):
        _load_msl(ctx)


def disable(ctx):
    _unload_msl()
    _expanded_ids.clear()


def on_unload(ctx):
    disable(ctx)
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()
    _animators.clear()


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"

    def _on_compact(v):
        if v:
            enable(ctx)

    def _on_msl(v):
        if v and ctx.config.get_bool(ENABLED_KEY, True):
            _load_msl(ctx)
        else:
            _unload_msl()

    _sync = lambda _v=None: _sync_msl_settings(ctx)

    sheet.new_group("CompactPlugins (Список плагинов)" if ru else "CompactPlugins")
    sheet.add_switch(
        "zwy_compact_enabled",
        "Скрывать описания плагинов" if ru else "Collapse plugin descriptions",
        "Добавляет стрелочку раскрытия в каждой карточке плагина" if ru else "Adds animated expand arrow to plugin cards",
        default=True,
        on_change=_on_compact,
    )
    sheet.add_action(
        "Свернуть все раскрытые" if ru else "Collapse all expanded",
        on_click=lambda: (_expanded_ids.clear(), BulletinHelper.show_success("OK", get_last_fragment())),
    )

    sheet.new_group("MaterialSettingsList (Без ZwyLib)" if ru else "MaterialSettingsList (No ZwyLib)")
    sheet.add_switch(
        "zwy_msl_enabled",
        "Material 3 список настроек" if ru else "Material 3 main settings list",
        "Лениво подгружает встроенный DEX только при включении" if ru else "Lazy-loads bundled DEX only when enabled",
        default=False,
        on_change=_on_msl,
    )
    sheet.add_selector(
        "zwy_msl_style",
        "Стиль списка" if ru else "List style",
        ["Классика", "Material 3"] if ru else ["Classic", "Material 3"],
        default=1,
        on_change=_sync,
    )
    sheet.add_switch("zwy_msl_reorder", "Переупорядочить список" if ru else "Reorder settings list", default=False, on_change=_sync)

    sheet.new_group("Убрать лишнее из настроек" if ru else "Debloat Settings Rows")
    sheet.add_switch("zwy_debloat_prem", "Telegram Premium", default=False, on_change=_sync)
    sheet.add_switch("zwy_debloat_stars", "Telegram Stars", default=False, on_change=_sync)
    sheet.add_switch("zwy_debloat_ton", "My TON / Toncoin", default=False, on_change=_sync)
    sheet.add_switch("zwy_debloat_wallet", "Wallet", default=False, on_change=_sync)
    sheet.add_switch("zwy_debloat_biz", "Telegram Business", default=False, on_change=_sync)
    sheet.add_switch("zwy_debloat_gift", "Отправить подарок" if ru else "Send a Gift", default=False, on_change=_sync)
    sheet.add_switch("zwy_debloat_help", "Помощь" if ru else "Help section", default=False, on_change=_sync)

# -*- coding: utf-8 -*-
"""
Material Design 3 Expressive UI framework for ylwayTweaks.
Modeled directly on hs6 (Header Settings M3eButtonGroupView):
- Zero outlines/strokes on cards, toggles, pills, and buttons
- Connected cards: 20dp outer top/bottom, 6dp inner corners, 2dp gap
- Right-side animated MD3 pill switch on every tweak card
- Tapping the card opens that tweak's dedicated MD3 BottomSheet settings screen
"""
import traceback

from android.content.res import ColorStateList
from android.graphics import Color, Typeface
from android.graphics.drawable import GradientDrawable, RippleDrawable
from android.text import InputType, TextUtils
from android.util import TypedValue
from android.view import Gravity, MotionEvent, View, ViewGroup
from android.webkit import ValueCallback
from android.widget import (
    EditText,
    FrameLayout,
    LinearLayout,
    ScrollView,
    TextView,
)
from android_utils import log, run_on_ui_thread
from client_utils import get_last_fragment
from java import dynamic_proxy, jclass
from org.telegram.messenger import AndroidUtilities
from org.telegram.ui.ActionBar import BottomSheet, Theme
from org.telegram.ui.Components import LayoutHelper
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper
from ui.settings import Custom, SimpleSettingFactory

from .i18n import tr

MATCH_PARENT = -1
WRAP_CONTENT = -2

# Keep strong references to dynamic proxies so GC never collects them
_PROXY_REFS = []


def _keep(obj):
    _PROXY_REFS.append(obj)
    if len(_PROXY_REFS) > 600:
        del _PROXY_REFS[:200]
    return obj


def _dp(val: float) -> int:
    try:
        return int(AndroidUtilities.dp(float(val)))
    except Exception:
        return int(val * 2.75)


def _dpf(val: float) -> float:
    try:
        return float(AndroidUtilities.dpf2(float(val)))
    except Exception:
        return float(_dp(val))


def is_dark() -> bool:
    try:
        return bool(Theme.isCurrentThemeDark())
    except Exception:
        return True


def _i32(val: int) -> int:
    v = int(val) & 0xFFFFFFFF
    return v - 0x100000000 if v >= 0x80000000 else v


def color_of(key: str, fallback: int) -> int:
    try:
        return _i32(int(Theme.getColor(getattr(Theme, key))))
    except Exception:
        return _i32(fallback)


def surface_color() -> int:
    return color_of("key_windowBackgroundWhite", 0xFF17212B if is_dark() else 0xFFFFFFFF)


def canvas_bg_color() -> int:
    return color_of("key_windowBackgroundGray", 0xFF0E1621 if is_dark() else 0xFFF0F2F5)


def accent_color() -> int:
    return color_of("key_windowBackgroundWhiteBlueText", 0xFF3390EC)


def text_primary() -> int:
    return color_of("key_windowBackgroundWhiteBlackText", 0xFFFFFFFF if is_dark() else 0xFF1F1F1F)


def text_secondary() -> int:
    return color_of("key_windowBackgroundWhiteGrayText", 0xFF8B98A5 if is_dark() else 0xFF707579)


def contrast_on(bg_argb: int) -> int:
    r = (bg_argb >> 16) & 0xFF
    g = (bg_argb >> 8) & 0xFF
    b = bg_argb & 0xFF
    return _i32(0xFF111111 if (r * 0.299 + g * 0.587 + b * 0.114) > 175 else 0xFFFFFFFF)


def alpha_color(argb: int, alpha: int) -> int:
    return _i32(((alpha & 0xFF) << 24) | (argb & 0x00FFFFFF))


def blend_color(c1: int, c2: int, ratio: float) -> int:
    inv = 1.0 - ratio
    a = int(((c1 >> 24) & 0xFF) * inv + ((c2 >> 24) & 0xFF) * ratio)
    r = int(((c1 >> 16) & 0xFF) * inv + ((c2 >> 16) & 0xFF) * ratio)
    g = int(((c1 >> 8) & 0xFF) * inv + ((c2 >> 8) & 0xFF) * ratio)
    b = int((c1 & 0xFF) * inv + (c2 & 0xFF) * ratio)
    return _i32(((a & 0xFF) << 24) | ((r & 0xFF) << 16) | ((g & 0xFF) << 8) | (b & 0xFF))


def make_click(fn):
    class _Click(dynamic_proxy(View.OnClickListener)):
        def onClick(self, v):
            try:
                fn(v)
            except Exception as e:
                log(f"[ylwayTweaks] UI click err: {e}\n{traceback.format_exc()}")
    return _keep(_Click())


def make_bool_cb(fn):
    class _BoolCb(dynamic_proxy(ValueCallback)):
        def onReceiveValue(self, val):
            try:
                fn(bool(val))
            except Exception as e:
                log(f"[ylwayTweaks] UI switch cb err: {e}")
    return _keep(_BoolCb())


def make_int_cb(fn):
    class _IntCb(dynamic_proxy(ValueCallback)):
        def onReceiveValue(self, val):
            try:
                fn(int(val))
            except Exception as e:
                log(f"[ylwayTweaks] UI select cb err: {e}")
    return _keep(_IntCb())


def apply_card_shape(plugin, view, pos: int, total: int, ripple: bool = True, bg_override=None):
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi")
    if m3 is not None and bg_override is None:
        try:
            m3.applyM3CardShape(view, int(pos), int(total), bool(ripple))
            return
        except Exception:
            pass
    outer = _dpf(20.0)
    inner = _dpf(6.0)
    tr_r = outer if pos <= 0 else inner
    br_r = outer if (total <= 1 or pos >= total - 1) else inner
    bg = GradientDrawable()
    bg.setColor(surface_color() if bg_override is None else int(bg_override))
    bg.setCornerRadii([tr_r, tr_r, tr_r, tr_r, br_r, br_r, br_r, br_r])
    if ripple:
        try:
            rip_col = color_of("key_listSelector", 0x24FFFFFF if is_dark() else 0x1A000000)
            view.setBackground(RippleDrawable(ColorStateList.valueOf(rip_col), bg, bg))
            return
        except Exception:
            pass
    view.setBackground(bg)


def apply_press_scale(plugin, view):
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi")
    if m3 is not None:
        try:
            m3.applyPressScale(view)
            return
        except Exception:
            pass
    class _Touch(dynamic_proxy(View.OnTouchListener)):
        def onTouch(self, v, ev):
            try:
                a = ev.getActionMasked()
                if a == MotionEvent.ACTION_DOWN:
                    v.animate().scaleX(0.975).scaleY(0.975).setDuration(80).start()
                elif a in (MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL):
                    v.animate().scaleX(1.0).scaleY(1.0).setDuration(130).start()
            except Exception:
                pass
            return False
    view.setOnTouchListener(_keep(_Touch()))


def make_switch_view(plugin, ctx, checked: bool, on_toggle):
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi")
    if m3 is not None:
        try:
            return m3.createM3Switch(ctx, bool(checked), make_bool_cb(on_toggle))
        except Exception:
            pass
    # Pure Python fallback pill switch
    state = [bool(checked)]
    btn = FrameLayout(ctx)
    bg = GradientDrawable()
    bg.setCornerRadius(_dpf(15))
    def _paint():
        bg.setColor(accent_color() if state[0] else blend_color(surface_color(), 0xFFFFFFFF if is_dark() else 0xFF000000, 0.14))
    _paint()
    btn.setBackground(bg)
    lbl = TextView(ctx)
    lbl.setText("ON" if state[0] else "OFF")
    lbl.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 10.5)
    lbl.setTypeface(Typeface.DEFAULT_BOLD)
    lbl.setGravity(Gravity.CENTER)
    lbl.setTextColor(contrast_on(accent_color()) if state[0] else text_secondary())
    btn.addView(lbl, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
    btn.setLayoutParams(LinearLayout.LayoutParams(_dp(48), _dp(28)))
    def _tap(_v):
        state[0] = not state[0]
        _paint()
        lbl.setText("ON" if state[0] else "OFF")
        lbl.setTextColor(contrast_on(accent_color()) if state[0] else text_secondary())
        on_toggle(state[0])
    btn.setOnClickListener(make_click(_tap))
    return btn


def _make_pill_badge(ctx, text: str, bg_col: int, fg_col: int):
    tv = TextView(ctx)
    tv.setText(text)
    tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 10.5)
    tv.setTypeface(Typeface.DEFAULT_BOLD)
    tv.setTextColor(fg_col)
    tv.setPadding(_dp(8), _dp(2.5), _dp(8), _dp(2.5))
    gd = GradientDrawable()
    gd.setCornerRadius(_dpf(10))
    gd.setColor(bg_col)
    tv.setBackground(gd)
    return tv


def _custom_setting(create_fn, bind_fn=None):
    def _create_wrapped(context, list_view=None, current_account=0, class_guid=0, resources_provider=None):
        try:
            v = create_fn(context, resources_provider, None, list_view)
            if v is not None:
                if v.getLayoutParams() is None:
                    v.setLayoutParams(ViewGroup.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
                return v
        except Exception as e:
            log(f"[ylwayTweaks] create_view err: {e}\n{traceback.format_exc()}")
        fb = FrameLayout(context)
        fb.setLayoutParams(ViewGroup.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return fb

    def _bind(*args):
        if bind_fn and args:
            try:
                bind_fn(args[0])
            except Exception:
                pass

    factory = SimpleSettingFactory(_create_wrapped, _bind, is_clickable=False, is_shadow=False)
    _keep(factory)
    return Custom(factory=factory.instance.java if hasattr(factory, "instance") else factory)


def _set_card_lp(outer):
    outer.setLayoutParams(ViewGroup.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
    return outer


def make_hero_card(plugin, on_count: int, total_count: int, version: str):
    def _create(ctx, _rp, _adapter, _list_view):
        outer = FrameLayout(ctx)
        outer.setPadding(_dp(12), _dp(10), _dp(12), _dp(4))

        card = LinearLayout(ctx)
        card.setOrientation(LinearLayout.VERTICAL)
        card.setPadding(_dp(18), _dp(16), _dp(18), _dp(16))
        bg = GradientDrawable()
        bg.setCornerRadius(_dpf(24))
        bg.setColor(surface_color())
        card.setBackground(bg)

        top_row = LinearLayout(ctx)
        top_row.setOrientation(LinearLayout.HORIZONTAL)
        top_row.setGravity(Gravity.CENTER_VERTICAL)

        title = TextView(ctx)
        title.setText("ylwayTweaks")
        title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 22)
        title.setTypeface(Typeface.DEFAULT_BOLD)
        title.setTextColor(text_primary())
        top_row.addView(title, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))

        acc = accent_color()
        pill = _make_pill_badge(ctx, "@ylway", alpha_color(acc, 0x28), acc)
        top_row.addView(pill, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
        card.addView(top_row, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        sub = TextView(ctx)
        sub.setText(tr("brand_sub", ver=version, on=on_count, total=total_count))
        sub.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.5)
        sub.setTextColor(text_secondary())
        lp_sub = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        lp_sub.topMargin = _dp(4)
        card.addView(sub, lp_sub)

        outer.addView(card, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return _set_card_lp(outer)

    return _custom_setting(_create)


def make_quick_actions_row(plugin, actions):
    """actions = list of (label, on_click)"""
    def _create(ctx, _rp, _adapter, _list_view):
        outer = FrameLayout(ctx)
        outer.setPadding(_dp(12), _dp(2), _dp(12), _dp(6))

        row = LinearLayout(ctx)
        row.setOrientation(LinearLayout.HORIZONTAL)
        n = len(actions)
        acc = accent_color()
        seg_col = blend_color(surface_color(), 0xFFFFFFFF if is_dark() else 0xFF000000, 0.08)
        for i, (label, fn) in enumerate(actions):
            btn = TextView(ctx)
            btn.setText(label)
            btn.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11.5)
            btn.setTypeface(Typeface.DEFAULT_BOLD)
            btn.setGravity(Gravity.CENTER)
            btn.setSingleLine(True)
            btn.setEllipsize(TextUtils.TruncateAt.END)
            btn.setPadding(_dp(6), _dp(10), _dp(6), _dp(10))
            btn.setTextColor(acc if i == 0 else text_primary())
            outer_r = _dpf(18)
            inner_r = _dpf(6)
            lr = outer_r if i == 0 else inner_r
            rr = outer_r if i == n - 1 else inner_r
            gd = GradientDrawable()
            gd.setCornerRadii([lr, lr, rr, rr, rr, rr, lr, lr])
            gd.setColor(alpha_color(acc, 0x24) if i == 0 else surface_color())
            try:
                rip = color_of("key_listSelector", 0x22FFFFFF if is_dark() else 0x16000000)
                btn.setBackground(RippleDrawable(ColorStateList.valueOf(rip), gd, gd))
            except Exception:
                btn.setBackground(gd)
            btn.setClickable(True)
            btn.setOnClickListener(make_click(lambda _v, f=fn: f()))
            apply_press_scale(plugin, btn)
            lp = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
            if i > 0:
                lp.leftMargin = _dp(3)
            row.addView(btn, lp)

        outer.addView(row, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return _set_card_lp(outer)

    return _custom_setting(_create)


def make_section_header(title: str):
    def _create(ctx, _rp, _adapter, _list_view):
        tv = TextView(ctx)
        tv.setText(title)
        tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13)
        tv.setTypeface(Typeface.DEFAULT_BOLD)
        tv.setTextColor(accent_color())
        tv.setBackgroundColor(0)
        tv.setPadding(_dp(22), _dp(12), _dp(22), _dp(4))
        tv.setLayoutParams(ViewGroup.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return tv
    return _custom_setting(_create)


def make_tweak_card(plugin, mod, pos: int, total: int, on_toggle_cb, on_open_cb):
    """
    Main MD3 card for a tweak:
    - Left: bold title + description under it (+ optional badge pill)
    - Right: animated MD3 switch toggling this tweak live
    - Tap card body: opens tweak's dedicated MD3 settings BottomSheet
    """
    def _create(ctx, _rp, _adapter, _list_view):
        outer = FrameLayout(ctx)
        top_p = _dp(2) if pos > 0 else _dp(1)
        bot_p = _dp(2) if pos < total - 1 else _dp(4)
        outer.setPadding(_dp(12), top_p, _dp(12), bot_p)

        card = LinearLayout(ctx)
        card.setOrientation(LinearLayout.HORIZONTAL)
        card.setGravity(Gravity.CENTER_VERTICAL)
        card.setPadding(_dp(16), _dp(13), _dp(14), _dp(13))
        card.setClickable(True)
        card.setFocusable(True)
        apply_card_shape(plugin, card, pos, total, ripple=True)
        apply_press_scale(plugin, card)

        text_col = LinearLayout(ctx)
        text_col.setOrientation(LinearLayout.VERTICAL)

        title_row = LinearLayout(ctx)
        title_row.setOrientation(LinearLayout.HORIZONTAL)
        title_row.setGravity(Gravity.CENTER_VERTICAL)

        tv_title = TextView(ctx)
        tv_title.setText(tr(mod.TITLE_KEY))
        tv_title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15.5)
        tv_title.setTypeface(Typeface.DEFAULT_BOLD)
        tv_title.setTextColor(text_primary())
        tv_title.setSingleLine(True)
        tv_title.setEllipsize(TextUtils.TruncateAt.END)
        title_row.addView(tv_title, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))

        badge_text = ""
        try:
            badge_text = mod.get_status_badge(plugin.ctx) or ""
        except Exception:
            pass
        if badge_text:
            is_warn = "!" in badge_text or "Doze" in badge_text or "Err" in badge_text
            b_col = _i32(0xFFFF7043) if is_warn else accent_color()
            b_view = _make_pill_badge(ctx, badge_text, alpha_color(b_col, 0x26), b_col)
            lp_b = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            lp_b.leftMargin = _dp(7)
            title_row.addView(b_view, lp_b)

        text_col.addView(title_row, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        tv_desc = TextView(ctx)
        tv_desc.setText(tr(mod.DESC_KEY))
        tv_desc.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.5)
        tv_desc.setTextColor(text_secondary())
        tv_desc.setMaxLines(2)
        tv_desc.setEllipsize(TextUtils.TruncateAt.END)
        lp_d = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        lp_d.topMargin = _dp(2.5)
        text_col.addView(tv_desc, lp_d)

        lp_col = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
        lp_col.rightMargin = _dp(12)
        card.addView(text_col, lp_col)

        is_on = plugin.config.get_bool(mod.ENABLED_KEY)
        sw = make_switch_view(plugin, ctx, is_on, lambda checked: on_toggle_cb(mod, checked))
        card.addView(sw)

        card.setOnClickListener(make_click(lambda _v: on_open_cb(mod)))
        outer.addView(card, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return _set_card_lp(outer)

    return _custom_setting(_create)


# ==============================================================================
# MD3 BottomSheet Builder for Tweak Detail Screens
# ==============================================================================

class M3SheetBuilder:
    """Builds a connected MD3 Expressive BottomSheet for any tweak's settings."""

    def __init__(self, plugin, act, title: str, subtitle: str = ""):
        self.plugin = plugin
        self.act = act
        self.title = title
        self.subtitle = subtitle
        self._sheet = None
        self._groups = []
        self._current_group = None

    def _ensure_group(self):
        if self._current_group is None:
            self.new_group()
        return self._current_group

    def new_group(self, header: str = ""):
        grp = {"header": header, "items": []}
        self._groups.append(grp)
        self._current_group = grp
        return self

    def add_switch(self, key: str, title: str, subtext: str = "", default: bool = False, on_change=None):
        def _build(ctx, pos, total):
            row = LinearLayout(ctx)
            row.setOrientation(LinearLayout.HORIZONTAL)
            row.setGravity(Gravity.CENTER_VERTICAL)
            row.setPadding(_dp(16), _dp(12), _dp(14), _dp(12))
            apply_card_shape(self.plugin, row, pos, total, ripple=True)

            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)
            tv = TextView(ctx)
            tv.setText(title)
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
            tv.setTypeface(Typeface.DEFAULT_BOLD)
            tv.setTextColor(text_primary())
            col.addView(tv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            if subtext:
                sv = TextView(ctx)
                sv.setText(subtext)
                sv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.2)
                sv.setTextColor(text_secondary())
                lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                lp_s.topMargin = _dp(2)
                col.addView(sv, lp_s)
            lp_c = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
            lp_c.rightMargin = _dp(10)
            row.addView(col, lp_c)

            cur = self.plugin.config.get_bool(key, default)
            def _on_t(val):
                self.plugin.config.set(key, bool(val))
                if on_change:
                    on_change(bool(val))
            sw = make_switch_view(self.plugin, ctx, cur, _on_t)
            row.addView(sw)
            row.setClickable(True)
            row.setOnClickListener(make_click(lambda _v: sw.performClick()))
            return row

        self._ensure_group()["items"].append(_build)
        return self

    def add_selector(self, key: str, title: str, items, default: int = 0, subtext: str = "", force_vertical: bool = False, on_change=None):
        items_list = [str(x) for x in items]
        def _build(ctx, pos, total):
            cur = max(0, min(len(items_list) - 1, self.plugin.config.get_int(key, default)))
            def _on_sel(idx):
                self.plugin.config.set(key, int(idx))
                if on_change:
                    on_change(int(idx))
            m3 = self.plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi")
            if m3 is not None:
                try:
                    j_str = jclass("java.lang.String")
                    from java import jarray
                    view = m3.createConnectedSelector(
                        ctx,
                        str(title),
                        str(subtext or ""),
                        jarray(j_str)(items_list),
                        int(cur),
                        bool(force_vertical),
                        make_int_cb(_on_sel),
                    )
                    apply_card_shape(self.plugin, view, pos, total, ripple=False)
                    return view
                except Exception as e:
                    log(f"[ylwayTweaks] M3 selector fallback: {e}")

            box = LinearLayout(ctx)
            box.setOrientation(LinearLayout.VERTICAL)
            box.setPadding(_dp(16), _dp(12), _dp(16), _dp(12))
            apply_card_shape(self.plugin, box, pos, total, ripple=False)
            tv = TextView(ctx)
            tv.setText(title)
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
            tv.setTypeface(Typeface.DEFAULT_BOLD)
            tv.setTextColor(text_primary())
            box.addView(tv)
            sel_refs = []
            def _refresh(active_idx):
                for i, b_tv in enumerate(sel_refs):
                    gd = GradientDrawable()
                    gd.setCornerRadius(_dpf(12))
                    gd.setColor(accent_color() if i == active_idx else blend_color(surface_color(), 0xFFFFFFFF if is_dark() else 0xFF000000, 0.1))
                    b_tv.setBackground(gd)
                    b_tv.setTextColor(contrast_on(accent_color()) if i == active_idx else text_primary())
            for i, lbl in enumerate(items_list):
                b = TextView(ctx)
                b.setText(lbl)
                b.setPadding(_dp(12), _dp(9), _dp(12), _dp(9))
                b.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5)
                b.setTypeface(Typeface.DEFAULT_BOLD)
                b.setClickable(True)
                def _pick(_v, idx=i):
                    _on_sel(idx)
                    _refresh(idx)
                b.setOnClickListener(make_click(_pick))
                lp_b = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                lp_b.topMargin = _dp(4)
                box.addView(b, lp_b)
                sel_refs.append(b)
            _refresh(cur)
            return box

        self._ensure_group()["items"].append(_build)
        return self

    def add_action(self, title: str, subtext: str = "", on_click=None, accent: bool = False, danger: bool = False, badge: str = ""):
        def _build(ctx, pos, total):
            row = LinearLayout(ctx)
            row.setOrientation(LinearLayout.HORIZONTAL)
            row.setGravity(Gravity.CENTER_VERTICAL)
            row.setPadding(_dp(16), _dp(13), _dp(16), _dp(13))
            apply_card_shape(self.plugin, row, pos, total, ripple=True)
            apply_press_scale(self.plugin, row)

            col = LinearLayout(ctx)
            col.setOrientation(LinearLayout.VERTICAL)
            tv = TextView(ctx)
            tv.setText(title)
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
            tv.setTypeface(Typeface.DEFAULT_BOLD)
            t_col = _i32(0xFFEF5350) if danger else (accent_color() if accent else text_primary())
            tv.setTextColor(t_col)
            col.addView(tv, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            if subtext:
                sv = TextView(ctx)
                sv.setText(subtext)
                sv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.2)
                sv.setTextColor(text_secondary())
                lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                lp_s.topMargin = _dp(2)
                col.addView(sv, lp_s)
            row.addView(col, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))

            if badge:
                b_col = _i32(0xFFEF5350) if danger else accent_color()
                row.addView(_make_pill_badge(ctx, badge, alpha_color(b_col, 0x24), b_col))
            else:
                chev = TextView(ctx)
                chev.setText("›")
                chev.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 20)
                chev.setTextColor(text_secondary())
                row.addView(chev)

            if on_click:
                row.setClickable(True)
                row.setOnClickListener(make_click(lambda _v: on_click()))
            return row

        self._ensure_group()["items"].append(_build)
        return self

    def add_input(self, key: str, title: str, subtext: str = "", default: str = "", numeric: bool = False, on_change=None):
        def _open():
            cur = self.plugin.config.get_str(key, str(default))
            et = EditText(self.act)
            et.setText(cur)
            et.setTextColor(text_primary())
            et.setHintTextColor(text_secondary())
            if numeric:
                et.setInputType(InputType.TYPE_CLASS_NUMBER)
            wrap = FrameLayout(self.act)
            wrap.setPadding(_dp(20), _dp(8), _dp(20), _dp(4))
            wrap.addView(et, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

            def _save(d, _w):
                val = str(et.getText().toString()).strip()
                if numeric:
                    try:
                        val_out = int(val)
                    except Exception:
                        val_out = int(default) if str(default).isdigit() else 0
                    self.plugin.config.set(key, val_out)
                    if on_change:
                        on_change(val_out)
                else:
                    self.plugin.config.set(key, val)
                    if on_change:
                        on_change(val)
                BulletinHelper.show_success(tr("saved"), get_last_fragment())
                d.dismiss()

            b = AlertDialogBuilder(self.act)
            b.set_title(title)
            b.set_view(wrap)
            b.set_positive_button(tr("ok"), _save)
            b.set_negative_button(tr("cancel"), lambda d, _w: d.dismiss())
            b.show()

        cur_val = self.plugin.config.get_str(key, str(default))
        shown = cur_val if len(cur_val) <= 28 else (cur_val[:26] + "…")
        disp_sub = f"{subtext}\n{shown}" if (subtext and shown) else (shown or subtext)
        return self.add_action(title, disp_sub, on_click=_open)

    def add_info(self, title: str, body: str):
        def _build(ctx, pos, total):
            box = LinearLayout(ctx)
            box.setOrientation(LinearLayout.VERTICAL)
            box.setPadding(_dp(16), _dp(12), _dp(16), _dp(12))
            apply_card_shape(self.plugin, box, pos, total, ripple=False)
            if title:
                tv = TextView(ctx)
                tv.setText(title)
                tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5)
                tv.setTypeface(Typeface.DEFAULT_BOLD)
                tv.setTextColor(accent_color())
                box.addView(tv)
            bv = TextView(ctx)
            bv.setText(body)
            bv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.6)
            bv.setTextColor(text_secondary())
            lp_b = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            lp_b.topMargin = _dp(3)
            box.addView(bv, lp_b)
            return box

        self._ensure_group()["items"].append(_build)
        return self

    def show(self):
        ctx = self.act
        root = LinearLayout(ctx)
        root.setOrientation(LinearLayout.VERTICAL)
        root.setBackgroundColor(canvas_bg_color())

        # Drag handle pill
        handle_wrap = FrameLayout(ctx)
        handle_wrap.setPadding(0, _dp(10), 0, _dp(6))
        handle = View(ctx)
        h_bg = GradientDrawable()
        h_bg.setCornerRadius(_dpf(3))
        h_bg.setColor(alpha_color(text_secondary(), 0x66))
        handle.setBackground(h_bg)
        handle_wrap.addView(handle, FrameLayout.LayoutParams(_dp(40), _dp(4.5), Gravity.CENTER))
        root.addView(handle_wrap, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        # Header
        hdr = LinearLayout(ctx)
        hdr.setOrientation(LinearLayout.VERTICAL)
        hdr.setPadding(_dp(20), _dp(2), _dp(20), _dp(10))
        t_tv = TextView(ctx)
        t_tv.setText(self.title)
        t_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 20)
        t_tv.setTypeface(Typeface.DEFAULT_BOLD)
        t_tv.setTextColor(text_primary())
        hdr.addView(t_tv)
        if self.subtitle:
            s_tv = TextView(ctx)
            s_tv.setText(self.subtitle)
            s_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.8)
            s_tv.setTextColor(text_secondary())
            lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            lp_s.topMargin = _dp(2)
            hdr.addView(s_tv, lp_s)
        root.addView(hdr, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        # Scroll body
        scroll = ScrollView(ctx)
        scroll.setVerticalScrollBarEnabled(False)
        content = LinearLayout(ctx)
        content.setOrientation(LinearLayout.VERTICAL)
        content.setPadding(_dp(12), _dp(2), _dp(12), _dp(18))

        for grp in self._groups:
            if not grp["items"]:
                continue
            if grp["header"]:
                gt = TextView(ctx)
                gt.setText(grp["header"])
                gt.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.8)
                gt.setTypeface(Typeface.DEFAULT_BOLD)
                gt.setTextColor(accent_color())
                gt.setPadding(_dp(10), _dp(10), _dp(10), _dp(5))
                content.addView(gt)
            n = len(grp["items"])
            for i, builder_fn in enumerate(grp["items"]):
                item_v = builder_fn(ctx, i, n)
                lp = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                if i > 0:
                    lp.topMargin = _dp(2.5)
                content.addView(item_v, lp)

        # Close pill button
        close_btn = TextView(ctx)
        close_btn.setText(tr("close"))
        close_btn.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
        close_btn.setTypeface(Typeface.DEFAULT_BOLD)
        close_btn.setGravity(Gravity.CENTER)
        acc = accent_color()
        close_btn.setTextColor(contrast_on(acc))
        c_bg = GradientDrawable()
        c_bg.setCornerRadius(_dpf(22))
        c_bg.setColor(acc)
        close_btn.setBackground(c_bg)
        close_btn.setPadding(0, _dp(13), 0, _dp(13))
        close_btn.setClickable(True)
        close_btn.setOnClickListener(make_click(lambda _v: self.dismiss()))
        apply_press_scale(self.plugin, close_btn)
        lp_btn = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        lp_btn.topMargin = _dp(14)
        content.addView(close_btn, lp_btn)

        scroll.addView(content, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        root.addView(scroll, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        b = BottomSheet.Builder(ctx)
        b.setCustomView(root)
        b.setApplyBottomPadding(False)
        sheet = b.create()
        self._sheet = sheet
        sheet.show()
        return sheet

    def dismiss(self):
        if self._sheet is not None:
            try:
                self._sheet.dismiss()
            except Exception:
                pass
            self._sheet = None

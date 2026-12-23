# -*- coding: utf-8 -*-
"""
Material Design 3 Expressive UI framework for ylwayTweaks v0.1.
- Clean 28dp rounded BottomSheet with floating semi-transparent handle OUTSIDE the sheet (no double layer!)
- Generous 14dp gap between groups even without headers (fixes cramped action rows like Stop Downloads)
- Transparent hero header (NO card background)
- 3-button MD3 nav bar (NO outer card background; each button has its own pill surface, active = accent)
- Live 1-second ticker for M3SheetBuilder (auto-stopped on dismiss!)
"""
import traceback

from android.content import DialogInterface
from android.content.res import ColorStateList
from android.graphics import Color, Typeface
from android.graphics.drawable import GradientDrawable, RippleDrawable
from android.os import Handler, Looper
from android.text import InputType, TextUtils
from android.util import TypedValue
from android.view import Gravity, MotionEvent, View, ViewGroup
from android.webkit import ValueCallback
from android.widget import EditText, FrameLayout, LinearLayout, ScrollView, TextView
from android_utils import log
from client_utils import get_last_fragment
from java import dynamic_proxy, jarray, jclass
from java.lang import Runnable as JRunnable
from org.telegram.messenger import AndroidUtilities
from org.telegram.ui.ActionBar import BottomSheet, Theme
from ui.alert import AlertDialogBuilder
from ui.bulletin import BulletinHelper
from ui.settings import Custom, SimpleSettingFactory

from .i18n import tr

MATCH_PARENT = -1
WRAP_CONTENT = -2

_PROXY_REFS = []
_PINNED_REFS = []


def _keep(obj):
    _PROXY_REFS.append(obj)
    if len(_PROXY_REFS) > 600:
        del _PROXY_REFS[:200]
    return obj


def _keep_pinned(obj):
    """Stores long-lived shell/drawer/timer proxies outside the rotating _PROXY_REFS buffer."""
    _PINNED_REFS.append(obj)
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
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi") if plugin else None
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
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi") if plugin else None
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
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi") if plugin else None
    if m3 is not None:
        try:
            return m3.createM3Switch(ctx, bool(checked), make_bool_cb(on_toggle))
        except Exception:
            pass
    state = [bool(checked)]
    btn = FrameLayout(ctx)
    bg = GradientDrawable()
    bg.setCornerRadius(_dpf(15))
    bg.setColor(accent_color() if state[0] else blend_color(surface_color(), 0xFFFFFFFF if is_dark() else 0xFF000000, 0.14))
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
        bg.setColor(accent_color() if state[0] else blend_color(surface_color(), 0xFFFFFFFF if is_dark() else 0xFF000000, 0.14))
        lbl.setText("ON" if state[0] else "OFF")
        lbl.setTextColor(contrast_on(accent_color()) if state[0] else text_secondary())
        on_toggle(state[0])
    btn.setOnClickListener(make_click(_tap))
    return btn


def make_pill_badge(ctx, text: str, bg_col: int, fg_col: int):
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


def make_pill_button(plugin, ctx, label: str, filled: bool, on_tap, danger: bool = False):
    btn = TextView(ctx)
    btn.setText(label)
    btn.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.2)
    btn.setTypeface(Typeface.DEFAULT_BOLD)
    btn.setGravity(Gravity.CENTER)
    btn.setSingleLine(True)
    btn.setPadding(_dp(12), _dp(7), _dp(12), _dp(7))
    acc = _i32(0xFFEF5350) if danger else accent_color()
    gd = GradientDrawable()
    gd.setCornerRadius(_dpf(16))
    if filled:
        gd.setColor(acc)
        btn.setTextColor(contrast_on(acc))
    else:
        gd.setColor(alpha_color(acc, 0x24))
        btn.setTextColor(acc)
    btn.setBackground(gd)
    btn.setClickable(True)
    btn.setOnClickListener(make_click(lambda _v: on_tap()))
    apply_press_scale(plugin, btn)
    return btn


def present_clean_sheet(plugin, act, card_view, bg_col: int, on_dismiss=None, attach_handle_drag: bool = True):
    """
    Single clean 28dp top-rounded BottomSheet card with a semi-transparent drag handle pill
    floating ABOVE the card (nothing behind the pill, zero double-layer artifact!).
    """
    outer = LinearLayout(act)
    outer.setOrientation(LinearLayout.VERTICAL)
    outer.setGravity(Gravity.CENTER_HORIZONTAL)
    outer.setBackgroundColor(Color.TRANSPARENT)
    outer.setPadding(0, _dp(26), 0, 0)
    outer.setClipChildren(False)
    outer.setClipToPadding(False)

    # Generous touch zone for the floating semi-transparent drag handle pill ABOVE the sheet card
    handle_zone = LinearLayout(act)
    handle_zone.setOrientation(LinearLayout.VERTICAL)
    handle_zone.setGravity(Gravity.CENTER)
    handle_zone.setPadding(0, _dp(10), 0, _dp(10))
    handle_zone.setBackgroundColor(Color.TRANSPARENT)

    handle = View(act)
    h_bg = GradientDrawable()
    h_bg.setCornerRadius(_dpf(3))
    h_bg.setColor(_i32(0xA6FFFFFF))
    handle.setBackground(h_bg)
    handle_zone.addView(handle, LinearLayout.LayoutParams(_dp(42), _dp(4.5)))
    outer.addView(handle_zone, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    # Single clean 28dp rounded top sheet card (zero border/stroke)
    r28 = _dpf(28.0)
    c_bg = GradientDrawable()
    c_bg.setColor(_i32(bg_col))
    c_bg.setCornerRadii([r28, r28, r28, r28, 0.0, 0.0, 0.0, 0.0])
    card_view.setBackground(c_bg)
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi") if plugin else None
    if m3 is not None:
        try:
            m3.applyTopRoundedClip(card_view, 28.0)
        except Exception:
            pass
    outer.addView(card_view, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    b = BottomSheet.Builder(act)
    b.setCustomView(outer)
    try:
        b.setApplyTopPadding(False)
    except Exception:
        pass
    try:
        b.setApplyBottomPadding(False)
    except Exception:
        pass
    sheet = b.create()
    try:
        sheet.setApplyTopPadding(False)
    except Exception:
        pass
    try:
        sheet.setApplyBottomPadding(False)
    except Exception:
        pass
    try:
        sheet.setCanDismissWithSwipe(False)
    except Exception:
        pass
    try:
        sheet.setCanceledOnTouchOutside(True)
    except Exception:
        pass
    try:
        sheet.setCanDismissWithTouchOutside(True)
    except Exception:
        pass
    if m3 is not None:
        try:
            m3.stripBottomSheetChrome(sheet, int(_i32(bg_col)))
        except Exception:
            pass
        if attach_handle_drag:
            try:
                class _DismissRun(dynamic_proxy(JRunnable)):
                    def run(inner_self):
                        try:
                            sheet.dismiss()
                        except Exception:
                            pass
                m3.attachHandleDragToDismiss(handle_zone, outer, _keep(_DismissRun()))
            except Exception:
                pass
    # Tapping transparent area around handle_zone (above card) also dismisses cleanly
    outer.setOnClickListener(make_click(lambda _v: sheet.dismiss()))
    card_view.setClickable(True)
    # Track active sheet stack so toasts ALWAYS render over the topmost open BottomSheet!
    if plugin is not None:
        if not hasattr(plugin, "_sheet_stack"):
            plugin._sheet_stack = []
        plugin._sheet_stack.append(sheet)

    class _Dis(dynamic_proxy(DialogInterface.OnDismissListener)):
        def onDismiss(self, _d):
            if plugin is not None and hasattr(plugin, "_sheet_stack"):
                try:
                    plugin._sheet_stack.remove(sheet)
                except ValueError:
                    pass
            if on_dismiss is not None:
                try:
                    on_dismiss()
                except Exception:
                    pass
    sheet.setOnDismissListener(_keep(_Dis()))
    sheet.show()
    # Strip once more after show/layout in case BottomSheet re-applies padding / swipe flag
    if m3 is not None:
        try:
            m3.stripBottomSheetChrome(sheet, int(_i32(bg_col)))
        except Exception:
            pass
    sheet._ylway_handle_zone = handle_zone
    return sheet


def _custom_setting(create_fn, bind_fn=None, is_shadow: bool = True):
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

    factory = SimpleSettingFactory(_create_wrapped, _bind, is_clickable=False, is_shadow=bool(is_shadow))
    _keep(factory)
    return Custom(factory=factory.instance.java if hasattr(factory, "instance") else factory)


def make_hero_header(plugin, version: str, installed_n: int, active_n: int, on_menu_fallback=None):
    """Transparent hero header (NO card background!)."""
    def _create(ctx, _rp, _adapter, _list_view):
        outer = LinearLayout(ctx)
        outer.setOrientation(LinearLayout.VERTICAL)
        outer.setBackgroundColor(Color.TRANSPARENT)
        outer.setPadding(_dp(18), _dp(8), _dp(16), _dp(8))

        top = LinearLayout(ctx)
        top.setOrientation(LinearLayout.HORIZONTAL)
        top.setGravity(Gravity.CENTER_VERTICAL)

        title = TextView(ctx)
        title.setText("ylwayTweaks")
        title.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 25)
        title.setTypeface(Typeface.DEFAULT_BOLD)
        title.setTextColor(text_primary())
        top.addView(title, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))

        acc = accent_color()
        pill = make_pill_badge(ctx, "@ylway", alpha_color(acc, 0x26), acc)
        top.addView(pill, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))

        if on_menu_fallback is not None:
            more = TextView(ctx)
            more.setText("⋮")
            more.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 20)
            more.setTypeface(Typeface.DEFAULT_BOLD)
            more.setTextColor(text_primary())
            more.setGravity(Gravity.CENTER)
            more.setPadding(_dp(10), _dp(2), _dp(4), _dp(2))
            more.setClickable(True)
            more.setOnClickListener(make_click(lambda v: on_menu_fallback(v)))
            lp_m = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            lp_m.leftMargin = _dp(6)
            top.addView(more, lp_m)

        outer.addView(top, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        sub = TextView(ctx)
        sub.setText(tr("brand_sub", ver=version, installed=installed_n, active=active_n))
        sub.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.8)
        sub.setTextColor(text_secondary())
        lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        lp_s.topMargin = _dp(2)
        outer.addView(sub, lp_s)
        outer.setLayoutParams(ViewGroup.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return outer

    return _custom_setting(_create)


def make_nav_bar(plugin, labels, selected_idx: int, on_select):
    """3-button MD3 nav bar with NO outer card background; selected tab is solid accent."""
    lbls = [str(x) for x in labels]

    def _create(ctx, _rp, _adapter, _list_view):
        outer = FrameLayout(ctx)
        outer.setBackgroundColor(Color.TRANSPARENT)
        outer.setPadding(_dp(12), _dp(2), _dp(12), _dp(8))
        row = LinearLayout(ctx)
        row.setOrientation(LinearLayout.HORIZONTAL)
        for i, lbl in enumerate(lbls):
            active = (i == selected_idx)
            b = TextView(ctx)
            b.setText(lbl)
            b.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13)
            b.setTypeface(Typeface.DEFAULT_BOLD)
            b.setGravity(Gravity.CENTER)
            b.setSingleLine(True)
            b.setPadding(_dp(8), _dp(11), _dp(8), _dp(11))
            gd = GradientDrawable()
            gd.setCornerRadius(_dpf(22 if active else 14))
            gd.setColor(accent_color() if active else surface_color())
            b.setBackground(gd)
            b.setTextColor(contrast_on(accent_color()) if active else text_primary())
            b.setClickable(True)
            b.setOnClickListener(make_click(lambda _v, idx=i: on_select(idx)))
            lp = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0)
            if i > 0:
                lp.leftMargin = _dp(6)
            row.addView(b, lp)
        outer.addView(row, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        outer.setLayoutParams(ViewGroup.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return outer

    return _custom_setting(_create)


def make_section_header(title: str):
    def _create(ctx, _rp, _adapter, _list_view):
        tv = TextView(ctx)
        tv.setText(title)
        tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13)
        tv.setTypeface(Typeface.DEFAULT_BOLD)
        tv.setTextColor(accent_color())
        tv.setBackgroundColor(Color.TRANSPARENT)
        tv.setPadding(_dp(20), _dp(12), _dp(20), _dp(4))
        tv.setLayoutParams(ViewGroup.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        return tv
    return _custom_setting(_create)


def make_custom_row(create_view_fn):
    return _custom_setting(create_view_fn)


# ==============================================================================
# MD3 BottomSheet Builder (Clean 28dp rounded top + floating handle + 1s live ticks!)
# ==============================================================================

def show_sheet_toast(plugin, sheet, message: str, is_error: bool = False):
    """Shows a floating pill toast DIRECTLY OVER the topmost open BottomSheet so it's never hidden behind it."""
    target = sheet
    use_overlay = True
    if plugin is not None and hasattr(plugin, "config"):
        try:
            use_overlay = bool(plugin.config.get_bool("ui_toast_overlay", True))
        except Exception:
            pass
    if use_overlay:
        if target is None and plugin is not None:
            stack = getattr(plugin, "_sheet_stack", None)
            if stack:
                target = stack[-1]
        m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi") if plugin else None
        if m3 is not None and target is not None:
            try:
                m3.showOverlayToast(target, str(message), bool(is_error))
                return
            except Exception:
                pass
    try:
        if is_error:
            BulletinHelper.show_error(str(message), get_last_fragment())
        else:
            BulletinHelper.show_success(str(message), get_last_fragment())
    except Exception:
        pass


def make_wavy_progress(plugin, ctx, color=None):
    wavy_cls = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi$WavyProgressView") if plugin else None
    if wavy_cls is not None:
        try:
            v = wavy_cls(ctx, int(_i32(accent_color() if color is None else color)))
            sz = _dp(30)
            v.setLayoutParams(LinearLayout.LayoutParams(sz, sz))
            return v
        except Exception:
            pass
    from android.widget import ProgressBar
    return ProgressBar(ctx)


def make_morph_checkbox(plugin, ctx, checked: bool, on_toggle):
    """M3 Expressive morphing checkbox (rounded square -> scalloped cookie with animated checkmark)."""
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi") if plugin else None
    if m3 is not None:
        try:
            return m3.createM3MorphCheckbox(ctx, bool(checked), make_bool_cb(on_toggle))
        except Exception:
            pass
    return make_switch_view(plugin, ctx, checked, on_toggle)


def make_split_button(plugin, ctx, primary_label: str, on_primary, on_toggle_expand):
    """Optical M3 Expressive split button (left action + right morphing chevron)."""
    m3 = plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi") if plugin else None
    if m3 is not None:
        try:
            return m3.createSplitButton(
                ctx,
                str(primary_label),
                make_bool_cb(lambda _v: on_primary()),
                make_bool_cb(on_toggle_expand),
            )
        except Exception:
            pass
    return make_pill_button(plugin, ctx, primary_label, True, lambda _v: on_primary())


class M3SheetBuilder:
    def __init__(self, plugin, act, title: str, subtitle: str = "", version: str = "", toggle_key: str = "", toggle_default: bool = True, on_toggle=None):
        self.plugin = plugin
        self.act = act
        self.title = title
        self.subtitle = subtitle
        self.version = str(version or "")
        self.toggle_key = str(toggle_key or "")
        self.toggle_default = bool(toggle_default)
        self.on_toggle = on_toggle
        self._sheet = None
        self._groups = []
        self._current_group = None
        self._live_updaters = []
        self._handler = None
        self._tick_runnable = None
        self._alive = False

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
                self.refresh_live()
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
                self.refresh_live()
            m3 = self.plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi")
            if m3 is not None:
                try:
                    view = m3.createConnectedSelector(
                        ctx, str(title), str(subtext or ""),
                        jarray(jclass("java.lang.String"))(items_list),
                        int(cur), bool(force_vertical), make_int_cb(_on_sel),
                    )
                    apply_card_shape(self.plugin, view, pos, total, ripple=False)
                    return view
                except Exception as e:
                    log(f"[ylwayTweaks] selector fallback: {e}")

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
                b.setOnClickListener(make_click(lambda _v, idx=i: (_on_sel(idx), _refresh(idx))))
                lp_b = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                lp_b.topMargin = _dp(4)
                box.addView(b, lp_b)
                sel_refs.append(b)
            _refresh(cur)
            return box

        self._ensure_group()["items"].append(_build)
        return self

    def add_action(self, title: str, subtext: str = "", on_click=None, accent: bool = False, danger: bool = False, badge: str = "", live_sub_fn=None):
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

            sv = None
            init_sub = live_sub_fn() if live_sub_fn else subtext
            if init_sub or live_sub_fn:
                sv = TextView(ctx)
                sv.setText(str(init_sub))
                sv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.2)
                sv.setTextColor(text_secondary())
                lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                lp_s.topMargin = _dp(2)
                col.addView(sv, lp_s)
                if live_sub_fn:
                    self._live_updaters.append(lambda s=sv, f=live_sub_fn: s.setText(str(f())))
            row.addView(col, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1.0))

            if badge:
                b_col = _i32(0xFFEF5350) if danger else accent_color()
                row.addView(make_pill_badge(ctx, badge, alpha_color(b_col, 0x24), b_col))
            else:
                chev = TextView(ctx)
                chev.setText("›")
                chev.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 20)
                chev.setTextColor(text_secondary())
                row.addView(chev)

            if on_click:
                row.setClickable(True)
                row.setOnClickListener(make_click(lambda _v: (on_click(), self.refresh_live())))
            return row

        self._ensure_group()["items"].append(_build)
        return self

    def add_input(self, key: str, title: str, subtext: str = "", default: str = "", numeric: bool = False, on_change=None):
        def _fmt_sub():
            cur_val = self.plugin.config.get_str(key, str(default))
            shown = cur_val if len(cur_val) <= 28 else (cur_val[:26] + "…")
            return f"{subtext}\n{shown}" if (subtext and shown) else (shown or subtext)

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
                self.refresh_live()
                show_sheet_toast(self.plugin, self._sheet, tr("saved"))
                if d is not None:
                    d.dismiss()

            from org.telegram.ui.ActionBar import AlertDialog as TgAlertDialog

            class _Pos(dynamic_proxy(TgAlertDialog.OnButtonClickListener)):
                def onClick(inner_self, d, w):
                    _save(d, w)

            b = TgAlertDialog.Builder(self.act)
            b.setTitle(title)
            b.setView(wrap)
            b.setPositiveButton(tr("ok"), _keep(_Pos()))
            b.setNegativeButton(tr("cancel"), None)
            b.show()

        return self.add_action(title, "", on_click=_open, live_sub_fn=_fmt_sub)

    def add_info(self, title: str, body: str, live_body_fn=None):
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
            bv.setText(str(live_body_fn() if live_body_fn else body))
            bv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.6)
            bv.setTextColor(text_secondary())
            lp_b = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            lp_b.topMargin = _dp(3)
            box.addView(bv, lp_b)
            if live_body_fn is not None:
                self._live_updaters.append(lambda b=bv, f=live_body_fn: b.setText(str(f())))
            return box

        self._ensure_group()["items"].append(_build)
        return self

    def refresh_live(self):
        for fn in list(self._live_updaters):
            try:
                fn()
            except Exception:
                pass

    def _start_ticker(self):
        if not self._live_updaters:
            return
        self._alive = True
        self._handler = Handler(Looper.getMainLooper())

        class _Tick(dynamic_proxy(JRunnable)):
            def run(inner_self):
                if not self._alive:
                    return
                self.refresh_live()
                if self._handler is not None and self._alive:
                    self._handler.postDelayed(inner_self, 1000)

        self._tick_runnable = _keep(_Tick())
        self._handler.postDelayed(self._tick_runnable, 1000)

    def _stop_ticker(self):
        self._alive = False
        if self._handler is not None and self._tick_runnable is not None:
            try:
                self._handler.removeCallbacks(self._tick_runnable)
            except Exception:
                pass
        self._handler = None
        self._tick_runnable = None

    def show(self):
        ctx = self.act
        bg_col = canvas_bg_color()
        hdr_col = bg_col
        card = LinearLayout(ctx)
        card.setOrientation(LinearLayout.VERTICAL)

        # A1: Flat top header (NO bottom corners!) — fills cleanly up under the status bar when expanded
        hdr = LinearLayout(ctx)
        hdr.setOrientation(LinearLayout.VERTICAL)
        hdr.setPadding(_dp(20), _dp(18), _dp(18), _dp(16))
        hdr.setBackgroundColor(_i32(hdr_col))

        title_row = LinearLayout(ctx)
        title_row.setOrientation(LinearLayout.HORIZONTAL)
        title_row.setGravity(Gravity.CENTER_VERTICAL)

        t_tv = TextView(ctx)
        t_tv.setText(self.title)
        t_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 20)
        t_tv.setTypeface(Typeface.DEFAULT_BOLD)
        t_tv.setTextColor(text_primary())
        title_row.addView(t_tv, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))

        if self.version:
            acc = accent_color()
            ver_pill = make_pill_badge(ctx, f"v{self.version}", alpha_color(acc, 0x26), acc)
            lp_v = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
            lp_v.leftMargin = _dp(8)
            title_row.addView(ver_pill, lp_v)

        title_row.addView(View(ctx), LinearLayout.LayoutParams(0, 1, 1.0))

        body_wrap_ref = [None]

        def _apply_enabled_state(is_on: bool, animate: bool = True):
            bw = body_wrap_ref[0]
            if bw is None:
                return
            if animate:
                d_in = self.plugin._anim_ms(220) if (self.plugin is not None and hasattr(self.plugin, "_anim_ms")) else 220
                d_out = self.plugin._anim_ms(190) if (self.plugin is not None and hasattr(self.plugin, "_anim_ms")) else 190
                if is_on:
                    bw.setVisibility(View.VISIBLE)
                    bw.animate().alpha(1.0).scaleY(1.0).setDuration(int(d_in)).start()
                else:
                    bw.animate().alpha(0.0).scaleY(0.96).setDuration(int(d_out)).withEndAction(
                        _keep(type("_H", (dynamic_proxy(JRunnable),), {"run": lambda _s: bw.setVisibility(View.GONE)})())
                    ).start()
            else:
                bw.setAlpha(1.0 if is_on else 0.0)
                bw.setVisibility(View.VISIBLE if is_on else View.GONE)

        init_on = True
        if self.toggle_key:
            init_on = self.plugin.config.get_bool(self.toggle_key, self.toggle_default)

            def _hdr_toggle(val):
                self.plugin.config.set(self.toggle_key, bool(val))
                _apply_enabled_state(bool(val), animate=True)
                if self.on_toggle is not None:
                    self.on_toggle(bool(val))
                self.refresh_live()

            sw = make_switch_view(self.plugin, ctx, init_on, _hdr_toggle)
            title_row.addView(sw)

        hdr.addView(title_row, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        if self.subtitle:
            s_tv = TextView(ctx)
            s_tv.setText(self.subtitle)
            s_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.6)
            s_tv.setTextColor(text_secondary())
            lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            lp_s.topMargin = _dp(4)
            hdr.addView(s_tv, lp_s)
        card.addView(hdr, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        # A1: Smooth gradient transition + convex 28dp TOP corners on the settings container below header!
        m3 = self.plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi") if self.plugin else None
        if m3 is not None:
            try:
                card.addView(m3.createGradientFade(ctx, int(_i32(hdr_col)), 10.0, True))
            except Exception:
                pass

        body_shell = LinearLayout(ctx)
        body_shell.setOrientation(LinearLayout.VERTICAL)
        r28 = _dpf(28.0)
        bs_bg = GradientDrawable()
        bs_bg.setColor(_i32(bg_col))
        bs_bg.setCornerRadii([r28, r28, r28, r28, 0.0, 0.0, 0.0, 0.0])
        body_shell.setBackground(bs_bg)

        scroll = ScrollView(ctx)
        scroll.setVerticalScrollBarEnabled(False)
        scroll_inner = LinearLayout(ctx)
        scroll_inner.setOrientation(LinearLayout.VERTICAL)

        content = LinearLayout(ctx)
        content.setOrientation(LinearLayout.VERTICAL)
        content.setPadding(_dp(12), _dp(12), _dp(12), _dp(48))
        body_wrap_ref[0] = content

        visible_groups = [g for g in self._groups if g["items"]]
        for g_idx, grp in enumerate(visible_groups):
            if grp["header"]:
                gt = TextView(ctx)
                gt.setText(grp["header"])
                gt.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.8)
                gt.setTypeface(Typeface.DEFAULT_BOLD)
                gt.setTextColor(accent_color())
                gt.setPadding(_dp(10), _dp(14 if g_idx > 0 else 6), _dp(10), _dp(6))
                content.addView(gt)
            n = len(grp["items"])
            for i, builder_fn in enumerate(grp["items"]):
                item_v = builder_fn(ctx, i, n)
                lp = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
                if i > 0:
                    lp.topMargin = _dp(2.5)
                elif g_idx > 0 and not grp["header"]:
                    lp.topMargin = _dp(14)
                content.addView(item_v, lp)

        scroll_inner.addView(content, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        _apply_enabled_state(init_on, animate=False)

        scroll.addView(scroll_inner, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        # Wrap ScrollView in elastic bottom "End" overscroll (wavy wheel -> convex accent End pill, spring back only!)
        scroll_host = scroll
        if m3 is not None:
            try:
                scroll_host = m3.createElasticScrollShell(ctx, scroll, False, None)
                m3.setElasticBottomEnabled(scroll_host, bool(self.plugin.config.get_bool("ui_elastic_end", True)))
            except Exception as e:
                log(f"[ylwayTweaks] sheet elastic fallback: {e}")
        body_shell.addView(scroll_host, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1.0))
        card.addView(body_shell, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1.0))

        self._sheet = present_clean_sheet(self.plugin, ctx, card, hdr_col, on_dismiss=self._stop_ticker, attach_handle_drag=False)
        # Dynamic height: wrap_content capped at 70% screen height -> 100% fullscreen (fills status bar!) -> peek -> fast swipe dismiss!
        if m3 is not None and self._sheet is not None:
            try:
                from android.view import View as _V
                from org.telegram.messenger import AndroidUtilities
                dm = ctx.getResources().getDisplayMetrics()
                screen_w = int(dm.widthPixels)
                screen_h = int(dm.heightPixels)
                cap_h = int(screen_h * 0.70)
                sb_h = int(AndroidUtilities.statusBarHeight)
                # Measure natural content height so short sheets stay compact!
                w_spec = _V.MeasureSpec.makeMeasureSpec(screen_w, _V.MeasureSpec.EXACTLY)
                h_spec = _V.MeasureSpec.makeMeasureSpec(0, _V.MeasureSpec.UNSPECIFIED)
                hdr.measure(w_spec, h_spec)
                scroll_inner.measure(w_spec, h_spec)
                natural_h = int(hdr.getMeasuredHeight()) + int(scroll_inner.getMeasuredHeight()) + _dp(18)
                peek_h = min(max(_dp(210), natural_h), cap_h)
                full_h = screen_h
                lp_c = card.getLayoutParams()
                if lp_c is not None:
                    lp_c.height = peek_h
                    card.setLayoutParams(lp_c)

                handle_zone = getattr(self._sheet, "_ylway_handle_zone", None)

                class _HdrDis(dynamic_proxy(JRunnable)):
                    def run(inner_self):
                        self.dismiss()
                m3.attachTwoStageSheetDrag(hdr, card, handle_zone, sb_h, int(hdr.getPaddingTop()), peek_h, full_h, _keep(_HdrDis()))
            except Exception as e:
                log(f"[ylwayTweaks] dynamic sheet height warn: {e}")
        self._start_ticker()
        return self._sheet

    def dismiss(self):
        self._stop_ticker()
        if self._sheet is not None:
            try:
                self._sheet.dismiss()
            except Exception:
                pass
            self._sheet = None

# -*- coding: utf-8 -*-
"""
Pill (Pill Stack to Header) v0.4.
- Uses bundled pillstack.dex — lazy-loaded ONLY when enabled (zero startup cost!).
- Maps X% (0-100%) and Y% (0-100%) percentage sliders directly to screen-aware dp offsets.
- Immediately calls Main.pyFlushConfigFull() on every change & on AppEvent.RESUME so theme
  switches, chat returns, and fragment recreations never break positioning!
"""
from android_utils import log, run_on_ui_thread
from org.telegram.messenger import ApplicationLoader

from ylway_pkg.i18n import get_lang
from ylway_pkg.ui_m3 import show_sheet_toast

MOD_ID = "pill"
ENABLED_KEY = "mod_pill_enabled"
SECTION = "ui"
TITLE_KEY = "t_pill_title"
DESC_KEY = "t_pill_desc"

ENTRY_CLASS = "com.maxplugins.pillstack.Main"
PREFS_NAME = "pill_stack_prefs"

_cls = [None]
_loaded = [False]


def _pct_to_offsets(ctx):
    """Converts active positioning mode (0 = %, 1 = exact dp) into dp offsets for PillStack Main."""
    mode = ctx.config.get_int("pill_pos_mode", 0)
    if mode == 1:
        fine_x = ctx.config.get_int("pill_offset_dp", 0)
        fine_y = ctx.config.get_int("pill_offset_top_dp", 0)
        off_x = int(fine_x)
        off_r = max(0, -int(fine_x))
        off_y = int(fine_y)
        return off_x, off_r, off_y

    app = ApplicationLoader.applicationContext
    w_dp, h_dp = 392.0, 820.0
    try:
        dm = app.getResources().getDisplayMetrics()
        dens = max(1.0, float(dm.density))
        w_dp = float(dm.widthPixels) / dens
        h_dp = float(dm.heightPixels) / dens
    except Exception:
        pass
    x_pct = max(0, min(100, ctx.config.get_int("pill_pos_x_pct", 50)))
    y_pct = max(0, min(100, ctx.config.get_int("pill_pos_y_pct", 8)))

    # Map X% (0..100) across safe header width (left edge to right edge)
    usable_w = max(80.0, w_dp - 120.0)
    off_x = int(round((x_pct / 100.0) * usable_w))
    off_r = int(round(((100 - x_pct) / 100.0) * usable_w))
    # Map Y% (0..100) across header/screen range
    usable_h = max(60.0, h_dp * 0.25)
    off_y = int(round((y_pct / 100.0) * usable_h))
    return off_x, max(0, off_r), off_y


def _flush_dex_config(full: bool = True):
    entry = _cls[0]
    if entry is None or not _loaded[0]:
        return
    names = ("pyFlushConfigFull", "pyFlushConfig") if full else ("pyFlushConfig", "pyFlushConfigFull")
    for mn in names:
        try:
            m = entry.getDeclaredMethod(mn)
            m.setAccessible(True)
            m.invoke(None)
            return
        except Exception:
            pass


def _sync_prefs(ctx, flush: bool = True, full: bool = True):
    try:
        sp = ApplicationLoader.applicationContext.getSharedPreferences(PREFS_NAME, 0)
        ed = sp.edit()
        for k in ("hide_title", "expanded_only", "align_right"):
            ed.putBoolean(k, ctx.config.get_bool(f"pill_{k}", False))
        off_x, off_r, off_y = _pct_to_offsets(ctx)
        ed.putInt("offset_dp", off_x)
        ed.putInt("offset_right_dp", off_r)
        ed.putInt("offset_top_dp", off_y)
        ed.commit()
        if flush:
            run_on_ui_thread(lambda: _flush_dex_config(full=full))
    except Exception as e:
        log(f"[ylwayTweaks:pill] sync warn: {e}")


def get_status_badge(ctx) -> str:
    return "ON" if _loaded[0] else ""


def on_app_event(ctx, event_type):
    if not _loaded[0] or not ctx.config.get_bool(ENABLED_KEY, False):
        return
    try:
        ev_s = str(event_type).upper()
        if "START" in ev_s or "RESUME" in ev_s:
            _sync_prefs(ctx, flush=True, full=True)
    except Exception:
        pass


def enable(ctx):
    _sync_prefs(ctx, flush=False)
    if _loaded[0]:
        _flush_dex_config(full=True)
        return
    try:
        cl = ctx.load_bundled_dex("pillstack.dex")
        if cl is None:
            return
        entry = cl.loadClass(ENTRY_CLASS)
        _cls[0] = entry
        invoked = False
        for mname in ("load", "init", "enable"):
            try:
                m = entry.getDeclaredMethod(mname)
                m.setAccessible(True)
                m.invoke(None)
                invoked = True
                break
            except Exception:
                pass
        if not invoked:
            for mname in ("init", "load", "enable"):
                try:
                    m = entry.getDeclaredMethod(mname, ApplicationLoader.applicationContext.getClass())
                    m.setAccessible(True)
                    m.invoke(None, ApplicationLoader.applicationContext)
                    invoked = True
                    break
                except Exception:
                    pass
        if not invoked:
            log("[ylwayTweaks:pill] ERROR: no load()/init() method invoked!")
            return
        _loaded[0] = True
        _sync_prefs(ctx, flush=True, full=True)
        log("[ylwayTweaks:pill] pillstack.dex loaded & flushed")
    except Exception as e:
        log(f"[ylwayTweaks:pill] load warn: {e}")


def disable(ctx):
    if not _loaded[0] or _cls[0] is None:
        return
    for mname in ("unload", "disable", "stop"):
        try:
            m = _cls[0].getDeclaredMethod(mname)
            m.setAccessible(True)
            m.invoke(None)
            break
        except Exception:
            pass
    _loaded[0] = False


def on_unload(ctx):
    disable(ctx)


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    _s = lambda _v=None: _sync_prefs(ctx, flush=True, full=True)
    sheet.new_group("Положение Pill Stack (% экрана)" if ru else "Pill Stack Position (% of screen)")
    sheet.add_switch(
        "pill_hide_title",
        "Скрывать заголовок" if ru else "Hide title",
        "Убирает название «exteraGram» рядом с таблеткой" if ru else "Hides the main title next to the pill",
        default=False, on_change=_s,
    )
    sheet.add_switch(
        "pill_expanded_only",
        "Только при развёрнутой шапке" if ru else "Expanded header only",
        "Показывать только когда шапка полностью раскрыта" if ru else "Show only when header is fully expanded",
        default=False, on_change=_s,
    )
    sheet.add_switch(
        "pill_align_right",
        "Выравнивать вправо" if ru else "Align right",
        "Прижимает таблетку к правому краю" if ru else "Aligns pill to the right edge",
        default=False, on_change=_s,
    )

    def _build_position_block(c, pos, total):
        from android.text import InputType, TextWatcher
        from android.util import TypedValue as _TVU
        from android.view import View
        from android.widget import EditText, LinearLayout as _LL, TextView as _TV
        from java import dynamic_proxy
        from java.util.function import IntConsumer
        from org.telegram.ui.Components import SeekBarView
        from ylway_pkg.ui_m3 import (
            MATCH_PARENT,
            WRAP_CONTENT,
            _dp,
            _keep_pinned,
            apply_card_shape,
            text_primary,
            text_secondary,
        )

        wrap = _LL(c)
        wrap.setOrientation(_LL.VERTICAL)
        wrap.setPadding(_dp(14), _dp(12), _dp(14), _dp(12))
        apply_card_shape(ctx.plugin, wrap, pos, total, ripple=False)

        mode_val = [max(0, min(1, ctx.config.get_int("pill_pos_mode", 0)))]

        pct_box = _LL(c)
        pct_box.setOrientation(_LL.VERTICAL)
        dp_box = _LL(c)
        dp_box.setOrientation(_LL.VERTICAL)

        def _sync_visibility():
            pct_box.setVisibility(View.VISIBLE if mode_val[0] == 0 else View.GONE)
            dp_box.setVisibility(View.VISIBLE if mode_val[0] == 1 else View.GONE)

        m3 = ctx.plugin.get_java_class("com.ylway.tweaks.YiwayM3eUi")
        labels = ["По экрану (%)", "Точное (dp)"] if ru else ["Screen (%)", "Exact (dp)"]

        def _on_mode(idx):
            iv = 1 if int(idx) == 1 else 0
            mode_val[0] = iv
            ctx.config.set("pill_pos_mode", iv)
            _sync_visibility()
            _sync_prefs(ctx, flush=True, full=True)

        if m3 is not None:
            class _ModeCb(dynamic_proxy(IntConsumer)):
                def accept(self, idx):
                    _on_mode(idx)

            sel = m3.createConnectedSelector(
                c,
                "Режим позиционирования" if ru else "Positioning mode",
                None,
                labels,
                int(mode_val[0]),
                False,
                _keep_pinned(_ModeCb()),
            )
            wrap.addView(sel, _LL.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        else:
            lbl_m = _TV(c)
            lbl_m.setText("Режим: " + labels[mode_val[0]])
            lbl_m.setTextColor(text_primary())
            wrap.addView(lbl_m)

        def _make_native_seek(key: str, label: str, default_val: int):
            cur = max(0, min(100, ctx.config.get_int(key, default_val)))
            row = _LL(c)
            row.setOrientation(_LL.VERTICAL)
            row.setPadding(_dp(2), _dp(10), _dp(2), _dp(2))

            hdr = _LL(c)
            hdr.setOrientation(_LL.HORIZONTAL)
            lbl = _TV(c)
            lbl.setText(label)
            lbl.setTextSize(_TVU.COMPLEX_UNIT_DIP, 14.5)
            lbl.setTextColor(text_primary())
            val_tv = _TV(c)
            val_tv.setText(f"{cur}%")
            val_tv.setTextSize(_TVU.COMPLEX_UNIT_DIP, 14.0)
            val_tv.setTextColor(text_secondary())
            hdr.addView(lbl, _LL.LayoutParams(0, WRAP_CONTENT, 1.0))
            hdr.addView(val_tv)
            row.addView(hdr)

            sb = SeekBarView(c)
            sb.setReportChanges(True)
            sb.setProgress(float(cur) / 100.0)

            class _Del(dynamic_proxy(SeekBarView.SeekBarViewDelegate)):
                def onSeekBarDrag(self, stop, progress):
                    p = max(0, min(100, int(round(float(progress) * 100.0))))
                    val_tv.setText(f"{p}%")
                    ctx.config.set(key, p)
                    _sync_prefs(ctx, flush=True, full=bool(stop))

                def onSeekBarPressed(self, pressed):
                    pass

            sb.setDelegate(_keep_pinned(_Del()))
            lp_sb = _LL.LayoutParams(MATCH_PARENT, _dp(38))
            lp_sb.topMargin = _dp(2)
            row.addView(sb, lp_sb)
            return row

        pct_box.addView(_make_native_seek("pill_pos_x_pct", "Позиция X (горизонталь)" if ru else "Position X (horizontal)", 50))
        pct_box.addView(_make_native_seek("pill_pos_y_pct", "Позиция Y (вертикаль)" if ru else "Position Y (vertical)", 8))

        def _make_dp_field(key: str, label: str):
            row = _LL(c)
            row.setOrientation(_LL.VERTICAL)
            row.setPadding(_dp(2), _dp(10), _dp(2), _dp(2))
            lbl = _TV(c)
            lbl.setText(label)
            lbl.setTextSize(_TVU.COMPLEX_UNIT_DIP, 13.5)
            lbl.setTextColor(text_secondary())
            row.addView(lbl)

            et = EditText(c)
            et.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_SIGNED)
            et.setSingleLine(True)
            et.setText(str(ctx.config.get_int(key, 0)))
            et.setTextColor(text_primary())
            et.setTextSize(_TVU.COMPLEX_UNIT_DIP, 15.0)

            class _TW(dynamic_proxy(TextWatcher)):
                def beforeTextChanged(self, s, st, cnt, af):
                    pass

                def onTextChanged(self, s, st, bf, cnt):
                    pass

                def afterTextChanged(self, s):
                    raw = str(s.toString() if s is not None else "").strip()
                    if raw in ("", "-"):
                        return
                    try:
                        val = int(raw)
                        ctx.config.set(key, val)
                        if mode_val[0] == 1:
                            _sync_prefs(ctx, flush=True, full=True)
                    except Exception:
                        pass

            et.addTextChangedListener(_keep_pinned(_TW()))
            row.addView(et, _LL.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
            return row

        dp_box.addView(_make_dp_field("pill_offset_dp", "Точное смещение X (dp)" if ru else "Exact X offset (dp)"))
        dp_box.addView(_make_dp_field("pill_offset_top_dp", "Точное смещение Y (dp)" if ru else "Exact Y offset (dp)"))

        lp_sub = _LL.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        lp_sub.topMargin = _dp(4)
        wrap.addView(pct_box, lp_sub)
        wrap.addView(dp_box, lp_sub)
        _sync_visibility()
        return wrap

    sheet._ensure_group()["items"].append(_build_position_block)
    sheet.new_group()
    sheet.add_action(
        "Применить положение сейчас" if ru else "Reapply position now",
        "Перечитывает координаты X/Y и переприкрепляет Pill Stack" if ru else "Flushes X/Y coordinates and re-attaches Pill Stack",
        on_click=lambda: (
            _sync_prefs(ctx, flush=True, full=True),
            show_sheet_toast(ctx.plugin, None, "Применено" if ru else "Applied"),
        ),
        accent=True,
    )

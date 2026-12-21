# -*- coding: utf-8 -*-
"""
Пилл (Pill Stack to Header).
Uses bundled pillstack.dex — lazy-loaded ONLY when enabled (zero startup cost!).
"""
from android_utils import log
from org.telegram.messenger import ApplicationLoader

from ..i18n import get_lang

MOD_ID = "pill"
ENABLED_KEY = "mod_pill_enabled"
SECTION = "ui"
TITLE_KEY = "t_pill_title"
DESC_KEY = "t_pill_desc"

ENTRY_CLASS = "com.maxplugins.pillstack.Main"
PREFS_NAME = "pill_stack_prefs"

_cls = [None]
_loaded = [False]


def _sync_prefs(ctx):
    try:
        sp = ApplicationLoader.applicationContext.getSharedPreferences(PREFS_NAME, 0)
        ed = sp.edit()
        for k in ("hide_title", "expanded_only", "align_right"):
            ed.putBoolean(k, ctx.config.get_bool(f"pill_{k}", False))
        for k in ("offset_dp", "offset_top_dp", "offset_right_dp"):
            ed.putInt(k, ctx.config.get_int(f"pill_{k}", 0))
        ed.apply()
    except Exception:
        pass


def get_status_badge(ctx) -> str:
    return "ON" if _loaded[0] else ""


def enable(ctx):
    _sync_prefs(ctx)
    if _loaded[0]:
        return
    try:
        cl = ctx.load_bundled_dex("pillstack.dex")
        if cl is None:
            return
        entry = cl.loadClass(ENTRY_CLASS)
        _cls[0] = entry
        invoked = False
        # PillStack Main.load() is a 0-arg static method!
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
        log("[ylwayTweaks:pill] pillstack.dex loaded & activated")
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
    _s = lambda _v=None: _sync_prefs(ctx)
    sheet.new_group("Положение Pill Stack (% экрана)" if ru else "Pill Stack Position (% of screen)")
    sheet.add_switch("pill_hide_title", "Скрывать заголовок" if ru else "Hide title", "Убирает название «exteraGram» рядом с таблеткой" if ru else "Hides the main title next to the pill", default=False, on_change=_s)
    sheet.add_switch("pill_expanded_only", "Только при развёрнутой шапке" if ru else "Expanded header only", "Показывать только когда шапка полностью раскрыта" if ru else "Show only when header is fully expanded", default=False, on_change=_s)
    sheet.add_switch("pill_align_right", "Выравнивать вправо" if ru else "Align right", "Прижимает таблетку к правому краю" if ru else "Aligns pill to the right edge", default=False, on_change=_s)

    def _add_pct_slider(key: str, label: str, default_val: int):
        from android.widget import SeekBar, LinearLayout as _LL, TextView as _TV
        from android.util import TypedValue as _TVU
        from java import dynamic_proxy
        from ylway_pkg.ui_m3 import apply_card_shape, text_primary, text_secondary, _dp, MATCH_PARENT, WRAP_CONTENT

        def _build(c, pos, total):
            cur = max(0, min(100, ctx.config.get_int(key, default_val)))
            box = _LL(c)
            box.setOrientation(_LL.VERTICAL)
            box.setPadding(_dp(16), _dp(12), _dp(16), _dp(12))
            apply_card_shape(ctx.plugin, box, pos, total, ripple=False)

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
            box.addView(hdr)

            sb = SeekBar(c)
            sb.setMax(100)
            sb.setProgress(cur)

            class _L(dynamic_proxy(SeekBar.OnSeekBarChangeListener)):
                def onProgressChanged(self, _sbar, prog, _user):
                    p = int(prog)
                    val_tv.setText(f"{p}%")
                    ctx.config.set(key, p)
                    _sync_prefs(ctx)

                def onStartTrackingTouch(self, _sbar):
                    pass

                def onStopTrackingTouch(self, _sbar):
                    pass

            sb.setOnSeekBarChangeListener(_L())
            lp = _LL.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
            lp.topMargin = _dp(6)
            box.addView(sb, lp)
            return box

        sheet._ensure_group()["items"].append(_build)

    _add_pct_slider("pill_pos_x_pct", "Позиция X (горизонталь)" if ru else "Position X (horizontal)", 50)
    _add_pct_slider("pill_pos_y_pct", "Позиция Y (вертикаль)" if ru else "Position Y (vertical)", 8)
    sheet.add_input("pill_offset_dp", "Точное смещение X (dp)" if ru else "Fine X offset (dp)", default="0", numeric=True, on_change=_s)
    sheet.add_input("pill_offset_top_dp", "Точное смещение Y (dp)" if ru else "Fine Y offset (dp)", default="0", numeric=True, on_change=_s)

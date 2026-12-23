# -*- coding: utf-8 -*-
"""
Badge v0.1 (upgraded Cherry Badges) for ylwayTweaks Store.
Fixes:
- Clean 28dp rounded BottomSheet with floating semi-transparent handle (no double layer!)
- ZERO dark-mode square background behind 3D badges!
- Authentic Cherrygram palette: Standard burgundy (#C6284F, NO particles), Epic glowing cyan-blue (#2EA6FF, WITH particles)
- Profile floating bubble shows BOTH icons inline (Custom/Arrow + Cherry!) via YiwayDualBadgeView.buildBadgeHintSpannable
- Clickable markdown links in custom captions via BadgesController.formatBadgeCaption (fixes @lie2srvv g.dev link!)
- Labels strictly use English 'Custom', 'Epic', 'Classic', 'Dev' and 'exteraGram & Cherrygram'
- Inline expandable 'How to get' / 'Supporters receive' <-> 'OK' panel right inside the same sheet (no extra dialog!)
"""
import json
import os
import threading
import urllib.request

from android.graphics import Color, Typeface
from android.graphics.drawable import GradientDrawable
from android.text.method import LinkMovementMethod
from android.util import TypedValue
from android.view import Gravity, View
from android.widget import LinearLayout, TextView
from android_utils import log, run_on_ui_thread
from base_plugin import MethodHook
from java.lang import Boolean as JBoolean, Class as JClass, Integer as JInteger, Long as JLong
from org.telegram.messenger import (
    ApplicationLoader,
    DialogObject,
    MessagesController,
    NotificationCenter,
    UserConfig,
    UserObject,
)

from ylway_pkg.ui_m3 import (
    MATCH_PARENT,
    WRAP_CONTENT,
    _dp,
    _dpf,
    _i32,
    accent_color,
    alpha_color,
    apply_press_scale,
    canvas_bg_color,
    contrast_on,
    make_click,
    present_clean_sheet,
    surface_color,
    text_primary,
    text_secondary,
)

MOD_ID = "badge"
ENABLED_KEY = "mod_badge_enabled"
SECTION = "ui"
TITLE_KEY = "t_badge_title"
DESC_KEY = "t_badge_desc"

CHERRY_TIER1_URL = "https://gitlab.com/arslan4k1390/Cherrygram-IDS/-/raw/main/donates.txt"
CHERRY_TIER2_URL = "https://gitlab.com/arslan4k1390/Cherrygram-IDS/-/raw/main/donates_marketplace.txt"

EMOJI_CHERRY_DEV = 5285294339646328611
EMOJI_CHERRY_EPIC = 5285439990577268512
EMOJI_CHERRY_STD = 5285250281871805026
EMOJI_DUAL_EPIC = 5285158494125720908
EMOJI_DUAL_STD = 5285001744999288188

ETG_SUPPORTER_DOC = 5391059537102927631
CHERRY_DEV_ID = 282287840

# Authentic Cherrygram palette (signed int32 for Java/Chaquopy)
CHERRY_STD_COL = _i32(0xFFC6284F)    # Classic burgundy/crimson (NO particles)
CHERRY_EPIC_COL = _i32(0xFF2EA6FF)   # Epic glowing blue (WITH particles)
CHERRY_DEV_COL = _i32(0xFFE53955)

CACHE_NAME = "ylway_cherry_v2_cache.json"
LEGACY_CACHE_NAME = "yiway_cherry_v2_cache.json"

_cherry_map = {}
_injected_originals = {}
_stop_event = threading.Event()
_updating = [False]
_hooks = []

_api_cache_map = [None]
_dto_ctor = [None]
_bi_ctor = [None]
_profile_status_supporter = [None]
_hint_field = [None]
_bc_format_caption = [None]


def _get_cache_paths():
    try:
        ext = ApplicationLoader.applicationContext.getExternalFilesDir(None)
        if ext:
            base = str(ext.getAbsolutePath())
            return os.path.join(base, CACHE_NAME), os.path.join(base, LEGACY_CACHE_NAME)
    except Exception:
        pass
    return f"/sdcard/{CACHE_NAME}", f"/sdcard/{LEGACY_CACHE_NAME}"


def _load_cache():
    p_new, p_old = _get_cache_paths()
    for p in (p_new, p_old):
        if not os.path.isfile(p):
            continue
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                continue
            for k, v in data.items():
                try:
                    uid = int(k)
                    _cherry_map[uid] = {
                        "tier": int(v.get("tier", 1)),
                        "num": v.get("num"),
                        "emoji": int(v.get("emoji", EMOJI_CHERRY_STD)),
                    }
                except Exception:
                    continue
            if _cherry_map:
                break
        except Exception:
            pass


def _save_cache():
    p_new, _ = _get_cache_paths()
    try:
        tmp = p_new + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in _cherry_map.items()}, f)
        os.replace(tmp, p_new)
    except Exception:
        pass


def _fetch_id_list(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "ylwayTweaks/0.1"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        text = resp.read().decode("utf-8", errors="ignore")
    return [int(line.strip()) for line in text.splitlines() if line.strip().isdigit()]


def _refresh_cherry_remote(ctx):
    if _updating[0]:
        return
    _updating[0] = True
    try:
        t1 = _fetch_id_list(CHERRY_TIER1_URL)
        t2 = _fetch_id_list(CHERRY_TIER2_URL)
        new_map = {}
        for idx, uid in enumerate(t1, start=1):
            new_map[uid] = {"tier": 1, "num": idx, "emoji": EMOJI_CHERRY_STD}
        for idx, uid in enumerate(t2, start=1):
            new_map[uid] = {"tier": 2, "num": idx, "emoji": EMOJI_CHERRY_EPIC}
        new_map[CHERRY_DEV_ID] = {"tier": 3, "num": 1, "emoji": EMOJI_CHERRY_DEV}
        if new_map:
            _cherry_map.clear()
            _cherry_map.update(new_map)
            _save_cache()
            _inject_badges(ctx)
            log(f"[ylwayTweaks:badge] synced {len(new_map)} cherry supporters")
    except Exception as e:
        log(f"[ylwayTweaks:badge] sync err: {e}")
    finally:
        _updating[0] = False


def _update_loop(ctx):
    while not _stop_event.is_set():
        _refresh_cherry_remote(ctx)
        hours = max(1, ctx.config.get_int("badge_refresh_hours", 2))
        if _stop_event.wait(hours * 3600):
            break


def _init_reflection():
    if _api_cache_map[0] is not None and _dto_ctor[0] is not None and _bi_ctor[0] is not None:
        return True
    try:
        bc_cls = JClass.forName("com.exteragram.messenger.badges.BadgesController")
        f_inst = bc_cls.getDeclaredField("INSTANCE")
        f_inst.setAccessible(True)
        bc_inst = f_inst.get(None)

        f_src = bc_cls.getDeclaredField("apiBadgeSource")
        f_src.setAccessible(True)
        api_src = f_src.get(bc_inst)

        f_cache = api_src.getClass().getDeclaredField("cache")
        f_cache.setAccessible(True)
        _api_cache_map[0] = f_cache.get(api_src)

        for m in bc_cls.getDeclaredMethods():
            if m.getName() == "formatBadgeCaption" and len(m.getParameterTypes()) == 4:
                m.setAccessible(True)
                _bc_format_caption[0] = m
                break

        dto_cls = JClass.forName("com.exteragram.messenger.api.dto.BadgeDTO")
        for c in dto_cls.getDeclaredConstructors():
            if len(c.getParameterTypes()) == 2:
                c.setAccessible(True)
                _dto_ctor[0] = c
                break

        bi_cls = JClass.forName("com.exteragram.messenger.badges.source.BadgeInfo")
        for c in bi_cls.getDeclaredConstructors():
            if len(c.getParameterTypes()) == 4:
                c.setAccessible(True)
                _bi_ctor[0] = c
                break

        ps_cls = JClass.forName("com.exteragram.messenger.api.model.ProfileStatus")
        _profile_status_supporter[0] = ps_cls.getField("SUPPORTER").get(None)
        return True
    except Exception as e:
        log(f"[ylwayTweaks:badge] reflection warn: {e}")
        return False


def _notify_badges_changed(ctx=None):
    def _run():
        try:
            if ctx is not None:
                br = ctx.get_java_class("com.ylway.tweaks.YiwayDexBridge")
                if br is not None:
                    br.notifyBadgesChanged()
        except Exception:
            pass
    run_on_ui_thread(_run)


def _inject_badges(ctx):
    if not ctx.config.get_bool(ENABLED_KEY, True):
        return
    if not _init_reflection():
        return
    cmap = _api_cache_map[0]
    dto_c = _dto_ctor[0]
    bi_c = _bi_ctor[0]
    ps_sup = _profile_status_supporter[0]
    if cmap is None or dto_c is None or bi_c is None:
        return
    br = ctx.get_java_class("com.ylway.tweaks.YiwayDexBridge")
    preserve_custom = ctx.config.get_bool("badge_preserve_custom", True)
    show_dual = ctx.config.get_bool("badge_show_dual_icons", True)
    injected_docs = (EMOJI_DUAL_STD, EMOJI_DUAL_EPIC, EMOJI_CHERRY_STD, EMOJI_CHERRY_EPIC, EMOJI_CHERRY_DEV)
    dual_n = only_n = pres_n = err_n = 0

    for uid, info in list(_cherry_map.items()):
        j_uid = JLong.valueOf(int(uid))
        tier = info["tier"]
        try:
            cur = cmap.get(j_uid)
            cur_doc = int(cur.getBadge().getDocumentId()) if (cur and cur.getBadge()) else 0
            if uid not in _injected_originals or (cur is not None and cur_doc not in injected_docs):
                _injected_originals[uid] = cur
            orig = _injected_originals[uid]
            if orig is not None:
                orig_badge = orig.getBadge()
                orig_doc = int(orig_badge.getDocumentId()) if orig_badge else 0
                orig_status = str(orig.getStatus())
                # For Cherrygram creator (@arslan), keep EMOJI_CHERRY_DEV visible in chats & profiles!
                if int(uid) == CHERRY_DEV_ID and br is not None:
                    new_bi = br.createBadgeInfo(dto_c, bi_c, int(EMOJI_CHERRY_DEV), "", ps_sup, False, 1, True)
                    if new_bi is not None:
                        cmap.put(j_uid, new_bi)
                        dual_n += 1
                        continue
                if orig_status == "DEVELOPER" or (preserve_custom and orig_doc not in (0, ETG_SUPPORTER_DOC)):
                    cmap.put(j_uid, orig)
                    pres_n += 1
                    continue
                if show_dual and br is not None:
                    dual_id = EMOJI_DUAL_EPIC if tier == 2 else EMOJI_DUAL_STD
                    orig_txt = orig_badge.getText() if orig_badge else None
                    num_obj = orig.getNumber()
                    new_bi = br.createBadgeInfo(
                        dto_c, bi_c, int(dual_id), orig_txt, orig.getStatus(),
                        bool(orig.getCanChangeBadge()), int(num_obj) if num_obj is not None else 0, num_obj is not None,
                    )
                    if new_bi is not None:
                        cmap.put(j_uid, new_bi)
                        dual_n += 1
                    else:
                        err_n += 1
                else:
                    cmap.put(j_uid, orig)
                    pres_n += 1
            else:
                ch_emoji = EMOJI_CHERRY_DEV if tier == 3 else (EMOJI_CHERRY_EPIC if tier == 2 else EMOJI_CHERRY_STD)
                if br is not None:
                    # Pass empty string (not null) so chat list cells render Cherry-only badges reliably!
                    new_bi = br.createBadgeInfo(dto_c, bi_c, int(ch_emoji), "", ps_sup, False, 0, False)
                    if new_bi is not None:
                        cmap.put(j_uid, new_bi)
                        only_n += 1
                    else:
                        err_n += 1
        except Exception:
            err_n += 1
    log(f"[ylwayTweaks:badge] injected dual={dual_n} only={only_n} preserved={pres_n} errs={err_n}")
    try:
        bc_cls = JClass.forName("com.exteragram.messenger.badges.BadgesController")
        f_inst = bc_cls.getDeclaredField("INSTANCE")
        f_inst.setAccessible(True)
        bc_inst = f_inst.get(None)
        m_n = bc_cls.getDeclaredMethod("notifyBadgesChanged")
        m_n.setAccessible(True)
        m_n.invoke(bc_inst)
    except Exception:
        pass
    _notify_badges_changed(ctx)


def _remove_injected(ctx=None):
    cmap = _api_cache_map[0]
    if cmap is None:
        return
    for uid, orig in list(_injected_originals.items()):
        j_uid = JLong.valueOf(int(uid))
        try:
            if orig is None:
                cmap.remove(j_uid)
            else:
                cmap.put(j_uid, orig)
        except Exception:
            pass
    _injected_originals.clear()
    _notify_badges_changed(ctx)


def _get_peer_id(tl_obj) -> int:
    try:
        return int(tl_obj.id) if tl_obj is not None else 0
    except Exception:
        return 0


def _get_orig_etg_meta(uid: int):
    orig = _injected_originals.get(uid)
    if orig is None and _api_cache_map[0] is not None:
        try:
            orig = _api_cache_map[0].get(JLong.valueOf(uid))
        except Exception:
            orig = None
    if orig is None:
        return {"has_etg": False, "is_dev": False, "is_custom": False, "doc_id": 0, "num": None, "text": None}
    try:
        badge = orig.getBadge()
        doc_id = int(badge.getDocumentId()) if badge else 0
        text = str(badge.getText()) if (badge and badge.getText()) else None
        status = str(orig.getStatus())
        num = int(orig.getNumber()) if orig.getNumber() is not None else None
        if doc_id in (EMOJI_CHERRY_STD, EMOJI_CHERRY_EPIC, EMOJI_CHERRY_DEV) and num is None:
            return {"has_etg": False, "is_dev": False, "is_custom": False, "doc_id": 0, "num": None, "text": None}
        is_dev = (status == "DEVELOPER")
        is_custom = (not is_dev) and doc_id not in (0, ETG_SUPPORTER_DOC, EMOJI_DUAL_STD, EMOJI_DUAL_EPIC)
        return {"has_etg": True, "is_dev": is_dev, "is_custom": is_custom, "doc_id": doc_id, "num": num, "text": text}
    except Exception:
        return {"has_etg": False, "is_dev": False, "is_custom": False, "doc_id": 0, "num": None, "text": None}


def _make_pill(act, text: str, bg_col: int, fg_col: int):
    tv = TextView(act)
    tv.setText(text)
    tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13)
    tv.setTypeface(Typeface.DEFAULT_BOLD)
    tv.setTextColor(fg_col)
    tv.setGravity(Gravity.CENTER)
    tv.setPadding(_dp(12), _dp(5), _dp(12), _dp(5))
    gd = GradientDrawable()
    gd.setCornerRadius(_dpf(14))
    gd.setColor(bg_col)
    tv.setBackground(gd)
    return tv


def _format_caption(raw_text: str, name: str, frag):
    if _bc_format_caption[0] is not None:
        try:
            res = _bc_format_caption[0].invoke(None, str(raw_text), str(name), frag, None)
            if res is not None:
                return res
        except Exception:
            pass
    return raw_text.replace("{name}", name).replace("**", "")


def _open_donations(frag, custom_tier: bool):
    try:
        m = JClass.forName("com.exteragram.messenger.badges.DonationLauncher")
        if bool(m.getMethod("isEnabled").invoke(None)):
            m.getMethod("open", frag.getClass().getSuperclass(), JBoolean.TYPE).invoke(None, frag, bool(custom_tier))
            return
    except Exception:
        pass
    try:
        MessagesController.getInstance(frag.getCurrentAccount()).openByUserName("exteraDonate", frag, 1)
    except Exception:
        pass


def _show_badge_sheet(ctx, frag, user, etg_meta, ch_info):
    act = frag.getParentActivity()
    if act is None:
        return
    ru = ctx.get_lang() == "ru"
    raw_name = str(UserObject.getFirstName(user) or DialogObject.getName(user) or "")
    name = raw_name.strip(" \t\n\r\xad\u200b\u200c\u200d\ufeff")
    if not name:
        uname = str(getattr(user, "username", "") or "").strip()
        name = f"@{uname}" if uname else "User"
    account = int(frag.getCurrentAccount())
    my_uid = int(UserConfig.getInstance(account).getClientUserId())
    peer_uid = _get_peer_id(user)
    is_self = (peer_uid > 0 and peer_uid == my_uid)

    has_ch = ch_info is not None
    is_epic = bool(has_ch and ch_info["tier"] == 2)
    is_ch_dev = bool(has_ch and ch_info["tier"] == 3)
    ch_doc = EMOJI_CHERRY_DEV if is_ch_dev else (EMOJI_CHERRY_EPIC if is_epic else EMOJI_CHERRY_STD)
    cherry_col = CHERRY_DEV_COL if is_ch_dev else (CHERRY_EPIC_COL if is_epic else CHERRY_STD_COL)
    etg_col = accent_color()
    # Joint badges (like @arslan, creator of Cherrygram) show ONLY the inner combined icon in 3D view!
    is_side_by_side = bool(has_ch and etg_meta["is_custom"] and not is_ch_dev)

    etg_back_num = ""
    ch_back_num = ""

    sheet_ref = [None]
    card = LinearLayout(act)
    card.setOrientation(LinearLayout.VERTICAL)
    card.setGravity(Gravity.CENTER_HORIZONTAL)
    card.setPadding(_dp(18), _dp(16), _dp(18), _dp(20))

    # v0.2 Top bar: Nickname pill on LEFT, badge counter pills stacked on RIGHT (Cherry below Arrow/Custom!)
    top_bar = LinearLayout(act)
    top_bar.setOrientation(LinearLayout.HORIZONTAL)
    top_bar.setGravity(Gravity.TOP)

    name_pill = _make_pill(act, name, alpha_color(etg_col, 0x26), etg_col)
    top_bar.addView(name_pill, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))

    top_bar.addView(View(act), LinearLayout.LayoutParams(0, 1, 1.0))

    right_pills = LinearLayout(act)
    right_pills.setOrientation(LinearLayout.VERTICAL)
    right_pills.setGravity(Gravity.END)

    if etg_meta["has_etg"]:
        if etg_meta["is_custom"]:
            etg_lbl = ctx.tr("cb_custom_label")
        elif etg_meta["is_dev"]:
            etg_lbl = ctx.tr("cb_etg_dev_label")
        else:
            etg_lbl = ctx.tr("cb_arrow_label")
        if etg_meta["num"] is not None:
            etg_lbl += f" #{etg_meta['num']}"
        p_etg = _make_pill(act, etg_lbl, alpha_color(etg_col, 0x26), etg_col)
        right_pills.addView(p_etg, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))

    if has_ch:
        ch_lbl = ctx.tr("cb_cherry_dev_label") if is_ch_dev else (
            ctx.tr("cb_cherry_epic_label") if is_epic else ctx.tr("cb_cherry_std_label")
        )
        if ch_info.get("num") is not None:
            ch_lbl += f" #{ch_info['num']}"
        p_ch = _make_pill(act, ch_lbl, alpha_color(cherry_col, 0x26), cherry_col)
        lp_ch = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
        if etg_meta["has_etg"]:
            lp_ch.topMargin = _dp(5)
        right_pills.addView(p_ch, lp_ch)

    top_bar.addView(right_pills, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
    card.addView(top_bar, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

    # 3D Badge Header — NO backdrop halo in 3D view; native StarParticlesView for Custom/Epic/Dev!
    badge_hdr_ref = [None]
    badge_java = ctx.get_java_class("com.ylway.tweaks.YiwayDualBadgeView")
    rp = None
    try:
        rp = frag.getResourceProvider()
    except Exception:
        pass
    if badge_java is not None:
        try:
            if is_ch_dev and peer_uid == CHERRY_DEV_ID:
                hdr = badge_java.createCherry3DHeader(act, False, True, True)
            elif is_side_by_side:
                hdr = badge_java.createSideBySideHeader(
                    act, account, int(etg_meta["doc_id"]), int(ch_doc),
                    int(etg_col), bool(etg_meta["is_custom"] or etg_meta["is_dev"]),
                    bool(is_epic), bool(is_ch_dev), bool(is_epic),
                    "", "",
                )
            elif etg_meta["has_etg"] and has_ch:
                hdr = badge_java.createJoint3DHeader(act, bool(is_epic), bool(is_epic))
            elif etg_meta["is_dev"]:
                hdr = badge_java.createNative3DArrowHeader(act, rp, "", int(etg_col))
            elif etg_meta["has_etg"] and not etg_meta["is_custom"]:
                hdr = badge_java.createNative3DArrowHeader(act, rp, "", int(etg_col))
            elif etg_meta["has_etg"]:
                hdr = badge_java.createCombined3DHeader(
                    act, account, int(etg_meta["doc_id"]), int(etg_col), False, True, "",
                )
            else:
                hdr = badge_java.createCherry3DHeader(act, bool(is_epic), bool(is_ch_dev), bool(is_epic or is_ch_dev))
            badge_hdr_ref[0] = hdr
            card.addView(hdr)
        except Exception as e:
            log(f"[ylwayTweaks:badge] 3D header warn: {e}")

    # Role text ONLY for dev team members (regular supporter line removed per v0.2 design!)
    if etg_meta["is_dev"] and not has_ch:
        tv_role = TextView(act)
        tv_role.setText(f"{name} — команда exteraGram" if ru else f"{name} is part of the exteraGram team")
        tv_role.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 17.5)
        tv_role.setTypeface(Typeface.DEFAULT_BOLD)
        tv_role.setTextColor(text_primary())
        tv_role.setGravity(Gravity.CENTER)
        lp_r = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        lp_r.topMargin = _dp(8)
        card.addView(tv_role, lp_r)

    # Formatted custom caption with REAL clickable markdown links!
    if etg_meta.get("text"):
        cap_tv = TextView(act)
        cap_tv.setText(_format_caption(etg_meta["text"], name, frag))
        cap_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.8)
        cap_tv.setTextColor(text_secondary())
        cap_tv.setLinkTextColor(etg_col)
        cap_tv.setMovementMethod(LinkMovementMethod.getInstance())
        cap_tv.setGravity(Gravity.CENTER)
        cap_tv.setPadding(_dp(14), _dp(9), _dp(14), _dp(9))
        cb_bg = GradientDrawable()
        cb_bg.setCornerRadius(_dpf(14))
        cb_bg.setColor(surface_color())
        cap_tv.setBackground(cb_bg)
        lp_cap = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
        lp_cap.topMargin = _dp(10)
        card.addView(cap_tv, lp_cap)

    def _mk_btn(label: str, filled: bool, on_tap):
        btn = TextView(act)
        btn.setText(label)
        btn.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15)
        btn.setTypeface(Typeface.DEFAULT_BOLD)
        btn.setGravity(Gravity.CENTER)
        btn.setPadding(0, _dp(13), 0, _dp(13))
        gd = GradientDrawable()
        gd.setCornerRadius(_dpf(22))
        if filled:
            gd.setColor(etg_col)
            btn.setTextColor(contrast_on(etg_col))
        else:
            gd.setColor(surface_color())
            btn.setTextColor(etg_col)
        btn.setBackground(gd)
        btn.setClickable(True)
        btn.setOnClickListener(make_click(lambda _v: on_tap()))
        apply_press_scale(ctx.plugin, btn)
        return btn

    # System / Developer team badges: NO Close button (swipe down anywhere outside 3D badge to close!)
    if etg_meta["is_dev"] and not has_ch:
        host_view = card
        if badge_java is not None:
            try:
                from java.lang import Runnable as JRunnable
                from ylway_pkg.ui_m3 import _keep

                class _BDis(dynamic_proxy(JRunnable)):
                    def run(inner_self):
                        if sheet_ref[0] is not None:
                            sheet_ref[0].dismiss()
                host_view = badge_java.wrapWithBadgeSwipeDismiss(act, card, badge_hdr_ref[0], _keep(_BDis()))
            except Exception:
                pass
        sheet_ref[0] = present_clean_sheet(ctx.plugin, act, host_view, canvas_bg_color())
        return

    # Inline expandable panel with smooth M3 Expressive animation!
    is_custom_or_side = bool(is_side_by_side or etg_meta["is_custom"])
    is_cherry_only = bool(has_ch and not etg_meta["has_etg"])
    if is_self:
        sec_label_closed = "Ваши возможности" if ru else "Your perks"
    else:
        sec_label_closed = ctx.tr("cb_how_to_get") if is_custom_or_side else ctx.tr("cb_perks_btn")

    info_box = LinearLayout(act)
    info_box.setOrientation(LinearLayout.VERTICAL)
    info_box.setPadding(_dp(10), _dp(10), _dp(10), _dp(10))
    ib_bg = GradientDrawable()
    ib_bg.setCornerRadius(_dpf(18))
    ib_bg.setColor(surface_color())
    info_box.setBackground(ib_bg)
    info_box.setVisibility(View.GONE)

    populated = False
    # Dedicated Cherrygram perks rendered as native SupporterFeatureCell rows (strict tier separation, no receipt/counter text!)
    if is_cherry_only and badge_java is not None:
        if is_ch_dev:
            ch_rows = [
                (
                    "msg_settings",
                    "Разработчик Cherrygram" if ru else "Cherrygram Developer",
                    "Создатель и команда разработки клиента (@arsLan)" if ru else "Creator and developer team of Cherrygram (@arsLan)",
                ),
            ]
        elif is_epic:
            ch_rows = [
                (
                    "msg_star",
                    "Эпический значок Cherrygram" if ru else "Epic Cherrygram Badge",
                    "Анимированный синий значок с частицами" if ru else "Animated blue badge with native particles",
                ),
                (
                    "msg_gift_premium",
                    "Маркетплейс подарков" if ru else "Gifts Marketplace",
                    "Кнопка быстрого доступа в боковом меню" if ru else "Quick access button in the side drawer",
                ),
                (
                    "msg_search",
                    "Фильтр сообщений" if ru else "Message Filter",
                    "Гибкая фильтрация сообщений в чатах" if ru else "Flexible message filtering in chats",
                ),
                (
                    "msg_settings",
                    "Меню сообщения в стиле iOS" if ru else "iOS-style Message Menu",
                    "Современное контекстное меню сообщений" if ru else "Modern iOS-style context menu",
                ),
            ]
        else:
            ch_rows = [
                (
                    "menu_supporter_badge",
                    "Значок Cherrygram" if ru else "Cherrygram Badge",
                    "Отображается рядом с вашим именем" if ru else "Displayed next to your name",
                ),
                (
                    "msg_list",
                    "Компактное меню сообщения" if ru else "Compact Message Menu",
                    "Упрощённое контекстное меню в чатах" if ru else "Streamlined message context menu",
                ),
                (
                    "msg_folders",
                    "Панель папок внизу" if ru else "Bottom Folders Bar",
                    "Быстрое переключение папок снизу экрана" if ru else "Quick folder switching at the bottom",
                ),
            ]
        for ic_name, r_title, r_sub in ch_rows:
            try:
                if bool(badge_java.addNativeFeatureCell(info_box, act, rp, ic_name, r_title, r_sub, None)):
                    populated = True
            except Exception as ce:
                log(f"[ylwayTweaks:badge] cherry cell warn: {ce}")
    elif badge_java is not None:
        try:
            if is_custom_or_side and not is_self:
                populated = bool(badge_java.populateNativeHowToGet(info_box, act, rp, bool(etg_meta["is_custom"])))
            else:
                from java import dynamic_proxy
                from java.lang import Runnable as JRunnable
                from ylway_pkg.ui_m3 import _keep

                def _on_badge_perk():
                    try:
                        if sheet_ref[0] is not None:
                            sheet_ref[0].dismiss()
                        pa_cls = JClass.forName("org.telegram.ui.ProfileActivity")
                        is_own_prof = False
                        try:
                            if pa_cls.isInstance(frag) and int(frag.getDialogId()) == my_uid:
                                is_own_prof = True
                        except Exception:
                            pass
                        if not is_own_prof:
                            frag.presentFragment(pa_cls.of(my_uid))
                    except Exception as pe:
                        log(f"[ylwayTweaks:badge] perk badge nav warn: {pe}")

                def _on_now_playing_perk():
                    try:
                        if sheet_ref[0] is not None:
                            sheet_ref[0].dismiss()
                        snp_cls = JClass.forName("com.exteragram.messenger.nowplaying.ui.SetupNowPlayingActivity")
                        frag.presentFragment(snp_cls.getDeclaredConstructor().newInstance())
                    except Exception as pe:
                        log(f"[ylwayTweaks:badge] perk now_playing warn: {pe}")

                def _on_early_builds_perk():
                    try:
                        if sheet_ref[0] is not None:
                            sheet_ref[0].dismiss()
                        ch_link = ""
                        try:
                            ru_cls = JClass.forName("com.exteragram.messenger.utils.network.RemoteUtils")
                            key = ru_cls.getDeclaredField("SUPPORTERS_CHANNEL_LINK").get(None)
                            ch_link = str(ru_cls.getMethod("getStringConfigValue", JClass.forName("java.lang.String"), JClass.forName("java.lang.String")).invoke(None, key, "") or "").strip()
                        except Exception:
                            pass
                        if ch_link:
                            JClass.forName("org.telegram.messenger.browser.Browser").openUrl(act, ch_link)
                        else:
                            MessagesController.getInstance(account).openByUserName("exteraGram", frag, 1)
                    except Exception as pe:
                        log(f"[ylwayTweaks:badge] perk early_builds warn: {pe}")

                class _PerkRun(dynamic_proxy(JRunnable)):
                    def __init__(self, fn):
                        super().__init__()
                        self._fn = fn

                    def run(inner_self):
                        run_on_ui_thread(inner_self._fn)

                populated = bool(badge_java.populateNativePerks(
                    info_box, act, rp,
                    _keep(_PerkRun(_on_badge_perk)),
                    _keep(_PerkRun(_on_now_playing_perk)),
                    _keep(_PerkRun(_on_early_builds_perk)),
                ))
        except Exception as e:
            log(f"[ylwayTweaks:badge] native perks warn: {e}")

    # In self profile: add native SupporterFeatureCell "Transfer to another account" INSIDE the collapsed perks panel!
    if is_self and badge_java is not None:
        try:
            from java import dynamic_proxy
            from java.lang import Runnable as JRunnable
            from ylway_pkg.ui_m3 import _keep

            def _do_native_transfer():
                try:
                    cur_frag = frag
                    container = None
                    if sheet_ref[0] is not None:
                        try:
                            container = sheet_ref[0].getContainer()
                        except Exception:
                            container = None
                    if container is None and cur_frag is not None and hasattr(cur_frag, "getFragmentView"):
                        container = cur_frag.getFragmentView()
                    class _PickedRun(dynamic_proxy(JRunnable)):
                        def run(inner_self):
                            if sheet_ref[0] is not None:
                                sheet_ref[0].dismiss()
                    ok = bool(badge_java.startNativeTransfer(cur_frag, container, sec_btn_ref[0] or card, rp, _keep(_PickedRun())))
                    if not ok and sheet_ref[0] is not None:
                        sheet_ref[0].dismiss()
                        _open_donations(cur_frag, False)
                except Exception as te:
                    log(f"[ylwayTweaks:badge] native transfer warn: {te}")

            class _TransferTapRun(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    _do_native_transfer()

            tr_title = "Передать другому аккаунту" if ru else "Transfer to another account"
            tr_sub = "Перенести значок на другой аккаунт" if ru else "Move badge to another account"
            if bool(badge_java.addNativeTransferCell(info_box, act, rp, tr_title, tr_sub, _keep(_TransferTapRun()))):
                populated = True
        except Exception as e:
            log(f"[ylwayTweaks:badge] addNativeTransferCell warn: {e}")

    if not populated:
        if is_custom_or_side:
            info_body = ctx.tr("cb_howto_body") if has_ch else ctx.tr("cb_howto_custom_only")
        else:
            tier_name = "Epic" if is_epic else ("Dev" if is_ch_dev else "Classic")
            info_body = ctx.tr(
                "cb_perks_body",
                etg_num=etg_meta["num"] if etg_meta["num"] is not None else "?",
                cherry_tier=tier_name,
                cherry_num=ch_info["num"] if (has_ch and ch_info.get("num") is not None) else "?",
            )
        fb = TextView(act)
        fb.setText(info_body)
        fb.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.0)
        fb.setTextColor(text_secondary())
        fb.setPadding(_dp(10), _dp(6), _dp(10), _dp(6))
        info_box.addView(fb)

    lp_ib = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
    lp_ib.topMargin = _dp(12)
    card.addView(info_box, lp_ib)

    expanded = [False]
    sec_btn_ref = [None]
    measured_info_h = [0]

    def _toggle_info():
        expanded[0] = not expanded[0]
        if measured_info_h[0] <= 0:
            try:
                from android.view import View as _V
                dm = act.getResources().getDisplayMetrics()
                w_spec = _V.MeasureSpec.makeMeasureSpec(max(100, int(dm.widthPixels) - _dp(36)), _V.MeasureSpec.EXACTLY)
                h_spec = _V.MeasureSpec.makeMeasureSpec(0, _V.MeasureSpec.UNSPECIFIED)
                info_box.measure(w_spec, h_spec)
                measured_info_h[0] = max(_dp(48), int(info_box.getMeasuredHeight()))
            except Exception:
                measured_info_h[0] = _dp(180)
        if badge_java is not None:
            try:
                badge_java.animateExpandPanel(info_box, int(measured_info_h[0]), bool(expanded[0]))
            except Exception:
                info_box.setVisibility(View.VISIBLE if expanded[0] else View.GONE)
        else:
            info_box.setVisibility(View.VISIBLE if expanded[0] else View.GONE)
        sec_btn_ref[0].setText(("Свернуть" if ru else "Hide") if expanded[0] else sec_label_closed)

    sec_btn = _mk_btn(sec_label_closed, False, _toggle_info)
    sec_btn_ref[0] = sec_btn
    lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
    lp_s.topMargin = _dp(14)
    card.addView(sec_btn, lp_s)

    # NO Close/OK button at the bottom — keep ONLY Donate for custom/side-by-side badges!
    if is_custom_or_side and not is_self:
        pri_btn = _mk_btn(ctx.tr("cb_donate"), True, lambda: (sheet_ref[0].dismiss(), _open_donations(frag, True)))
        lp_pr = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
        lp_pr.topMargin = _dp(8)
        card.addView(pri_btn, lp_pr)

    # Swipe down ANYWHERE outside the 3D badge rotates nothing & dismisses smoothly; inside 3D badge rotates!
    host_view = card
    if badge_java is not None:
        try:
            from java.lang import Runnable as JRunnable
            from ylway_pkg.ui_m3 import _keep

            class _BDis2(dynamic_proxy(JRunnable)):
                def run(inner_self):
                    if sheet_ref[0] is not None:
                        sheet_ref[0].dismiss()
            host_view = badge_java.wrapWithBadgeSwipeDismiss(act, card, badge_hdr_ref[0], _keep(_BDis2()))
        except Exception:
            pass
    sheet_ref[0] = present_clean_sheet(ctx.plugin, act, host_view, canvas_bg_color())


class _SupporterAlertHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True) or not self.ctx.config.get_bool("badge_3d_sheet", True):
            return
        try:
            frag = param.args[0]
            tl_obj = param.args[1] if len(param.args) > 1 else None
            if tl_obj is None:
                acct = int(frag.getCurrentAccount())
                tl_obj = UserConfig.getInstance(acct).getCurrentUser()
            if tl_obj is None:
                return
            uid = _get_peer_id(tl_obj)
            ch_info = _cherry_map.get(uid)
            etg_meta = _get_orig_etg_meta(uid)
            if ch_info is None and not etg_meta["has_etg"]:
                return
            param.setResult(None)
            run_on_ui_thread(lambda: _show_badge_sheet(self.ctx, frag, tl_obj, etg_meta, ch_info))
        except Exception:
            pass


class _SupporterWelcomeHook(MethodHook):
    """Intercepts own-profile SupporterWelcomeSheet.show(...) so our collapsible 'Ваши возможности' sheet opens."""

    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True) or not self.ctx.config.get_bool("badge_3d_sheet", True):
            return
        try:
            frag = param.args[0]
            if frag is None:
                return
            acct = int(frag.getCurrentAccount())
            me = UserConfig.getInstance(acct).getCurrentUser()
            if me is None:
                return
            uid = _get_peer_id(me)
            ch_info = _cherry_map.get(uid)
            etg_meta = _get_orig_etg_meta(uid)
            if ch_info is None and not etg_meta["has_etg"]:
                return
            param.setResult(None)
            run_on_ui_thread(lambda: _show_badge_sheet(self.ctx, frag, me, etg_meta, ch_info))
        except Exception as e:
            log(f"[ylwayTweaks:badge] welcome hook warn: {e}")


_suppress_bulletin_ts = [0.0]


class _BulletinSuppressHook(MethodHook):
    def before_hooked_method(self, param):
        import time as _t
        if _suppress_bulletin_ts[0] > 0.0 and (_t.time() - _suppress_bulletin_ts[0]) < 0.8:
            _suppress_bulletin_ts[0] = 0.0
            param.setResult(None)


class _BadgeBulletinHook(MethodHook):
    """Intercepts exteraGram's badge bulletin for custom/dual badges so tapping opens our 3D sheet directly."""

    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True) or not self.ctx.config.get_bool("badge_3d_sheet", True):
            return
        try:
            args = param.args
            if len(args) < 2 or args[1] is None:
                return
            from client_utils import get_last_fragment
            frag = get_last_fragment()
            if frag is None:
                return
            tl_obj = None
            uid = 0
            acc = int(frag.getCurrentAccount())
            mc = MessagesController.getInstance(acc)
            try:
                f_uid = frag.getClass().getDeclaredField("userId")
                f_uid.setAccessible(True)
                uid = int(f_uid.getLong(frag))
                if uid > 0:
                    tl_obj = mc.getUser(JLong.valueOf(uid))
            except Exception:
                pass
            # In group chats (e.g. @CherrygramSupport), ProfileActivity.userId is absent — match user from bulletin text!
            if tl_obj is None:
                raw_txt = str(args[1]).strip()
                users_map = mc.getUsers()
                if users_map is not None:
                    it_keys = users_map.keySet().toArray() if hasattr(users_map, "keySet") else []
                    for k in it_keys:
                        u_cand = users_map.get(k)
                        if u_cand is None:
                            continue
                        u_id = int(u_cand.id)
                        if u_id not in _cherry_map and not _get_orig_etg_meta(u_id)["has_etg"]:
                            continue
                        fn = str(getattr(u_cand, "first_name", "") or "").strip()
                        if fn and (raw_txt.startswith(fn + " ") or (len(fn) >= 3 and fn in raw_txt)):
                            tl_obj = u_cand
                            uid = u_id
                            break
            if tl_obj is None or uid <= 0:
                return
            ch_info = _cherry_map.get(uid)
            etg_meta = _get_orig_etg_meta(uid)
            if ch_info is None and not etg_meta["has_etg"]:
                return
            txt = str(args[1]).lower()
            # Never hijack Telegram Premium emoji status bulletins!
            ignore_markers = ("эмодзи", "emoji", "набора", "из набора", "status", "статус", "премиум", "premium")
            if any(im in txt for im in ignore_markers):
                return
            markers = (
                "поддержал разработку", "поддержала разработку", "уникальный значок",
                "supported extera", "supported the development", "unique badge",
                "разработчик", "является разработчиком", "членом команды",
                "is a developer", "is part of", "developer of",
            )
            matched = any(m in txt for m in markers)
            if not matched and len(args) >= 3 and args[2] is not None:
                btn_txt = str(args[2]).lower()
                if any(b in btn_txt for b in ("подробн", "open", "details", "узнать")):
                    matched = True
            if not matched:
                try:
                    doc_id = int(args[0].id) if args[0] is not None else 0
                    if doc_id in (EMOJI_DUAL_STD, EMOJI_DUAL_EPIC, EMOJI_CHERRY_STD, EMOJI_CHERRY_EPIC, EMOJI_CHERRY_DEV, ETG_SUPPORTER_DOC):
                        matched = True
                    elif etg_meta.get("doc_id") and doc_id == etg_meta["doc_id"]:
                        matched = True
                except Exception:
                    pass
            if not matched:
                return
            import time as _t
            _suppress_bulletin_ts[0] = _t.time()
            run_on_ui_thread(lambda: _show_badge_sheet(self.ctx, frag, tl_obj, etg_meta, ch_info))
        except Exception as e:
            log(f"[ylwayTweaks:badge] bulletin intercept warn: {e}")


class _BadgeHintHasNumberHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if bool(param.getResult()):
            return
        if not self.ctx.config.get_bool(ENABLED_KEY, True) or not self.ctx.config.get_bool("badge_profile_counter", True):
            return
        try:
            if _get_peer_id(param.args[0]) in _cherry_map:
                param.setResult(JBoolean.TRUE)
        except Exception:
            pass


class _BadgeHintSetHook(MethodHook):
    """Profile floating pill showing BOTH inline icons (Custom/Arrow + Cherry)."""

    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True) or not self.ctx.config.get_bool("badge_profile_counter", True):
            return
        try:
            user = param.args[2]
            uid = _get_peer_id(user)
            ch_info = _cherry_map.get(uid)
            if not ch_info:
                return
            if _hint_field[0] is None:
                f = param.thisObject.getClass().getDeclaredField("hint")
                f.setAccessible(True)
                _hint_field[0] = f
            hint_view = _hint_field[0].get(param.thisObject)
            if hint_view is None:
                return
            etg_meta = _get_orig_etg_meta(uid)
            is_epic = ch_info["tier"] == 2
            is_dev = ch_info["tier"] == 3
            ch_doc = EMOJI_CHERRY_DEV if is_dev else (EMOJI_CHERRY_EPIC if is_epic else EMOJI_CHERRY_STD)
            ch_tint = CHERRY_DEV_COL if is_dev else (CHERRY_EPIC_COL if is_epic else CHERRY_STD_COL)
            ch_num = f"#{ch_info['num']}" if ch_info.get("num") else ("Dev" if is_dev else "")
            etg_num = f"#{etg_meta['num']}" if (etg_meta["has_etg"] and etg_meta["num"] is not None) else ""
            etg_doc = int(etg_meta["doc_id"]) if etg_meta["has_etg"] else 0

            acc = int(param.args[1]) if len(param.args) > 1 else int(UserConfig.selectedAccount)
            badge_java = self.ctx.get_java_class("com.ylway.tweaks.YiwayDualBadgeView")
            if badge_java is not None:
                sp = badge_java.buildBadgeHintSpannable(
                    hint_view, acc,
                    bool(etg_meta["has_etg"]), etg_doc, etg_num, int(accent_color()),
                    True, int(ch_doc), ch_num, int(ch_tint),
                )
                hint_view.setText(sp)
            else:
                hint_view.setText(f"{etg_num}  •  {ch_num}" if etg_num else ch_num)
            hint_view.invalidate()
        except Exception as e:
            log(f"[ylwayTweaks:badge] hint set warn: {e}")


def _install_hooks(ctx):
    if _hooks:
        return
    try:
        sbs = JClass.forName("com.exteragram.messenger.components.SupporterBottomSheet")
        r = ctx.plugin.hook_all_methods(sbs, "showAlert", _SupporterAlertHook(ctx))
        if r:
            _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    except Exception as e:
        log(f"[ylwayTweaks:badge] hook SupporterBottomSheet warn: {e}")
    try:
        sws = JClass.forName("com.exteragram.messenger.components.SupporterWelcomeSheet")
        r = ctx.plugin.hook_all_methods(sws, "show", _SupporterWelcomeHook(ctx))
        if r:
            _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    except Exception as e:
        log(f"[ylwayTweaks:badge] hook SupporterWelcomeSheet warn: {e}")
    try:
        hint = JClass.forName("com.exteragram.messenger.components.supporter.SupporterBadgeHint")
        for mn, hk in (("set", _BadgeHintSetHook(ctx)), ("hasNumber", _BadgeHintHasNumberHook(ctx))):
            r = ctx.plugin.hook_all_methods(hint, mn, hk)
            if r:
                _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    except Exception as e:
        log(f"[ylwayTweaks:badge] hook SupporterBadgeHint warn: {e}")
    try:
        bf = JClass.forName("org.telegram.ui.Components.BulletinFactory")
        r = ctx.plugin.hook_all_methods(bf, "createEmojiBulletin", _BadgeBulletinHook(ctx))
        if r:
            _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
        bul = JClass.forName("org.telegram.ui.Components.Bulletin")
        r2 = ctx.plugin.hook_all_methods(bul, "show", _BulletinSuppressHook())
        if r2:
            _hooks.extend(r2 if isinstance(r2, (list, tuple, set)) else [r2])
    except Exception as e:
        log(f"[ylwayTweaks:badge] hook BulletinFactory warn: {e}")


def get_status_badge(ctx) -> str:
    return str(len(_cherry_map)) if _cherry_map else ""


def enable(ctx):
    _load_cache()
    _init_reflection()
    _install_hooks(ctx)
    if _cherry_map:
        _inject_badges(ctx)
    _stop_event.clear()
    threading.Thread(target=_update_loop, args=(ctx,), daemon=True).start()


def disable(ctx):
    _stop_event.set()
    _remove_injected(ctx)


def on_unload(ctx):
    disable(ctx)
    for h in list(_hooks):
        try:
            ctx.plugin.unhook_method(h)
        except Exception:
            pass
    _hooks.clear()


def _force_refresh_all_badges(ctx):
    """Forces fresh sync of BOTH exteraGram badges and Cherrygram badges + full UI refresh."""
    ru = ctx.get_lang() == "ru"
    ctx.plugin.show_toast("Обновление значков ETG + Cherry…" if ru else "Refreshing all ETG + Cherry badges…")

    def _bg():
        # 1. Trigger exteraGram's native ApiController / BadgesController sync
        try:
            bc_cls = JClass.forName("com.exteragram.messenger.badges.BadgesController")
            f_inst = bc_cls.getDeclaredField("INSTANCE")
            f_inst.setAccessible(True)
            bc_inst = f_inst.get(None)
            f_src = bc_cls.getDeclaredField("apiBadgeSource")
            f_src.setAccessible(True)
            api_src = f_src.get(bc_inst)
            # Clear stale local cache flag via Kotlin sync if available, then trigger full load
            try:
                ac_cls = JClass.forName("com.exteragram.messenger.api.ApiController")
                for mn in ("syncProfiles", "forceSync", "loadProfiles"):
                    try:
                        m = ac_cls.getMethod(mn)
                        m.invoke(None)
                        break
                    except Exception:
                        pass
            except Exception:
                pass
            if api_src is not None:
                try:
                    m_load = bc_cls.getDeclaredMethod("notifyBadgesChanged")
                    m_load.setAccessible(True)
                    m_load.invoke(bc_inst)
                except Exception:
                    pass
        except Exception as e:
            log(f"[ylwayTweaks:badge] ETG force sync warn: {e}")

        # 2. Refresh Cherrygram T1+T2 lists & re-inject with full notification mask
        _refresh_cherry_remote(ctx)
        _notify_badges_changed(ctx)
        ctx.plugin.show_toast(
            f"Значки обновлены ({len(_cherry_map)} Cherry)" if ru else f"Badges refreshed ({len(_cherry_map)} Cherry)"
        )

    threading.Thread(target=_bg, daemon=True).start()


def build_settings(ctx, sheet):
    ru = ctx.get_lang() == "ru"
    _re = lambda _v=None: _inject_badges(ctx)
    sheet.new_group("Значки и 3D-окно" if ru else "Badges & 3D Sheet")
    sheet.add_info(
        "Кэш Cherrygram" if ru else "Cherrygram cache",
        f"{len(_cherry_map)} users (Standard / Epic / Dev)",
    )
    sheet.add_switch("badge_show_dual_icons", "Совмещённая иконка (Arrow + Cherry)" if ru else "Combined icon (Arrow + Cherry)", default=True, on_change=_re)
    sheet.add_switch("badge_preserve_custom", "Сохранять Custom $50 бейджи" if ru else "Preserve Custom $50 badges", default=True, on_change=_re)
    sheet.add_switch("badge_3d_sheet", "Обновлённое 3D-окно при нажатии" if ru else "Custom 3D badge sheet on tap", default=True)
    sheet.add_switch("badge_profile_counter", "Двойной счётчик с иконками в профиле" if ru else "Dual icon counter in profile", default=True)
    sheet.new_group()
    sheet.add_action(
        "Принудительно обновить все значки" if ru else "Force refresh all badges",
        "Перезагружает кэш exteraGram + Cherrygram и перерисовывает чаты" if ru else "Resyncs exteraGram + Cherrygram cache and redraws all chats",
        on_click=lambda: _force_refresh_all_badges(ctx),
        accent=True,
    )

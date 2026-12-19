# -*- coding: utf-8 -*-
"""
Cherry Badges v2 for exteraGram 13.4.6 beta.
Key upgrades:
- NEVER overwrites real custom $50 exteraGram donor badges or DEVELOPER badges!
- Tracks Cherry supporter #number (1-based line index from GitLab lists) + tier color (standard vs Epic blue vs Dev)
- Combined dual emoji for standard arrow + Cherry (EMOJI_DUAL_5 / EMOJI_DUAL_2)
- Custom interactive 3D BottomSheet (YiwayDualBadgeView) on tap:
  * Standard Arrow + Cherry: 3D combined badge, "Стрелка #N" & "Вишня #M", "{name} поддерживает:\\nэкстераграм и чериграм",
    minimalist "Поддержавшие получают" above "ОК"
  * Custom $50 + Cherry: preserves custom icon in chat -> popup with "Подробнее" ->
    side-by-side icons (custom left, Cherry right), individual labels & numbers,
    "Как получить" above "Сделать пожертвование"
- Profile popup counter (SupporterBadgeHint): displays Cherry counter right next to exteraGram counter!
"""
import json
import os
import threading
import time
import urllib.request

from android.graphics import Typeface
from android.graphics.drawable import GradientDrawable
from android.util import TypedValue
from android.view import Gravity, View
from android.widget import FrameLayout, LinearLayout, ScrollView, TextView
from android_utils import log, run_on_ui_thread
from base_plugin import MethodHook
from client_utils import get_last_fragment
from hook_utils import find_class
from java import jint, jlong
from java.lang import Boolean as JBoolean, Class as JClass, Integer as JInteger, Long as JLong
from org.telegram.messenger import (
    AndroidUtilities,
    ApplicationLoader,
    DialogObject,
    MessagesController,
    NotificationCenter,
    UserConfig,
    UserObject,
)
from org.telegram.ui.ActionBar import AlertDialog, BottomSheet, Theme
from org.telegram.ui.Components import AnimatedEmojiDrawable, BulletinFactory

from ..i18n import get_lang, tr
from ..ui_m3 import (
    MATCH_PARENT,
    WRAP_CONTENT,
    _dp,
    _dpf,
    accent_color,
    alpha_color,
    apply_press_scale,
    canvas_bg_color,
    contrast_on,
    is_dark,
    make_click,
    surface_color,
    text_primary,
    text_secondary,
)

MOD_ID = "cherry"
ENABLED_KEY = "mod_cherry_enabled"
SECTION = "ui"
TITLE_KEY = "t_cherry_title"
DESC_KEY = "t_cherry_desc"

CHERRY_TIER1_URL = "https://gitlab.com/arslan4k1390/Cherrygram-IDS/-/raw/main/donates.txt"
CHERRY_TIER2_URL = "https://gitlab.com/arslan4k1390/Cherrygram-IDS/-/raw/main/donates_marketplace.txt"

EMOJI_CHERRY_DEV = 5285294339646328611
EMOJI_CHERRY_EPIC = 5285439990577268512   # Blue/epic tier 2
EMOJI_CHERRY_STD = 5285250281871805026    # Default tier 1
EMOJI_DUAL_EPIC = 5285158494125720908     # Dual arrow + epic blue cherry
EMOJI_DUAL_STD = 5285001744999288188      # Dual arrow + standard cherry

ETG_SUPPORTER_DOC = 5391059537102927631
ETG_DEV_DOC = 5359407509327085568
CHERRY_DEV_ID = 282287840

CACHE_NAME = "yiway_cherry_v2_cache.json"
LEGACY_CACHE_NAME = "cherry_badges_cache.json"

# {uid_int: {"tier": 1|2|3, "num": int|None, "emoji": int}}
_cherry_map = {}
_injected_originals = {}   # {uid_int: original BadgeInfo or None}
_stop_event = threading.Event()
_updating = [False]
_hooks = []

# Reflection handles
_api_cache_map = [None]
_dto_ctor = [None]
_bi_ctor = [None]
_profile_status_supporter = [None]
_badges_ctrl_instance = [None]
_hint_field = [None]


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
    v2_path, legacy_path = _get_cache_paths()
    for p, is_v2 in ((v2_path, True), (legacy_path, False)):
        if not os.path.exists(p):
            continue
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                continue
            for k, v in data.items():
                try:
                    uid = int(k)
                except Exception:
                    continue
                if not isinstance(v, dict):
                    continue
                if is_v2:
                    _cherry_map[uid] = {
                        "tier": int(v.get("tier", 1)),
                        "num": v.get("num"),
                        "emoji": int(v.get("emoji", EMOJI_CHERRY_STD)),
                    }
                else:
                    em = int(v.get("emoji", EMOJI_CHERRY_STD))
                    tp = str(v.get("type", "CHERRY"))
                    tier = 3 if tp == "DEV" else (2 if em in (EMOJI_CHERRY_EPIC, EMOJI_DUAL_EPIC) else 1)
                    _cherry_map[uid] = {
                        "tier": tier,
                        "num": v.get("num"),
                        "emoji": EMOJI_CHERRY_DEV if tier == 3 else (EMOJI_CHERRY_EPIC if tier == 2 else EMOJI_CHERRY_STD),
                    }
            if _cherry_map:
                break
        except Exception as e:
            log(f"[ylwayTweaks:cherry] cache load warn: {e}")


def _save_cache():
    v2_path, _ = _get_cache_paths()
    try:
        tmp = v2_path + ".tmp"
        serial = {str(k): v for k, v in _cherry_map.items()}
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(serial, f)
        os.replace(tmp, v2_path)
    except Exception as e:
        log(f"[ylwayTweaks:cherry] cache save warn: {e}")


def _fetch_id_list(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "ylwayTweaks/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        text = resp.read().decode("utf-8", errors="ignore")
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.isdigit():
            out.append(int(s))
    return out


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
            log(f"[ylwayTweaks:cherry] synced {len(new_map)} cherry supporters")
    except Exception as e:
        log(f"[ylwayTweaks:cherry] sync err: {e}")
    finally:
        _updating[0] = False


def _update_loop(ctx):
    while not _stop_event.is_set():
        _refresh_cherry_remote(ctx)
        hours = max(1, ctx.config.get_int("cherry_refresh_hours", 2))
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
        _badges_ctrl_instance[0] = bc_inst

        f_src = bc_cls.getDeclaredField("apiBadgeSource")
        f_src.setAccessible(True)
        api_src = f_src.get(bc_inst)

        f_cache = api_src.getClass().getDeclaredField("cache")
        f_cache.setAccessible(True)
        _api_cache_map[0] = f_cache.get(api_src)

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
        log(f"[ylwayTweaks:cherry] reflection init warn: {e}")
        return False


def _notify_badges_changed(ctx=None):
    def _run():
        try:
            if ctx is not None:
                bridge = ctx.get_java_class("com.ylway.tweaks.YiwayDexBridge")
                if bridge is not None:
                    bridge.notifyBadgesChanged()
                    return
            # Fallback: pure Java reflection with explicit Object[] Integer array
            from java import jarray
            from java.lang import Object as JObject
            mask = JInteger.valueOf(int(MessagesController.UPDATE_MASK_EMOJI_STATUS))
            arr = jarray(JObject)([mask])
            for acc in range(4):
                if UserConfig.getInstance(acc).isClientActivated():
                    NotificationCenter.getInstance(acc).postNotificationName(
                        int(NotificationCenter.updateInterfaces),
                        arr,
                    )
        except Exception as e:
            log(f"[ylwayTweaks:cherry] notify warn: {e}")
    run_on_ui_thread(_run)


def _inject_badges(ctx):
    """
    Inject Cherry badges safely:
    - Custom $50 exteraGram donor badges & DEVELOPER badges are NEVER overwritten!
    - Standard exteraGram supporter arrow (ETG_SUPPORTER_DOC) gets dual icon (DUAL_STD / DUAL_EPIC)
      while keeping original BadgeInfo saved for clean unload and accurate info display.
    - Cherry-only users get Cherry icon (STD / EPIC / DEV).
    """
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

    preserve_custom = ctx.config.get_bool("cherry_preserve_custom", True)
    show_dual = ctx.config.get_bool("cherry_show_dual_icons", True)
    injected_docs = (
        EMOJI_DUAL_STD,
        EMOJI_DUAL_EPIC,
        EMOJI_CHERRY_STD,
        EMOJI_CHERRY_EPIC,
        EMOJI_CHERRY_DEV,
    )
    dual_n = 0
    only_n = 0
    pres_n = 0
    err_n = 0
    logged_errs = 0

    bridge = ctx.get_java_class("com.ylway.tweaks.YiwayDexBridge")

    for uid, info in list(_cherry_map.items()):
        j_uid = JLong.valueOf(int(uid))
        tier = info["tier"]
        try:
            cur = cmap.get(j_uid)
            cur_doc = 0
            if cur is not None:
                cb = cur.getBadge()
                cur_doc = int(cb.getDocumentId()) if cb is not None else 0
            # Refresh saved original whenever ETG puts a fresh real entry (handles cold-start race & applySync!)
            if uid not in _injected_originals or (cur is not None and cur_doc not in injected_docs):
                _injected_originals[uid] = cur
            orig = _injected_originals[uid]

            if orig is not None:
                orig_badge = orig.getBadge()
                orig_doc = int(orig_badge.getDocumentId()) if orig_badge is not None else 0
                orig_status = str(orig.getStatus())
                # ALWAYS preserve DEVELOPER and custom $50 donor badges!
                if orig_status == "DEVELOPER":
                    cmap.put(j_uid, orig)
                    pres_n += 1
                    continue
                if preserve_custom and orig_doc not in (0, ETG_SUPPORTER_DOC):
                    cmap.put(j_uid, orig)
                    pres_n += 1
                    continue
                # Standard ETG arrow supporter + Cherry -> DUAL icon!
                if show_dual:
                    dual_id = EMOJI_DUAL_EPIC if tier == 2 else EMOJI_DUAL_STD
                    orig_txt = orig_badge.getText() if orig_badge is not None else None
                    orig_num_obj = orig.getNumber()
                    has_num = orig_num_obj is not None
                    num_val = int(orig_num_obj) if has_num else 0
                    if bridge is not None:
                        new_bi = bridge.createBadgeInfo(
                            dto_c, bi_c, int(dual_id), orig_txt, orig.getStatus(),
                            bool(orig.getCanChangeBadge()), num_val, bool(has_num),
                        )
                    else:
                        new_dto = dto_c.newInstance(JLong.valueOf(int(dual_id)), orig_txt)
                        new_bi = bi_c.newInstance(
                            new_dto, orig.getStatus(), JBoolean.valueOf(bool(orig.getCanChangeBadge())),
                            JInteger.valueOf(num_val) if has_num else None,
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
                # Cherry-only user
                ch_emoji = EMOJI_CHERRY_DEV if tier == 3 else (EMOJI_CHERRY_EPIC if tier == 2 else EMOJI_CHERRY_STD)
                if bridge is not None:
                    new_bi = bridge.createBadgeInfo(dto_c, bi_c, int(ch_emoji), None, ps_sup, False, 0, False)
                else:
                    new_dto = dto_c.newInstance(JLong.valueOf(int(ch_emoji)), None)
                    new_bi = bi_c.newInstance(new_dto, ps_sup, JBoolean.FALSE, None)
                if new_bi is not None:
                    cmap.put(j_uid, new_bi)
                    only_n += 1
                else:
                    err_n += 1
        except Exception as e:
            err_n += 1
            if logged_errs < 3:
                logged_errs += 1
                log(f"[ylwayTweaks:cherry] inject err uid={uid}: {e}")
    log(f"[ylwayTweaks:cherry] injected dual={dual_n} only={only_n} preserved={pres_n} errs={err_n}")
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
    if tl_obj is None:
        return 0
    try:
        return int(tl_obj.id)
    except Exception:
        return 0


def _get_orig_etg_meta(uid: int):
    """Returns dict: {has_etg, is_dev, is_custom, doc_id, num, text}"""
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
        # Exclude pure injected cherry-only docIds from being counted as ETG
        if doc_id in (EMOJI_CHERRY_STD, EMOJI_CHERRY_EPIC, EMOJI_CHERRY_DEV) and num is None:
            return {"has_etg": False, "is_dev": False, "is_custom": False, "doc_id": 0, "num": None, "text": None}
        is_dev = (status == "DEVELOPER")
        is_custom = (not is_dev) and doc_id not in (0, ETG_SUPPORTER_DOC, EMOJI_DUAL_STD, EMOJI_DUAL_EPIC)
        return {
            "has_etg": True,
            "is_dev": is_dev,
            "is_custom": is_custom,
            "doc_id": doc_id,
            "num": num,
            "text": text,
        }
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


def _show_perks_dialog(act, etg_meta, ch_info):
    tier_name = "Epic Blue" if ch_info["tier"] == 2 else ("Developer" if ch_info["tier"] == 3 else "Standard")
    body = tr(
        "cb_perks_body",
        etg_num=etg_meta["num"] if etg_meta["num"] is not None else "?",
        cherry_tier=tier_name,
        cherry_num=ch_info["num"] if ch_info["num"] is not None else "?",
    )
    b = AlertDialog.Builder(act)
    b.setTitle(tr("cb_perks_title"))
    b.setMessage(body)
    b.setPositiveButton(tr("ok"), None)
    b.show()


def _show_howto_dialog(act):
    b = AlertDialog.Builder(act)
    b.setTitle(tr("cb_how_to_get"))
    b.setMessage(tr("cb_howto_body"))
    b.setPositiveButton(tr("ok"), None)
    b.show()


def _open_donations(frag, custom_tier: bool):
    try:
        dl = find_class("com.exteragram.messenger.badges.DonationLauncher")
        if dl is not None and bool(dl.isEnabled()):
            dl.open(frag, bool(custom_tier))
            return
    except Exception:
        pass
    try:
        MessagesController.getInstance(frag.getCurrentAccount()).openByUserName("exteraDonate", frag, 1)
    except Exception:
        pass


def _show_dual_3d_sheet(ctx, frag, user, etg_meta, ch_info):
    """
    Renders the redesigned minimalist 3D BottomSheet:
    - Case A: Standard Arrow + Cherry -> combined 3D icon, "Стрелка #N" & "Вишня #M" side by side,
      "{name} поддерживает:\nэкстераграм и чериграм", minimalist "Поддержавшие получают" above "ОК"
    - Case B: Custom $50 Badge + Cherry (or Dev + Cherry) -> side-by-side icons (custom LEFT, Cherry RIGHT),
      label & #number under each, "Как получить" above "Сделать пожертвование"
    """
    act = frag.getParentActivity()
    if act is None:
        return
    name = str(UserObject.getFirstName(user) or DialogObject.getName(user) or "User")
    account = int(frag.getCurrentAccount())
    is_epic = (ch_info["tier"] == 2)
    is_ch_dev = (ch_info["tier"] == 3)
    ch_doc = EMOJI_CHERRY_DEV if is_ch_dev else (EMOJI_CHERRY_EPIC if is_epic else EMOJI_CHERRY_STD)
    cherry_col = -12612353 if is_epic else -1754827  # 0xFF3F8CFF / 0xFFE53935 signed int32
    etg_col = accent_color()

    is_side_by_side = bool(etg_meta["is_custom"] or etg_meta["is_dev"])

    sheet_ref = [None]
    root = LinearLayout(act)
    root.setOrientation(LinearLayout.VERTICAL)
    root.setGravity(Gravity.CENTER_HORIZONTAL)
    root.setBackgroundColor(canvas_bg_color())
    root.setPadding(_dp(18), _dp(12), _dp(18), _dp(18))

    # Drag pill
    handle = View(act)
    h_bg = GradientDrawable()
    h_bg.setCornerRadius(_dpf(3))
    h_bg.setColor(alpha_color(text_secondary(), 0x66))
    handle.setBackground(h_bg)
    root.addView(handle, LinearLayout.LayoutParams(_dp(40), _dp(4.5)))

    # 3D Header View (handles: Arrow+Cherry, Custom/Dev+Cherry, AND Cherry-only!)
    badge_java = ctx.get_java_class("com.ylway.tweaks.YiwayDualBadgeView")
    if badge_java is not None:
        try:
            if is_side_by_side:
                hdr = badge_java.createSideBySideHeader(
                    act, account, int(etg_meta["doc_id"]), int(ch_doc), int(etg_col), bool(is_epic)
                )
            elif etg_meta["has_etg"]:
                dual_doc = EMOJI_DUAL_EPIC if is_epic else EMOJI_DUAL_STD
                hdr = badge_java.createCombined3DHeader(
                    act, account, int(dual_doc), int(etg_col), bool(is_epic)
                )
            else:
                # Cherry-only supporter (no exteraGram arrow)
                hdr = badge_java.createCombined3DHeader(
                    act, account, int(ch_doc), int(cherry_col), bool(is_epic)
                )
            root.addView(hdr)
        except Exception as e:
            log(f"[ylwayTweaks:cherry] 3D header warn: {e}")

    # Side-by-side labels & #numbers directly under icons
    pills_row = LinearLayout(act)
    pills_row.setOrientation(LinearLayout.HORIZONTAL)
    pills_row.setGravity(Gravity.CENTER)

    if etg_meta["has_etg"]:
        etg_lbl = tr("cb_custom_label") if etg_meta["is_custom"] else ("Dev" if etg_meta["is_dev"] else tr("cb_arrow_label"))
        if etg_meta["num"] is not None:
            etg_lbl += f" #{etg_meta['num']}"
        p_etg = _make_pill(act, etg_lbl, alpha_color(etg_col, 0x26), etg_col)
        lp_p1 = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
        lp_p1.rightMargin = _dp(8)
        pills_row.addView(p_etg, lp_p1)

    ch_lbl = tr("cb_cherry_dev_label") if is_ch_dev else (tr("cb_cherry_epic_label") if is_epic else tr("cb_cherry_label"))
    if ch_info["num"] is not None:
        ch_lbl += f" #{ch_info['num']}"
    p_ch = _make_pill(act, ch_lbl, alpha_color(cherry_col, 0x26), cherry_col)
    pills_row.addView(p_ch, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT))

    lp_pills = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
    lp_pills.topMargin = _dp(4)
    root.addView(pills_row, lp_pills)

    # Support / role text
    msg = tr("cb_supports_both", name=name) if etg_meta["has_etg"] else tr("cb_supports_cherry", name=name)
    tv_msg = TextView(act)
    tv_msg.setText(msg)
    tv_msg.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 18.5)
    tv_msg.setTypeface(Typeface.DEFAULT_BOLD)
    tv_msg.setTextColor(text_primary())
    tv_msg.setGravity(Gravity.CENTER)
    lp_m = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
    lp_m.topMargin = _dp(12)
    root.addView(tv_msg, lp_m)

    # Preserve developer / custom role caption bubble!
    if etg_meta.get("text"):
        cap = etg_meta["text"].replace("{name}", name).replace("**", "")
        cap_tv = TextView(act)
        cap_tv.setText(cap)
        cap_tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5)
        cap_tv.setTextColor(text_secondary())
        cap_tv.setGravity(Gravity.CENTER)
        cap_tv.setPadding(_dp(14), _dp(9), _dp(14), _dp(9))
        cb_bg = GradientDrawable()
        cb_bg.setCornerRadius(_dpf(14))
        cb_bg.setColor(surface_color())
        cap_tv.setBackground(cb_bg)
        lp_cap = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
        lp_cap.topMargin = _dp(10)
        root.addView(cap_tv, lp_cap)

    # Minimalist Secondary Button above Primary Button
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

    if is_side_by_side:
        sec_btn = _mk_btn(tr("cb_how_to_get"), False, lambda: _show_howto_dialog(act))
        pri_btn = _mk_btn(tr("cb_donate"), True, lambda: (sheet_ref[0].dismiss(), _open_donations(frag, True)))
    else:
        sec_btn = _mk_btn(tr("cb_perks_btn"), False, lambda: _show_perks_dialog(act, etg_meta, ch_info))
        pri_btn = _mk_btn(tr("ok"), True, lambda: sheet_ref[0].dismiss())

    lp_s = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
    lp_s.topMargin = _dp(18)
    root.addView(sec_btn, lp_s)
    lp_pr = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)
    lp_pr.topMargin = _dp(8)
    root.addView(pri_btn, lp_pr)

    b = BottomSheet.Builder(act)
    b.setCustomView(root)
    sheet = b.create()
    sheet_ref[0] = sheet
    sheet.show()


def _show_custom_popup_then_sheet(ctx, frag, user, etg_meta, ch_info):
    """For custom $50 badge + Cherry: show popup/bulletin with 'Подробнее' -> side-by-side sheet."""
    try:
        bf = BulletinFactory.of(frag)
        name = str(UserObject.getFirstName(user) or DialogObject.getName(user) or "User")
        doc = AnimatedEmojiDrawable.findDocument(int(frag.getCurrentAccount()), int(etg_meta["doc_id"]))
        txt = tr("cb_supports_both", name=name).replace("\n", " ")
        from java.lang import Runnable as JRunnable
        from java import dynamic_proxy
        class _Open(dynamic_proxy(JRunnable)):
            def run(self):
                run_on_ui_thread(lambda: _show_dual_3d_sheet(ctx, frag, user, etg_meta, ch_info))
        bul = bf.createEmojiBulletin(doc, txt, tr("cb_details"), _Open())
        bul.show()
    except Exception:
        _show_dual_3d_sheet(ctx, frag, user, etg_meta, ch_info)


class _OpenProfileBadgeHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        if not self.ctx.config.get_bool("cherry_3d_sheet", True):
            return
        try:
            frag = param.args[0]
            user = param.args[1]
            uid = _get_peer_id(user)
            ch_info = _cherry_map.get(uid)
            if not ch_info:
                return
            etg_meta = _get_orig_etg_meta(uid)
            param.setResult(None)
            if etg_meta["is_custom"] or etg_meta["is_dev"]:
                run_on_ui_thread(lambda: _show_custom_popup_then_sheet(self.ctx, frag, user, etg_meta, ch_info))
            else:
                run_on_ui_thread(lambda: _show_dual_3d_sheet(self.ctx, frag, user, etg_meta, ch_info))
        except Exception as e:
            log(f"[ylwayTweaks:cherry] openProfileBadge hook warn: {e}")


class _SupporterAlertHook(MethodHook):
    def __init__(self, ctx):
        self.ctx = ctx

    def before_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        if not self.ctx.config.get_bool("cherry_3d_sheet", True):
            return
        try:
            frag = param.args[0]
            tl_obj = param.args[1] if len(param.args) > 1 else None
            if tl_obj is None:
                return
            uid = _get_peer_id(tl_obj)
            ch_info = _cherry_map.get(uid)
            if not ch_info:
                return
            etg_meta = _get_orig_etg_meta(uid)
            param.setResult(None)
            run_on_ui_thread(lambda: _show_dual_3d_sheet(self.ctx, frag, tl_obj, etg_meta, ch_info))
        except Exception:
            pass


class _BadgeHintHasNumberHook(MethodHook):
    """Allows profile floating bubble to appear for Cherry-only supporters too!"""
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if bool(param.getResult()):
            return
        if not self.ctx.config.get_bool(ENABLED_KEY, True) or not self.ctx.config.get_bool("cherry_profile_counter", True):
            return
        try:
            uid = _get_peer_id(param.args[0])
            if uid in _cherry_map:
                param.setResult(JBoolean.TRUE)
        except Exception:
            pass


class _BadgeHintSetHook(MethodHook):
    """Appends Cherry counter to profile floating SupporterBadgeHint bubble (and supports Cherry-only)!"""
    def __init__(self, ctx):
        self.ctx = ctx

    def after_hooked_method(self, param):
        if not self.ctx.config.get_bool(ENABLED_KEY, True):
            return
        if not self.ctx.config.get_bool("cherry_profile_counter", True):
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
            ch_num = f"#{ch_info['num']}" if ch_info.get("num") else ("Dev" if ch_info["tier"] == 3 else "✓")
            ch_tag = f"🍒 {ch_num}"
            if etg_meta["has_etg"] and etg_meta["num"] is not None:
                hint_view.setText(f"#{etg_meta['num']}  •  {ch_tag}")
            else:
                hint_view.setText(ch_tag)
            hint_view.invalidate()
        except Exception:
            pass


def _install_hooks(ctx):
    if _hooks:
        return
    # Note: exteraGram 13.4.6 explicitly refuses hooking BadgesController.{openProfileBadge,showBadgeBulletin}
    # and ApiBadgeSource.applySync. We hook SupporterBottomSheet.showAlert & SupporterBadgeHint.{set,hasNumber}.
    try:
        sbs_cls = JClass.forName("com.exteragram.messenger.components.SupporterBottomSheet")
        if sbs_cls:
            r = ctx.plugin.hook_all_methods(sbs_cls, "showAlert", _SupporterAlertHook(ctx))
            if r:
                _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    except Exception as e:
        log(f"[ylwayTweaks:cherry] hook SupporterBottomSheet warn: {e}")

    try:
        hint_cls = JClass.forName("com.exteragram.messenger.components.supporter.SupporterBadgeHint")
        if hint_cls:
            for mn, hk in (("set", _BadgeHintSetHook(ctx)), ("hasNumber", _BadgeHintHasNumberHook(ctx))):
                r = ctx.plugin.hook_all_methods(hint_cls, mn, hk)
                if r:
                    _hooks.extend(r if isinstance(r, (list, tuple, set)) else [r])
    except Exception as e:
        log(f"[ylwayTweaks:cherry] hook SupporterBadgeHint warn: {e}")


def get_status_badge(ctx) -> str:
    return f"{len(_cherry_map)}" if _cherry_map else ""


def enable(ctx):
    _load_cache()
    _init_reflection()
    _install_hooks(ctx)
    if _cherry_map:
        _inject_badges(ctx)
    _stop_event.clear()
    t = threading.Thread(target=_update_loop, args=(ctx,), daemon=True)
    t.start()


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


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    _reinject = lambda _v=None: _inject_badges(ctx)
    sheet.new_group("Значки и 3D-окно" if ru else "Badges & 3D Sheet")
    sheet.add_info(
        "Статус кэша" if ru else "Cache status",
        (f"В базе Cherrygram: {len(_cherry_map)} пользователей (с номерами и уровнями)")
        if ru else
        (f"Cached Cherrygram users: {len(_cherry_map)} (with numbers & tiers)")
    )
    sheet.add_switch(
        "cherry_show_dual_icons",
        "Совмещённая иконка (Стрелка + Вишня)" if ru else "Combined icon (Arrow + Cherry)",
        "С разделением по цвету: обычная / Epic синяя" if ru else "Color-separated: Standard / Epic Blue",
        default=True,
        on_change=_reinject,
    )
    sheet.add_switch(
        "cherry_preserve_custom",
        "Не скрывать кастомные $50 бейджи" if ru else "Preserve custom $50 donor badges",
        "Оставляет оригинальную кастомную иконку и показывает оба бейджа в окне" if ru else "Keeps custom icon visible & shows both badges",
        default=True,
        on_change=_reinject,
    )
    sheet.add_switch(
        "cherry_3d_sheet",
        "Обновлённое 3D-окно при нажатии" if ru else "Custom 3D badge sheet on tap",
        "Интерактивная 3D-иконка, #номера, минималистичная кнопка наград" if ru else "Interactive 3D spin icon, #numbers & minimal perks button",
        default=True,
    )
    sheet.add_switch(
        "cherry_profile_counter",
        "Счётчик вишни в профиле" if ru else "Cherry counter in profile popup",
        "Показывает номер Cherry рядом с номером exteraGram" if ru else "Shows Cherry #number next to exteraGram counter",
        default=True,
    )
    sheet.new_group()
    sheet.add_action(
        "Обновить базу сейчас" if ru else "Sync database now",
        on_click=lambda: threading.Thread(target=_refresh_cherry_remote, args=(ctx,), daemon=True).start(),
        accent=True,
    )

# -*- coding: utf-8 -*-
"""
Exterium Reborn (Safe background plugin hibernation).
Safer than standalone shareui_exterium:
- Crash-recovery persistence so plugins never stay stuck disabled
- Never unloads yiway_tweaks itself
- Skips hibernation while files are downloading
- Runs serialized with lock off UI thread
"""
import json
import threading

from android.app import AlertDialog as AndroidAlertDialog
from android.content import DialogInterface
from android_utils import log
from base_plugin import AppEvent
from client_utils import GLOBAL_QUEUE, get_last_fragment, run_on_queue
from com.exteragram.messenger.plugins import PluginsController
from java import dynamic_proxy, jarray

from ..config import PLUGIN_ID
from ..i18n import get_lang, tr

MOD_ID = "exterium"
ENABLED_KEY = "mod_exterium_enabled"
SECTION = "bg"
TITLE_KEY = "t_exterium_title"
DESC_KEY = "t_exterium_desc"

DELAYS = [0, 15, 30, 60, 120]

_lock = threading.Lock()
_timer = [None]
_frozen = {}


def _get_excluded(ctx) -> set:
    raw = ctx.config.get_str("exterium_excluded_ids", "")
    s = {x.strip() for x in raw.split(",") if x.strip()}
    s.add(PLUGIN_ID)
    return s


def _cancel_timer():
    t = _timer[0]
    if t is not None:
        try:
            t.cancel()
        except Exception:
            pass
        _timer[0] = None


def _set_enabled(ctrl, pid, p_obj, flag: bool):
    try:
        if hasattr(ctrl, "setPluginEnabled"):
            ctrl.setPluginEnabled(pid, bool(flag))
            return
    except Exception:
        pass
    if p_obj is not None and hasattr(p_obj, "setEnabled"):
        p_obj.setEnabled(bool(flag))


def _freeze_now(ctx):
    if not ctx.config.get_bool(ENABLED_KEY, False):
        return
    with _lock:
        if ctx.config.get_bool("exterium_skip_dl", True):
            dl = ctx.get_java_class("com.ylway.tweaks.YiwayDownloadController")
            if dl is not None:
                try:
                    if int(dl.getActiveDownloadCount()) > 0:
                        return
                except Exception:
                    pass
        excl = _get_excluded(ctx)
        try:
            ctrl = PluginsController.getInstance()
            pmap = ctrl.plugins
            keys = pmap.keySet().toArray()
            for k in keys:
                pid = str(k)
                if pid in excl:
                    continue
                p_obj = pmap.get(k)
                if p_obj and hasattr(p_obj, "isEnabled") and p_obj.isEnabled():
                    if pid not in _frozen:
                        _frozen[pid] = True
                        _set_enabled(ctrl, pid, p_obj, False)
            if _frozen:
                ctx.config.set("exterium_frozen_json", json.dumps(_frozen))
                ctx.config.set("exterium_frozen_flag", True)
                log(f"[yiway_tweaks:exterium] frozen {len(_frozen)} plugins")
        except Exception as e:
            log(f"[yiway_tweaks:exterium] freeze err: {e}")


def _restore_now(ctx):
    with _lock:
        if not _frozen:
            return
        try:
            ctrl = PluginsController.getInstance()
            pmap = ctrl.plugins
            for pid in list(_frozen.keys()):
                p_obj = pmap.get(pid)
                if p_obj and hasattr(p_obj, "isEnabled") and not p_obj.isEnabled():
                    _set_enabled(ctrl, pid, p_obj, True)
        except Exception as e:
            log(f"[yiway_tweaks:exterium] restore err: {e}")
        finally:
            _frozen.clear()
            ctx.config.set("exterium_frozen_json", "{}")
            ctx.config.set("exterium_frozen_flag", False)


def get_status_badge(ctx) -> str:
    return f"{len(_frozen)}" if _frozen else ""


def enable(ctx):
    if ctx.config.get_bool("exterium_frozen_flag", False):
        saved = ctx.config.get_json("exterium_frozen_json", {})
        if isinstance(saved, dict) and saved:
            _frozen.update(saved)
            run_on_queue(lambda: _restore_now(ctx), GLOBAL_QUEUE, 2500)
        else:
            ctx.config.set("exterium_frozen_flag", False)


def disable(ctx):
    _cancel_timer()
    if _frozen:
        _restore_now(ctx)


def on_unload(ctx):
    disable(ctx)


def on_app_event(ctx, event_type):
    if not ctx.config.get_bool(ENABLED_KEY, False):
        return
    if event_type == AppEvent.PAUSE:
        _cancel_timer()
        idx = max(0, min(len(DELAYS) - 1, ctx.config.get_int("exterium_delay_idx", 2)))
        delay = DELAYS[idx]
        if delay <= 0:
            threading.Thread(target=_freeze_now, args=(ctx,), daemon=True).start()
        else:
            t = threading.Timer(delay, _freeze_now, args=(ctx,))
            t.daemon = True
            _timer[0] = t
            t.start()
    elif event_type == AppEvent.RESUME:
        _cancel_timer()
        if _frozen:
            threading.Thread(target=_restore_now, args=(ctx,), daemon=True).start()


def _open_picker(ctx):
    frag = get_last_fragment()
    act = frag.getParentActivity() if frag else None
    if act is None:
        return
    ru = get_lang() == "ru"
    try:
        ctrl = PluginsController.getInstance()
        pmap = ctrl.plugins
        keys = pmap.keySet().toArray()
        excl = _get_excluded(ctx)
        ids, labels, state = [], [], []
        for k in keys:
            pid = str(k)
            if pid == PLUGIN_ID:
                continue
            p_obj = pmap.get(k)
            name = str(p_obj.getName()) if (p_obj and hasattr(p_obj, "getName")) else pid
            ids.append(pid)
            labels.append(f"{name} ({pid})")
            state.append(pid in excl)
        if not ids:
            return

        class _Multi(dynamic_proxy(DialogInterface.OnMultiChoiceClickListener)):
            def onClick(self, d, which, checked):
                state[int(which)] = bool(checked)

        class _Ok(dynamic_proxy(DialogInterface.OnClickListener)):
            def onClick(self, d, which):
                chosen = [ids[i] for i, on in enumerate(state) if on]
                ctx.config.set("exterium_excluded_ids", ", ".join(chosen))

        b = AndroidAlertDialog.Builder(act)
        b.setTitle("Не замораживать" if ru else "Keep active")
        b.setMultiChoiceItems(jarray("java.lang.CharSequence")(labels), jarray("boolean")(state), _Multi())
        b.setPositiveButton(tr("ok"), _Ok())
        b.setNegativeButton(tr("cancel"), None)
        b.show()
    except Exception as e:
        log(f"[yiway_tweaks:exterium] picker err: {e}")


def build_settings(ctx, sheet):
    ru = get_lang() == "ru"
    excl_n = max(0, len(_get_excluded(ctx)) - 1)
    sheet.new_group("Гибернация" if ru else "Hibernation")
    sheet.add_selector(
        "exterium_delay_idx",
        "Задержка перед заморозкой" if ru else "Freeze delay",
        ["Сразу", "15с", "30с", "60с", "120с"] if ru else ["Instant", "15s", "30s", "60s", "120s"],
        default=2,
    )
    sheet.add_switch(
        "exterium_skip_dl",
        "Не замораживать при загрузках" if ru else "Skip while downloading",
        default=True,
    )
    sheet.add_action(
        "Выбрать исключения" if ru else "Pick excluded plugins",
        (f"Исключено плагинов: {excl_n}" if ru else f"Excluded plugins: {excl_n}"),
        on_click=lambda: _open_picker(ctx),
        accent=True,
    )
    sheet.add_input(
        "exterium_excluded_ids",
        "Исключения по ID" if ru else "Excluded IDs",
        "ID через запятую" if ru else "Comma-separated plugin IDs",
        default="",
    )

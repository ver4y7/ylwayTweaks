from base_plugin import MethodHook
from hook_utils import find_class, get_private_field
from android_utils import log
from java.lang import Boolean, Float, Integer
from android.app import Activity
from common import GOOGLE_EDIT_REQUEST_CODE, MY_INDEX, MY_REQUEST_CODE, MY_TAG, TAG, _INDEX_FIELD_SUFFIXES


class PluginHook(MethodHook):

    def __init__(self, plugin):
        self.plugin = plugin

class AdapterRowsHook(PluginHook):

    def after_hooked_method(self, param):
        try:
            self.plugin._rows_ok = self._shift(param.thisObject)
        except Exception as exc:
            log(TAG + "row shift failed: " + str(exc))
            self.plugin._rows_ok = False

    def _shift(self, adapter):
        fields = self._index_fields(adapter)
        if not fields:
            log(TAG + "warning: no row index fields found")
            return False

        base = self.plugin.rows_base(adapter)
        if not base:
            values = {}
            for field in fields:
                field.setAccessible(True)
                values[str(field.getName())] = int(field.get(adapter))

            if not any(value > 0 for value in values.values()):
                log(TAG + "row layout is not ready, shift postponed")
                return False
            base.update(values)

        shifted = 0
        for field in fields:
            name = str(field.getName())
            value = base.get(name)
            if value is None:
                continue
            field.setAccessible(True)

            live = int(field.get(adapter))
            ours = value + 1 if value >= MY_INDEX else value
            if live != value and live != ours:
                base[name] = value = live
            if value >= MY_INDEX:
                field.set(adapter, Integer(value + 1))
                shifted += 1
            else:
                field.set(adapter, Integer(value))

        if shifted == 0:
            log(TAG + "warning: no row indices shifted")
            return False
        return True

    @classmethod
    def _index_fields(cls, adapter):
        return [f for f in adapter.getClass().getDeclaredFields()
                if cls._is_index_field(f)]

    @staticmethod
    def _is_index_field(field):
        try:
            if str(field.getType().getName()) != "int":
                return False
            name = str(field.getName())
            return name == "buttonsCount" or name.endswith(_INDEX_FIELD_SUFFIXES)
        except Exception:
            return False

class AdapterBindHook(PluginHook):

    def __init__(self, plugin):
        self.plugin = plugin
        self._ours = False

    def before_hooked_method(self, param):
        try:
            self._ours = int(param.args[1]) == MY_INDEX
        except Exception:
            self._ours = False

    def after_hooked_method(self, param):
        ours, self._ours = self._ours, False
        try:
            view = self._item_view(param.args[0])
            if view is None:
                return
            if not ours or not self.plugin._rows_ok:

                self.plugin.clear_stale_tag(view)
                return

            view.setTag(Integer(MY_TAG))
            self.plugin.style_button(view)
        except Exception as exc:
            log(TAG + "bind our tab failed: " + str(exc))

    @staticmethod
    def _item_view(holder):
        try:
            return holder.itemView
        except Exception:
            return get_private_field(holder, "itemView")

class AlertButtonHook(PluginHook):

    def __init__(self, plugin):
        self.plugin = plugin
        self._alert = None

    def before_hooked_method(self, param):
        self._alert = None
        try:
            button = int(param.args[0])
        except Exception:
            return
        if button != MY_TAG:
            return
        alert = getattr(param, "thisObject", None)

        if not self._is_attach_alert(alert):
            return
        self._alert = alert

    @staticmethod
    def _is_attach_alert(alert):
        try:
            attach_alert = find_class(
                "org.telegram.ui.Components.ChatAttachAlert"
            )
            return bool(attach_alert.isInstance(alert))
        except Exception:

            return True

    def after_hooked_method(self, param):
        alert = self._alert
        self._alert = None
        if alert is None:
            return
        self.plugin.on_menu_item_selected(alert, None)

class ProcessSelectedAttachHook(PluginHook):

    def before_hooked_method(self, param):
        try:
            which = int(param.args[0])
        except Exception:
            return
        if which != MY_TAG:
            return
        param.setResult(None)
        self.plugin.on_menu_item_selected(None, getattr(param, "thisObject", None))

class PickerResultHook(PluginHook):

    def before_hooked_method(self, param):
        try:
            request_code = int(param.args[0])
        except Exception:
            return
        if request_code == GOOGLE_EDIT_REQUEST_CODE:
            param.setResult(None)
            data = None
            try:
                data = param.args[2]
            except Exception:
                data = None
            try:
                self.plugin.on_google_edited(int(param.args[1]), data)
            except Exception as exc:
                log(TAG + "google editor result failed: " + str(exc))
            return
        if request_code != MY_REQUEST_CODE:
            return
        param.setResult(None)
        try:
            result_code = int(param.args[1])
            data = param.args[2]
            if result_code != Activity.RESULT_OK or data is None:

                self.plugin._release_screen_on()
                return
            self.plugin.on_picked(param.thisObject, data)
        except Exception as exc:
            log(TAG + "result handling failed: " + str(exc))
            self.plugin._release_screen_on()

class VideoEditedInfoNeedConvertHook(PluginHook):

    def after_hooked_method(self, param):
        try:
            this = getattr(param, "thisObject", None)
            path = str(getattr(this, "originalPath", "") or "")
            if path and path in self.plugin._bypass_paths:
                param.setResult(Boolean(False))
        except Exception as exc:
            log(TAG + "needConvert hook error: " + str(exc))

class ScheduleVideoConvertHook(PluginHook):

    def before_hooked_method(self, param):
        try:
            if param.args is not None and len(param.args) > 0:
                obj = param.args[0]
                info = getattr(obj, "videoEditedInfo", None)
                if info is not None:
                    path = str(getattr(info, "originalPath", "") or "")
                    if path and path in self.plugin._bypass_paths:
                        param.setResult(Boolean(False))
        except Exception as exc:
            log(TAG + "scheduleVideoConvert hook error: " + str(exc))

class VideoAttributeHook(PluginHook):

    def after_hooked_method(self, param):
        try:
            args = param.args
            if args is None or len(args) < 2:
                return
            path = str(args[0] or "")
            attribute = args[1]
            if not path or attribute is None:
                return
            meta = self.plugin._video_meta.get(path)
            if meta is None:
                return
            width, height, duration = meta
            if not attribute.w:
                attribute.w = width
            if not attribute.h:
                attribute.h = height
            if not attribute.duration:
                attribute.duration = duration
        except Exception as exc:
            log(TAG + "video attribute hook error: " + str(exc))

class TabWidthHook(PluginHook):

    def after_hooked_method(self, param):
        try:
            glass = param.thisObject
            if glass is None or not self.plugin.is_our_glass(glass):
                return
            width = self.plugin.needed_width()
            if width > 0:
                param.setResult(Float(width))
        except Exception as exc:
            log(TAG + "tab width hook error: " + str(exc))

class EditorCanEditHook(PluginHook):

    def after_hooked_method(self, param):
        try:
            if self.plugin.is_editor_provider(param.thisObject):
                index = param.args[0] if param.args else 0
                param.setResult(
                    Boolean(not self.plugin.editor_entry_is_video(index))
                )
        except Exception as exc:
            log(TAG + "editor canEdit hook error: " + str(exc))

class EditorSendHook(PluginHook):

    def after_hooked_method(self, param):
        try:
            if self.plugin.is_editor_provider(param.thisObject):
                self.plugin.finish_editor()
        except Exception as exc:
            log(TAG + "editor send hook error: " + str(exc))

class EditorCaptionHook(PluginHook):

    def after_hooked_method(self, param):
        try:
            if self.plugin.is_editor_provider(param.thisObject):
                self.plugin.save_editor_caption(
                    param.args[0] if param.args else None
                )
        except Exception as exc:
            log(TAG + "editor caption hook error: " + str(exc))

class EditorCloseHook(PluginHook):

    def after_hooked_method(self, param):
        try:
            if self.plugin.is_editor_provider(param.thisObject):
                self.plugin._clear_editor()
        except Exception as exc:
            log(TAG + "editor close hook error: " + str(exc))

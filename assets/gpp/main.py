__id__ = "google_photo_picker"
__name__ = "Google Photo Picker"
__description__ = (
    "Добавляет пункт «Google Photo» в меню вложений "
    "Adds a Google Photo item to the attachment menu"
)
__author__ = "@varwqxddd"
__version__ = "4.6.1"
__icon__ = "pixelcamera/15"
__app_version__ = ">=12.10.6"
__min_version__ = "12.10.6"

from base_plugin import BasePlugin
from hook_utils import find_class
from android_utils import log, run_on_ui_thread
from android.os import Build
from common import *
from hooks import AdapterBindHook, AdapterRowsHook, AlertButtonHook, PickerResultHook, ProcessSelectedAttachHook, ScheduleVideoConvertHook, TabWidthHook, VideoAttributeHook, VideoEditedInfoNeedConvertHook
from settings import SettingsMixin
from media import MediaMixin
from picker import PickerMixin
from sending import SendingMixin
from editors import EditorsMixin


class GooglePhotoPickerPlugin(SettingsMixin, MediaMixin, PickerMixin, SendingMixin, EditorsMixin, BasePlugin):

    _hooks = None

    _rows_ok = False

    _rows_state = None

    def on_plugin_load(self):
        self._icon = None
        self._hooks = []
        self._gallery_animation = None
        self._rows_ok = False
        self._last_launch = 0.0
        self._rows_state = None
        self._system_picker = None
        self._max_items = None
        self._bypass_paths = set()
        self._video_meta = {}
        self._screen_activity = None
        self._screen_seq = 0
        self._label_glass = None
        self._label_dp = 0.0
        self._width_hook_ok = False
        self._editor_provider = None
        self._editor_entries = None
        self._editor_fragment = None
        self._editor_hooks = False
        self._editor_caption_text = ""
        self._ge_media = []
        self._ge_reset()

        self._check_bulletin()

        for install in (
            self._hook_attach_menu,
            self._hook_chat_activity,
            self._hook_send_messages_helper,
            self._hook_video_convert,
            self._hook_tab_width,
        ):
            self._try(install.__name__, install)

        self.log(
            TAG + "loaded, hooks: " + str(len(self._hooks))
            + ", max: " + str(self.max_items())
            + ", sdk=" + str(Build.VERSION.SDK_INT)
            + ", mode=" + PICKER_MODES[self.picker_mode()]
        )

    def _check_bulletin(self):
        try:
            from ui.bulletin import BulletinHelper

            self._bulletin_helper = BulletinHelper
        except Exception as exc:
            self._bulletin_helper = None
            log(TAG + "WARN: bulletin недоступен, сообщения только в лог: " + str(exc))

    def on_plugin_unload(self):

        self._hooks = []
        self._icon = None
        self._rows_state = None
        self._bypass_paths = set()
        self._video_meta = {}
        self._clear_editor()
        self._ge_reset()
        run_on_ui_thread(self._release_screen_on)

    def _hook_attach_menu(self):
        adapter = self._safe_find(
            "org.telegram.ui.Components.ChatAttachAlert$ButtonsAdapter"
        )
        if adapter is None:
            self.log(TAG + "ButtonsAdapter не найден: кнопка не добавлена")
            return

        if not self._install(
            adapter, "notifyDataSetChanged", AdapterRowsHook(self), priority=1000
        ):
            self.log(TAG + "notifyDataSetChanged не подключён: кнопка не добавлена")
            return

        self._install(adapter, "onBindViewHolder", AdapterBindHook(self))

        for class_name in (
            "org.telegram.ui.Components.ChatAttachAlert",
            "org.telegram.ui.ActionBar.BottomSheet",
        ):
            alert = self._safe_find(class_name)
            if alert is not None:
                self._install(alert, "dismissWithButtonClick", AlertButtonHook(self))

        self.log(TAG + "attach menu hooked, hooks: " + str(len(self._hooks)))

    def rows_base(self, adapter):
        key = self._key(adapter)
        if self._rows_state is None or self._rows_state[0] != key:
            self._rows_state = (key, {})
        return self._rows_state[1]

    def _hook_chat_activity(self):
        chat_activity = self._safe_find("org.telegram.ui.ChatActivity")
        if chat_activity is None:
            self.log(TAG + "ChatActivity не найден")
            return

        self._install(
            chat_activity, "processSelectedAttach", ProcessSelectedAttachHook(self)
        )

        self._install(chat_activity, "onActivityResultFragment", PickerResultHook(self))

    def _hook_send_messages_helper(self):
        helper = self._safe_find("org.telegram.messenger.SendMessagesHelper")
        if helper is None:
            self.log(TAG + "SendMessagesHelper не найден")
            return
        if self._install(helper, "fillVideoAttribute", VideoAttributeHook(self)):
            self.log(TAG + "SendMessagesHelper.fillVideoAttribute hooked")

    def _hook_video_convert(self):
        info_class = self._safe_find("org.telegram.messenger.VideoEditedInfo")
        if info_class is not None and self._install(
            info_class, "needConvert", VideoEditedInfoNeedConvertHook(self)
        ):
            self.log(TAG + "VideoEditedInfo.needConvert hooked")

        controller = self._safe_find("org.telegram.messenger.MediaController")
        if controller is not None and self._install(
            controller, "scheduleVideoConvert", ScheduleVideoConvertHook(self)
        ):
            self.log(TAG + "MediaController.scheduleVideoConvert hooked")

    def _hook_tab_width(self):
        glass = self._safe_find("org.telegram.ui.Components.glass.GlassTabView")
        if glass is None:
            self.log(TAG + "GlassTabView не найден")
            return
        self._width_hook_ok = self._install(
            glass, "measureAttachTabWidth", TabWidthHook(self)
        )
        if self._width_hook_ok:
            self.log(TAG + "GlassTabView.measureAttachTabWidth hooked")
        else:
            self.log(TAG + "WARN: ширина вкладки не расширится, длинная подпись обрежется")

    def _install(self, clazz, name, hook, priority=None):
        try:
            if priority is None:
                unhooks = self.hook_all_methods(clazz, name, hook)
            else:
                unhooks = self.hook_all_methods(clazz, name, hook, priority=priority)
        except TypeError as exc:
            if priority is None:
                log(TAG + "HOOK FAILED: " + name + ": " + str(exc))
                return False
            log(TAG + "hook_all_methods(" + name + ") без priority: " + str(exc))
            return self._install(clazz, name, hook)
        except Exception as exc:
            log(TAG + "HOOK FAILED: " + name + ": " + str(exc))
            return False
        if not unhooks:
            log(TAG + "HOOK EMPTY: " + name)
            return False
        if not isinstance(unhooks, (list, tuple)):
            unhooks = [unhooks]
        self._hooks.extend(unhooks)
        return True

    def _safe_find(self, class_name):
        try:
            return find_class(class_name)
        except Exception as exc:
            log(TAG + "find_class(" + class_name + ") failed: " + str(exc))
            return None

    @staticmethod
    def _try(what, func, *args):
        try:
            func(*args)
        except Exception as exc:
            log(TAG + what + " failed: " + str(exc))

from typing import Any, List
from android_utils import log
from java import jclass
from common import EDITOR_GOOGLE, EDITOR_GOOGLE_TELEGRAM, EDITOR_TELEGRAM, MODE_AUTO, PICKER_MODES, QUALITY_SIDES, SETTING_BUTTON_LABEL, SETTING_EDITOR_CHOICE, SETTING_EDIT_BEFORE_SEND, SETTING_GOOGLE_SEND_ON_EXIT, SETTING_GOOGLE_TELEGRAM_ON_EXIT, SETTING_PICKER_MODE, SETTING_QUALITY, SETTING_SEND_AS_FILE, STRINGS, TAG


class SettingsMixin:

    def create_settings(self) -> List[Any]:
        try:
            import importlib

            ui = importlib.import_module("ui.settings")
        except Exception as exc:
            log(TAG + "settings import failed: " + str(exc))
            return []

        items = []

        def add(what, name, **kwargs):
            factory = getattr(ui, name, None)
            if factory is None:
                log(TAG + "setting " + what + " skipped: no " + name)
                return False
            try:
                items.append(factory(**kwargs))
                return True
            except TypeError as exc:
                log(TAG + "setting " + what + " retry without extras: " + str(exc))
            except Exception as exc:
                log(TAG + "setting " + what + " skipped: " + str(exc))
                return False
            for extra in ("subtext", "icon"):
                kwargs.pop(extra, None)
            try:
                items.append(factory(**kwargs))
                return False
            except Exception as exc:
                log(TAG + "setting " + what + " skipped: " + str(exc))
                return False

        def add_note(text):
            for name in ("Divider", "Header", "Text"):
                factory = getattr(ui, name, None)
                if factory is None:
                    continue
                try:
                    items.append(factory(text=text))
                    return
                except Exception as exc:
                    log(TAG + "setting note via " + name + " failed: " + str(exc))

        def add_hint(what, name, **kwargs):
            if not add(what, name, **kwargs):
                add_note(kwargs.get("subtext") or "")

        def add_toggle(what, key, text, subtext, default=False):
            switch = getattr(ui, "Switch", None)
            if switch is not None:
                try:
                    items.append(switch(
                        key=key, text=text, default=default, subtext=subtext
                    ))
                    return
                except Exception as exc:
                    log(TAG + "setting " + what + " switch failed: " + str(exc))
            add(
                what, "Selector",
                key=key, text=text, default=0 if not default else 1,
                items=[self._s("toggle_off"), self._s("toggle_on")],
                subtext=subtext,
            )

        add("header", "Header", text=self._s("button_header"))
        add(
            "button label", "Input",
            key=SETTING_BUTTON_LABEL,
            text=self._s("button_label"),
            default="",
            subtext=self._s("button_label_hint"),
            icon="msg_text",
        )
        add("picker divider", "Divider", text=self._s("picker_header"))
        add(
            "picker mode", "Selector",
            key=SETTING_PICKER_MODE,
            text=self._s("picker_mode"),
            default=MODE_AUTO,
            items=[
                self._s("mode_auto"),
                self._s("mode_system"),
                self._s("mode_photos"),
                self._s("mode_aosp"),
            ],
            icon="msg_list",
        )
        add("quality divider", "Divider", text=self._s("quality_header"))
        add_hint(
            "quality", "Selector",
            key=SETTING_QUALITY,
            text=self._s("quality"),
            default=0,
            items=[
                self._s("quality_original"),
                self._s("quality_good"),
                self._s("quality_medium"),
                self._s("quality_low"),
            ],
            subtext=self._s("quality_hint"),
        )
        add("editor divider", "Divider", text=self._s("editor_header"))
        add_toggle(
            "editor", SETTING_EDIT_BEFORE_SEND,
            self._s("editor"),
            self._s("editor_hint"),
            default=True,
        )
        if self.edit_before_send():
            add_hint(
                "editor choice", "Selector",
                key=SETTING_EDITOR_CHOICE,
                text=self._s("editor_choice"),
                default=EDITOR_TELEGRAM,
                items=[
                    self._s("editor_telegram"),
                    self._s("editor_google"),
                    self._s("editor_google_telegram"),
                ],
                subtext=self._editor_hint(),
            )
            if self.editor_choice() == EDITOR_GOOGLE:
                add_toggle(
                    "google send on exit", SETTING_GOOGLE_SEND_ON_EXIT,
                    self._s("google_send_on_exit"),
                    self._s("google_send_on_exit_hint"),
                )
            if self.editor_choice() == EDITOR_GOOGLE_TELEGRAM:
                add_toggle(
                    "google telegram on exit", SETTING_GOOGLE_TELEGRAM_ON_EXIT,
                    self._s("google_telegram_on_exit"),
                    self._s("google_telegram_on_exit_hint"),
                    default=True,
                )
        add("send divider", "Divider", text=self._s("send_header"))
        add_toggle(
            "send as file", SETTING_SEND_AS_FILE,
            self._s("send_file"),
            self._s("send_file_hint"),
        )
        log(
            TAG + "settings built: " + str(len(items))
            + ", lang=" + self._lang()
        )
        return items

    def _editor_hint(self):
        choice = self.editor_choice()
        if choice == EDITOR_GOOGLE_TELEGRAM:
            return self._s("editor_google_telegram_hint")
        if choice == EDITOR_GOOGLE:
            return self._s("editor_google_hint")
        return self._s("editor_telegram_hint")

    def picker_mode(self):
        try:
            mode = int(self.get_setting(SETTING_PICKER_MODE, MODE_AUTO))
        except Exception as exc:
            log(TAG + "picker mode read failed: " + str(exc))
            return MODE_AUTO
        return mode if 0 <= mode < len(PICKER_MODES) else MODE_AUTO

    def quality_side(self):
        try:
            index = int(self.get_setting(SETTING_QUALITY, 0))
        except Exception as exc:
            log(TAG + "quality read failed: " + str(exc))
            index = 0
        if not 0 <= index < len(QUALITY_SIDES):
            index = 0
        return QUALITY_SIDES[index]

    def _lang(self):
        code = ""
        try:
            code = str(
                jclass(
                    "org.telegram.messenger.LocaleController"
                ).getLocaleStringIso639() or ""
            )
        except Exception as exc:
            log(TAG + "locale read failed: " + str(exc))
        if not code:
            try:
                code = str(jclass("java.util.Locale").getDefault().getLanguage())
            except Exception as exc:
                log(TAG + "system locale read failed: " + str(exc))
        return code or "en"

    def _s(self, key):
        pair = STRINGS.get(key)
        if pair is None:
            return key
        return pair[0] if self._lang() == "ru" else pair[1]

    def _flag(self, key, default=False):
        try:
            return bool(self.get_setting(key, default))
        except Exception as exc:
            log(TAG + key + " read failed: " + str(exc))
            return default

    def edit_before_send(self):
        return self._flag(SETTING_EDIT_BEFORE_SEND, True)

    def editor_choice(self):
        try:
            choice = int(self.get_setting(SETTING_EDITOR_CHOICE, EDITOR_TELEGRAM))
        except Exception as exc:
            log(TAG + "editor choice read failed: " + str(exc))
            return EDITOR_TELEGRAM
        return choice if 0 <= choice <= EDITOR_GOOGLE_TELEGRAM else EDITOR_TELEGRAM

    def google_send_on_exit(self):
        if not self.edit_before_send():
            return False
        if self.editor_choice() != EDITOR_GOOGLE:
            return False
        return self._flag(SETTING_GOOGLE_SEND_ON_EXIT)

    def google_telegram_on_exit(self):
        if not self.edit_before_send():
            return False
        if self.editor_choice() != EDITOR_GOOGLE_TELEGRAM:
            return False
        return self._flag(SETTING_GOOGLE_TELEGRAM_ON_EXIT, True)

    def _telegram_editing(self):
        return self.edit_before_send() and self.editor_choice() == EDITOR_TELEGRAM

    def _google_editing(self):
        return self.edit_before_send() and self.editor_choice() in (
            EDITOR_GOOGLE, EDITOR_GOOGLE_TELEGRAM,
        )

    def _telegram_after_google(self):
        return self.edit_before_send() and self.editor_choice() == (
            EDITOR_GOOGLE_TELEGRAM
        )

    def send_as_file(self):
        return self._flag(SETTING_SEND_AS_FILE)

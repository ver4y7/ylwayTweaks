def _close(stream):
    if stream is None:
        return
    try:
        stream.close()
    except Exception:
        pass

MY_INDEX = 1

MY_TAG = 1000

MY_REQUEST_CODE = 0x6F11

LAUNCH_DELAY_MS = 400

MAX_PICK_ITEMS = 100

SCREEN_ON_MAX_MS = 30 * 60 * 1000

TAG = "[GooglePhotoPicker] "

STRINGS = {
    "button_header": ("Кнопка", "Button"),
    "button_label": ("Название кнопки", "Button label"),
    "button_label_hint": (
        "Пусто: используется Google Photo", "Empty: Google Photo is used",
    ),
    "picker_header": ("Пикер", "Picker"),
    "picker_mode": ("Чем открывать выбор", "Which picker to open"),
    "quality_header": ("Качество", "Quality"),
    "quality": ("Качество", "Quality"),
    "quality_hint": (
        "Файлом всегда исходное качество", "As file: always original quality",
    ),
    "editor_header": ("Редактор", "Editor"),
    "editor": ("Редактор перед отправкой", "Editor before sending"),
    "editor_hint": (
        "Включено по умолчанию: фото открываются в редакторе по очереди",
        "On by default: photos open in the editor one by one",
    ),
    "editor_choice": ("Какой редактор", "Which editor"),
    "editor_telegram_hint": (
        "Основной вариант, работает на любых телефонах",
        "The main option, works on any phone",
    ),
    "editor_google_hint": (
        "Лучше работает на Google Pixel. Экспериментальный вариант: "
        "нельзя подписать фото, возможны проблемы при выборе нескольких "
        "фото сразу. Чтобы фото отправилось, измените его и нажмите "
        "«Сохранить»",
        "Works best on Google Pixel. Experimental: it cannot add a caption "
        "and may fail when several photos are selected at once. To send a "
        "photo, change it and press Save",
    ),
    "editor_google_telegram": (
        "Google Photo + Telegram (эксп.)",
        "Google Photo + Telegram (exp.)",
    ),
    "editor_google_telegram_hint": (
        "Сначала правки в Google Photo, потом редактор Telegram: "
        "там можно добавить текст под фото",
        "Edits in Google Photo first, then the Telegram editor where you "
        "can add a caption",
    ),
    "google_send_on_exit": (
        "Отправлять при выходе из редактора",
        "Send when leaving the editor",
    ),
    "google_send_on_exit_hint": (
        "Жест назад или выход из Google Photo отправляет фото без "
        "сохранения правок. Выключено: выход отменяет отправку",
        "Back gesture or leaving Google Photo sends the photo without "
        "saving edits. Off: leaving cancels sending",
    ),
    "google_telegram_on_exit": (
        "Открывать редактор Telegram при выходе",
        "Open the Telegram editor when leaving",
    ),
    "google_telegram_on_exit_hint": (
        "Если в Google Photo ничего не изменили и вышли, откроется редактор "
        "Telegram, чтобы добавить подпись. Выключено: выход отменяет отправку",
        "If nothing was changed in Google Photo and you leave, the Telegram "
        "editor opens so you can add a caption. Off: leaving cancels sending",
    ),
    "send_header": ("Отправка файлом", "Sending as file"),
    "send_file": ("Отправлять файлом без сжатия", "Send as file, no compression"),
    "send_file_hint": (
        "Фото и видео уходят документом в исходном качестве",
        "Photos and videos are sent as a document in original quality",
    ),
    "mode_auto": ("Авто", "Auto"),
    "mode_system": ("Системный (реком.)", "System (recommended)"),
    "mode_photos": ("Google Photo", "Google Photo"),
    "mode_aosp": ("AOSP", "AOSP"),
    "quality_original": ("Исходное", "Original"),
    "quality_good": ("Хорошее (1080p)", "Good (1080p)"),
    "quality_medium": ("Среднее (720p)", "Medium (720p)"),
    "quality_low": ("Низкое (480p)", "Low (480p)"),
    "toggle_off": ("Выкл", "Off"),
    "toggle_on": ("Вкл", "On"),
    "editor_telegram": (
        "Telegram (рекомендуется)", "Telegram (recommended)",
    ),
    "editor_google": (
        "Google Photo (эксп.)", "Google Photo (exp.)",
    ),
    "err_no_chat": (
        "Не удалось определить чат для отправки", "Could not find the chat",
    ),
    "err_send": ("Не удалось отправить медиа", "Could not send the media"),
    "err_picker": (
        "Не удалось открыть системный выбор фото и видео",
        "Could not open the system photo picker",
    ),
    "err_prepare": ("Не удалось подготовить файлов: ", "Could not prepare files: "),
    "err_editor": (
        "Редактор Google Photo недоступен",
        "The Google Photo editor is not available",
    ),
    "err_editor_photo": (
        "Не удалось подготовить фото для редактора",
        "Could not prepare the photo for the editor",
    ),
}

GOOGLE_NATIVE_PICKERS = (
    (
        "com.google.android.photopicker",
        "com.android.photopicker.MainActivity",
    ),
    (
        "com.google.android.providers.media.module",
        "com.android.providers.media.photopicker.PhotoPickerActivity",
    ),
)

GOOGLE_PHOTOS_PACKAGE = "com.google.android.apps.photos"

GOOGLE_PHOTOS_PICKER_CLASS = (
    "com.google.android.apps.photos.picker.external.ExternalPickerActivity"
)

CLOUD_MEDIA_PROVIDER_ACTION = "android.content.action.CLOUD_MEDIA_PROVIDER"

SETTING_PICKER_MODE = "picker_mode"

SETTING_BUTTON_LABEL = "button_label"

SETTING_QUALITY = "quality"

SETTING_EDIT_BEFORE_SEND = "edit_before_send"

SETTING_EDITOR_CHOICE = "editor_choice"

SETTING_GOOGLE_SEND_ON_EXIT = "google_send_on_exit"

SETTING_GOOGLE_TELEGRAM_ON_EXIT = "google_telegram_on_exit"

SETTING_SEND_AS_FILE = "send_as_file"

EDITOR_TELEGRAM, EDITOR_GOOGLE, EDITOR_GOOGLE_TELEGRAM = 0, 1, 2

GOOGLE_EDIT_REQUEST_CODE = 0x6F12

GOOGLE_EDIT_ACTIVITY = "com.google.android.apps.photos.editor.intents.EditActivity"

GOOGLE_EDIT_VIDEO_ACTIVITY = (
    "com.google.android.apps.photos.editor.intents.EditVideoActivity"
)

EDITOR_SIDE = 4096

PICKER_MODES = ("auto", "system", "photos", "aosp")

MODE_AUTO, MODE_SYSTEM, MODE_PHOTOS, MODE_AOSP = range(len(PICKER_MODES))

QUALITY_SIDES = (0, 1080, 720, 480)

AOSP_PICKER_PACKAGES = (
    "com.android.providers.media.module",
    "com.android.providers.media",
)

AOSP_PICKER_CLASS = "com.android.providers.media.photopicker.PhotoPickerActivity"

_INDEX_FIELD_SUFFIXES = ("Button", "Row")

ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
    'viewBox="0 0 24 24"><path fill="#FFFFFF" d="M2.5 11.3 2.56 10.64 2.74 9.84 3.02 9.11 3.44 8.41 3.9 7.85 4.39 7.42 4.93 7.05 5.57 6.74 6.27 6.52 6.96 6.41 7.93 6.39 8.69 6.47 9.43 6.67 10.17 7 10.74 7.38 11.3 7.86 11.31 3.1 11.34 2.89 11.41 2.74 11.5 2.64 11.74 2.53 12.01 2.5 13.03 2.52 13.67 2.61 14.4 2.82 14.95 3.06 15.59 3.46 16.07 3.85 16.58 4.42 16.99 5.03 17.31 5.73 17.51 6.41 17.61 7.17 17.61 8.04 17.51 8.8 17.3 9.5 16.99 10.17 16.65 10.7 16.14 11.31 20.8 11.33 21.15 11.38 21.36 11.5 21.47 11.73 21.5 12.08 21.48 12.94 21.35 13.76 21.15 14.47 20.85 15.11 20.49 15.69 20.21 16.03 19.86 16.38 19.52 16.66 18.93 17.03 18.29 17.31 17.64 17.5 16.84 17.6 16 17.6 15.21 17.5 14.6 17.33 13.89 17.02 13.3 16.66 12.7 16.16 12.68 20.95 12.65 21.12 12.51 21.35 12.23 21.48 11.11 21.48 10.32 21.36 9.56 21.15 8.92 20.85 8.39 20.52 7.92 20.14 7.41 19.57 7.02 18.99 6.69 18.26 6.5 17.6 6.4 16.85 6.4 15.93 6.5 15.17 6.69 14.52 6.99 13.85 7.42 13.21 7.88 12.69 3.19 12.67 2.82 12.62 2.61 12.5 2.53 12.3ZM3.95 11.32 11.3 11.3 11.28 11.07 11.17 10.57 10.92 9.91 10.56 9.3 10.04 8.72 9.53 8.33 9.01 8.06 8.36 7.85 7.69 7.76 6.96 7.83 6.21 8.06 5.59 8.39 5.04 8.82 4.57 9.38 4.25 9.95 4.04 10.52 3.91 11.24ZM7.84 17.09 8.02 17.68 8.34 18.32 8.76 18.88 9.33 19.39 9.92 19.73 10.56 19.97 10.98 20.06 11.3 20.09 11.32 12.72 11.23 12.69 10.64 12.81 9.83 13.11 9.17 13.53 8.67 14 8.32 14.46 8 15.1 7.83 15.67 7.75 16.32ZM12.68 11.28 12.7 11.31 12.81 11.31 13.5 11.16 14.23 10.85 14.71 10.55 15.23 10.08 15.64 9.55 15.84 9.18 15.99 8.83 16.16 8.24 16.23 7.57 16.14 6.86 15.92 6.19 15.6 5.6 15.22 5.11 14.7 4.66 14.08 4.29 13.68 4.12 13.21 3.99 12.82 3.92 12.7 3.92 12.68 3.95ZM12.86 13.5 13.01 13.9 13.21 14.3 13.59 14.88 13.98 15.28 14.49 15.67 15.01 15.94 15.61 16.14 16.23 16.23 16.88 16.19 17.59 16 18.22 15.71 18.8 15.29 19.3 14.76 19.66 14.21 19.94 13.52 20.09 12.79 20.09 12.72 20.06 12.69 12.73 12.68 12.69 12.73Z"/></svg>'
)

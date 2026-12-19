import time
from hook_utils import get_private_field, set_private_field
from android_utils import log, run_on_ui_thread
from client_utils import run_on_queue, get_last_fragment
from java import jarray, jclass
from java.lang import Integer, String
from android.content import ComponentName, Intent
from android.os import Build, Bundle
from common import AOSP_PICKER_CLASS, AOSP_PICKER_PACKAGES, CLOUD_MEDIA_PROVIDER_ACTION, GOOGLE_NATIVE_PICKERS, GOOGLE_PHOTOS_PACKAGE, GOOGLE_PHOTOS_PICKER_CLASS, ICON_SVG, LAUNCH_DELAY_MS, MAX_PICK_ITEMS, MODE_AOSP, MODE_AUTO, MODE_PHOTOS, MODE_SYSTEM, MY_REQUEST_CODE, MY_TAG, PICKER_MODES, SCREEN_ON_MAX_MS, SETTING_BUTTON_LABEL, TAG


class PickerMixin:

    _icon = None

    _gallery_animation = None

    _last_launch = 0.0

    _system_picker = None

    _max_items = None

    _label_glass = None

    _screen_activity = None

    _screen_seq = 0

    def style_button(self, button):
        self._try("currentId", set_private_field, button, "currentId", Integer(MY_TAG))

        glass = get_private_field(button, "glassTabView")
        if glass is None:
            log(TAG + "glassTabView not found")
            return
        if not self.is_our_glass(glass):
            self._try("self measure", glass.setAdditionalWidth, 0)
            animation = self.gallery_animation()
            if animation is not None:
                self._try("setTabAnimation", glass.setTabAnimation, animation)
            self._try("own icon", self._apply_own_icon, glass)
        self._try("label", self._apply_label, glass)

    def _apply_own_icon(self, glass):
        image_view = get_private_field(glass, "imageView")
        if image_view is None:
            log(TAG + "icon: imageView not found")
            return

        drawable = self.own_icon_drawable()
        if drawable is None:
            log(TAG + "icon: drawable not built")
            return

        try:
            image_view.clearAnimationDrawable()
        except Exception as exc:
            log(TAG + "icon: clearAnimationDrawable failed: " + str(exc))

        image_view.setImageDrawable(drawable)
        try:
            image_view.setVisibility(0)
        except Exception:
            pass

    def own_icon_drawable(self):
        if self._icon is not None:
            return self._icon
        bitmap = self._icon_bitmap()
        if bitmap is not None:
            try:
                resources = jclass(
                    "org.telegram.messenger.ApplicationLoader"
                ).applicationContext.getResources()
                self._icon = jclass("android.graphics.drawable.BitmapDrawable")(
                    resources, bitmap
                )
                return self._icon
            except Exception as exc:
                log(TAG + "icon: drawable build failed: " + str(exc))
        self._icon = self._builtin_icon()
        return self._icon

    @staticmethod
    def _icon_bitmap():
        try:
            dp = int(jclass("org.telegram.messenger.AndroidUtilities").dp(24))
        except Exception:
            dp = 24
        try:

            from elyx import assets

            bitmap = assets.icon.to_svg_bitmap(dp, dp, white=True)
            if bitmap is not None:
                return bitmap
            log(TAG + "icon: asset bitmap is empty")
        except Exception as exc:
            log(TAG + "icon: assets unavailable (" + str(exc) + ")")
        try:
            return jclass("org.telegram.messenger.SvgHelper").getBitmap(
                String(ICON_SVG), dp, dp, False
            )
        except Exception as exc:
            log(TAG + "icon: SvgHelper failed: " + str(exc))
            return None

    def _builtin_icon(self):
        try:
            context = jclass("org.telegram.messenger.ApplicationLoader").applicationContext
            resources = context.getResources()
            identifier = int(
                resources.getIdentifier(
                    "msg_gallery", "drawable", str(context.getPackageName())
                )
            )
            if identifier == 0:
                log(TAG + "icon: msg_gallery not found")
                return None
            return resources.getDrawable(identifier)
        except Exception as exc:
            log(TAG + "icon: builtin failed: " + str(exc))
            return None

    def clear_stale_tag(self, view):
        try:
            tag = view.getTag()
            if tag is None or int(tag) != MY_TAG:
                return
            view.setTag(None)
            self._label_glass = None
            self._label_dp = 0.0
        except Exception as exc:
            log(TAG + "clear stale tag failed: " + str(exc))

    def gallery_animation(self):
        if self._gallery_animation is not None:
            return self._gallery_animation
        try:
            enum_class = jclass(
                "org.telegram.ui.Components.glass.GlassTabView$TabAnimation"
            )
        except Exception as exc:
            log(TAG + "TabAnimation not found: " + str(exc))
            return None
        for name in ("GALLERY", "PHOTOS", "IMAGES"):
            try:
                constant = enum_class.getField(name).get(None)
            except Exception:
                continue
            self._gallery_animation = constant
            return constant
        log(TAG + "TabAnimation.GALLERY not found")
        return None

    LABEL_PAD_MAX_DP = 16

    LABEL_PAD_MIN_DP = 8

    LABEL_PAD_SPAN_DP = 16

    LABEL_PAD_FROM_DP = 36

    LABEL_HOOK_CAP_DP = 80.0

    LABEL_CHAR_DP = 6.5

    LABEL_DEFAULT = "Google Photo"

    def _apply_label(self, glass):
        view = self._label_view(glass)
        if view is None:
            log(TAG + "label: textView not found")
            return
        text = self.custom_label() or self.LABEL_DEFAULT
        width = self._label_width(view, text)
        glass.setText(text)
        self._label_glass = self._key(glass)
        self._label_dp = width
        if not self._width_hook_ok:
            extra = int(self._label_dp * self._dp(1.0) - self._dp(self.LABEL_HOOK_CAP_DP))
            if extra > 0:
                self._try("self measure", glass.setAdditionalWidth, extra)
        self._try("relayout", glass.requestLayout)
        log(TAG + "label " + text + ": " + str(int(width)) + " dp")

    def is_our_glass(self, glass):
        if self._label_glass is None:
            return False
        return self._key(glass) == self._label_glass

    def needed_width(self):
        return self._label_dp * self._dp(1.0)

    @staticmethod
    def _items(java_list):
        if java_list is None:
            return []
        try:
            return [java_list.get(i) for i in range(int(java_list.size()))]
        except Exception as exc:
            log(TAG + "list read failed: " + str(exc))
            return []

    @staticmethod
    def _key(obj):
        try:
            return int(jclass("java.lang.System").identityHashCode(obj))
        except Exception:
            return id(obj)

    def _label_width(self, view, text):
        text = str(text)
        try:
            px = float(view.getPaint().measureText(text))
        except Exception as exc:
            log(TAG + "text width failed: " + str(exc))
            px = 0.0
        width = px / self._dp(1.0)
        if width <= 0.0 and text:
            width = len(text) * self.LABEL_CHAR_DP
        span = (width - self.LABEL_PAD_FROM_DP) / self.LABEL_PAD_SPAN_DP
        ratio = min(max(span, 0.0), 1.0)
        pad = self.LABEL_PAD_MAX_DP + (self.LABEL_PAD_MIN_DP - self.LABEL_PAD_MAX_DP) * ratio
        return width + pad * 2

    @staticmethod
    def _label_view(glass):
        try:
            return get_private_field(glass, "textView")
        except Exception as exc:
            log(TAG + "label view failed: " + str(exc))
            return None

    def custom_label(self):
        try:
            return str(self.get_setting(SETTING_BUTTON_LABEL, "") or "").strip()
        except Exception as exc:
            log(TAG + "button label read failed: " + str(exc))
            return ""

    @staticmethod
    def _dp(value):
        try:
            return float(jclass("org.telegram.messenger.AndroidUtilities").dp(value))
        except Exception:
            return float(value)

    def on_menu_item_selected(self, alert=None, activity=None):
        now = time.monotonic()
        if now - self._last_launch < 0.2:
            return
        self._last_launch = now

        fragment = self._resolve_fragment(alert, activity)

        if alert is None and fragment is not None:
            alert = self._alert_of(fragment)
        if alert is not None:
            try:
                alert.dismiss()
            except Exception as exc:
                log(TAG + "alert dismiss failed: " + str(exc))

        if fragment is None:
            log(TAG + "chat fragment not found")
            self._bulletin(self._s("err_no_chat"))
            return

        self._hold_screen_on(self._activity_of(fragment))

        run_on_ui_thread(lambda: self.launch_picker(fragment), LAUNCH_DELAY_MS)

    def _alert_of(self, fragment):
        try:
            return get_private_field(fragment, "chatAttachAlert")
        except Exception as exc:
            log(TAG + "chatAttachAlert lookup failed: " + str(exc))
            return None

    def _resolve_fragment(self, alert, activity):
        if alert is not None:
            try:
                fragment = get_private_field(alert, "baseFragment")
            except Exception as exc:
                log(TAG + "baseFragment lookup failed: " + str(exc))
                fragment = None
            if fragment is not None:
                return fragment
        if activity is not None:
            return activity
        return self._fallback_fragment()

    def _fallback_fragment(self):
        for getter in (
            lambda: jclass("org.telegram.ui.LaunchActivity").getLastFragment(),
            get_last_fragment,
        ):
            try:
                fragment = getter()
            except Exception as exc:
                log(TAG + "last fragment lookup failed: " + str(exc))
                continue
            if fragment is not None:
                return fragment
        return None

    def launch_picker(self, fragment):
        if fragment is None:
            log(TAG + "launch_picker without fragment")
            self._bulletin(self._s("err_no_chat"))
            return

        targets = []
        try:
            activity = fragment.getParentActivity()
        except Exception as exc:
            log(TAG + "getParentActivity failed: " + str(exc))
            activity = None
        if activity is not None:
            targets.append(activity)
        targets.append(fragment)

        last_error = None
        variants = self.picker_intent_variants()
        for index, build in enumerate(variants):
            try:
                intent = build()
            except Exception as exc:
                last_error = exc
                continue
            if intent is None:

                continue
            for target in targets:
                try:
                    target.startActivityForResult(intent, MY_REQUEST_CODE)
                except Exception as exc:
                    last_error = exc
                    continue
                log(TAG + "picker launched, variant " + str(index))
                return

        log(TAG + "picker not launched: " + str(last_error))
        self._release_screen_on()
        self._bulletin(self._s("err_picker"))

    def picker_intent(self, component=None):
        if component is None and not self.system_picker_available():

            return None
        media_store = jclass("android.provider.MediaStore")
        intent = Intent(media_store.ACTION_PICK_IMAGES)
        limit = self.max_items()
        key = str(media_store.EXTRA_PICK_IMAGES_MAX)

        extras = Bundle()
        extras.putInt(key, limit)
        intent.putExtras(extras)
        log(TAG + "extra " + key + "=" + str(limit))

        if component is not None:

            intent.setComponent(ComponentName(component[0], component[1]))
            log(TAG + "explicit picker: " + component[0] + "/" + component[1])

        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        return intent

    def picker_intent_variants(self):
        mode = self.picker_mode()
        detected, native = self.detect_strategy() if mode == MODE_AUTO else (None, None)

        groups = {
            "photos": [self.photos_app_intent, self.photos_app_package_intent],
            "native": self.native_picker_variants(native),
            "aosp": self.aosp_picker_variants(),
            "system": [self.picker_intent] if self.system_picker_available() else [],
            "fallback": [self.fallback_intent],
        }

        if detected == "native":

            order = ("native", "photos", "system", "fallback")
        else:
            order = ("photos", "native", "system", "fallback")

        chosen = {
            MODE_SYSTEM: "system",
            MODE_PHOTOS: "photos",
            MODE_AOSP: "aosp",
        }.get(mode)
        if chosen is not None:
            order = (chosen,) + tuple(name for name in order if name != chosen)

        variants = []
        for name in order:
            variants.extend(groups[name])

        log(
            TAG + "mode=" + PICKER_MODES[mode]
            + (", strategy=" + detected if detected else "")
            + ", variants=" + str(len(variants))
        )
        return variants

    def native_picker_variants(self, native=None):

        variants = []
        if native is not None:
            variants.append(lambda c=native: self.picker_intent(c))
        variants.extend(
            lambda c=component: self.picker_intent(component)
            for component in GOOGLE_NATIVE_PICKERS
            if component != native
        )
        return variants

    def aosp_picker_variants(self):
        return [
            lambda p=name: self.picker_intent((p, AOSP_PICKER_CLASS))
            for name in AOSP_PICKER_PACKAGES
        ]

    def photos_app_intent(self):
        intent = self._pick_media_intent()
        intent.setComponent(
            ComponentName(GOOGLE_PHOTOS_PACKAGE, GOOGLE_PHOTOS_PICKER_CLASS)
        )
        return intent

    def photos_app_package_intent(self):
        intent = self._pick_media_intent()
        intent.setPackage(GOOGLE_PHOTOS_PACKAGE)
        return intent

    def fallback_intent(self):
        return self._pick_media_intent()

    @staticmethod
    def _pick_media_intent():
        intent = Intent(Intent.ACTION_GET_CONTENT)
        intent.setType("*/*")
        intent.putExtra(
            Intent.EXTRA_MIME_TYPES, jarray(String)(["image/*", "video/*"])
        )

        extras = Bundle()
        extras.putBoolean(str(Intent.EXTRA_ALLOW_MULTIPLE), True)
        intent.putExtras(extras)

        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        return intent

    def system_picker_available(self):
        if self._system_picker is not None:
            return self._system_picker
        self._system_picker = self._detect_system_picker()
        return self._system_picker

    @staticmethod
    def _detect_system_picker():
        try:
            sdk = int(Build.VERSION.SDK_INT)
        except Exception:
            return False
        if sdk >= 33:
            return True
        if sdk >= 30:
            try:
                extensions = jclass("android.os.ext.SdkExtensions")
                return int(extensions.getExtensionVersion(30)) >= 2
            except Exception:
                return False
        return False

    def detect_strategy(self):

        manager = self.package_manager()
        if manager is None:
            return ("system", None)

        cloud_ok = GOOGLE_PHOTOS_PACKAGE in self.cloud_provider_packages(manager)
        native = self.first_native_picker(manager)
        if native is not None and cloud_ok:
            return ("native", native)
        if self.package_installed(GOOGLE_PHOTOS_PACKAGE, manager):
            return ("photos_app", native)
        return ("system", native)

    @staticmethod
    def package_manager():
        try:
            return jclass(
                "org.telegram.messenger.ApplicationLoader"
            ).applicationContext.getPackageManager()
        except Exception as exc:
            log(TAG + "package manager unavailable: " + str(exc))
            return None

    @staticmethod
    def package_installed(package_name, manager=None):
        manager = manager or PickerMixin.package_manager()
        if manager is None:
            return False
        try:
            manager.getPackageInfo(package_name, 0)
            return True
        except Exception:
            return False

    def cloud_provider_packages(self, manager=None):
        manager = manager or self.package_manager()
        if manager is None:
            return []
        found = []
        try:
            resolved = manager.queryIntentContentProviders(
                Intent(CLOUD_MEDIA_PROVIDER_ACTION), 0
            )
            for index in range(int(resolved.size())):
                provider = resolved.get(index).providerInfo
                if provider is not None:
                    found.append(str(provider.packageName))
        except Exception as exc:
            log(TAG + "cloud provider query failed: " + str(exc))
        return found

    @staticmethod
    def first_native_picker(manager=None):
        manager = manager or PickerMixin.package_manager()
        if manager is None:
            return None
        for component in GOOGLE_NATIVE_PICKERS:
            try:
                manager.getActivityInfo(ComponentName(component[0], component[1]), 0)
                return component
            except Exception:
                continue
        return None

    def max_items(self):
        if self._max_items is not None:
            return self._max_items
        limit = MAX_PICK_ITEMS
        try:

            if int(Build.VERSION.SDK_INT) >= 33:
                system_limit = int(
                    jclass("android.provider.MediaStore").getPickImagesMaxLimit()
                )
                if 1 <= system_limit < limit:
                    limit = system_limit
        except Exception as exc:
            log(TAG + "getPickImagesMaxLimit failed: " + str(exc))
        self._max_items = limit
        return limit

    def on_picked(self, fragment, data):

        self._bypass_paths = set()
        self._video_meta = {}
        uris = self._clip_uris(data)
        if not uris:
            try:
                uri = data.getData()
            except Exception:
                uri = None
            if uri is not None:
                uris = [uri]
        if not uris:
            self._release_screen_on()
            return

        limit = self.max_items()
        if len(uris) > limit:
            uris = uris[:limit]

        log(TAG + "picked " + str(len(uris)) + " item(s)")

        self._hold_screen_on(self._activity_of(fragment))

        run_on_queue(lambda: self.prepare_media(fragment, uris))

    @staticmethod
    def _clip_uris(data):
        try:
            clip = data.getClipData()
            if clip is None:
                return []
            uris = []
            for index in range(int(clip.getItemCount())):
                item = clip.getItemAt(index)
                uri = item.getUri() if item is not None else None
                if uri is not None:
                    uris.append(uri)
            return uris
        except Exception:

            return []

    def _hold_screen_on(self, activity):
        if activity is None:
            return
        if self._screen_activity is not None and self._screen_activity is not activity:

            self._release_screen_on()
        self._screen_activity = activity
        self._keep_screen_flag(activity)
        self._screen_seq += 1
        run_on_ui_thread(
            lambda seq=self._screen_seq: self._release_screen_on(seq),
            SCREEN_ON_MAX_MS,
        )

    def _release_screen_on(self, seq=None):
        if seq is not None and seq != self._screen_seq:
            return
        activity, self._screen_activity = self._screen_activity, None
        if activity is None:
            return
        try:
            params = jclass("android.view.WindowManager$LayoutParams")
            activity.getWindow().clearFlags(int(params.FLAG_KEEP_SCREEN_ON))
        except Exception as exc:
            log(TAG + "screen flag release failed: " + str(exc))

    @staticmethod
    def _keep_screen_flag(activity):
        try:
            params = jclass("android.view.WindowManager$LayoutParams")
            activity.getWindow().addFlags(int(params.FLAG_KEEP_SCREEN_ON))
        except Exception as exc:
            log(TAG + "screen flag failed: " + str(exc))

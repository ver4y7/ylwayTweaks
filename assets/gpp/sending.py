from android_utils import log, run_on_ui_thread
from java import jclass
from java.lang import Boolean, Integer
from java.util import ArrayList
from common import TAG


class SendingMixin:

    def prepare_media(self, fragment, uris):
        as_file = self.send_as_file()
        if as_file and not self.edit_before_send():
            run_on_ui_thread(lambda: self._finish_files(fragment, uris))
            return
        side = 0 if (as_file or self._google_editing()) else self.quality_side()
        try:
            infos = self._build_infos(fragment, uris, side)
        except Exception as exc:
            log(TAG + "prepare failed: " + str(exc))
            infos = None
        run_on_ui_thread(lambda: self._finish_prepare(fragment, infos))

    def _finish_files(self, fragment, uris):
        try:
            if not self._send_as_files(fragment, uris):
                self._bulletin(self._s("err_send"), fragment)
        finally:
            self._release_screen_on()

    def _finish_prepare(self, fragment, infos):
        try:
            if infos is None or infos.isEmpty():
                self._bulletin(self._s("err_send"), fragment)
                return
            log(
                TAG + "prepare done, editing: on=" + str(self.edit_before_send())
                + " choice=" + str(self.editor_choice()) + " items=" + str(infos.size())
            )
            if self._google_editing() and self._start_google_edit(fragment, infos):
                return
            if self._telegram_editing() and self._open_editor(fragment, infos):
                return
            self.send_media(fragment, infos)
        finally:
            self._release_screen_on()

    def _build_infos(self, fragment, uris, side=0):
        sending_info_class = self._sending_media_info_class()
        if sending_info_class is None:
            return None

        resolver = self._resolver_of(fragment)
        infos = ArrayList()
        skipped = 0

        for uri in uris:
            try:
                mime = None
                if resolver is not None:
                    try:
                        mime = resolver.getType(uri)
                    except Exception:
                        mime = None

                info = sending_info_class()
                info.isVideo = False

                if self._is_video(uri, mime, resolver):
                    info.isVideo = True
                    path = self._video_path(
                        uri, mime, resolver, self._media_size(resolver, uri)
                    )
                    if path is None:

                        info.uri = uri
                    else:
                        info.path = path
                        info.uri = None
                        info.canDeleteAfter = path.startswith(self._cache_dir())
                        info.videoEditedInfo = self._create_video_edited_info(path, side)

                        info.thumbPath = self._make_thumbnail(path)
                else:
                    info.highQuality = True
                    animated = self._animated_image(uri, resolver, mime)
                    path = (
                        None if animated
                        else self._scaled_photo(uri, resolver, side)
                    )
                    if path is None and not animated and self._telegram_editing():
                        path = self._materialize(uri)
                    if path is None:
                        info.uri = uri
                    else:
                        info.path = path
                        info.uri = None
                        info.canDeleteAfter = path.startswith(self._cache_dir())
                infos.add(info)
            except Exception as exc:
                log(TAG + "prepare item failed: " + str(exc))
                skipped += 1

        if skipped:
            self._bulletin(
                self._s("err_prepare") + str(skipped), fragment
            )
        return infos

    @staticmethod
    def _activity_of(fragment):
        try:
            return fragment.getParentActivity()
        except Exception:
            return None

    @staticmethod
    def _sending_media_info_class():
        for name in (
            "org.telegram.messenger.SendMessagesHelper$SendingMediaInfo",
            "org.telegram.messenger.SendMessagesHelper.SendingMediaInfo",
        ):
            try:
                return jclass(name)
            except Exception:
                continue
        log(TAG + "SendingMediaInfo not found")
        return None

    @classmethod
    def _resolver_of(cls, fragment):
        activity = cls._activity_of(fragment)
        if activity is None:
            return None
        try:
            return activity.getContentResolver()
        except Exception:
            return None

    def _bulletin(self, message, fragment=None):
        def _show():
            helper = getattr(self, "_bulletin_helper", None)
            if helper is None:
                log(TAG + "bulletin skipped: " + message)
                return
            try:
                helper.show_info(message, fragment)
            except Exception as exc:
                log(TAG + "bulletin failed: " + str(exc))

        run_on_ui_thread(_show)

    def send_media(self, fragment, infos):
        if infos.isEmpty():
            return

        try:
            if fragment.getParentActivity() is None:
                log(TAG + "fragment detached, send skipped")
                self._bulletin(self._s("err_send"), fragment)
                return
        except Exception:
            pass

        try:
            fragment.didSelectSearchPhotos(infos, True, 0)
            log(TAG + "sent media via didSelectSearchPhotos")
            return
        except Exception as exc:
            log(TAG + "didSelectSearchPhotos failed: " + str(exc))

        if not self._call_did_select_photos(fragment, infos):
            self._bulletin(self._s("err_send"), fragment)

    def _send_as_files(self, fragment, uris):
        pending = ArrayList()
        for uri in uris:
            pending.add(uri)
        if pending.isEmpty():
            return False
        if self._call_private(
            fragment, "sendUrisAsDocuments", [pending, Boolean(True), Integer(0)]
        ):
            log(TAG + "sent " + str(pending.size()) + " file(s) without compression")
            return True
        log(TAG + "sendUrisAsDocuments unavailable")
        return False

    @staticmethod
    def _call_private(target, name, args):
        try:
            methods = target.getClass().getDeclaredMethods()
        except Exception as exc:
            log(TAG + name + " lookup failed: " + str(exc))
            return False
        for method in methods:
            try:
                if method.getName() != name:
                    continue
                if len(method.getParameterTypes()) != len(args):
                    continue
                method.setAccessible(True)
                method.invoke(target, *args)
                return True
            except Exception as exc:
                log(TAG + name + " invoke failed: " + str(exc))
        return False

    @staticmethod
    def _file_uris(paths):
        uris = []
        for path in paths:
            try:
                uris.append(
                    jclass("android.net.Uri").fromFile(jclass("java.io.File")(str(path)))
                )
            except Exception as exc:
                log(TAG + "file uri failed: " + str(exc))
        return uris

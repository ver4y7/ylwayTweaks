import time
from android_utils import log, run_on_ui_thread
from client_utils import run_on_queue
from java import jclass
from java.lang import Boolean, Integer, Long
from java.util import ArrayList
from android.app import Activity
from android.content import ComponentName, ContentValues, Intent
from android.provider import MediaStore
from common import EDITOR_SIDE, GOOGLE_EDIT_ACTIVITY, GOOGLE_EDIT_REQUEST_CODE, GOOGLE_EDIT_VIDEO_ACTIVITY, GOOGLE_PHOTOS_PACKAGE, TAG, _close
from hooks import EditorCanEditHook, EditorCaptionHook, EditorCloseHook, EditorSendHook


class EditorsMixin:

    _editor_provider = None

    _editor_entries = None

    _editor_fragment = None

    _editor_hooks = False

    _editor_caption_text = ""

    _ge_activity = None

    _ge_fragment = None

    _ge_infos = None

    _ge_photos = []

    _ge_index = 0

    _ge_edits = 0

    _ge_started = False

    _ge_media = None

    _ge_reason = None

    _ge_pending = None

    def _editable_photo(self, info, resolver):
        mime = ""
        try:
            if info.uri is not None and resolver is not None:
                mime = str(resolver.getType(info.uri) or "").lower()
        except Exception as exc:
            log(TAG + "editor mime failed: " + str(exc))
        if mime.startswith("image/"):
            if info.uri is not None and self._animated_image(
                info.uri, resolver, mime
            ):
                return False
            return True
        return True

    def _start_google_edit(self, fragment, infos):
        activity = None
        try:
            activity = fragment.getParentActivity()
        except Exception as exc:
            log(TAG + "google editor activity failed: " + str(exc))
        if activity is None:
            log(TAG + "google editor: no activity")
            return False
        resolver = self._resolver_of(fragment)
        photos = [
            info
            for info in self._items(infos)
            if self._editable_photo(info, resolver)
        ]
        if not photos:
            log(TAG + "google editor: nothing editable")
            return False
        if self._ge_fragment is not None:
            log(TAG + "google editor: previous session dropped")
            self._discard_edits()
            self._ge_reset()
        self._ge_activity = activity
        self._ge_fragment = fragment
        self._ge_infos = infos
        self._ge_photos = photos
        self._ge_index = 0
        self._ge_edits = 0
        self._ge_started = False
        self._ge_reason = None
        self._ge_launch()
        return True

    def _ge_launch(self):
        while self._ge_index < len(self._ge_photos):
            info = self._ge_photos[self._ge_index]
            self._ge_index += 1
            run_on_queue(lambda info=info: self._prepare_editor_source(info))
            return
        if not self._ge_started:
            self._google_edit_failed()
            return
        self._ge_finish()

    def _prepare_editor_source(self, info):
        source = None
        try:
            source = self._editor_source_uri(info)
        except Exception as exc:
            log(TAG + "editor source failed: " + str(exc))
        run_on_ui_thread(lambda: self._launch_with_source(info, source))

    def _launch_with_source(self, info, source):
        if source is None:
            log(TAG + "google editor skipped: no source uri")
            self._ge_reason = "photo"
            self._ge_launch()
            return
        video = bool(info.isVideo)
        log(
            TAG + "google editor intent: data=" + str(source)
            + " video=" + str(video)
        )
        intent = Intent("android.intent.action.EDIT")
        intent.setDataAndType(source, "video/*" if video else "image/jpeg")
        try:
            intent.setComponent(ComponentName(
                GOOGLE_PHOTOS_PACKAGE,
                GOOGLE_EDIT_VIDEO_ACTIVITY if video else GOOGLE_EDIT_ACTIVITY,
            ))
        except Exception as exc:
            log(TAG + "google editor component failed: " + str(exc))
            self._ge_reason = "launch"
            self._ge_launch()
            return
        try:
            intent.putExtra("output", source)
        except Exception as exc:
            log(TAG + "google editor output extra failed: " + str(exc))
            self._ge_reason = "launch"
            self._ge_launch()
            return
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
        self._ge_pending = (info, source)
        starter = self._ge_fragment if self._ge_fragment is not None else self._ge_activity
        try:
            starter.startActivityForResult(intent, GOOGLE_EDIT_REQUEST_CODE)
        except Exception as exc:
            log(
                TAG + "google editor launch failed: "
                + type(exc).__name__ + ": " + str(exc)
            )
            self._ge_pending = None
            self._ge_reason = "launch"
            self._ge_launch()
            return
        self._ge_started = True
        log(TAG + "google editor opened, item " + str(self._ge_index))

    def _google_edit_failed(self):
        fragment, infos = self._ge_fragment, self._ge_infos
        reason = self._ge_reason
        self._ge_reset()
        if fragment is None or infos is None:
            return
        log(TAG + "google editor not started: " + str(reason))
        self._bulletin(
            self._s("err_editor_photo" if reason == "photo" else "err_editor"),
            fragment,
        )
        self.send_media(fragment, infos)

    def on_google_edited(self, result_code, data=None):
        pending, self._ge_pending = self._ge_pending, None
        if pending is not None:
            info, source = pending
            if int(result_code) == int(Activity.RESULT_OK):
                target = source
                try:
                    if data is not None and data.getData() is not None:
                        target = data.getData()
                except Exception as exc:
                    log(TAG + "google editor result data failed: " + str(exc))
                run_on_queue(
                    lambda: self._apply_edit(info, source, target)
                )
                return
            if self.google_send_on_exit():
                log(TAG + "google editor left, sending as is")
                self._ge_finish()
                return
            if self.google_telegram_on_exit():
                log(TAG + "google editor left, opening telegram editor")
                self._ge_finish()
                return
            log(TAG + "google editor cancelled, nothing sent")
            self._discard_edits()
            self._ge_reset()
            return
        run_on_ui_thread(self._ge_launch)

    def _apply_edit(self, info, source, target):
        video = bool(info.isVideo)
        path = self._edited_copy(target, self._copy_extension(target, video))
        edited = None
        thumb = None
        if path and video:
            edited = self._create_video_edited_info(path, 0)
            thumb = self._make_thumbnail(path)
        run_on_ui_thread(
            lambda: self._finish_item(info, source, target, path, edited, thumb)
        )

    def _copy_extension(self, uri, video):
        if not video:
            return "jpg"
        try:
            resolver = jclass(
                "org.telegram.messenger.ApplicationLoader"
            ).applicationContext.getContentResolver()
            return self.extension_for(str(resolver.getType(uri) or ""))
        except Exception as exc:
            log(TAG + "google editor copy mime failed: " + str(exc))
            return "mp4"

    def _finish_item(self, info, source, target, path, edited, thumb):
        if path:
            info.path = path
            info.uri = None
            info.canDeleteAfter = True
            if edited is not None:
                info.videoEditedInfo = edited
            if thumb:
                info.thumbPath = thumb
            self._ge_edits += 1
            if str(target) != str(source):
                log(TAG + "google editor returned another uri: " + str(target))
        else:
            log(TAG + "google editor result unreadable")
        self._ge_launch()

    def _edited_copy(self, uri, extension="jpg"):
        try:
            path = jclass(
                "org.telegram.messenger.MediaController"
            ).copyFileToCache(uri, extension)
        except Exception as exc:
            log(TAG + "google editor copy failed: " + str(exc))
            return None
        if not path:
            log(TAG + "google editor copy: empty result")
            return None
        path = str(path)
        if not self._file_size(path):
            log(TAG + "google editor copy is empty: " + path)
            return None
        return path

    def _ensure_paths(self, infos):
        for info in self._items(infos):
            if info.path or info.uri is None:
                continue
            path = self._materialize(
                info.uri, "mp4" if bool(info.isVideo) else "jpg"
            )
            if not path:
                continue
            info.path = path
            info.uri = None
            info.canDeleteAfter = path.startswith(self._cache_dir())

    def _ge_finish(self):
        fragment, infos = self._ge_fragment, self._ge_infos
        edited = self._ge_edits
        telegram_next = self._telegram_after_google()
        self._ge_reset()
        if fragment is None or infos is None:
            return
        log(TAG + "google editor done, edited " + str(edited))
        if telegram_next:
            self._ensure_paths(infos)
            if self._open_editor(fragment, infos):
                return
            log(TAG + "telegram editor after google not opened")
        if self.send_as_file():
            paths = []
            for info in self._items(infos):
                uri = info.uri
                if uri is None:
                    path = str(info.path or "")
                else:
                    path = self._materialize(
                        uri, "mp4" if bool(info.isVideo) else "jpg"
                    )
                if not path:
                    paths = []
                    break
                paths.append(path)
            if paths and self._send_as_files(fragment, self._file_uris(paths)):
                return
        self.send_media(fragment, infos)

    def _ge_reset(self):
        for uri in self._ge_media or []:
            self._delete_media(uri)
        self._ge_media = []
        self._ge_activity = None
        self._ge_fragment = None
        self._ge_infos = None
        self._ge_photos = []
        self._ge_index = 0
        self._ge_started = False
        self._ge_edits = 0
        self._ge_reason = None
        self._ge_pending = None

    def _discard_edits(self):
        for info in self._ge_photos:
            if not info.canDeleteAfter:
                continue
            if info.uri is None and info.path:
                try:
                    jclass("java.io.File")(str(info.path)).delete()
                except Exception:
                    pass

    def _editor_source_uri(self, info):
        uri = None
        try:
            if info.uri is not None:
                uri = info.uri
            elif info.path:
                uri = jclass("android.net.Uri").fromFile(
                    jclass("java.io.File")(str(info.path))
                )
            if uri is None:
                log(TAG + "google editor source: no uri")
                return None
            if bool(info.isVideo):
                return self._media_store_raw_copy(uri, video=True)
            copied = self._media_store_raw_copy(uri)
            if copied is not None:
                return copied
            bitmap = self._editor_bitmap(uri)
            if bitmap is None:
                log(TAG + "google editor source: cannot decode")
                return None
            try:
                return self._media_store_copy(bitmap)
            finally:
                try:
                    bitmap.recycle()
                except Exception:
                    pass
        except Exception as exc:
            log(TAG + "editor source failed: " + str(exc))
            return None

    def _media_store_raw_copy(self, uri, video=False):
        resolver = jclass(
            "org.telegram.messenger.ApplicationLoader"
        ).applicationContext.getContentResolver()
        stream = None
        output = None
        target = None
        try:
            stream = resolver.openInputStream(uri)
            if stream is None:
                return None
            head = bytearray(3)
            if int(stream.read(head, 0, 3)) < 2:
                return None
            jpeg = ((int(head[0]) & 0xFF) == 0xFF
                    and (int(head[1]) & 0xFF) == 0xD8)
            if video and jpeg:
                return None
            if not video and not jpeg:
                return None
            values = ContentValues()
            if video:
                mime = "video/mp4"
                try:
                    mime = str(resolver.getType(uri) or mime).lower()
                except Exception as exc:
                    log(TAG + "google editor mime failed: " + str(exc))
                extension = self.extension_for(mime) or "mp4"
                values.put(
                    "_display_name",
                    self._cache_name("gpp_edit_", "." + extension),
                )
                values.put("mime_type", mime)
                values.put("relative_path", "Movies/")
                collection = MediaStore.Video.Media.EXTERNAL_CONTENT_URI
            else:
                values.put("_display_name", self._cache_name("gpp_edit_", ".jpg"))
                values.put("mime_type", "image/jpeg")
                values.put("relative_path", "Pictures/")
                collection = MediaStore.Images.Media.EXTERNAL_CONTENT_URI
            target = resolver.insert(collection, values)
            if target is None:
                log(TAG + "google editor raw copy: insert failed")
                return None
            self._ge_media.append(target)
            output = resolver.openOutputStream(target)
            if output is None:
                log(TAG + "google editor raw copy: no output stream")
                self._delete_media(target)
                return None
            output.write(bytes(head))
            buffer = bytearray(65536)
            while True:
                count = int(stream.read(buffer, 0, 65536))
                if count <= 0:
                    break
                output.write(bytes(buffer[:count]))
            log(TAG + "google editor source: raw copy " + str(target))
            return target
        except Exception as exc:
            log(TAG + "google editor raw copy failed: " + str(exc))
            if target is not None:
                self._delete_media(target)
            return None
        finally:
            _close(output)
            _close(stream)

    def _editor_bitmap(self, uri):
        resolver = jclass(
            "org.telegram.messenger.ApplicationLoader"
        ).applicationContext.getContentResolver()
        bitmap = self._decode_stream(uri, resolver, EDITOR_SIDE)
        if bitmap is None:
            return None
        rotated = self._orient_bitmap(bitmap, uri, resolver)
        if rotated is not bitmap:
            bitmap.recycle()
            bitmap = rotated
        return bitmap

    def _media_store_copy(self, bitmap):
        resolver = jclass(
            "org.telegram.messenger.ApplicationLoader"
        ).applicationContext.getContentResolver()
        values = ContentValues()
        values.put("_display_name", self._cache_name("gpp_edit_", ".jpg"))
        values.put("mime_type", "image/jpeg")
        uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
        if uri is None:
            log(TAG + "google editor source: media store insert failed")
            return None
        self._ge_media.append(uri)
        stream = None
        try:
            stream = resolver.openOutputStream(uri)
            if stream is None or not bitmap.compress(
                jclass("android.graphics.Bitmap$CompressFormat").JPEG, 95, stream
            ):
                log(TAG + "google editor source: jpeg write failed")
                self._delete_media(uri)
                return None
        finally:
            _close(stream)
        log(TAG + "google editor source: " + str(uri))
        return uri

    def _delete_media(self, uri):
        if uri is None:
            return
        if str(uri) not in [str(item) for item in (self._ge_media or [])]:
            log(TAG + "google editor cleanup skipped, not ours: " + str(uri))
            return
        try:
            jclass(
                "org.telegram.messenger.ApplicationLoader"
            ).applicationContext.getContentResolver().delete(uri, None, None)
        except Exception as exc:
            log(TAG + "google editor cleanup failed: " + str(exc))

    def _open_editor(self, fragment, infos):
        try:
            activity = fragment.getParentActivity()
            if activity is None:
                return False
            if not self._install_editor_hooks():
                return False
            entries = self._editor_entries_of(infos)
            if entries.isEmpty():
                return False
            if entries.size() != infos.size():
                log(
                    TAG + "editor skipped, items without path: "
                    + str(infos.size() - entries.size())
                )
                return False
            provider = jclass("org.telegram.ui.PhotoViewer$EmptyPhotoViewerProvider")()
            self._editor_entries = entries
            self._editor_fragment = fragment
            self._editor_provider = self._key(provider)
            viewer = jclass("org.telegram.ui.PhotoViewer").getInstance()
            viewer.setParentActivity(activity, None)
            if viewer.openPhotoForSelect(entries, 0, 0, False, provider, fragment):
                log(TAG + "editor opened, photos " + str(entries.size()))
                return True
            log(TAG + "editor not opened")
        except Exception as exc:
            log(TAG + "editor open failed: " + str(exc))
        self._clear_editor()
        return False

    def _install_editor_hooks(self):
        if self._editor_hooks:
            return True
        clazz = self._safe_find(
            "org.telegram.ui.PhotoViewer$EmptyPhotoViewerProvider"
        )
        if clazz is None:
            log(TAG + "editor provider not found")
            return False
        can_edit = self._install(clazz, "canEdit", EditorCanEditHook(self))
        send = self._install(clazz, "sendButtonPressed", EditorSendHook(self))
        self._install(clazz, "onApplyCaption", EditorCaptionHook(self))
        self._install(clazz, "onClose", EditorCloseHook(self))
        self._editor_hooks = bool(can_edit and send)
        return self._editor_hooks

    def is_editor_provider(self, provider):
        if provider is None or self._editor_provider is None:
            return False
        return self._key(provider) == self._editor_provider

    def editor_entry_is_video(self, index):
        entries = self._editor_entries
        if entries is None:
            return False
        try:
            position = int(index)
            if 0 <= position < entries.size():
                return bool(entries.get(position).isVideo)
        except Exception as exc:
            log(TAG + "editor entry lookup failed: " + str(exc))
        return False

    def _editor_entries_of(self, infos):
        entries = ArrayList()
        index = 0
        for info in self._items(infos):
            try:
                path = str(info.path or "")
                if not path:
                    continue
                index += 1
                orientation, invert = self._image_orientation(path)
                entry = jclass("org.telegram.messenger.MediaController$PhotoEntry")(
                    index, index, int(time.time() * 1000), path,
                    0, 0, bool(info.isVideo), orientation, invert, 0,
                )
                entries.add(entry)
            except Exception as exc:
                log(TAG + "editor entry failed: " + str(exc))
        return entries

    def save_editor_caption(self, text):
        self._editor_caption_text = "" if text is None else str(text)

    def _editor_caption(self):
        if self._editor_caption_text:
            return self._editor_caption_text
        try:
            text = jclass("org.telegram.ui.PhotoViewer").getInstance().captionForAllMedia
        except Exception as exc:
            log(TAG + "editor caption failed: " + str(exc))
            return ""
        if text is None:
            return ""
        return str(text)

    def finish_editor(self):
        fragment = self._editor_fragment
        entries = self._editor_entries
        caption = self._editor_caption()
        self._clear_editor()
        try:
            jclass("org.telegram.ui.PhotoViewer").getInstance().closePhoto(False, True)
        except Exception as exc:
            log(TAG + "editor close failed: " + str(exc))
        if fragment is None or entries is None:
            return
        has_video = any(
            bool(entry.isVideo) for entry in self._items(entries)
        )
        if self.send_as_file() and not has_video:
            paths = []
            for entry in self._items(entries):
                try:
                    path = str(entry.imagePath or entry.path or "")
                except Exception:
                    path = ""
                if path:
                    paths.append(path)
            if paths and self._send_as_files(fragment, self._file_uris(paths)):
                return
        infos = self._entries_to_infos(entries, caption)
        if infos.isEmpty():
            self._bulletin(self._s("err_send"), fragment)
            return
        self.send_media(fragment, infos)

    def _entries_to_infos(self, entries, caption=""):
        sending_info_class = self._sending_media_info_class()
        infos = ArrayList()
        if sending_info_class is None:
            return infos
        for entry in self._items(entries):
            try:
                path = str(entry.imagePath or entry.path or "")
                if not path:
                    continue
                info = sending_info_class()
                info.path = path
                if caption:
                    info.caption = caption
                info.isVideo = bool(entry.isVideo)
                if not info.isVideo:
                    info.highQuality = True
                if path.startswith(self._cache_dir()):
                    info.canDeleteAfter = True
                if info.isVideo:
                    edited = getattr(entry, "editedInfo", None)
                    if edited is not None:
                        info.videoEditedInfo = edited
                    else:
                        info.videoEditedInfo = self._create_video_edited_info(
                            path, self.quality_side()
                        )
                infos.add(info)
            except Exception as exc:
                log(TAG + "editor info failed: " + str(exc))
        return infos

    def _clear_editor(self):
        self._editor_provider = None
        self._editor_entries = None
        self._editor_fragment = None
        self._editor_caption_text = ""

    def _call_did_select_photos(self, fragment, infos):
        try:
            methods = fragment.getClass().getMethods()
        except Exception:
            return False
        for method in methods:
            try:
                if method.getName() != "didSelectPhotos":
                    continue
                count = len(method.getParameterTypes())
                if count == 3:
                    method.invoke(fragment, infos, Boolean(True), Integer(0))
                elif count == 5:
                    method.invoke(
                        fragment, infos, Boolean(True), Integer(0), Integer(0), Long(0)
                    )
                else:
                    continue
                log(TAG + "sent via didSelectPhotos/" + str(count))
                return True
            except Exception as exc:
                log(TAG + "didSelectPhotos invoke failed: " + str(exc))
        return False

import time
from android_utils import log
from java import jarray, jclass
from java.lang import String
from common import TAG, _close


class MediaMixin:

    _cache_seq = 0

    def _video_path(self, uri, mime, resolver=None, expected_size=None):

        path = self._local_video(resolver, uri, expected_size)
        if path is not None:
            return path

        extension = self.extension_for(mime)
        try:
            path = jclass("org.telegram.messenger.MediaController").copyFileToCache(
                uri, extension
            )
            if path is not None and jclass("java.io.File")(path).exists():
                return path
        except Exception as exc:
            log(TAG + "copyFileToCache failed: " + str(exc))

        return self._stream_to_cache(uri, resolver, extension)

    def _stream_to_cache(self, uri, resolver, extension):
        if resolver is None:
            return None
        try:
            stream = resolver.openInputStream(uri)
        except Exception as exc:
            log(TAG + "openInputStream failed: " + str(exc))
            return None
        if stream is None:
            return None

        try:
            cache_dir = jclass(
                "org.telegram.messenger.ApplicationLoader"
            ).applicationContext.getCacheDir()
            name = self._cache_name("gphoto_vid_", "." + extension)
            target = jclass("java.io.File")(cache_dir, name)
            copied = jclass("org.telegram.messenger.FileLoader").copyFile(
                stream, target
            )
            if copied and target.exists() and target.length() > 0:
                log(TAG + "streamed video to cache: " + str(target.getAbsolutePath()))
                return str(target.getAbsolutePath())
        except Exception as exc:
            log(TAG + "stream copy failed: " + str(exc))
        finally:
            try:
                stream.close()
            except Exception:
                pass
        return None

    VIDEO_EXTENSIONS = (
        ".mp4", ".mov", ".mkv", ".webm", ".3gp", ".avi", ".ts", ".m4v", ".hevc",
    )

    VIDEO_BOXES = (b"ftyp", b"moov", b"wide", b"mdat", b"free", b"skip")

    VIDEO_MAGIC = (b"\x1a\x45\xdf\xa3",)

    IMAGE_BRANDS = (
        b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif",
        b"avis",
    )

    def _is_video(self, uri, mime, resolver=None):
        if mime is not None and str(mime).lower().startswith("video"):
            return True
        if mime is not None and str(mime).lower().startswith("image"):
            return False
        if self._has_video_extension(str(uri) if uri is not None else ""):
            return True
        if resolver is None or uri is None:
            return False

        cursor = self._query(resolver, uri, ["_display_name", "title", "_data"])
        if cursor is not None:
            try:
                if cursor.moveToFirst():
                    for column in ("_display_name", "title", "_data"):
                        index = cursor.getColumnIndex(column)
                        if index < 0:
                            continue
                        if self._has_video_extension(str(cursor.getString(index) or "")):
                            return True
            except Exception:
                pass
            finally:
                cursor.close()

        return self._header_is_video(resolver, uri)

    def _has_video_extension(self, value):
        name = value.rsplit("/", 1)[-1].lower()
        return name.endswith(self.VIDEO_EXTENSIONS)

    def _animated_image(self, uri, resolver, mime):
        kind = str(mime or "").lower()
        if kind == "image/gif":
            return True
        if kind.startswith("image/") and kind != "image/webp":
            return False
        try:
            stream = resolver.openInputStream(uri)
        except Exception:
            return False
        if stream is None:
            return False
        try:
            header = bytearray(32)
            if stream.read(header, 0, 32) < 24:
                return False
            flags = header[20]
            return (
                bytes(header[0:4]) == b"RIFF"
                and bytes(header[8:12]) == b"WEBP"
                and bytes(header[12:16]) == b"VP8X"
                and (flags & 0x02) != 0
            )
        except Exception:
            return False
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def _header_is_video(self, resolver, uri):
        try:
            stream = resolver.openInputStream(uri)
        except Exception:
            return False
        if stream is None:
            return False
        try:
            header = bytearray(32)
            if stream.read(header, 0, 32) < 12:
                return False
            box = bytes(header[4:8])
            if box == b"ftyp":

                return bytes(header[8:12]) not in self.IMAGE_BRANDS
            if box in self.VIDEO_BOXES:
                return True
            if bytes(header[0:4]) in self.VIDEO_MAGIC:
                return True
            return bytes(header[0:4]) == b"RIFF" and bytes(header[8:12]) == b"AVI "
        except Exception:
            return False
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def _query(self, resolver, uri, columns):
        if resolver is None or uri is None:
            return None
        try:

            return resolver.query(uri, jarray(String)(columns), None, None, None)
        except Exception:
            return None

    def _cell(self, resolver, uri, column, as_number=False):
        cursor = self._query(resolver, uri, [column])
        if cursor is None:
            return None
        try:
            if not cursor.moveToFirst():
                return None
            index = cursor.getColumnIndex(column)
            if index < 0:
                return None
            value = cursor.getLong(index) if as_number else cursor.getString(index)
            if value is None:
                return None
            return int(value) if as_number else str(value)
        except Exception:
            return None
        finally:
            cursor.close()

    def _media_size(self, resolver, uri):
        return self._cell(resolver, uri, "_size", as_number=True)

    def _telegram_path(self, uri):
        try:
            value = jclass(
                "org.telegram.messenger.AndroidUtilities"
            ).getPath(uri)
            return str(value) if value else None
        except Exception:
            return None

    def _local_video(self, resolver, uri, expected_size=None):
        try:
            if not str(uri).startswith("content://media/external/"):
                return None
            media_id = str(uri.getLastPathSegment())
        except Exception:
            return None
        if not media_id.isdigit():
            return None

        for base in (
            "content://media/external/video/media/",
            "content://media/external/file/",
        ):
            try:
                query_uri = jclass("android.net.Uri").parse(base + media_id)
            except Exception:
                continue
            for path in (
                self._cell(resolver, query_uri, "_data"),
                self._telegram_path(query_uri),
            ):
                if not path:
                    continue
                path = str(path)

                if "/.transforms/" in path:
                    continue
                try:
                    file_obj = jclass("java.io.File")(path)
                    if not file_obj.exists() or file_obj.length() <= 0:
                        continue
                    if expected_size and file_obj.length() != expected_size:
                        continue
                    return path
                except Exception:
                    continue
        return None

    def _materialize(self, uri, extension="jpg"):
        for name, call in (
            (
                "getPath",
                lambda: jclass("org.telegram.messenger.AndroidUtilities").getPath(uri),
            ),
            (
                "copyFileToCache",
                lambda: jclass(
                    "org.telegram.messenger.MediaController"
                ).copyFileToCache(uri, extension),
            ),
        ):
            try:
                path = call()
            except Exception as exc:
                log(TAG + "editor " + name + " failed: " + str(exc))
                continue
            if path:
                return str(path)
        return None

    @staticmethod
    def _file_size(path):
        try:
            return int(jclass("java.io.File")(str(path)).length())
        except Exception:
            return 0

    @staticmethod
    def _image_orientation(path):
        try:
            pair = jclass(
                "org.telegram.messenger.AndroidUtilities"
            ).getImageOrientation(str(path))
            return int(pair.first), int(pair.second)
        except Exception as exc:
            log(TAG + "editor orientation failed: " + str(exc))
            return 0, 0

    def extension_for(self, mime):
        if mime:
            try:
                extension = jclass(
                    "android.webkit.MimeTypeMap"
                ).getSingleton().getExtensionFromMimeType(str(mime))
                if extension:
                    return str(extension)
            except Exception:
                pass
        return "mp4"

    def _read_video_meta(self, path):
        try:
            params = jclass("java.lang.reflect.Array").newInstance(
                jclass("java.lang.Integer").TYPE, 11
            )
        except Exception as exc:
            log(TAG + "params array failed: " + str(exc))
            return None

        try:
            jclass("org.telegram.ui.Components.AnimatedFileNative").getVideoInfo(
                str(path), params, 0
            )
            size = int(jclass("java.io.File")(str(path)).length())
            width = int(params[1])
            height = int(params[2])
            bitrate = int(params[3])
            duration = int(params[4])
            rotation = int(params[8])
        except Exception as exc:
            log(TAG + "video meta failed: " + str(exc))
            return None

        if width <= 0 or height <= 0 or duration <= 0 or size <= 0:
            log(TAG + "video meta invalid: " + str((width, height, duration, size)))
            return None

        if bitrate <= 0:

            bitrate = int(size * 8 / (duration / 1000.0))

        self._video_meta[str(path)] = (width, height, int(duration / 1000))
        return {
            "width": width,
            "height": height,
            "bitrate": bitrate,
            "duration": duration,
            "rotation": rotation,
            "size": size,
        }

    def _make_thumbnail(self, path):
        try:
            helper = jclass("org.telegram.messenger.SendMessagesHelper")
        except Exception as exc:
            log(TAG + "SendMessagesHelper not found: " + str(exc))
            return None

        bitmap = self._first_frame(helper, path)
        if bitmap is None:
            return None

        try:
            return self._save_bitmap(bitmap, "gpp_thumb_", 80)
        finally:
            try:
                bitmap.recycle()
            except Exception:
                pass

    def _first_frame(self, helper, path):
        try:
            bitmap = helper.createVideoThumbnailAtTime(str(path), 0, None, True)
        except Exception as exc:
            log(TAG + "thumbnail call failed: " + str(exc))
            return None
        if bitmap is None:
            log(TAG + "thumbnail empty for " + str(path))
        return bitmap

    @staticmethod
    def _cache_name(prefix, suffix):

        MediaMixin._cache_seq += 1
        return (
            prefix + str(int(time.time() * 1000)) + "_"
            + str(MediaMixin._cache_seq) + suffix
        )

    def _create_video_edited_info(self, path, side=0):
        meta = self._read_video_meta(path)
        if meta is None:
            return None

        width, height = self._fit_side(meta["width"], meta["height"], side)
        try:
            info = jclass("org.telegram.messenger.VideoEditedInfo")()
            info.originalPath = str(path)
            info.originalWidth = meta["width"]
            info.originalHeight = meta["height"]
            info.resultWidth = width
            info.resultHeight = height
            info.rotationValue = meta["rotation"]
            info.originalBitrate = info.bitrate = meta["bitrate"]
            info.originalDuration = info.estimatedDuration = meta["duration"]
            info.estimatedSize = meta["size"]
            info.startTime = -1
            info.endTime = -1
            info.avatarStartTime = -1
            info.roundVideo = False
            info.muted = False
        except Exception as exc:
            log(TAG + "VideoEditedInfo failed: " + str(exc))
            return None

        if side <= 0:
            self._register_bypass(path)
        log(
            TAG + "video " + str(meta["width"]) + "x" + str(meta["height"])
            + " bitrate=" + str(meta["bitrate"])
            + " dur=" + str(meta["duration"])
            + " size=" + str(meta["size"])
        )
        return info

    def _register_bypass(self, path):
        self._bypass_paths.add(str(path))

    @staticmethod
    def _fit_side(width, height, side):
        width = int(width)
        height = int(height)
        if side <= 0 or width <= 0 or height <= 0:
            return width, height
        longest = max(width, height)
        if longest <= side:
            return width, height
        scale = float(side) / float(longest)
        return (
            max(2, int(width * scale) // 2 * 2),
            max(2, int(height * scale) // 2 * 2),
        )

    def _scaled_photo(self, uri, resolver, side):
        if side <= 0 or resolver is None:
            return None
        bitmap = self._decode_stream(uri, resolver, side * 2)
        if bitmap is None:
            return None
        try:
            width = int(bitmap.getWidth())
            height = int(bitmap.getHeight())
            if max(width, height) <= side:
                return None
            rotated = self._orient_bitmap(bitmap, uri, resolver)
            if rotated is not bitmap:
                bitmap.recycle()
                bitmap = rotated
            new_width, new_height = self._fit_side(
                int(bitmap.getWidth()), int(bitmap.getHeight()), side
            )
            scaled = jclass("android.graphics.Bitmap").createScaledBitmap(
                bitmap, new_width, new_height, True
            )
            if scaled is None:
                return None
            try:
                return self._save_bitmap(scaled, "gpp_q_", 92)
            finally:
                try:
                    scaled.recycle()
                except Exception:
                    pass
        except Exception as exc:
            log(TAG + "photo scale failed: " + str(exc))
            return None
        finally:
            try:
                bitmap.recycle()
            except Exception:
                pass

    @staticmethod
    def _orient_bitmap(bitmap, uri, resolver):
        stream = None
        try:
            stream = resolver.openInputStream(uri)
            if stream is None:
                return bitmap
            pair = jclass(
                "org.telegram.messenger.AndroidUtilities"
            ).getImageOrientation(stream)
            angle = int(pair.first)
            invert = bool(pair.second)
        except Exception as exc:
            log(TAG + "photo orientation failed: " + str(exc))
            return bitmap
        finally:
            _close(stream)
        if not angle and not invert:
            return bitmap
        matrix = jclass("android.graphics.Matrix")()
        if invert:
            matrix.postScale(-1.0, 1.0)
        if angle:
            matrix.postRotate(float(angle))
        try:
            rotated = jclass("android.graphics.Bitmap").createBitmap(
                bitmap, 0, 0, int(bitmap.getWidth()), int(bitmap.getHeight()),
                matrix, True,
            )
        except Exception as exc:
            log(TAG + "photo rotate failed: " + str(exc))
            return bitmap
        return rotated if rotated is not None else bitmap

    def _decode_stream(self, uri, resolver, side):
        bounds = self._stream_bounds(uri, resolver)
        if bounds is None:
            return None
        width, height = bounds
        longest = max(width, height)
        sample = 1
        if side > 0:
            while longest / sample > side:
                sample *= 2
        options = jclass("android.graphics.BitmapFactory$Options")()
        options.inSampleSize = sample
        stream = None
        try:
            stream = resolver.openInputStream(uri)
            if stream is None:
                return None
            return jclass("android.graphics.BitmapFactory").decodeStream(
                stream, None, options
            )
        except Exception as exc:
            log(TAG + "photo decode failed: " + str(exc))
            return None
        finally:
            _close(stream)

    @staticmethod
    def _stream_bounds(uri, resolver):
        stream = None
        try:
            stream = resolver.openInputStream(uri)
            if stream is None:
                return None
            options = jclass("android.graphics.BitmapFactory$Options")()
            options.inJustDecodeBounds = True
            jclass("android.graphics.BitmapFactory").decodeStream(
                stream, None, options
            )
            width = int(options.outWidth)
            height = int(options.outHeight)
            if width <= 0 or height <= 0:
                return None
            return width, height
        except Exception as exc:
            log(TAG + "photo bounds failed: " + str(exc))
            return None
        finally:
            _close(stream)

    @staticmethod
    def _cache_dir():
        try:
            return str(
                jclass("org.telegram.messenger.ApplicationLoader")
                .applicationContext.getCacheDir().getAbsolutePath()
            ) + "/"
        except Exception:
            return "/data/user/0/"

    def _save_bitmap(self, bitmap, prefix, quality):
        stream = None
        try:
            cache_dir = jclass(
                "org.telegram.messenger.ApplicationLoader"
            ).applicationContext.getCacheDir()
            target = jclass("java.io.File")(
                cache_dir, self._cache_name(prefix, ".jpg")
            )
            stream = jclass("java.io.FileOutputStream")(target)
            if not bitmap.compress(
                jclass("android.graphics.Bitmap$CompressFormat").JPEG, quality, stream
            ):
                log(TAG + prefix + " compress failed")
                self._try("empty file cleanup", target.delete)
                return None
            path = str(target.getAbsolutePath())
            log(TAG + prefix + "ready: " + path)
            return path
        except Exception as exc:
            log(TAG + prefix + " save failed: " + str(exc))
            return None
        finally:
            _close(stream)

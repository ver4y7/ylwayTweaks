package com.ylway.tweaks;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.graphics.drawable.Icon;
import android.net.Uri;
import android.os.Build;
import android.os.StrictMode;
import android.util.Log;
import android.webkit.ValueCallback;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.lang.reflect.Method;

/**
 * Native Android helpers compiled into classes.dex:
 * - Bulletproof confirm & list dialogs (uses Telegram's themed AlertDialog.Builder when available)
 * - System file picker (ACTION_OPEN_DOCUMENT) with callback routing via LaunchActivity.onActivityResult hook
 * - Android share sheet (ACTION_SEND) via FileProvider (fallback safe copy to Downloads/external files)
 * - Home screen shortcut pinning (ShortcutManager)
 */
public final class YiwayNativeTweaks {
    private static final String TAG = "YiwayNativeTweaks";
    public static final int REQ_OPEN_FILE = 0x794C; // "yL"

    private static volatile ValueCallback<String> pendingFileCallback;
    private static volatile String pendingTargetPath;

    private YiwayNativeTweaks() {}

    public static void showConfirmDialog(
            Activity act,
            String title,
            String message,
            String positiveText,
            String negativeText,
            final boolean dangerPositive,
            final Runnable onConfirm
    ) {
        if (act == null) return;
        try {
            Class<?> tgBuilder = Class.forName("org.telegram.ui.ActionBar.AlertDialog$Builder");
            Object b = tgBuilder.getConstructor(Context.class).newInstance(act);
            tgBuilder.getMethod("setTitle", CharSequence.class).invoke(b, title);
            tgBuilder.getMethod("setMessage", CharSequence.class).invoke(b, message);
            Class<?> btnListenerCls = Class.forName("org.telegram.ui.ActionBar.AlertDialog$OnButtonClickListener");
            Object posListener = java.lang.reflect.Proxy.newProxyInstance(
                    btnListenerCls.getClassLoader(),
                    new Class<?>[]{btnListenerCls},
                    new java.lang.reflect.InvocationHandler() {
                        @Override
                        public Object invoke(Object proxy, Method method, Object[] args) {
                            if ("onClick".equals(method.getName()) && onConfirm != null) {
                                onConfirm.run();
                            }
                            return null;
                        }
                    }
            );
            tgBuilder.getMethod("setPositiveButton", CharSequence.class, btnListenerCls).invoke(b, positiveText, posListener);
            tgBuilder.getMethod("setNegativeButton", CharSequence.class, btnListenerCls).invoke(b, negativeText, null);
            Object dlg = tgBuilder.getMethod("show").invoke(b);
            if (dangerPositive && dlg != null) {
                try {
                    Method getBtn = dlg.getClass().getMethod("getButton", int.class);
                    Object posBtn = getBtn.invoke(dlg, -1);
                    if (posBtn instanceof android.widget.TextView) {
                        ((android.widget.TextView) posBtn).setTextColor(0xFFEF5350);
                    }
                } catch (Throwable ignored) {
                }
            }
            return;
        } catch (Throwable t) {
            Log.w(TAG, "TG AlertDialog fallback: " + t.getMessage());
        }
        try {
            AlertDialog.Builder b = new AlertDialog.Builder(act);
            b.setTitle(title);
            b.setMessage(message);
            b.setPositiveButton(positiveText, new DialogInterface.OnClickListener() {
                @Override
                public void onClick(DialogInterface dialog, int which) {
                    if (onConfirm != null) onConfirm.run();
                }
            });
            b.setNegativeButton(negativeText, null);
            b.show();
        } catch (Throwable t) {
            Log.e(TAG, "showConfirmDialog failed: " + t.getMessage());
        }
    }

    public static void showPickerDialog(
            Activity act,
            String title,
            String[] items,
            String cancelText,
            final ValueCallback<Integer> onPick
    ) {
        if (act == null || items == null) return;
        try {
            Class<?> tgBuilder = Class.forName("org.telegram.ui.ActionBar.AlertDialog$Builder");
            Object b = tgBuilder.getConstructor(Context.class).newInstance(act);
            tgBuilder.getMethod("setTitle", CharSequence.class).invoke(b, title);
            tgBuilder.getMethod("setItems", CharSequence[].class, DialogInterface.OnClickListener.class)
                    .invoke(b, items, new DialogInterface.OnClickListener() {
                        @Override
                        public void onClick(DialogInterface dialog, int which) {
                            if (onPick != null) onPick.onReceiveValue(which);
                        }
                    });
            Class<?> btnListenerCls = Class.forName("org.telegram.ui.ActionBar.AlertDialog$OnButtonClickListener");
            tgBuilder.getMethod("setNegativeButton", CharSequence.class, btnListenerCls).invoke(b, cancelText, null);
            tgBuilder.getMethod("show").invoke(b);
            return;
        } catch (Throwable t) {
            Log.w(TAG, "TG picker fallback: " + t.getMessage());
        }
        try {
            AlertDialog.Builder b = new AlertDialog.Builder(act);
            b.setTitle(title);
            b.setItems(items, new DialogInterface.OnClickListener() {
                @Override
                public void onClick(DialogInterface dialog, int which) {
                    if (onPick != null) onPick.onReceiveValue(which);
                }
            });
            b.setNegativeButton(cancelText, null);
            b.show();
        } catch (Throwable t) {
            Log.e(TAG, "showPickerDialog failed: " + t.getMessage());
        }
    }

    /**
     * Launches Android system file picker (SAF ACTION_OPEN_DOCUMENT).
     * Requires handleActivityResult(requestCode, resultCode, data, ctx) wired to LaunchActivity.onActivityResult.
     */
    public static boolean openSystemFilePicker(Activity act, String mimeType, String destCopyPath, ValueCallback<String> callback) {
        if (act == null) return false;
        pendingFileCallback = callback;
        pendingTargetPath = destCopyPath;
        try {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType((mimeType == null || mimeType.isEmpty()) ? "*/*" : mimeType);
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            act.startActivityForResult(intent, REQ_OPEN_FILE);
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "ACTION_OPEN_DOCUMENT failed, trying GET_CONTENT: " + t.getMessage());
            try {
                Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("*/*");
                act.startActivityForResult(Intent.createChooser(intent, "Select file"), REQ_OPEN_FILE);
                return true;
            } catch (Throwable t2) {
                pendingFileCallback = null;
                pendingTargetPath = null;
                Log.e(TAG, "openSystemFilePicker failed: " + t2.getMessage());
                return false;
            }
        }
    }

    public static boolean handleActivityResult(Context ctx, int requestCode, int resultCode, Intent data) {
        if (requestCode != REQ_OPEN_FILE) return false;
        ValueCallback<String> cb = pendingFileCallback;
        String destPath = pendingTargetPath;
        pendingFileCallback = null;
        pendingTargetPath = null;
        if (cb == null) return true;
        if (resultCode != Activity.RESULT_OK || data == null || data.getData() == null) {
            cb.onReceiveValue("");
            return true;
        }
        try {
            Uri uri = data.getData();
            InputStream in = ctx.getContentResolver().openInputStream(uri);
            if (in == null) {
                cb.onReceiveValue("");
                return true;
            }
            if (destPath == null || destPath.isEmpty()) {
                File tmp = new File(ctx.getCacheDir(), "ylway_picked_" + System.currentTimeMillis());
                destPath = tmp.getAbsolutePath();
            } else {
                File pf = new File(destPath).getParentFile();
                if (pf != null && !pf.exists()) pf.mkdirs();
            }
            FileOutputStream out = new FileOutputStream(destPath);
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
            in.close();
            out.close();
            cb.onReceiveValue(destPath);
        } catch (Throwable t) {
            Log.e(TAG, "handleActivityResult copy err: " + t.getMessage());
            cb.onReceiveValue("");
        }
        return true;
    }

    /**
     * Shares a local file via Android Share Sheet (FileProvider across cache/external dirs -> MediaStore.Downloads content:// URI -> fallback file://).
     */
    public static boolean shareFile(Activity act, String filePath, String mimeType, String chooserTitle) {
        if (act == null || filePath == null) return false;
        File src = new File(filePath);
        if (!src.isFile()) {
            Log.e(TAG, "shareFile: source missing: " + filePath);
            return false;
        }
        String safeMime = (mimeType == null || mimeType.isEmpty()) ? "*/*" : mimeType;
        try {
            Uri uri = null;
            // 1. Try FileProvider across all directories Telegram/exteraGram typically declares in file_paths.xml
            try {
                Class<?> fpCls = Class.forName("androidx.core.content.FileProvider");
                Method getUri = fpCls.getMethod("getUriForFile", Context.class, String.class, File.class);
                String authority = act.getPackageName() + ".provider";
                File[] candidates = new File[]{
                        act.getExternalCacheDir(),
                        act.getCacheDir(),
                        act.getExternalFilesDir(null),
                        act.getFilesDir(),
                };
                for (File dir : candidates) {
                    if (dir == null) continue;
                    try {
                        File dst = new File(dir, src.getName());
                        if (!dst.getAbsolutePath().equals(src.getAbsolutePath())) {
                            copyFile(src, dst);
                        }
                        Uri u = (Uri) getUri.invoke(null, act, authority, dst);
                        if (u != null) {
                            uri = u;
                            break;
                        }
                    } catch (Throwable inner) {
                        Log.w(TAG, "FileProvider miss for " + dir + ": " + inner.getMessage());
                    }
                }
            } catch (Throwable fpErr) {
                Log.w(TAG, "FileProvider unavailable: " + fpErr.getMessage());
            }
            // 2. Android 10-16 guaranteed content:// URI via MediaStore.Downloads!
            if (uri == null && Build.VERSION.SDK_INT >= 29) {
                try {
                    android.content.ContentValues cv = new android.content.ContentValues();
                    cv.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, src.getName());
                    cv.put(android.provider.MediaStore.MediaColumns.MIME_TYPE, safeMime);
                    cv.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOWNLOADS + "/ylwayTweaks");
                    Uri col = android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI;
                    Uri inserted = act.getContentResolver().insert(col, cv);
                    if (inserted != null) {
                        java.io.OutputStream out = act.getContentResolver().openOutputStream(inserted);
                        if (out != null) {
                            FileInputStream in = new FileInputStream(src);
                            byte[] buf = new byte[8192];
                            int n;
                            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                            in.close();
                            out.close();
                            uri = inserted;
                        }
                    }
                } catch (Throwable msErr) {
                    Log.w(TAG, "MediaStore share fallback err: " + msErr.getMessage());
                }
            }
            // 3. Last-resort file:// URI
            if (uri == null) {
                File ext = act.getExternalFilesDir(null);
                File shareCopy = ext != null ? new File(ext, src.getName()) : src;
                if (!shareCopy.getAbsolutePath().equals(src.getAbsolutePath())) {
                    copyFile(src, shareCopy);
                }
                StrictMode.VmPolicy.Builder vmb = new StrictMode.VmPolicy.Builder();
                StrictMode.setVmPolicy(vmb.build());
                uri = Uri.fromFile(shareCopy);
            }
            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType(safeMime);
            send.putExtra(Intent.EXTRA_STREAM, uri);
            send.setClipData(ClipData.newRawUri(src.getName(), uri));
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            Intent chooser = Intent.createChooser(send, (chooserTitle == null || chooserTitle.isEmpty()) ? src.getName() : chooserTitle);
            chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            act.startActivity(chooser);
            Log.i(TAG, "shareFile opened chooser uri=" + uri);
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "shareFile failed: " + t.getMessage());
            return false;
        }
    }

    private static void copyFile(File src, File dst) throws Exception {
        FileInputStream in = new FileInputStream(src);
        FileOutputStream out = new FileOutputStream(dst);
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
        }
        in.close();
        out.close();
    }

    public static String readFileUtf8(String path) {
        try {
            File f = new File(path);
            if (!f.isFile()) return "";
            FileInputStream in = new FileInputStream(f);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
            in.close();
            return out.toString("UTF-8");
        } catch (Throwable ignored) {
            return "";
        }
    }

    /**
     * Native home screen shortcut pinning (Android 8-16).
     */
    public static boolean pinPluginShortcut(Context ctx, String pluginId, String label) {
        if (ctx == null || pluginId == null || pluginId.isEmpty()) return false;
        if (Build.VERSION.SDK_INT < 26) return false;
        try {
            ShortcutManager sm = (ShortcutManager) ctx.getSystemService(Context.SHORTCUT_SERVICE);
            if (sm == null || !sm.isRequestPinShortcutSupported()) {
                return false;
            }
            Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse("tg://exteragram/plugins?id=" + pluginId));
            intent.setPackage(ctx.getPackageName());
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            int iconRes = ctx.getApplicationInfo().icon;
            Icon icon = Icon.createWithResource(ctx, iconRes);
            String shortLbl = (label != null && !label.isEmpty()) ? label : pluginId;
            if (shortLbl.length() > 24) shortLbl = shortLbl.substring(0, 24);
            ShortcutInfo info = new ShortcutInfo.Builder(ctx, "ylway_sc_" + pluginId)
                    .setShortLabel(shortLbl)
                    .setLongLabel(label != null && !label.isEmpty() ? label : pluginId)
                    .setIcon(icon)
                    .setIntent(intent)
                    .build();
            return sm.requestPinShortcut(info, null);
        } catch (Throwable t) {
            Log.e(TAG, "pinPluginShortcut err: " + t.getMessage());
            return false;
        }
    }
}

package com.ylway.tweaks;

import android.content.Context;
import android.content.Intent;
import android.content.res.Resources;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;
import android.util.Log;

import dalvik.system.DexClassLoader;
import dalvik.system.InMemoryDexClassLoader;

import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Shared native helper for ylwayTweaks:
 * - Cached reflection for AndroidUtilities.dp & Theme colors
 * - In-memory / read-only lazy sub-DEX loader (Android 8-16 compliant)
 * - Doze / battery optimization inspection & settings launcher
 */
public final class YiwayDexBridge {
    private static final String TAG = "YiwayDexBridge";

    private static volatile boolean densityInit = false;
    private static volatile float cachedDensity = 0f;

    private static volatile boolean themeInit = false;
    private static Class<?> themeCls;
    private static Method mThemeGetColor;
    private static Method mThemeIsDark;
    private static final ConcurrentHashMap<String, Integer> THEME_KEY_CACHE = new ConcurrentHashMap<>();

    private YiwayDexBridge() {}

    public static float density() {
        if (densityInit && cachedDensity > 0f) {
            return cachedDensity;
        }
        try {
            Class<?> au = Class.forName("org.telegram.messenger.AndroidUtilities");
            Field f = au.getField("density");
            float d = f.getFloat(null);
            if (d > 0f) {
                cachedDensity = d;
                densityInit = true;
                return d;
            }
        } catch (Throwable ignored) {
        }
        try {
            return Resources.getSystem().getDisplayMetrics().density;
        } catch (Throwable ignored) {
            return 2.75f;
        }
    }

    public static int dp(float value) {
        if (value == 0f) return 0;
        return (int) Math.ceil(density() * value);
    }

    public static float dpf(float value) {
        return density() * value;
    }

    private static void ensureTheme() {
        if (themeInit) return;
        synchronized (YiwayDexBridge.class) {
            if (themeInit) return;
            try {
                themeCls = Class.forName("org.telegram.ui.ActionBar.Theme");
                mThemeGetColor = themeCls.getMethod("getColor", int.class);
                mThemeIsDark = themeCls.getMethod("isCurrentThemeDark");
            } catch (Throwable t) {
                Log.w(TAG, "Theme reflection init warning: " + t.getMessage());
            }
            themeInit = true;
        }
    }

    public static boolean isDarkTheme() {
        ensureTheme();
        try {
            if (mThemeIsDark != null) {
                return Boolean.TRUE.equals(mThemeIsDark.invoke(null));
            }
        } catch (Throwable ignored) {
        }
        return true;
    }

    public static int getThemeKey(String keyName, int fallbackKey) {
        if (keyName == null || keyName.isEmpty()) return fallbackKey;
        Integer cached = THEME_KEY_CACHE.get(keyName);
        if (cached != null) return cached;
        ensureTheme();
        if (themeCls == null) return fallbackKey;
        try {
            Field f = themeCls.getField(keyName);
            int val = f.getInt(null);
            THEME_KEY_CACHE.put(keyName, val);
            return val;
        } catch (Throwable ignored) {
            THEME_KEY_CACHE.put(keyName, fallbackKey);
            return fallbackKey;
        }
    }

    public static int resolveThemeColor(String keyName, int fallbackArgb) {
        ensureTheme();
        if (mThemeGetColor == null) return fallbackArgb;
        try {
            int key = getThemeKey(keyName, Integer.MIN_VALUE);
            if (key == Integer.MIN_VALUE) return fallbackArgb;
            Object res = mThemeGetColor.invoke(null, key);
            if (res instanceof Integer) {
                return (Integer) res;
            }
        } catch (Throwable ignored) {
        }
        return fallbackArgb;
    }

    public static ClassLoader loadSubDex(Context ctx, byte[] dexBytes, String cacheName, ClassLoader parent) {
        if (dexBytes == null || dexBytes.length < 112) {
            return null;
        }
        ClassLoader baseParent = parent != null ? parent : (ctx != null ? ctx.getClassLoader() : YiwayDexBridge.class.getClassLoader());
        if (Build.VERSION.SDK_INT >= 26) {
            try {
                ByteBuffer buf = ByteBuffer.wrap(dexBytes);
                return new InMemoryDexClassLoader(buf, baseParent);
            } catch (Throwable t) {
                Log.w(TAG, "InMemoryDexClassLoader fallback for " + cacheName + ": " + t.getMessage());
            }
        }
        if (ctx == null) return null;
        try {
            File dir = new File(ctx.getFilesDir(), "yiway_dex");
            if (!dir.exists() && !dir.mkdirs()) {
                return null;
            }
            String safeName = (cacheName == null || cacheName.isEmpty()) ? "sub.dex" : cacheName;
            File outFile = new File(dir, safeName);
            if (outFile.exists()) {
                outFile.setWritable(true, true);
                outFile.delete();
            }
            try (FileOutputStream fos = new FileOutputStream(outFile)) {
                fos.write(dexBytes);
                fos.flush();
            }
            // Android 14+ requires DCL files to be strictly read-only
            outFile.setWritable(false, false);
            outFile.setReadOnly();
            File optDir = ctx.getDir("yiway_dex_opt", Context.MODE_PRIVATE);
            return new DexClassLoader(outFile.getAbsolutePath(), optDir.getAbsolutePath(), null, baseParent);
        } catch (Throwable t) {
            Log.e(TAG, "loadSubDex error (" + cacheName + "): " + t.getMessage());
            return null;
        }
    }

    public static boolean isIgnoringBatteryOptimizations(Context ctx) {
        if (ctx == null || Build.VERSION.SDK_INT < 23) return true;
        try {
            PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
            return pm != null && pm.isIgnoringBatteryOptimizations(ctx.getPackageName());
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static boolean openBatteryOptimizationSettings(Context ctx) {
        if (ctx == null) return false;
        try {
            Intent intent = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(intent);
            return true;
        } catch (Throwable ignored) {
        }
        try {
            Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
            intent.setData(Uri.parse("package:" + ctx.getPackageName()));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(intent);
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "openBatteryOptimizationSettings failed: " + t.getMessage());
            return false;
        }
    }

    public static boolean openAppInfoSettings(Context ctx) {
        if (ctx == null) return false;
        try {
            Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
            intent.setData(Uri.parse("package:" + ctx.getPackageName()));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(intent);
            return true;
        } catch (Throwable ignored) {
            return false;
        }
    }

    /**
     * Pure-Java messagesDeleted notification avoiding Chaquopy Long/Integer varargs boxing crashes.
     */
    public static void postMessagesDeleted(int account, int[] msgIds, long channelId) {
        try {
            Class<?> ncCls = Class.forName("org.telegram.messenger.NotificationCenter");
            Method getNc = ncCls.getDeclaredMethod("getInstance", int.class);
            Object nc = getNc.invoke(null, Integer.valueOf(account));
            if (nc == null) return;
            int id = ncCls.getField("messagesDeleted").getInt(null);
            Method post = ncCls.getMethod("postNotificationName", int.class, Object[].class);
            java.util.ArrayList<Integer> list = new java.util.ArrayList<>(msgIds != null ? msgIds.length : 0);
            if (msgIds != null) {
                for (int mid : msgIds) {
                    list.add(Integer.valueOf(mid));
                }
            }
            post.invoke(nc, id, new Object[]{list, Long.valueOf(channelId), Boolean.FALSE});
        } catch (Throwable t) {
            Log.w(TAG, "postMessagesDeleted warning: " + t.getMessage());
        }
    }

    /**
     * Pure-Java updateInterfaces notification avoiding Chaquopy Long/Integer varargs boxing crashes.
     */
    public static void postUpdateInterfaces(int account, int mask) {
        try {
            Class<?> ncCls = Class.forName("org.telegram.messenger.NotificationCenter");
            Method getNc = ncCls.getDeclaredMethod("getInstance", int.class);
            Object nc = getNc.invoke(null, Integer.valueOf(account));
            if (nc == null) return;
            int id = ncCls.getField("updateInterfaces").getInt(null);
            Method post = ncCls.getMethod("postNotificationName", int.class, Object[].class);
            post.invoke(nc, id, new Object[]{Integer.valueOf(mask)});
        } catch (Throwable t) {
            Log.w(TAG, "postUpdateInterfaces warning: " + t.getMessage());
        }
    }

    /**
     * Pure-Java badge refresh avoiding Chaquopy varargs Long/Integer boxing bugs.
     */
    public static void notifyBadgesChanged() {
        try {
            Class<?> ucCls = Class.forName("org.telegram.messenger.UserConfig");
            Class<?> ncCls = Class.forName("org.telegram.messenger.NotificationCenter");
            Class<?> mcCls = Class.forName("org.telegram.messenger.MessagesController");
            Method getUc = ucCls.getDeclaredMethod("getInstance", int.class);
            Method isAct = ucCls.getDeclaredMethod("isClientActivated");
            Method getNc = ncCls.getDeclaredMethod("getInstance", int.class);
            int updateInterfacesId = ncCls.getField("updateInterfaces").getInt(null);
            int dialogsReloadId = 0;
            try {
                dialogsReloadId = ncCls.getField("dialogsNeedReload").getInt(null);
            } catch (Throwable ignored) {
            }
            int mask = 0x7FFFFFFF; // Full mask: updates chats, forwards, message headers & profiles!
            Method post = ncCls.getMethod("postNotificationName", int.class, Object[].class);
            int maxAcc = 16;
            try {
                maxAcc = ucCls.getDeclaredField("MAX_ACCOUNT_COUNT").getInt(null);
            } catch (Throwable ignored) {
            }
            for (int i = 0; i < maxAcc; i++) {
                try {
                    Object uc = getUc.invoke(null, i);
                    if (uc != null && Boolean.TRUE.equals(isAct.invoke(uc))) {
                        Object nc = getNc.invoke(null, i);
                        if (nc != null) {
                            post.invoke(nc, updateInterfacesId, new Object[]{Integer.valueOf(mask)});
                            if (dialogsReloadId != 0) {
                                post.invoke(nc, dialogsReloadId, new Object[0]);
                            }
                        }
                    }
                } catch (Throwable ignored) {
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "notifyBadgesChanged warning: " + t.getMessage());
        }
    }

    /**
     * Pure-Java BadgeInfo factory avoiding Chaquopy Long/Integer boxing mismatch
     * when calling Kotlin data class constructors via reflection.
     */
    public static Object createBadgeInfo(
            Object dtoCtorObj,
            Object biCtorObj,
            long docId,
            String text,
            Object status,
            boolean canChange,
            int number,
            boolean hasNumber
    ) {
        try {
            java.lang.reflect.Constructor<?> dtoCtor = (java.lang.reflect.Constructor<?>) dtoCtorObj;
            java.lang.reflect.Constructor<?> biCtor = (java.lang.reflect.Constructor<?>) biCtorObj;
            Object dto = dtoCtor.newInstance(Long.valueOf(docId), text);
            Integer num = hasNumber ? Integer.valueOf(number) : null;
            return biCtor.newInstance(dto, status, Boolean.valueOf(canChange), num);
        } catch (Throwable t) {
            Log.w(TAG, "createBadgeInfo failed: " + t.getMessage());
            return null;
        }
    }

    /**
     * Loads a sub-DEX file (e.g. from a downloaded tweak package) safely on Android 8-16.
     */
    public static ClassLoader loadDexFromPath(Context ctx, String absPath) {
        if (ctx == null || absPath == null || absPath.isEmpty()) return null;
        try {
            File src = new File(absPath);
            if (!src.isFile()) return null;
            ClassLoader parent = ctx.getClassLoader();
            if (Build.VERSION.SDK_INT >= 26) {
                try {
                    java.io.FileInputStream fis = new java.io.FileInputStream(src);
                    byte[] data = new byte[(int) src.length()];
                    int off = 0;
                    while (off < data.length) {
                        int n = fis.read(data, off, data.length - off);
                        if (n <= 0) break;
                        off += n;
                    }
                    fis.close();
                    return new InMemoryDexClassLoader(ByteBuffer.wrap(data), parent);
                } catch (Throwable ignored) {
                }
            }
            File roDir = new File(ctx.getFilesDir(), "ylway_ro_dex");
            if (!roDir.exists()) roDir.mkdirs();
            File dst = new File(roDir, src.getName());
            if (dst.exists()) {
                dst.setWritable(true, true);
                dst.delete();
            }
            java.io.FileInputStream in = new java.io.FileInputStream(src);
            FileOutputStream out = new FileOutputStream(dst);
            byte[] buf = new byte[8192];
            int r;
            while ((r = in.read(buf)) > 0) {
                out.write(buf, 0, r);
            }
            in.close();
            out.close();
            dst.setWritable(false, false);
            dst.setReadOnly();
            String opt = ctx.getDir("ylway_dex_opt", 0).getAbsolutePath();
            return new DexClassLoader(dst.getAbsolutePath(), opt, null, parent);
        } catch (Throwable t) {
            Log.w(TAG, "loadDexFromPath failed: " + t.getMessage());
            return null;
        }
    }
}

package com.ylway.tweaks;

import android.util.Log;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * High-speed native DKTA v2 controller for ylwayTweaks.
 * Cached reflection keeps overhead near zero across exteraGram updates.
 */
public final class YiwayDownloadController {
    private static final String TAG = "YiwayDownloadCtrl";

    public static volatile boolean keepDownloadsEnabled = true;
    public static volatile boolean keepPriorityEnabled = true;
    public static volatile boolean ignorePreviews = true;
    public static volatile boolean respectUserCancel = true;
    public static volatile long minFileSizeBytes = 1024L * 1024L;
    public static volatile boolean forceCancellingAll = false;

    private static final int FILE_TYPE_PHOTO = 0x01000000;

    private static final ThreadLocal<ArrayDeque<Boolean>> USER_CANCEL_STACK =
            new ThreadLocal<ArrayDeque<Boolean>>() {
                @Override
                protected ArrayDeque<Boolean> initialValue() {
                    return new ArrayDeque<>();
                }
            };

    private static volatile boolean opFieldsInit = false;
    private static Field fParentObject;
    private static Field fTotalBytesCount;
    private static Field fCurrentType;
    private static Field fIsPreloadVideo;
    private static Field fIsStory;
    private static Field fExt;
    private static Method mIsPreloadVideo;
    private static Method mCancelNoArgs;
    private static Method mCancelBool;

    private static volatile Class<?> cachedParentClass;
    private static volatile Field cachedLoadingCancelledField;
    private static volatile Runnable onChangeListener;

    public static void setOnChangeListener(Runnable listener) {
        onChangeListener = listener;
    }

    private static void notifyChanged() {
        Runnable r = onChangeListener;
        if (r != null) {
            try {
                r.run();
            } catch (Throwable ignored) {
            }
        }
    }

    private static final String[] OP_MAP_NAMES = {
            "loadOperationPaths", "loadOperationPathsUI", "audioLoadOperationQueue",
            "imageLoadOperationQueue", "photoLoadOperationQueue", "fileLoadOperationQueue",
            "documentLoadOperationQueue", "loadOperationQueue"
    };

    private YiwayDownloadController() {}

    public static void configure(
            boolean keepDownloads,
            boolean keepPriority,
            boolean ignorePrev,
            boolean respectManualCancel,
            long minBytes
    ) {
        keepDownloadsEnabled = keepDownloads;
        keepPriorityEnabled = keepPriority;
        ignorePreviews = ignorePrev;
        respectUserCancel = respectManualCancel;
        minFileSizeBytes = Math.max(0L, minBytes);
    }

    public static void onCancelLoadFileEnter() {
        ArrayDeque<Boolean> q = USER_CANCEL_STACK.get();
        if (q != null) q.push(Boolean.TRUE);
    }

    public static void onCancelLoadFileExit() {
        ArrayDeque<Boolean> q = USER_CANCEL_STACK.get();
        if (q != null && !q.isEmpty()) q.pop();
    }

    private static boolean isInsideUserCancelCall() {
        ArrayDeque<Boolean> q = USER_CANCEL_STACK.get();
        return q != null && !q.isEmpty();
    }

    private static void ensureOpReflection(Object op) {
        if (opFieldsInit || op == null) return;
        synchronized (YiwayDownloadController.class) {
            if (opFieldsInit) return;
            Class<?> cls = op.getClass();
            fParentObject = findField(cls, "parentObject");
            fTotalBytesCount = findField(cls, "totalBytesCount");
            fCurrentType = findField(cls, "currentType");
            fIsPreloadVideo = findField(cls, "isPreloadVideoOperation");
            fIsStory = findField(cls, "isStory");
            fExt = findField(cls, "ext");
            mIsPreloadVideo = findMethod(cls, "isPreloadVideoOperation");
            mCancelNoArgs = findMethod(cls, "cancel");
            mCancelBool = findMethod(cls, "cancel", boolean.class);
            opFieldsInit = true;
        }
    }

    private static Field findField(Class<?> cls, String name) {
        Class<?> cur = cls;
        while (cur != null && cur != Object.class) {
            try {
                Field f = cur.getDeclaredField(name);
                f.setAccessible(true);
                return f;
            } catch (NoSuchFieldException ignored) {
                cur = cur.getSuperclass();
            }
        }
        return null;
    }

    private static Method findMethod(Class<?> cls, String name, Class<?>... params) {
        Class<?> cur = cls;
        while (cur != null && cur != Object.class) {
            try {
                Method m = cur.getDeclaredMethod(name, params);
                m.setAccessible(true);
                return m;
            } catch (NoSuchMethodException ignored) {
                cur = cur.getSuperclass();
            }
        }
        return null;
    }

    private static boolean isParentCancelled(Object parent) {
        if (parent == null) return false;
        Class<?> cls = parent.getClass();
        Field f = (cls == cachedParentClass) ? cachedLoadingCancelledField : null;
        if (cls != cachedParentClass) {
            f = findField(cls, "loadingCancelled");
            cachedParentClass = cls;
            cachedLoadingCancelledField = f;
        }
        if (f == null) return false;
        try {
            return f.getBoolean(parent);
        } catch (Throwable ignored) {
            return false;
        }
    }

    public static boolean shouldBlockPriorityChange(Object[] args) {
        if (forceCancellingAll || !keepDownloadsEnabled || !keepPriorityEnabled) return false;
        if (args == null || args.length == 0) return false;
        Object p0 = args[0];
        if (p0 instanceof Integer && ((Integer) p0) == 0) {
            return true;
        }
        return false;
    }

    public static boolean shouldBlockCancel(Object op) {
        if (forceCancellingAll || !keepDownloadsEnabled || op == null) return false;
        ensureOpReflection(op);

        if (respectUserCancel && isInsideUserCancelCall()) {
            return false;
        }

        try {
            Object parent = fParentObject != null ? fParentObject.get(op) : null;
            if (respectUserCancel && isParentCancelled(parent)) {
                return false;
            }

            if (ignorePreviews) {
                if (fCurrentType != null) {
                    int type = fCurrentType.getInt(op);
                    if (type == FILE_TYPE_PHOTO) return false;
                }
                if (fIsPreloadVideo != null && fIsPreloadVideo.getBoolean(op)) return false;
                if (mIsPreloadVideo != null && Boolean.TRUE.equals(mIsPreloadVideo.invoke(op))) return false;
                if (fIsStory != null && fIsStory.getBoolean(op)) return false;
                if (fExt != null) {
                    Object extObj = fExt.get(op);
                    if (extObj != null) {
                        String ext = extObj.toString().toLowerCase();
                        if (ext.contains("webp") || ext.contains("tgs") || ext.contains("thumb") || ext.endsWith(".jpg")) {
                            return false;
                        }
                    }
                }
            }

            if (minFileSizeBytes > 0L && fTotalBytesCount != null) {
                long total = fTotalBytesCount.getLong(op);
                if (total > 0L && total < minFileSizeBytes) {
                    return false;
                }
            }
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    private static List<Object> collectActiveOperations() {
        List<Object> ops = new ArrayList<>();
        Set<Object> seen = Collections.newSetFromMap(new IdentityHashMap<>());
        try {
            Class<?> ucCls = Class.forName("org.telegram.messenger.UserConfig");
            Class<?> flCls = Class.forName("org.telegram.messenger.FileLoader");
            Method getUc = ucCls.getDeclaredMethod("getInstance", int.class);
            Method isAct = ucCls.getDeclaredMethod("isClientActivated");
            Method getFl = flCls.getDeclaredMethod("getInstance", int.class);

            int maxAcc = 4;
            try {
                Field fMax = ucCls.getDeclaredField("MAX_ACCOUNT_COUNT");
                fMax.setAccessible(true);
                maxAcc = fMax.getInt(null);
            } catch (Throwable ignored) {
            }

            for (int acc = 0; acc < maxAcc; acc++) {
                try {
                    Object uc = getUc.invoke(null, acc);
                    if (uc == null || !Boolean.TRUE.equals(isAct.invoke(uc))) continue;
                    Object fl = getFl.invoke(null, acc);
                    if (fl == null) continue;
                    for (String name : OP_MAP_NAMES) {
                        Field f = findField(flCls, name);
                        if (f == null) continue;
                        Object container = f.get(fl);
                        if (container instanceof Map) {
                            for (Object v : ((Map<?, ?>) container).values()) {
                                if (v != null && seen.add(v)) ops.add(v);
                            }
                        } else if (container instanceof Collection) {
                            for (Object v : (Collection<?>) container) {
                                if (v != null && seen.add(v)) ops.add(v);
                            }
                        }
                    }
                } catch (Throwable ignored) {
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "collectActiveOperations warning: " + t.getMessage());
        }
        return ops;
    }

    public static int getActiveDownloadCount() {
        int count = 0;
        for (Object op : collectActiveOperations()) {
            ensureOpReflection(op);
            try {
                if (fCurrentType != null && fCurrentType.getInt(op) == FILE_TYPE_PHOTO) continue;
                if (fIsPreloadVideo != null && fIsPreloadVideo.getBoolean(op)) continue;
                count++;
            } catch (Throwable ignored) {
            }
        }
        return count;
    }

    public static int forceCancelAllDownloads() {
        forceCancellingAll = true;
        int cancelled = 0;
        try {
            List<Object> ops = collectActiveOperations();
            for (Object op : ops) {
                ensureOpReflection(op);
                try {
                    if (mCancelBool != null) {
                        mCancelBool.invoke(op, true);
                        cancelled++;
                    } else if (mCancelNoArgs != null) {
                        mCancelNoArgs.invoke(op);
                        cancelled++;
                    }
                } catch (Throwable ignored) {
                }
            }
        } finally {
            forceCancellingAll = false;
            notifyChanged();
        }
        return cancelled;
    }
}

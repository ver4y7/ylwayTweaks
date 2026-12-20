package com.ylway.tweaks;

import android.app.ActivityManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Log;
import android.widget.Toast;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.Locale;

/**
 * Fixed Android 8-16 background keep-alive engine for ylwayTweaks
 * (unifies Async + Foreground Service with zero duplicate notifications).
 *
 * Key fixes vs Async v2.0:
 * 1. Removed aggressive System.gc() during background trim (was hurting ART heap & causing stalls).
 * 2. Gentle ImageLoader cache trim only when system reports lowMemory OR RSS threshold is high.
 * 3. Configurable keepAliveScreenOff (old code skipped blocking setAppPaused when screen turned off!).
 * 4. Optional short-lived WakeLock pulse (max 4s) only during network reconnect/keep-alive ticks.
 * 5. Handles Android 15/16 DATA_SYNC FGS timeout gracefully by re-arming on resume/network event.
 * 6. Built-in Doze whitelist status check & quick settings launcher.
 */
public final class YiwayServiceManager {
    private static final String TAG = "YiwayServiceMgr";

    public static final int MODE_PING = 0;
    public static final int MODE_HOOK = 1;
    public static final int MODE_SERVICE = 2;
    public static final int MODE_HYBRID = 3;

    public static final String CHANNEL_ID = "ylway_bg_engine_v2";
    private static final String OLD_CHANNEL_ID = "yiway_bg_engine_v1";
    public static final int NOTIFICATION_ID = 7799;

    public static volatile boolean useRussian = false;

    public static final String ACTION_NOTIF_DISMISSED = "com.ylway.tweaks.ACTION_NOTIF_DISMISSED";
    public static final String ACTION_STOP_DOWNLOADS = "com.ylway.tweaks.ACTION_STOP_DOWNLOADS";

    public static volatile boolean asyncEnabled = true;
    public static volatile boolean fserviceEnabled = true;
    public static volatile int currentMode = MODE_HYBRID;
    public static volatile boolean blockAppPaused = true;
    public static volatile boolean keepAliveScreenOff = true;
    public static volatile boolean trackUptime = true;
    public static volatile boolean liveNotificationStats = true;
    public static volatile boolean showStopButtonInNotif = true;
    public static volatile boolean networkWatchdogEnabled = true;
    public static volatile boolean wakePulseEnabled = true;
    public static volatile long pingIntervalMs = 120_000L;
    public static volatile boolean trimMemoryOnBg = true;
    public static volatile long trimMemoryDelayMs = 60_000L;
    public static volatile int trimRssThresholdMb = 900;

    private static volatile Context appContext;
    private static volatile Service activeService;
    private static volatile boolean engineRunning = false;
    private static volatile boolean intentionalStop = false;
    private static volatile long uptimeStartMs = 0L;
    private static volatile long lastTrimTimeMs = 0L;
    private static volatile long lastPingTimeMs = 0L;
    private static volatile int timeoutCount = 0;
    private static volatile int unexpectedKills = 0;
    private static volatile String lastNotifText = "";

    private static HandlerThread bgThread;
    private static Handler bgHandler;
    private static final Handler mainHandler = new Handler(Looper.getMainLooper());
    private static BroadcastReceiver notifReceiver;
    private static ConnectivityManager.NetworkCallback networkCallback;

    private static final Runnable pingRunnable = new Runnable() {
        @Override
        public void run() {
            if (!engineRunning || !asyncEnabled) return;
            if (currentMode == MODE_PING || currentMode == MODE_HYBRID) {
                pokeConnectionsWithWakePulse();
            }
            if (liveNotificationStats && isForegroundMode()) {
                refreshNotification(false);
            }
            scheduleNextTick();
        }
    };

    public static void setRussian(boolean ru) {
        useRussian = ru;
        if (engineRunning && isForegroundMode()) {
            refreshNotification(true);
        }
    }

    private static final Runnable memoryTrimRunnable = new Runnable() {
        @Override
        public void run() {
            if (!asyncEnabled || !trimMemoryOnBg) return;
            performGentleMemoryTrim();
        }
    };

    private YiwayServiceManager() {}

    public static synchronized void init(Context ctx) {
        if (ctx != null) {
            appContext = ctx.getApplicationContext();
        }
        if (bgThread == null || !bgThread.isAlive()) {
            bgThread = new HandlerThread("YiwayBgEngine");
            bgThread.start();
            bgHandler = new Handler(bgThread.getLooper());
        }
        registerInternalReceiver();
        YiwayDownloadController.setOnChangeListener(new Runnable() {
            @Override
            public void run() {
                if (engineRunning && isForegroundMode() && liveNotificationStats) {
                    refreshNotification(true);
                }
            }
        });
    }

    public static void configure(
            boolean isAsyncOn,
            boolean isFserviceOn,
            int mode,
            boolean noPause,
            boolean screenOffKeep,
            boolean uptime,
            boolean liveStats,
            boolean stopAction,
            boolean netWatchdog,
            boolean wakePulse,
            long pingSec,
            boolean trimMem,
            long trimDelaySec,
            int rssThresholdMb
    ) {
        asyncEnabled = isAsyncOn;
        fserviceEnabled = isFserviceOn;
        currentMode = mode;
        blockAppPaused = isAsyncOn && (noPause || mode == MODE_HOOK || mode == MODE_HYBRID);
        keepAliveScreenOff = screenOffKeep;
        trackUptime = uptime;
        liveNotificationStats = liveStats;
        showStopButtonInNotif = stopAction;
        networkWatchdogEnabled = netWatchdog;
        wakePulseEnabled = wakePulse;
        pingIntervalMs = Math.max(30_000L, pingSec * 1000L);
        trimMemoryOnBg = trimMem;
        trimMemoryDelayMs = Math.max(15_000L, trimDelaySec * 1000L);
        trimRssThresholdMb = Math.max(350, rssThresholdMb);

        if (engineRunning) {
            if (networkWatchdogEnabled && asyncEnabled) {
                startNetworkWatchdog();
            } else {
                stopNetworkWatchdog();
            }
            if (isForegroundMode()) {
                refreshNotification(true);
            } else {
                stopForegroundOnly();
            }
        }
    }

    public static boolean isForegroundMode() {
        return fserviceEnabled && (currentMode == MODE_SERVICE || currentMode == MODE_HYBRID);
    }

    public static boolean shouldBlockAppPaused(boolean isPausing, boolean byScreen) {
        if (!blockAppPaused || !isPausing) return false;
        if (byScreen && !keepAliveScreenOff) return false;
        return true;
    }

    public static boolean isEngineRunning() {
        return engineRunning;
    }

    public static int getTimeoutCount() {
        return timeoutCount;
    }

    public static int getUnexpectedKillCount() {
        return unexpectedKills;
    }

    public static long getLastPingAgeSec() {
        if (lastPingTimeMs <= 0L) return -1L;
        return Math.max(0L, (System.currentTimeMillis() - lastPingTimeMs) / 1000L);
    }

    public static long getUptimeSeconds() {
        if (!trackUptime || uptimeStartMs <= 0L) return -1L;
        return Math.max(0L, (System.currentTimeMillis() - uptimeStartMs) / 1000L);
    }

    public static String getFormattedUptime() {
        boolean ru = isRussian();
        if (!trackUptime) return ru ? "Выкл." : "Off";
        long sec = getUptimeSeconds();
        if (sec < 0L) return ru ? "Запуск..." : "Starting...";
        long h = sec / 3600L;
        long m = (sec % 3600L) / 60L;
        long s = sec % 60L;
        return String.format(Locale.US, "%02d:%02d:%02d", h, m, s);
    }

    public static synchronized void startEngine(Context ctx) {
        init(ctx);
        intentionalStop = false;
        engineRunning = true;
        if (trackUptime && uptimeStartMs <= 0L) {
            uptimeStartMs = System.currentTimeMillis();
        }
        if (networkWatchdogEnabled && asyncEnabled) {
            startNetworkWatchdog();
        }
        if (isForegroundMode()) {
            safeStartPushService(appContext);
        }
        if (bgHandler != null && asyncEnabled) {
            bgHandler.removeCallbacks(pingRunnable);
            scheduleNextTick();
        }
        Log.i(TAG, "Engine started mode=" + currentMode + " fgs=" + isForegroundMode());
    }

    private static void stopForegroundOnly() {
        try {
            if (activeService != null) {
                try {
                    activeService.stopForeground(true);
                } catch (Throwable ignored) {
                }
                activeService = null;
            }
            if (appContext != null) {
                NotificationManager nm = (NotificationManager) appContext.getSystemService(Context.NOTIFICATION_SERVICE);
                if (nm != null) nm.cancel(NOTIFICATION_ID);
            }
        } catch (Throwable ignored) {
        }
    }

    public static synchronized void stopEngine(Context ctx) {
        if (ctx != null) appContext = ctx.getApplicationContext();
        intentionalStop = true;
        engineRunning = false;
        uptimeStartMs = 0L;

        if (bgHandler != null) {
            bgHandler.removeCallbacks(pingRunnable);
            bgHandler.removeCallbacks(memoryTrimRunnable);
        }
        stopNetworkWatchdog();
        stopForegroundOnly();
        try {
            if (appContext != null) {
                Class<?> svcCls = Class.forName("org.telegram.messenger.NotificationsService");
                appContext.stopService(new Intent(appContext, svcCls));
            }
        } catch (Throwable ignored) {
        }
        Log.i(TAG, "Engine stopped cleanly");
    }

    public static synchronized void shutdownCompletely() {
        stopEngine(appContext);
        unregisterInternalReceiver();
        if (bgThread != null) {
            try {
                bgThread.quitSafely();
            } catch (Throwable ignored) {
            }
            bgThread = null;
            bgHandler = null;
        }
    }

    private static void scheduleNextTick() {
        if (bgHandler == null || !engineRunning || !asyncEnabled) return;
        // Native chronometer ticks every 1s in SystemUI; poll download count every 5s cleanly
        long delay = (liveNotificationStats && isForegroundMode())
                ? Math.min(pingIntervalMs, 5_000L)
                : pingIntervalMs;
        bgHandler.postDelayed(pingRunnable, delay);
    }

    public static void onServiceLifecycleHook(Service service) {
        if (service == null || !isForegroundMode() || intentionalStop) return;
        activeService = service;
        if (appContext == null) appContext = service.getApplicationContext();
        if (trackUptime && uptimeStartMs <= 0L) {
            uptimeStartMs = System.currentTimeMillis();
        }
        promoteToForeground(service);
    }

    public static void onServiceTimeout(Service service) {
        timeoutCount++;
        Log.w(TAG, "NotificationsService onTimeout (#" + timeoutCount + "), stopping gracefully to prevent OS crash");
        try {
            if (service != null) {
                service.stopForeground(false);
                service.stopSelf();
            }
        } catch (Throwable ignored) {
        }
        activeService = null;
    }

    public static boolean onServiceDestroyed(Service service) {
        if (activeService == service) {
            activeService = null;
        }
        if (intentionalStop || !engineRunning || !isForegroundMode()) {
            return false;
        }
        unexpectedKills++;
        if (trackUptime) {
            uptimeStartMs = System.currentTimeMillis();
        }
        return true;
    }

    public static void safeStartPushService(Context ctx) {
        if (ctx == null) ctx = appContext;
        if (ctx == null) return;
        try {
            Class<?> svcCls = Class.forName("org.telegram.messenger.NotificationsService");
            Intent intent = new Intent(ctx, svcCls);
            if (Build.VERSION.SDK_INT >= 26 && isForegroundMode() && !intentionalStop) {
                try {
                    ctx.startForegroundService(intent);
                } catch (Throwable fgsEx) {
                    Log.w(TAG, "startForegroundService blocked in bg: " + fgsEx.getClass().getSimpleName());
                    try {
                        ctx.startService(intent);
                    } catch (Throwable ignored) {
                    }
                }
            } else {
                try {
                    ctx.startService(intent);
                } catch (Throwable ignored) {
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "safeStartPushService warning: " + t.getMessage());
        }
    }

    private static void ensureNotificationChannel(Context ctx) {
        if (Build.VERSION.SDK_INT < 26 || ctx == null) return;
        try {
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null) return;
            try {
                if (nm.getNotificationChannel(OLD_CHANNEL_ID) != null) {
                    nm.deleteNotificationChannel(OLD_CHANNEL_ID);
                }
            } catch (Throwable ignored) {
            }
            if (nm.getNotificationChannel(CHANNEL_ID) != null) return;
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID,
                    "ylwayTweaks Background",
                    NotificationManager.IMPORTANCE_LOW
            );
            ch.setDescription(isRussian()
                    ? "Удерживает соединение и фоновые загрузки exteraGram"
                    : "Keeps exteraGram connection and background downloads alive");
            ch.setShowBadge(false);
            ch.enableLights(false);
            ch.enableVibration(false);
            ch.setSound(null, null);
            ch.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
            nm.createNotificationChannel(ch);
        } catch (Throwable ignored) {
        }
    }

    private static Notification buildNotification(Context ctx) {
        ensureNotificationChannel(ctx);
        boolean ru = isRussian();

        String modeLabel;
        switch (currentMode) {
            case MODE_HYBRID: modeLabel = "Hybrid"; break;
            case MODE_SERVICE: modeLabel = "Service"; break;
            case MODE_HOOK: modeLabel = "Hook"; break;
            default: modeLabel = "Ping"; break;
        }

        int activeDl = liveNotificationStats ? YiwayDownloadController.getActiveDownloadCount() : 0;
        boolean dozeOk = YiwayDexBridge.isIgnoringBatteryOptimizations(ctx);
        String title = "ylwayTweaks • " + modeLabel + (dozeOk ? "" : " (Doze!)");
        String text;
        if (activeDl > 0) {
            text = ru ? ("Активных загрузок: " + activeDl) : ("Active downloads: " + activeDl);
        } else {
            text = ru ? "Фон активен" : "Background active";
        }
        lastNotifText = title + "|" + text + "|" + (trackUptime ? uptimeStartMs : 0L);

        Notification.Builder builder = (Build.VERSION.SDK_INT >= 26)
                ? new Notification.Builder(ctx, CHANNEL_ID)
                : new Notification.Builder(ctx);

        builder.setSmallIcon(resolveNotificationIcon(ctx));
        builder.setContentTitle(title);
        builder.setContentText(text);
        builder.setOngoing(true);
        builder.setOnlyAlertOnce(true);
        // Native SystemUI chronometer: ticks EVERY SINGLE SECOND smoothly with zero battery drain!
        if (trackUptime && uptimeStartMs > 0L) {
            builder.setShowWhen(true);
            builder.setWhen(uptimeStartMs);
            builder.setUsesChronometer(true);
        } else {
            builder.setShowWhen(false);
            builder.setUsesChronometer(false);
        }
        builder.setCategory(Notification.CATEGORY_SERVICE);
        if (Build.VERSION.SDK_INT < 26) {
            builder.setPriority(Notification.PRIORITY_LOW);
        }

        int piFlags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        try {
            Class<?> launchCls = Class.forName("org.telegram.ui.LaunchActivity");
            Intent launchIntent = new Intent(ctx, launchCls);
            launchIntent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            builder.setContentIntent(PendingIntent.getActivity(ctx, 201, launchIntent, piFlags));
        } catch (Throwable ignored) {
        }

        try {
            Intent delIntent = new Intent(ACTION_NOTIF_DISMISSED);
            delIntent.setPackage(ctx.getPackageName());
            builder.setDeleteIntent(PendingIntent.getBroadcast(ctx, 202, delIntent, piFlags));
        } catch (Throwable ignored) {
        }

        if (showStopButtonInNotif) {
            try {
                Intent stopDlIntent = new Intent(ACTION_STOP_DOWNLOADS);
                stopDlIntent.setPackage(ctx.getPackageName());
                PendingIntent stopPi = PendingIntent.getBroadcast(ctx, 203, stopDlIntent, piFlags);
                builder.addAction(0, ru ? "Стоп загрузки" : "Stop downloads", stopPi);
            } catch (Throwable ignored) {
            }
        }

        if (Build.VERSION.SDK_INT >= 31) {
            try {
                Method mBehavior = builder.getClass().getMethod("setForegroundServiceBehavior", int.class);
                mBehavior.invoke(builder, 1);
            } catch (Throwable ignored) {
            }
        }

        Notification notif = builder.build();
        notif.flags |= Notification.FLAG_ONGOING_EVENT | Notification.FLAG_NO_CLEAR;
        return notif;
    }

    private static int resolveNotificationIcon(Context ctx) {
        try {
            int res = ctx.getResources().getIdentifier("notification", "drawable", ctx.getPackageName());
            if (res != 0) return res;
        } catch (Throwable ignored) {
        }
        return ctx.getApplicationInfo().icon;
    }

    private static void promoteToForeground(Service service) {
        try {
            Notification notif = buildNotification(service.getApplicationContext());
            if (Build.VERSION.SDK_INT >= 34) {
                Method mStartFg3 = Service.class.getMethod("startForeground", int.class, Notification.class, int.class);
                // DATA_SYNC (1), MANIFEST (-1), NONE (0)
                int[] candidateTypes = new int[]{1, -1, 0};
                for (int fgsType : candidateTypes) {
                    try {
                        mStartFg3.invoke(service, NOTIFICATION_ID, notif, fgsType);
                        return;
                    } catch (Throwable ignored) {
                    }
                }
            }
            service.startForeground(NOTIFICATION_ID, notif);
        } catch (Throwable t) {
            Log.e(TAG, "promoteToForeground error: " + t.getMessage());
        }
    }

    public static void refreshNotification(boolean force) {
        if (appContext == null || !engineRunning || !isForegroundMode()) return;
        try {
            String prev = lastNotifText;
            Notification notif = buildNotification(appContext);
            if (!force && prev != null && prev.equals(lastNotifText)) return;
            NotificationManager nm = (NotificationManager) appContext.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.notify(NOTIFICATION_ID, notif);
        } catch (Throwable ignored) {
        }
    }

    private static synchronized void registerInternalReceiver() {
        if (appContext == null || notifReceiver != null) return;
        notifReceiver = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                if (intent == null || intent.getAction() == null) return;
                String action = intent.getAction();
                if (ACTION_NOTIF_DISMISSED.equals(action)) {
                    if (engineRunning && isForegroundMode() && !intentionalStop) {
                        if (activeService != null) {
                            promoteToForeground(activeService);
                        } else {
                            refreshNotification(true);
                        }
                    }
                } else if (ACTION_STOP_DOWNLOADS.equals(action)) {
                    int count = YiwayDownloadController.forceCancelAllDownloads();
                    refreshNotification(true);
                    final String msg = isRussian()
                            ? (count > 0 ? "Остановлено загрузок: " + count : "Активных загрузок нет")
                            : (count > 0 ? "Stopped downloads: " + count : "No active downloads");
                    mainHandler.post(new Runnable() {
                        @Override
                        public void run() {
                            try {
                                Toast.makeText(appContext, msg, Toast.LENGTH_SHORT).show();
                            } catch (Throwable ignored) {
                            }
                        }
                    });
                }
            }
        };

        IntentFilter filter = new IntentFilter();
        filter.addAction(ACTION_NOTIF_DISMISSED);
        filter.addAction(ACTION_STOP_DOWNLOADS);

        try {
            if (Build.VERSION.SDK_INT >= 33) {
                Method mReg = Context.class.getMethod("registerReceiver", BroadcastReceiver.class, IntentFilter.class, int.class);
                mReg.invoke(appContext, notifReceiver, filter, 4);
            } else {
                appContext.registerReceiver(notifReceiver, filter);
            }
        } catch (Throwable t) {
            Log.w(TAG, "registerInternalReceiver warning: " + t.getMessage());
        }
    }

    private static synchronized void unregisterInternalReceiver() {
        if (appContext != null && notifReceiver != null) {
            try {
                appContext.unregisterReceiver(notifReceiver);
            } catch (Throwable ignored) {
            }
            notifReceiver = null;
        }
    }

    private static synchronized void startNetworkWatchdog() {
        if (appContext == null || networkCallback != null || Build.VERSION.SDK_INT < 24) return;
        try {
            ConnectivityManager cm = (ConnectivityManager) appContext.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return;
            networkCallback = new ConnectivityManager.NetworkCallback() {
                @Override
                public void onAvailable(Network network) {
                    if (engineRunning && asyncEnabled && networkWatchdogEnabled && bgHandler != null) {
                        bgHandler.postDelayed(new Runnable() {
                            @Override
                            public void run() {
                                pokeConnectionsWithWakePulse();
                                if (isForegroundMode() && activeService == null && !intentionalStop) {
                                    safeStartPushService(appContext);
                                }
                            }
                        }, 1200L);
                    }
                }
            };
            cm.registerDefaultNetworkCallback(networkCallback);
        } catch (Throwable t) {
            networkCallback = null;
        }
    }

    private static synchronized void stopNetworkWatchdog() {
        if (appContext == null || networkCallback == null || Build.VERSION.SDK_INT < 24) return;
        try {
            ConnectivityManager cm = (ConnectivityManager) appContext.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm != null) cm.unregisterNetworkCallback(networkCallback);
        } catch (Throwable ignored) {
        }
        networkCallback = null;
    }

    public static void pokeConnectionsWithWakePulse() {
        PowerManager.WakeLock wl = null;
        try {
            if (wakePulseEnabled && appContext != null) {
                PowerManager pm = (PowerManager) appContext.getSystemService(Context.POWER_SERVICE);
                if (pm != null) {
                    wl = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ylwayTweaks:keepalive");
                    wl.setReferenceCounted(false);
                    wl.acquire(4000L);
                }
            }
            pokeConnections();
            lastPingTimeMs = System.currentTimeMillis();
        } catch (Throwable t) {
            Log.w(TAG, "pokeConnectionsWithWakePulse warning: " + t.getMessage());
        } finally {
            if (wl != null) {
                try {
                    if (wl.isHeld()) wl.release();
                } catch (Throwable ignored) {
                }
            }
        }
    }

    public static void pokeConnections() {
        try {
            ClassLoader cl = appContext != null ? appContext.getClassLoader() : YiwayServiceManager.class.getClassLoader();
            Class<?> userConfigCls = Class.forName("org.telegram.messenger.UserConfig", false, cl);
            Class<?> cmCls = Class.forName("org.telegram.tgnet.ConnectionsManager", false, cl);
            Method getUc = userConfigCls.getDeclaredMethod("getInstance", int.class);
            Method isAct = userConfigCls.getDeclaredMethod("isClientActivated");
            Method getCm = cmCls.getDeclaredMethod("getInstance", int.class);
            Method resumeNet = cmCls.getDeclaredMethod("resumeNetworkMaybe");

            int maxAcc = 4;
            try {
                Field f = userConfigCls.getDeclaredField("MAX_ACCOUNT_COUNT");
                f.setAccessible(true);
                maxAcc = f.getInt(null);
            } catch (Throwable ignored) {
            }

            for (int i = 0; i < maxAcc; i++) {
                try {
                    Object uc = getUc.invoke(null, i);
                    if (uc != null && Boolean.TRUE.equals(isAct.invoke(uc))) {
                        Object cm = getCm.invoke(null, i);
                        if (cm != null) {
                            resumeNet.invoke(cm);
                        }
                    }
                } catch (Throwable ignored) {
                }
            }
        } catch (Throwable t) {
            Log.w(TAG, "pokeConnections warning: " + t.getMessage());
        }
    }

    public static void onAppPaused() {
        if (asyncEnabled && trimMemoryOnBg && bgHandler != null) {
            bgHandler.removeCallbacks(memoryTrimRunnable);
            bgHandler.postDelayed(memoryTrimRunnable, trimMemoryDelayMs);
        }
    }

    public static void onAppResumed() {
        if (bgHandler != null) {
            bgHandler.removeCallbacks(memoryTrimRunnable);
        }
        if (engineRunning && isForegroundMode() && activeService == null && !intentionalStop) {
            safeStartPushService(appContext);
        }
    }

    public static void performGentleMemoryTrim() {
        if (appContext == null) return;
        long now = System.currentTimeMillis();
        if (now - lastTrimTimeMs < 45_000L) return;

        boolean shouldTrim = false;
        try {
            ActivityManager am = (ActivityManager) appContext.getSystemService(Context.ACTIVITY_SERVICE);
            if (am != null) {
                ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
                am.getMemoryInfo(mi);
                if (mi.lowMemory) {
                    shouldTrim = true;
                }
            }
            Runtime rt = Runtime.getRuntime();
            long usedMb = (rt.totalMemory() - rt.freeMemory()) / (1024L * 1024L);
            if (usedMb >= trimRssThresholdMb) {
                shouldTrim = true;
            }
            if (!shouldTrim) {
                // Keep warm bitmap cache when memory is comfortable so resume is instant!
                return;
            }
            ClassLoader cl = appContext.getClassLoader();
            Class<?> imgLoaderCls = Class.forName("org.telegram.messenger.ImageLoader", false, cl);
            Method getInst = imgLoaderCls.getDeclaredMethod("getInstance");
            Object loader = getInst.invoke(null);
            if (loader != null) {
                Method clearMem = imgLoaderCls.getDeclaredMethod("clearMemory");
                clearMem.invoke(loader);
            }
            lastTrimTimeMs = now;
            Log.i(TAG, "Gentle ImageLoader trim completed (usedJavaMb=" + usedMb + ")");
        } catch (Throwable t) {
            Log.w(TAG, "Gentle trim skipped: " + t.getMessage());
        }
    }

    private static boolean isRussian() {
        return useRussian;
    }
}

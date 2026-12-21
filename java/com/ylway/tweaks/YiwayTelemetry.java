package com.ylway.tweaks;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Debug;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Process;
import android.os.SystemClock;

/**
 * Non-blocking telemetry helper for ylwayTweaks:
 * - Samples Debug.getMemoryInfo() / Battery / CPU strictly on a background HandlerThread
 *   so the UI thread NEVER blocks on /proc/smaps_rollup or Binder IPC.
 * - snapshot(ctx) returns the cached string in ~0.001ms.
 */
public final class YiwayTelemetry {
    private static final long REFRESH_MS = 5000L;

    private static volatile long lastCpuMs = -1L;
    private static volatile long lastWallMs = -1L;
    private static volatile float lastCpuPct = 0f;
    private static volatile float cachedPssMb = 0f;
    private static volatile String cachedSnapshot = "0.0|0.0|256|-1.0|-1|0.0";
    private static volatile boolean bgStarted = false;
    private static HandlerThread bgThread;
    private static Handler bgHandler;
    private static Context appCtx;

    private YiwayTelemetry() {}

    public static void startBackground(Context ctx) {
        if (ctx != null) {
            appCtx = ctx.getApplicationContext();
        }
        if (bgStarted) return;
        synchronized (YiwayTelemetry.class) {
            if (bgStarted) return;
            bgStarted = true;
            bgThread = new HandlerThread("ylway_telemetry", Process.THREAD_PRIORITY_BACKGROUND);
            bgThread.start();
            bgHandler = new Handler(bgThread.getLooper());
            bgHandler.post(new Runnable() {
                @Override
                public void run() {
                    sampleNow(appCtx);
                    if (bgHandler != null && bgStarted) {
                        bgHandler.postDelayed(this, REFRESH_MS);
                    }
                }
            });
        }
    }

    public static void stopBackground() {
        synchronized (YiwayTelemetry.class) {
            bgStarted = false;
            if (bgHandler != null) {
                bgHandler.removeCallbacksAndMessages(null);
                bgHandler = null;
            }
            if (bgThread != null) {
                try { bgThread.quitSafely(); } catch (Throwable ignored) {}
                bgThread = null;
            }
        }
    }

    public static void forceRefreshAsync(Context ctx) {
        if (ctx != null) appCtx = ctx.getApplicationContext();
        if (!bgStarted) {
            startBackground(ctx);
            return;
        }
        Handler h = bgHandler;
        if (h != null) {
            h.post(new Runnable() {
                @Override
                public void run() {
                    sampleNow(appCtx);
                }
            });
        }
    }

    private static void sampleNow(Context ctx) {
        float pss = getProcessPssMb();
        cachedPssMb = pss;
        float heap = getJavaHeapUsedMb();
        float hmax = getJavaHeapMaxMb();
        float temp = -1f;
        int batt = -1;
        if (ctx != null) {
            try {
                Intent i = ctx.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
                if (i != null) {
                    int tenths = i.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1);
                    if (tenths > 0) temp = tenths / 10f;
                    int level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                    int scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                    if (level >= 0 && scale > 0) batt = Math.round(level * 100f / scale);
                }
            } catch (Throwable ignored) {
            }
        }
        float cpu = getProcessCpuPercent();
        cachedSnapshot = String.format(java.util.Locale.US, "%.1f|%.1f|%.0f|%.1f|%d|%.1f", pss, heap, hmax, temp, batt, cpu);
    }

    public static float getProcessPssMb() {
        try {
            Debug.MemoryInfo mi = new Debug.MemoryInfo();
            Debug.getMemoryInfo(mi);
            return mi.getTotalPss() / 1024f;
        } catch (Throwable ignored) {
            return getJavaHeapUsedMb();
        }
    }

    public static float getProcessPssMbCached() {
        return cachedPssMb > 0f ? cachedPssMb : getJavaHeapUsedMb();
    }

    public static float getJavaHeapUsedMb() {
        try {
            Runtime rt = Runtime.getRuntime();
            return (rt.totalMemory() - rt.freeMemory()) / (1024f * 1024f);
        } catch (Throwable ignored) {
            return 0f;
        }
    }

    public static float getJavaHeapMaxMb() {
        try {
            return Runtime.getRuntime().maxMemory() / (1024f * 1024f);
        } catch (Throwable ignored) {
            return 256f;
        }
    }

    public static float getBatteryTempC(Context ctx) {
        if (ctx == null) return -1f;
        try {
            Intent i = ctx.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (i != null) {
                int tenths = i.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1);
                if (tenths > 0) return tenths / 10f;
            }
        } catch (Throwable ignored) {
        }
        return -1f;
    }

    public static float getProcessCpuPercent() {
        try {
            long cpu = Process.getElapsedCpuTime();
            long wall = SystemClock.elapsedRealtime();
            if (lastCpuMs >= 0L && wall > lastWallMs + 250L) {
                float pct = ((cpu - lastCpuMs) * 100f) / (float) (wall - lastWallMs);
                int cores = Math.max(1, Runtime.getRuntime().availableProcessors());
                lastCpuPct = Math.max(0f, Math.min(100f, pct / cores));
            }
            lastCpuMs = cpu;
            lastWallMs = wall;
        } catch (Throwable ignored) {
        }
        return lastCpuPct;
    }

    /**
     * Instant non-blocking cached snapshot for UI thread:
     * "pssMb|heapUsedMb|heapMaxMb|tempC|battPct|cpuPct"
     */
    public static String snapshot(Context ctx) {
        if (!bgStarted) {
            startBackground(ctx);
        }
        return cachedSnapshot;
    }
}

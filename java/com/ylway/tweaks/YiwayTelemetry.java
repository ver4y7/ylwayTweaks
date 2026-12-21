package com.ylway.tweaks;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Debug;
import android.os.Process;
import android.os.SystemClock;

/**
 * Lightweight native telemetry helper for ylwayTweaks:
 * - Process total PSS RAM (MB)
 * - Java heap used/max (MB)
 * - Battery temperature (C) & level (%)
 * - Process CPU delta % estimator
 */
public final class YiwayTelemetry {
    private static volatile long lastCpuMs = -1L;
    private static volatile long lastWallMs = -1L;
    private static volatile float lastCpuPct = 0f;

    private YiwayTelemetry() {}

    public static float getProcessPssMb() {
        try {
            Debug.MemoryInfo mi = new Debug.MemoryInfo();
            Debug.getMemoryInfo(mi);
            return mi.getTotalPss() / 1024f;
        } catch (Throwable ignored) {
            return getJavaHeapUsedMb();
        }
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
            IntentFilter f = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
            Intent i = ctx.registerReceiver(null, f);
            if (i != null) {
                int tenths = i.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1);
                if (tenths > 0) {
                    return tenths / 10f;
                }
            }
        } catch (Throwable ignored) {
        }
        return -1f;
    }

    public static int getBatteryLevelPct(Context ctx) {
        if (ctx == null) return -1;
        try {
            IntentFilter f = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
            Intent i = ctx.registerReceiver(null, f);
            if (i != null) {
                int level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                if (level >= 0 && scale > 0) {
                    return Math.round(level * 100f / scale);
                }
            }
        } catch (Throwable ignored) {
        }
        return -1;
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
     * Compact snapshot string: "pssMb|heapUsedMb|heapMaxMb|tempC|battPct|cpuPct"
     * Single reflection call from Python UI ticker for zero overhead!
     */
    public static String snapshot(Context ctx) {
        float pss = getProcessPssMb();
        float heap = getJavaHeapUsedMb();
        float hmax = getJavaHeapMaxMb();
        float temp = getBatteryTempC(ctx);
        int batt = getBatteryLevelPct(ctx);
        float cpu = getProcessCpuPercent();
        return String.format(java.util.Locale.US, "%.1f|%.1f|%.0f|%.1f|%d|%.1f", pss, heap, hmax, temp, batt, cpu);
    }
}

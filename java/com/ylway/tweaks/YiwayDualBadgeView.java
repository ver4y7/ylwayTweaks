package com.ylway.tweaks;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Camera;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffColorFilter;
import android.graphics.PorterDuffXfermode;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.LinearInterpolator;
import android.widget.FrameLayout;
import android.widget.LinearLayout;

import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/**
 * Custom interactive 3D badge showcase view for Cherry Badges v2.
 * Supports:
 * - Combined 3D dual icon (exteraGram Arrow + Cherry) with real perspective Camera tilt,
 *   drag-to-spin gesture, spring-back animation, and dynamic metallic sheen.
 * - Side-by-side dual showcase (Custom $50 exteraGram badge on left + Cherry badge on right).
 * - Optional exteraGram StarParticlesView sparkle backdrop loaded via reflection.
 */
public final class YiwayDualBadgeView {

    private YiwayDualBadgeView() {}

    public static FrameLayout createCombined3DHeader(
            Context ctx,
            int account,
            long dualDocId,
            int accentColor,
            boolean isEpicBlue
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setClipChildren(false);
        int h = YiwayDexBridge.dp(178f);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, h
        ));

        View particles = tryCreateStarParticles(ctx, accentColor);
        if (particles != null) {
            root.addView(particles, new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    Gravity.CENTER
            ));
        }

        int glowColor = isEpicBlue ? 0xFF42A5F5 : 0xFFE53935;
        Badge3DCanvas badgeView = new Badge3DCanvas(ctx, account, dualDocId, accentColor, glowColor, 128f);
        int size = YiwayDexBridge.dp(148f);
        root.addView(badgeView, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        return root;
    }

    public static FrameLayout createSideBySideHeader(
            Context ctx,
            int account,
            long customDocId,
            long cherryDocId,
            int customTint,
            boolean cherryEpicBlue
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setClipChildren(false);
        int h = YiwayDexBridge.dp(168f);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, h
        ));

        View particles = tryCreateStarParticles(ctx, customTint);
        if (particles != null) {
            root.addView(particles, new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    Gravity.CENTER
            ));
        }

        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER);
        row.setClipChildren(false);

        int size = YiwayDexBridge.dp(116f);
        Badge3DCanvas left = new Badge3DCanvas(ctx, account, customDocId, customTint, customTint, 96f);
        LinearLayout.LayoutParams lpL = new LinearLayout.LayoutParams(size, size);
        lpL.rightMargin = YiwayDexBridge.dp(18f);
        row.addView(left, lpL);

        int cherryColor = cherryEpicBlue ? 0xFF3F8CFF : 0xFFE53935;
        Badge3DCanvas right = new Badge3DCanvas(ctx, account, cherryDocId, cherryColor, cherryColor, 96f);
        LinearLayout.LayoutParams lpR = new LinearLayout.LayoutParams(size, size);
        row.addView(right, lpR);

        root.addView(row, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.CENTER
        ));
        return root;
    }

    private static View tryCreateStarParticles(Context ctx, int tint) {
        try {
            Class<?> spCls = Class.forName("org.telegram.ui.Components.Premium.StarParticlesView");
            Constructor<?> ctor = spCls.getConstructor(Context.class, int.class);
            View sp = (View) ctor.newInstance(ctx, 36);
            Field fDr = spCls.getDeclaredField("drawable");
            fDr.setAccessible(true);
            Object dr = fDr.get(sp);
            if (dr != null) {
                setBoolField(dr, "useGradient", false);
                setBoolField(dr, "useBlur", false);
                setBoolField(dr, "forceMaxAlpha", true);
                setBoolField(dr, "checkBounds", true);
                setIntField(dr, "colorKey", YiwayDexBridge.getThemeKey("key_featuredStickers_addButton", 0));
                Method initM = dr.getClass().getMethod("init");
                initM.invoke(dr);
            }
            return sp;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static void setBoolField(Object obj, String name, boolean val) {
        try {
            Field f = obj.getClass().getField(name);
            f.setBoolean(obj, val);
        } catch (Throwable ignored) {
        }
    }

    private static void setIntField(Object obj, String name, int val) {
        try {
            Field f = obj.getClass().getField(name);
            f.setInt(obj, val);
        } catch (Throwable ignored) {
        }
    }

    /**
     * Interactive 3D perspective badge view using Android Graphics Camera.
     * Renders AnimatedEmojiDrawable with real X/Y tilt, drag-to-spin, radial glow, and specular sweep.
     */
    private static final class Badge3DCanvas extends View {
        private final int account;
        private final long docId;
        private final int accentColor;
        private final int glowColor;
        private final int iconPx;

        private Drawable emojiDrawable;
        private PorterDuffColorFilter colorFilter;
        private final Camera camera = new Camera();
        private final Matrix matrix = new Matrix();
        private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint sheenPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        private float rotY = 0f;
        private float rotX = 0f;
        private float idlePhase = 0f;
        private float sheenPos = -1f;
        private float downX = 0f;
        private float downY = 0f;
        private boolean dragging = false;

        private ValueAnimator idleAnim;
        private ValueAnimator springAnim;

        Badge3DCanvas(Context ctx, int account, long docId, int accentColor, int glowColor, float iconDp) {
            super(ctx);
            this.account = account;
            this.docId = docId;
            this.accentColor = accentColor;
            this.glowColor = glowColor;
            this.iconPx = YiwayDexBridge.dp(iconDp);
            this.colorFilter = new PorterDuffColorFilter(accentColor, PorterDuff.Mode.SRC_IN);
            this.sheenPaint.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.SRC_ATOP));
            setClickable(true);
            initDrawable();
        }

        private void initDrawable() {
            if (docId == 0L) return;
            try {
                Class<?> aedCls = Class.forName("org.telegram.ui.Components.AnimatedEmojiDrawable");
                Method makeM = aedCls.getMethod("make", int.class, int.class, long.class);
                Object d = makeM.invoke(null, account, 24, docId);
                if (d instanceof Drawable) {
                    this.emojiDrawable = (Drawable) d;
                }
            } catch (Throwable ignored) {
            }
        }

        @Override
        protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            if (emojiDrawable != null) {
                try {
                    Method addV = emojiDrawable.getClass().getMethod("addView", View.class);
                    addV.invoke(emojiDrawable, this);
                } catch (Throwable ignored) {
                }
            }
            startIdleAnim();
        }

        @Override
        protected void onDetachedFromWindow() {
            stopIdleAnim();
            if (springAnim != null) {
                springAnim.cancel();
                springAnim = null;
            }
            if (emojiDrawable != null) {
                try {
                    Method remV = emojiDrawable.getClass().getMethod("removeView", View.class);
                    remV.invoke(emojiDrawable, this);
                } catch (Throwable ignored) {
                }
            }
            super.onDetachedFromWindow();
        }

        private void startIdleAnim() {
            if (idleAnim != null) return;
            idleAnim = ValueAnimator.ofFloat(0f, (float) (Math.PI * 2.0));
            idleAnim.setDuration(4200L);
            idleAnim.setRepeatCount(ValueAnimator.INFINITE);
            idleAnim.setInterpolator(new LinearInterpolator());
            idleAnim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                @Override
                public void onAnimationUpdate(ValueAnimator a) {
                    if (dragging) return;
                    idlePhase = (Float) a.getAnimatedValue();
                    sheenPos = (float) ((Math.sin(idlePhase) + 1.0) * 0.5);
                    invalidate();
                }
            });
            idleAnim.start();
        }

        private void stopIdleAnim() {
            if (idleAnim != null) {
                idleAnim.cancel();
                idleAnim = null;
            }
        }

        @Override
        public boolean onTouchEvent(MotionEvent event) {
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                dragging = true;
                downX = event.getX();
                downY = event.getY();
                if (springAnim != null) springAnim.cancel();
                return true;
            } else if (action == MotionEvent.ACTION_MOVE) {
                float dx = event.getX() - downX;
                float dy = event.getY() - downY;
                rotY = Math.max(-45f, Math.min(45f, dx * 0.38f));
                rotX = Math.max(-35f, Math.min(35f, -dy * 0.32f));
                invalidate();
                return true;
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                dragging = false;
                final float startX = rotX;
                final float startY = rotY;
                float targetSpin = (Math.abs(rotY) < 4f && Math.abs(rotX) < 4f) ? 360f : 0f;
                springAnim = ValueAnimator.ofFloat(0f, 1f);
                springAnim.setDuration(targetSpin > 0f ? 680L : 420L);
                springAnim.setInterpolator(new DecelerateInterpolator(2.0f));
                springAnim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                    @Override
                    public void onAnimationUpdate(ValueAnimator a) {
                        float t = (Float) a.getAnimatedValue();
                        rotX = startX * (1f - t);
                        rotY = (targetSpin > 0f) ? (targetSpin * t) : (startY * (1f - t));
                        if (t >= 0.999f) rotY = 0f;
                        invalidate();
                    }
                });
                springAnim.start();
                return true;
            }
            return super.onTouchEvent(event);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float cx = getWidth() / 2f;
            float cy = getHeight() / 2f;

            // Soft radial glow behind the 3D badge
            float rad = Math.min(cx, cy) * 0.95f;
            int gA = Color.argb(65, Color.red(glowColor), Color.green(glowColor), Color.blue(glowColor));
            int gZ = Color.argb(0, Color.red(glowColor), Color.green(glowColor), Color.blue(glowColor));
            glowPaint.setShader(new android.graphics.RadialGradient(cx, cy, Math.max(1f, rad), gA, gZ, Shader.TileMode.CLAMP));
            canvas.drawCircle(cx, cy, rad, glowPaint);

            float drawRotY = rotY + (dragging ? 0f : (float) Math.sin(idlePhase) * 14f);
            float drawRotX = rotX + (dragging ? 0f : (float) Math.cos(idlePhase * 0.5) * 6f);
            float bobY = dragging ? 0f : (float) Math.sin(idlePhase * 2.0) * YiwayDexBridge.dpf(3f);

            canvas.save();
            canvas.translate(cx, cy + bobY);

            camera.save();
            camera.setLocation(0f, 0f, -8f);
            camera.rotateX(drawRotX);
            camera.rotateY(drawRotY);
            camera.getMatrix(matrix);
            camera.restore();
            canvas.concat(matrix);

            int half = iconPx / 2;
            if (emojiDrawable != null) {
                emojiDrawable.setBounds(-half, -half, half, half);
                boolean canOverride = false;
                try {
                    Method mCo = emojiDrawable.getClass().getMethod("canOverrideColor");
                    canOverride = Boolean.TRUE.equals(mCo.invoke(emojiDrawable));
                } catch (Throwable ignored) {
                }
                if (canOverride) {
                    emojiDrawable.setColorFilter(colorFilter);
                }
                emojiDrawable.draw(canvas);
                if (canOverride) {
                    emojiDrawable.setColorFilter(null);
                }
            } else {
                Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
                p.setColor(accentColor);
                canvas.drawCircle(0, 0, half * 0.72f, p);
            }

            // Subtle specular metallic sheen sweep
            if (sheenPos >= 0f) {
                float sx = -half + (iconPx * 1.4f * sheenPos) - half * 0.3f;
                sheenPaint.setShader(new LinearGradient(
                        sx - 24f, -half, sx + 24f, half,
                        new int[]{0x00FFFFFF, 0x35FFFFFF, 0x00FFFFFF},
                        new float[]{0f, 0.5f, 1f},
                        Shader.TileMode.CLAMP
                ));
                canvas.drawRect(-half, -half, half, half, sheenPaint);
            }

            canvas.restore();
        }
    }
}

package com.ylway.tweaks;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Camera;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffColorFilter;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.ReplacementSpan;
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
 * Interactive 3D badge showcase for ylwayTweaks Badge module (v0.1).
 * Fixes:
 * - Zero square background artifact in dark theme (removed un-layered SRC_ATOP drawRect sheen!)
 * - Authentic Cherrygram palette: Standard burgundy (#C6284F, NO particles), Epic glowing cyan-blue (#2EA6FF, WITH particles)
 * - Pure-Java inline dual-icon Spannable builder for profile floating HintView2 (shows BOTH Custom/Arrow AND Cherry icons!)
 */
public final class YiwayDualBadgeView {

    public static final int CHERRY_STD_COLOR = 0xFFC6284F;   // Cherrygram classic burgundy/crimson
    public static final int CHERRY_EPIC_COLOR = 0xFF2EA6FF;  // Cherrygram Epic glowing blue
    public static final int CHERRY_EPIC_GLOW = 0xFF56C2FF;
    public static final int CHERRY_DEV_COLOR = 0xFFE53955;

    private YiwayDualBadgeView() {}

    public static FrameLayout createCombined3DHeader(
            Context ctx,
            int account,
            long docId,
            int accentColor,
            boolean isEpicBlue,
            boolean showParticles
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setBackgroundColor(Color.TRANSPARENT);
        root.setClipChildren(false);
        root.setClipToPadding(false);
        int h = YiwayDexBridge.dp(172f);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, h
        ));

        int glowColor = isEpicBlue ? CHERRY_EPIC_GLOW : accentColor;
        if (showParticles) {
            View particles = tryCreateStarParticles(ctx, glowColor);
            if (particles != null) {
                particles.setBackgroundColor(Color.TRANSPARENT);
                root.addView(particles, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        Gravity.CENTER
                ));
            }
        }

        Badge3DCanvas badgeView = new Badge3DCanvas(ctx, account, docId, accentColor, glowColor, 122f, isEpicBlue ? 92 : 48);
        int size = YiwayDexBridge.dp(146f);
        root.addView(badgeView, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        return root;
    }

    public static FrameLayout createSideBySideHeader(
            Context ctx,
            int account,
            long leftDocId,
            long cherryDocId,
            int leftTint,
            boolean cherryEpicBlue,
            boolean cherryDev,
            boolean showParticles
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setBackgroundColor(Color.TRANSPARENT);
        root.setClipChildren(false);
        root.setClipToPadding(false);
        int h = YiwayDexBridge.dp(164f);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, h
        ));

        int cherryColor = cherryDev ? CHERRY_DEV_COLOR : (cherryEpicBlue ? CHERRY_EPIC_COLOR : CHERRY_STD_COLOR);
        int cherryGlow = cherryEpicBlue ? CHERRY_EPIC_GLOW : cherryColor;

        if (showParticles) {
            View particles = tryCreateStarParticles(ctx, cherryEpicBlue ? CHERRY_EPIC_GLOW : leftTint);
            if (particles != null) {
                particles.setBackgroundColor(Color.TRANSPARENT);
                root.addView(particles, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        Gravity.CENTER
                ));
            }
        }

        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER);
        row.setBackgroundColor(Color.TRANSPARENT);
        row.setClipChildren(false);
        row.setClipToPadding(false);

        int size = YiwayDexBridge.dp(116f);
        Badge3DCanvas left = new Badge3DCanvas(ctx, account, leftDocId, leftTint, leftTint, 92f, 52);
        LinearLayout.LayoutParams lpL = new LinearLayout.LayoutParams(size, size);
        lpL.rightMargin = YiwayDexBridge.dp(20f);
        row.addView(left, lpL);

        Badge3DCanvas right = new Badge3DCanvas(ctx, account, cherryDocId, cherryColor, cherryGlow, 92f, cherryEpicBlue ? 98 : 42);
        LinearLayout.LayoutParams lpR = new LinearLayout.LayoutParams(size, size);
        row.addView(right, lpR);

        root.addView(row, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.CENTER
        ));
        return root;
    }

    /**
     * Builds a Spannable with real inline badge icons for SupporterBadgeHint (profile floating pill).
     * e.g. [Custom/Arrow icon] #3265  •  [Cherry icon] #287
     */
    public static CharSequence buildBadgeHintSpannable(
            final View hostView,
            int account,
            boolean hasEtg,
            long etgDocId,
            String etgNumText,
            int etgTint,
            boolean hasCherry,
            long cherryDocId,
            String cherryNumText,
            int cherryTint
    ) {
        SpannableStringBuilder sb = new SpannableStringBuilder();
        int iconSizePx = YiwayDexBridge.dp(14f);

        if (hasEtg) {
            if (etgDocId != 0L) {
                Drawable d = makeAnimatedEmoji(account, etgDocId);
                if (d != null) {
                    attachViewQuiet(d, hostView);
                    int start = sb.length();
                    sb.append("\uFFFC");
                    sb.setSpan(new TintedDrawableSpan(d, iconSizePx, etgTint), start, start + 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                    sb.append(" ");
                }
            }
            if (etgNumText != null && !etgNumText.isEmpty()) {
                sb.append(etgNumText);
            }
        }

        if (hasEtg && hasCherry) {
            sb.append("  •  ");
        }

        if (hasCherry) {
            if (cherryDocId != 0L) {
                Drawable d = makeAnimatedEmoji(account, cherryDocId);
                if (d != null) {
                    attachViewQuiet(d, hostView);
                    int start = sb.length();
                    sb.append("\uFFFC");
                    sb.setSpan(new TintedDrawableSpan(d, iconSizePx, cherryTint), start, start + 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                    sb.append(" ");
                }
            }
            if (cherryNumText != null && !cherryNumText.isEmpty()) {
                sb.append(cherryNumText);
            }
        }
        return sb;
    }

    private static Drawable makeAnimatedEmoji(int account, long docId) {
        if (docId == 0L) return null;
        try {
            Class<?> aedCls = Class.forName("org.telegram.ui.Components.AnimatedEmojiDrawable");
            Method makeM = aedCls.getMethod("make", int.class, int.class, long.class);
            Object d = makeM.invoke(null, account, 0, docId);
            if (d instanceof Drawable) {
                return (Drawable) d;
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static void attachViewQuiet(Drawable d, View v) {
        if (d == null || v == null) return;
        try {
            Method addV = d.getClass().getMethod("addView", View.class);
            addV.invoke(d, v);
        } catch (Throwable ignored) {
        }
    }

    private static final class TintedDrawableSpan extends ReplacementSpan {
        private final Drawable drawable;
        private final int sizePx;
        private final PorterDuffColorFilter filter;

        TintedDrawableSpan(Drawable drawable, int sizePx, int tint) {
            this.drawable = drawable;
            this.sizePx = sizePx;
            this.filter = new PorterDuffColorFilter(tint, PorterDuff.Mode.SRC_IN);
        }

        @Override
        public int getSize(Paint paint, CharSequence text, int start, int end, Paint.FontMetricsInt fm) {
            return sizePx + YiwayDexBridge.dp(1.5f);
        }

        @Override
        public void draw(Canvas canvas, CharSequence text, int start, int end, float x, int top, int y, int bottom, Paint paint) {
            if (drawable == null) return;
            canvas.save();
            int midY = (top + bottom) / 2;
            int dy = midY - sizePx / 2;
            canvas.translate(x, dy);
            drawable.setBounds(0, 0, sizePx, sizePx);
            boolean canOverride = false;
            try {
                Method mCo = drawable.getClass().getMethod("canOverrideColor");
                canOverride = Boolean.TRUE.equals(mCo.invoke(drawable));
            } catch (Throwable ignored) {
            }
            if (canOverride) {
                drawable.setColorFilter(filter);
            }
            drawable.draw(canvas);
            if (canOverride) {
                drawable.setColorFilter(null);
            }
            canvas.restore();
        }
    }

    private static View tryCreateStarParticles(Context ctx, int tintColor) {
        try {
            Class<?> spCls = Class.forName("org.telegram.ui.Components.Premium.StarParticlesView");
            Constructor<?> ctor = spCls.getConstructor(Context.class, int.class);
            View sp = (View) ctor.newInstance(ctx, 28);
            sp.setBackgroundColor(Color.TRANSPARENT);
            Field fDr = spCls.getDeclaredField("drawable");
            fDr.setAccessible(true);
            Object dr = fDr.get(sp);
            if (dr != null) {
                setBoolField(dr, "useGradient", false);
                setBoolField(dr, "useBlur", false);
                setBoolField(dr, "forceMaxAlpha", true);
                setBoolField(dr, "checkBounds", true);
                setIntField(dr, "colorKey", -1);
                // Override paint color directly so particles match Epic Blue (#56C2FF)!
                try {
                    Field fColor = dr.getClass().getField("overrideColor");
                    fColor.setInt(dr, tintColor);
                } catch (Throwable ignored) {
                }
                try {
                    Field fPaint = dr.getClass().getField("paint");
                    Object p = fPaint.get(dr);
                    if (p instanceof Paint) {
                        ((Paint) p).setColor(tintColor);
                    }
                } catch (Throwable ignored) {
                }
                Method initM = dr.getClass().getMethod("init");
                initM.invoke(dr);
                // Re-apply color after init() in case init resets it
                try {
                    Field fColor = dr.getClass().getField("color");
                    fColor.setInt(dr, tintColor);
                } catch (Throwable ignored) {
                }
                try {
                    Field fPaint = dr.getClass().getField("paint");
                    Object p = fPaint.get(dr);
                    if (p instanceof Paint) {
                        ((Paint) p).setColorFilter(new PorterDuffColorFilter(tintColor, PorterDuff.Mode.SRC_IN));
                    }
                } catch (Throwable ignored) {
                }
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
     * Clean interactive 3D perspective badge canvas (zero rectangular background artifacts!).
     */
    private static final class Badge3DCanvas extends View {
        private final int account;
        private final long docId;
        private final int accentColor;
        private final int glowColor;
        private final int glowAlpha;
        private final int iconPx;

        private Drawable emojiDrawable;
        private final PorterDuffColorFilter colorFilter;
        private final Camera camera = new Camera();
        private final Matrix matrix = new Matrix();
        private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        private float rotY = 0f;
        private float rotX = 0f;
        private float idlePhase = 0f;
        private float downX = 0f;
        private float downY = 0f;
        private boolean dragging = false;

        private ValueAnimator idleAnim;
        private ValueAnimator springAnim;

        Badge3DCanvas(Context ctx, int account, long docId, int accentColor, int glowColor, float iconDp, int glowAlpha) {
            super(ctx);
            this.account = account;
            this.docId = docId;
            this.accentColor = accentColor;
            this.glowColor = glowColor;
            this.glowAlpha = glowAlpha;
            this.iconPx = YiwayDexBridge.dp(iconDp);
            this.colorFilter = new PorterDuffColorFilter(accentColor, PorterDuff.Mode.SRC_IN);
            setBackgroundColor(Color.TRANSPARENT);
            setWillNotDraw(false);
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
            attachViewQuiet(emojiDrawable, this);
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
                final float targetSpin = (Math.abs(rotY) < 4f && Math.abs(rotX) < 4f) ? 360f : 0f;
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

            // Soft circular aura only (ZERO square box / drawRect!)
            float rad = Math.min(cx, cy) * 0.96f;
            int gA = Color.argb(glowAlpha, Color.red(glowColor), Color.green(glowColor), Color.blue(glowColor));
            int gZ = Color.argb(0, Color.red(glowColor), Color.green(glowColor), Color.blue(glowColor));
            glowPaint.setShader(new RadialGradient(cx, cy, Math.max(1f, rad), gA, gZ, Shader.TileMode.CLAMP));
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
                canvas.drawCircle(0, 0, half * 0.65f, p);
            }
            canvas.restore();
        }
    }
}

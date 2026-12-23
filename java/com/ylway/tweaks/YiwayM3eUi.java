package com.ylway.tweaks;

import android.animation.ValueAnimator;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.OvershootInterpolator;
import android.webkit.ValueCallback;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/**
 * Material Design 3 Expressive helper modeled on hs6 (Header Settings M3eButtonGroupView):
 * - Zero outlines/strokes on cards, buttons, pills, and toggles
 * - Connected cards: 20dp outer top/bottom, 6dp inner corners, 2dp gap
 * - Solid theme accent fills with luminance-contrasted text
 * - Smooth press-scale & pill-morph animations with subtle haptics
 */
public final class YiwayM3eUi {

    private static final int TAG_GROUP_STATE = 0x59570001;
    private static volatile float sAnimScale = 1.0f;

    private YiwayM3eUi() {}

    public static void setAnimationScale(float scale) {
        sAnimScale = Math.max(0.0f, Math.min(2.0f, scale));
    }

    public static float getAnimationScale() {
        return sAnimScale;
    }

    public static long scaleDur(long baseMs) {
        if (sAnimScale <= 0.01f) return 0L;
        return Math.max(1L, Math.round(baseMs * sAnimScale));
    }

    public static int resolveCardSurfaceColor(boolean dark) {
        return YiwayDexBridge.resolveThemeColor(
                "key_windowBackgroundWhite",
                dark ? 0xFF17212B : 0xFFFFFFFF
        );
    }

    public static int resolveSegmentSurfaceColor(boolean dark) {
        int bg = resolveCardSurfaceColor(dark);
        return dark ? blendArgb(bg, 0xFFFFFFFF, 0.14f) : blendArgb(bg, 0xFF000000, 0.105f);
    }

    public static int resolveAccentColor() {
        return YiwayDexBridge.resolveThemeColor("key_windowBackgroundWhiteBlueText", 0xFF3390EC);
    }

    public static int resolveTextPrimary(boolean dark) {
        return YiwayDexBridge.resolveThemeColor(
                "key_windowBackgroundWhiteBlackText",
                dark ? 0xFFFFFFFF : 0xFF1F1F1F
        );
    }

    public static int resolveTextSecondary(boolean dark) {
        return YiwayDexBridge.resolveThemeColor(
                "key_windowBackgroundWhiteGrayText",
                dark ? 0xFF8B98A5 : 0xFF707579
        );
    }

    public static int resolveContrastOnColor(int bgArgb) {
        double lum = Color.red(bgArgb) * 0.299 + Color.green(bgArgb) * 0.587 + Color.blue(bgArgb) * 0.114;
        return lum > 175.0 ? 0xFF111111 : 0xFFFFFFFF;
    }

    public static int blendArgb(int c1, int c2, float ratio) {
        float inv = 1f - ratio;
        int a = Math.round(Color.alpha(c1) * inv + Color.alpha(c2) * ratio);
        int r = Math.round(Color.red(c1) * inv + Color.red(c2) * ratio);
        int g = Math.round(Color.green(c1) * inv + Color.green(c2) * ratio);
        int b = Math.round(Color.blue(c1) * inv + Color.blue(c2) * ratio);
        return Color.argb(a, r, g, b);
    }

    public static void applyM3CardShape(View target, int posInGroup, int groupSize, boolean addRipple) {
        if (target == null) return;
        boolean dark = YiwayDexBridge.isDarkTheme();
        float outer = YiwayDexBridge.dpf(20f);
        float inner = YiwayDexBridge.dpf(6f);
        float topR = (posInGroup <= 0) ? outer : inner;
        float botR = (groupSize <= 1 || posInGroup >= groupSize - 1) ? outer : inner;
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(resolveCardSurfaceColor(dark));
        bg.setCornerRadii(new float[]{topR, topR, topR, topR, botR, botR, botR, botR});
        if (addRipple && Build.VERSION.SDK_INT >= 21) {
            int rippleCol = YiwayDexBridge.resolveThemeColor(
                    "key_listSelector",
                    dark ? 0x24FFFFFF : 0x1A000000
            );
            target.setBackground(new RippleDrawable(ColorStateList.valueOf(rippleCol), bg, bg));
        } else {
            target.setBackground(bg);
        }
    }

    public static void applyPressScale(final View view) {
        if (view == null) return;
        view.setOnTouchListener(new View.OnTouchListener() {
            @Override
            public boolean onTouch(View v, MotionEvent event) {
                int action = event.getActionMasked();
                if (action == MotionEvent.ACTION_DOWN) {
                    v.animate().scaleX(0.975f).scaleY(0.975f).setDuration(scaleDur(80L)).start();
                } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                    v.animate().scaleX(1.0f).scaleY(1.0f).setDuration(scaleDur(130L)).start();
                }
                return false;
            }
        });
    }

    /**
     * Native MD3 pill switch with smooth thumb slide & color morph (zero outline).
     */
    public static View createM3Switch(Context ctx, boolean checked, final ValueCallback<Boolean> onToggle) {
        final boolean[] state = new boolean[]{checked};
        final int w = YiwayDexBridge.dp(50f);
        final int h = YiwayDexBridge.dp(30f);
        final int thumbSizeOff = YiwayDexBridge.dp(18f);
        final int thumbSizeOn = YiwayDexBridge.dp(22f);
        final int pad = YiwayDexBridge.dp(4f);

        final android.widget.FrameLayout track = new android.widget.FrameLayout(ctx);
        final GradientDrawable trackBg = new GradientDrawable();
        trackBg.setShape(GradientDrawable.RECTANGLE);
        trackBg.setCornerRadius(h / 2f);
        track.setBackground(trackBg);

        final View thumb = new View(ctx);
        final GradientDrawable thumbBg = new GradientDrawable();
        thumbBg.setShape(GradientDrawable.OVAL);
        thumb.setBackground(thumbBg);

        android.widget.FrameLayout.LayoutParams tLp = new android.widget.FrameLayout.LayoutParams(thumbSizeOn, thumbSizeOn);
        tLp.gravity = Gravity.CENTER_VERTICAL | Gravity.START;
        track.addView(thumb, tLp);

        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(w, h);
        track.setLayoutParams(lp);

        final Runnable applyInstant = new Runnable() {
            @Override
            public void run() {
                boolean dark = YiwayDexBridge.isDarkTheme();
                int accent = resolveAccentColor();
                int offTrack = resolveSegmentSurfaceColor(dark);
                float p = state[0] ? 1f : 0f;
                applySwitchProgress(trackBg, thumb, thumbBg, p, accent, offTrack, dark, w, thumbSizeOff, thumbSizeOn, pad);
            }
        };
        applyInstant.run();

        track.setTag(state);
        track.setClickable(true);
        track.setFocusable(true);
        track.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                state[0] = !state[0];
                try {
                    v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                } catch (Throwable ignored) {
                }
                final boolean dark = YiwayDexBridge.isDarkTheme();
                final int accent = resolveAccentColor();
                final int offTrack = resolveSegmentSurfaceColor(dark);
                final float from = state[0] ? 0f : 1f;
                final float to = state[0] ? 1f : 0f;
                ValueAnimator anim = ValueAnimator.ofFloat(from, to);
                anim.setDuration(scaleDur(200L));
                anim.setInterpolator(new OvershootInterpolator(1.05f));
                anim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                    @Override
                    public void onAnimationUpdate(ValueAnimator a) {
                        float p = Math.max(0f, Math.min(1f, (Float) a.getAnimatedValue()));
                        applySwitchProgress(trackBg, thumb, thumbBg, p, accent, offTrack, dark, w, thumbSizeOff, thumbSizeOn, pad);
                    }
                });
                anim.start();
                if (onToggle != null) {
                    onToggle.onReceiveValue(state[0]);
                }
            }
        });
        return track;
    }

    private static void applySwitchProgress(
            GradientDrawable trackBg,
            View thumb,
            GradientDrawable thumbBg,
            float p,
            int accent,
            int offTrack,
            boolean dark,
            int w,
            int sizeOff,
            int sizeOn,
            int pad
    ) {
        trackBg.setColor(blendArgb(offTrack, accent, p));
        int thumbOffColor = dark ? 0xFFB0BEC5 : 0xFF707579;
        int thumbOnColor = resolveContrastOnColor(accent);
        thumbBg.setColor(blendArgb(thumbOffColor, thumbOnColor, p));
        float scale = (sizeOff + (sizeOn - sizeOff) * p) / (float) Math.max(1, sizeOn);
        thumb.setScaleX(scale);
        thumb.setScaleY(scale);
        float maxX = w - pad - sizeOn;
        float minX = pad + 2f;
        thumb.setTranslationX(minX + (maxX - minX) * p);
    }

    private static final class GroupState {
        final List<View> itemViews = new ArrayList<>();
        final List<GradientDrawable> backgrounds = new ArrayList<>();
        final List<TextView> titleViews = new ArrayList<>();
        final float[] progress;
        final boolean horizontal;
        int selectedIndex;
        ValueAnimator animator;

        GroupState(int n, int initial, boolean horizontal) {
            this.progress = new float[n];
            this.selectedIndex = Math.max(0, Math.min(Math.max(0, n - 1), initial));
            this.horizontal = horizontal;
            for (int i = 0; i < n; i++) {
                this.progress[i] = (i == this.selectedIndex) ? 1f : 0f;
            }
        }
    }

    public static LinearLayout createConnectedSelector(
            Context ctx,
            String title,
            String subtext,
            String[] labels,
            int initialIdx,
            boolean forceVertical,
            final ValueCallback<Integer> onSelect
    ) {
        int n = labels != null ? labels.length : 0;
        boolean horiz = !forceVertical && n >= 2 && n <= 4;
        if (horiz) {
            for (String s : labels) {
                if (s != null && s.length() > 16) {
                    horiz = false;
                    break;
                }
            }
        }

        final LinearLayout root = new LinearLayout(ctx);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(YiwayDexBridge.dp(16f), YiwayDexBridge.dp(12f), YiwayDexBridge.dp(16f), YiwayDexBridge.dp(12f));

        final boolean dark = YiwayDexBridge.isDarkTheme();
        final int accent = resolveAccentColor();
        final int textPrimary = resolveTextPrimary(dark);
        final int textSecondary = resolveTextSecondary(dark);

        if (title != null && !title.isEmpty()) {
            TextView tv = new TextView(ctx);
            tv.setText(title);
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15.5f);
            tv.setTypeface(Typeface.DEFAULT_BOLD);
            tv.setTextColor(textPrimary);
            root.addView(tv, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        }

        if (subtext != null && !subtext.isEmpty()) {
            TextView sv = new TextView(ctx);
            sv.setText(subtext);
            sv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.5f);
            sv.setTextColor(textSecondary);
            sv.setPadding(0, YiwayDexBridge.dp(2f), 0, 0);
            root.addView(sv, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        }

        final GroupState st = new GroupState(n, initialIdx, horiz);
        root.setTag(TAG_GROUP_STATE, st);

        LinearLayout container = new LinearLayout(ctx);
        container.setOrientation(horiz ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cLp.topMargin = YiwayDexBridge.dp(10f);
        root.addView(container, cLp);

        for (int i = 0; i < n; i++) {
            final int idx = i;
            GradientDrawable bg = new GradientDrawable();
            st.backgrounds.add(bg);

            TextView btn = new TextView(ctx);
            btn.setText(labels[i]);
            btn.setTextSize(TypedValue.COMPLEX_UNIT_DIP, horiz ? (n >= 4 ? 11.8f : 13f) : 13.8f);
            btn.setTypeface(Typeface.DEFAULT_BOLD);
            btn.setGravity(horiz ? Gravity.CENTER : (Gravity.CENTER_VERTICAL | Gravity.START));
            btn.setSingleLine(true);
            btn.setEllipsize(TextUtils.TruncateAt.END);
            btn.setPadding(
                    YiwayDexBridge.dp(horiz ? 8f : 14f),
                    YiwayDexBridge.dp(10f),
                    YiwayDexBridge.dp(horiz ? 8f : 14f),
                    YiwayDexBridge.dp(10f)
            );
            btn.setBackground(bg);
            st.itemViews.add(btn);
            st.titleViews.add(btn);

            LinearLayout.LayoutParams lp = horiz
                    ? new LinearLayout.LayoutParams(0, YiwayDexBridge.dp(40f), 1f)
                    : new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            if (i > 0) {
                if (horiz) lp.leftMargin = YiwayDexBridge.dp(2.5f);
                else lp.topMargin = YiwayDexBridge.dp(2.5f);
            }
            btn.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    if (st.selectedIndex == idx) return;
                    try {
                        v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                    } catch (Throwable ignored) {
                    }
                    final float[] start = st.progress.clone();
                    st.selectedIndex = idx;
                    if (st.animator != null) st.animator.cancel();
                    st.animator = ValueAnimator.ofFloat(0f, 1f);
                    st.animator.setDuration(scaleDur(220L));
                    st.animator.setInterpolator(new OvershootInterpolator(0.9f));
                    st.animator.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                        @Override
                        public void onAnimationUpdate(ValueAnimator a) {
                            float t = (Float) a.getAnimatedValue();
                            for (int j = 0; j < st.progress.length; j++) {
                                float target = (j == idx) ? 1f : 0f;
                                st.progress[j] = Math.max(0f, Math.min(1f, start[j] + (target - start[j]) * t));
                            }
                            applySelectorVisuals(st, accent, textPrimary, dark);
                        }
                    });
                    st.animator.start();
                    if (onSelect != null) {
                        onSelect.onReceiveValue(idx);
                    }
                }
            });
            container.addView(btn, lp);
        }

        applySelectorVisuals(st, accent, textPrimary, dark);
        return root;
    }

    private static void applySelectorVisuals(GroupState st, int accent, int textPrimary, boolean dark) {
        int segBg = resolveSegmentSurfaceColor(dark);
        int onAccent = resolveContrastOnColor(accent);
        float outer = YiwayDexBridge.dpf(20f);
        float inner = YiwayDexBridge.dpf(6f);
        float pill = YiwayDexBridge.dpf(20f);
        int n = st.itemViews.size();

        for (int i = 0; i < n; i++) {
            float p = st.progress[i];
            GradientDrawable bg = st.backgrounds.get(i);
            bg.setColor(blendArgb(segBg, accent, p));
            st.titleViews.get(i).setTextColor(blendArgb(textPrimary, onAccent, p));

            if (st.horizontal) {
                float lBase = (i == 0) ? outer : inner;
                float rBase = (i == n - 1) ? outer : inner;
                float lR = lBase + (pill - lBase) * p;
                float rR = rBase + (pill - rBase) * p;
                bg.setCornerRadii(new float[]{lR, lR, rR, rR, rR, rR, lR, lR});
            } else {
                float tBase = (i == 0) ? outer : inner;
                float bBase = (i == n - 1) ? outer : inner;
                float tR = tBase + (pill - tBase) * p;
                float bR = bBase + (pill - bBase) * p;
                bg.setCornerRadii(new float[]{tR, tR, tR, tR, bR, bR, bR, bR});
            }
        }
    }

    /**
     * Clips a view cleanly to rounded top corners (e.g. 28dp) with flat bottom corners.
     */
    public static void applyTopRoundedClip(View view, float topRadiusDp) {
        if (view == null || Build.VERSION.SDK_INT < 21) return;
        final int rPx = YiwayDexBridge.dp(topRadiusDp);
        view.setOutlineProvider(new android.view.ViewOutlineProvider() {
            @Override
            public void getOutline(View v, android.graphics.Outline outline) {
                outline.setRoundRect(0, 0, v.getWidth(), v.getHeight() + rPx, rPx);
            }
        });
        view.setClipToOutline(true);
    }

    /**
     * Strips exteraGram BottomSheet's default shadowDrawable & padding so a single clean
     * 28dp rounded card renders below a floating semi-transparent drag handle pill.
     */
    public static void stripBottomSheetChrome(Object bottomSheet, int navBarColor) {
        if (bottomSheet == null) return;
        try {
            Class<?> cls = bottomSheet.getClass();
            while (cls != null && !cls.getName().equals("org.telegram.ui.ActionBar.BottomSheet")) {
                cls = cls.getSuperclass();
            }
            if (cls == null) cls = bottomSheet.getClass();
            try {
                java.lang.reflect.Field fShadow = cls.getDeclaredField("shadowDrawable");
                fShadow.setAccessible(true);
                fShadow.set(bottomSheet, new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
            } catch (Throwable ignored) {
            }
            try {
                java.lang.reflect.Field fPadTop = cls.getDeclaredField("backgroundPaddingTop");
                fPadTop.setAccessible(true);
                fPadTop.setInt(bottomSheet, 0);
            } catch (Throwable ignored) {
            }
            try {
                java.lang.reflect.Field fPadLeft = cls.getDeclaredField("backgroundPaddingLeft");
                fPadLeft.setAccessible(true);
                fPadLeft.setInt(bottomSheet, 0);
            } catch (Throwable ignored) {
            }
            try {
                java.lang.reflect.Field fCv = cls.getDeclaredField("containerView");
                fCv.setAccessible(true);
                Object cv = fCv.get(bottomSheet);
                if (cv instanceof ViewGroup) {
                    ViewGroup vg = (ViewGroup) cv;
                    vg.setBackground(null);
                    vg.setPadding(0, 0, 0, 0);
                    vg.setClipChildren(false);
                    vg.setClipToPadding(false);
                }
            } catch (Throwable ignored) {
            }
            try {
                java.lang.reflect.Field fSwipe = cls.getDeclaredField("canDismissWithSwipe");
                fSwipe.setAccessible(true);
                fSwipe.setBoolean(bottomSheet, false);
            } catch (Throwable ignored) {
            }
            try {
                java.lang.reflect.Method mSwipe = cls.getMethod("setCanDismissWithSwipe", boolean.class);
                mSwipe.invoke(bottomSheet, false);
            } catch (Throwable ignored) {
            }
            try {
                java.lang.reflect.Method mOut = cls.getMethod("setCanceledOnTouchOutside", boolean.class);
                mOut.invoke(bottomSheet, true);
            } catch (Throwable ignored) {
            }
            try {
                java.lang.reflect.Method mOut2 = cls.getMethod("setCanDismissWithTouchOutside", boolean.class);
                mOut2.invoke(bottomSheet, true);
            } catch (Throwable ignored) {
            }
            try {
                java.lang.reflect.Method mFix = cls.getMethod("fixNavigationBar", int.class);
                mFix.invoke(bottomSheet, navBarColor);
            } catch (Throwable ignored) {
            }
        } catch (Throwable ignored) {
        }
    }

    /**
     * Allows dismissing the BottomSheet ONLY by dragging the top handle zone downward
     * (never by scrolling inner content downward!).
     */
    public static void attachHandleDragToDismiss(final View handleZone, final View sheetRoot, final Runnable onDismiss) {
        if (handleZone == null || sheetRoot == null) return;
        handleZone.setClickable(true);
        handleZone.setOnTouchListener(new View.OnTouchListener() {
            private float downRawY = 0f;
            private float curDy = 0f;
            private boolean dragging = false;
            private final float thresholdPx = YiwayDexBridge.dpf(88f);

            @Override
            public boolean onTouch(View v, MotionEvent ev) {
                int action = ev.getActionMasked();
                if (action == MotionEvent.ACTION_DOWN) {
                    downRawY = ev.getRawY();
                    curDy = 0f;
                    dragging = true;
                    sheetRoot.animate().cancel();
                    if (v.getParent() != null) {
                        v.getParent().requestDisallowInterceptTouchEvent(true);
                    }
                    return true;
                } else if (action == MotionEvent.ACTION_MOVE && dragging) {
                    float dy = ev.getRawY() - downRawY;
                    curDy = Math.max(0f, dy);
                    sheetRoot.setTranslationY(curDy);
                    return true;
                } else if ((action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) && dragging) {
                    dragging = false;
                    if (curDy >= thresholdPx && onDismiss != null) {
                        sheetRoot.animate()
                                .translationY(Math.max(sheetRoot.getHeight(), YiwayDexBridge.dpf(360f)))
                                .setDuration(scaleDur(180L))
                                .withEndAction(onDismiss)
                                .start();
                    } else {
                        sheetRoot.animate().translationY(0f).setDuration(scaleDur(180L)).start();
                    }
                    return true;
                }
                return false;
            }
        });
    }

    /**
     * M3 Expressive morphing checkbox:
     * - Unchecked: muted rounded square
     * - Checked: spring-morphs into an 8-lobe scalloped M3 Expressive shape with animated checkmark!
     */
    public static View createM3MorphCheckbox(Context ctx, boolean checked, final ValueCallback<Boolean> onToggle) {
        final boolean[] state = new boolean[]{checked};
        final int size = YiwayDexBridge.dp(26f);

        final View cb = new View(ctx) {
            private float p = checked ? 1f : 0f;
            private ValueAnimator anim;
            private final android.graphics.Paint fillPaint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            private final android.graphics.Paint strokePaint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            private final android.graphics.Paint checkPaint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            private final android.graphics.Path path = new android.graphics.Path();

            {
                fillPaint.setStyle(android.graphics.Paint.Style.FILL);
                strokePaint.setStyle(android.graphics.Paint.Style.STROKE);
                strokePaint.setStrokeWidth(YiwayDexBridge.dpf(1.8f));
                checkPaint.setStyle(android.graphics.Paint.Style.STROKE);
                checkPaint.setStrokeWidth(YiwayDexBridge.dpf(2.2f));
                checkPaint.setStrokeCap(android.graphics.Paint.Cap.ROUND);
                checkPaint.setStrokeJoin(android.graphics.Paint.Join.ROUND);
            }

            void setCheckedAnimated(boolean target) {
                if (anim != null) anim.cancel();
                final float from = p;
                final float to = target ? 1f : 0f;
                anim = ValueAnimator.ofFloat(from, to);
                anim.setDuration(scaleDur(260L));
                anim.setInterpolator(new OvershootInterpolator(1.25f));
                anim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                    @Override
                    public void onAnimationUpdate(ValueAnimator a) {
                        p = (Float) a.getAnimatedValue();
                        invalidate();
                    }
                });
                anim.start();
            }

            @Override
            protected void onDraw(android.graphics.Canvas c) {
                super.onDraw(c);
                float pc = Math.max(0f, Math.min(1f, p));
                boolean dark = YiwayDexBridge.isDarkTheme();
                int accent = resolveAccentColor();
                int muted = dark ? 0xFF3E4A56 : 0xFFC5CDD6;
                int onAccent = resolveContrastOnColor(accent);

                float cx = getWidth() / 2f;
                float cy = getHeight() / 2f;
                float baseR = Math.min(cx, cy) - YiwayDexBridge.dpf(2.0f);

                // Morph from rounded square (p=0) to 8-lobe M3 Expressive cookie/squircle (p=1)
                path.reset();
                int steps = 64;
                float amp = YiwayDexBridge.dpf(1.55f) * pc;
                for (int i = 0; i <= steps; i++) {
                    double ang = i * Math.PI * 2.0 / steps;
                    double cos = Math.cos(ang);
                    double sin = Math.sin(ang);
                    // Superellipse interpolation: n=4.5 (rounded square) -> n=2.0 (circle) + 8-lobe scallop
                    double n = 4.5 - 2.5 * pc;
                    double rSq = baseR / Math.pow(Math.pow(Math.abs(cos), n) + Math.pow(Math.abs(sin), n), 1.0 / n);
                    float r = (float) (rSq + Math.sin(ang * 8.0 + pc * 0.4) * amp);
                    float px = cx + (float) cos * r;
                    float py = cy + (float) sin * r;
                    if (i == 0) path.moveTo(px, py);
                    else path.lineTo(px, py);
                }
                path.close();

                c.save();
                float sc = 1.0f + (float) Math.sin(pc * Math.PI) * 0.08f;
                c.scale(sc, sc, cx, cy);
                fillPaint.setColor(blendArgb(Color.TRANSPARENT, accent, pc));
                c.drawPath(path, fillPaint);
                if (pc < 0.99f) {
                    strokePaint.setColor(blendArgb(muted, accent, pc));
                    c.drawPath(path, strokePaint);
                }

                // Animated checkmark drawn progressively when p > 0.25
                if (pc > 0.22f) {
                    float cp = Math.min(1f, (pc - 0.22f) / 0.78f);
                    checkPaint.setColor(Color.argb(Math.round(cp * 255f), Color.red(onAccent), Color.green(onAccent), Color.blue(onAccent)));
                    float x1 = cx - baseR * 0.42f, y1 = cy + baseR * 0.02f;
                    float x2 = cx - baseR * 0.12f, y2 = cy + baseR * 0.34f;
                    float x3 = cx + baseR * 0.44f, y3 = cy - baseR * 0.30f;
                    path.reset();
                    path.moveTo(x1, y1);
                    if (cp < 0.45f) {
                        float t = cp / 0.45f;
                        path.lineTo(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t);
                    } else {
                        float t = (cp - 0.45f) / 0.55f;
                        path.lineTo(x2, y2);
                        path.lineTo(x2 + (x3 - x2) * t, y2 + (y3 - y2) * t);
                    }
                    c.drawPath(path, checkPaint);
                }
                c.restore();
            }

            @Override
            public boolean performClick() {
                state[0] = !state[0];
                try {
                    performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                } catch (Throwable ignored) {
                }
                setCheckedAnimated(state[0]);
                if (onToggle != null) {
                    onToggle.onReceiveValue(state[0]);
                }
                return super.performClick();
            }
        };
        cb.setTag(state);
        cb.setClickable(true);
        cb.setFocusable(true);
        cb.setLayoutParams(new LinearLayout.LayoutParams(size, size));
        return cb;
    }

    /**
     * Optical M3 Expressive split button:
     * - Left pill executes primary action
     * - Right chevron button toggles expandable options & morphs into a circle when open!
     */
    public static LinearLayout createSplitButton(
            Context ctx,
            String primaryLabel,
            final ValueCallback<Boolean> onPrimary,
            final ValueCallback<Boolean> onToggleExpand
    ) {
        final boolean dark = YiwayDexBridge.isDarkTheme();
        final int accent = resolveAccentColor();
        final int onAccent = resolveContrastOnColor(accent);
        final boolean[] expanded = new boolean[]{false};

        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);

        final int h = YiwayDexBridge.dp(48f);
        final float outerR = YiwayDexBridge.dpf(24f);
        final float innerR = YiwayDexBridge.dpf(6f);

        final TextView primaryBtn = new TextView(ctx);
        primaryBtn.setText(primaryLabel);
        primaryBtn.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15f);
        primaryBtn.setTypeface(Typeface.DEFAULT_BOLD);
        primaryBtn.setTextColor(onAccent);
        primaryBtn.setGravity(Gravity.CENTER);
        primaryBtn.setSingleLine(true);
        final GradientDrawable pBg = new GradientDrawable();
        pBg.setColor(accent);
        pBg.setCornerRadii(new float[]{outerR, outerR, innerR, innerR, innerR, innerR, outerR, outerR});
        primaryBtn.setBackground(pBg);
        primaryBtn.setClickable(true);
        applyPressScale(primaryBtn);
        primaryBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try { v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
                if (onPrimary != null) onPrimary.onReceiveValue(true);
            }
        });
        LinearLayout.LayoutParams lpP = new LinearLayout.LayoutParams(0, h, 1f);
        lpP.rightMargin = YiwayDexBridge.dp(2.5f);
        row.addView(primaryBtn, lpP);

        final TextView chevBtn = new TextView(ctx);
        chevBtn.setText("⌄");
        chevBtn.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 22f);
        chevBtn.setTypeface(Typeface.DEFAULT_BOLD);
        chevBtn.setTextColor(onAccent);
        chevBtn.setGravity(Gravity.CENTER);
        chevBtn.setIncludeFontPadding(false);
        final GradientDrawable cBg = new GradientDrawable();
        cBg.setColor(accent);
        cBg.setCornerRadii(new float[]{innerR, innerR, outerR, outerR, outerR, outerR, innerR, innerR});
        chevBtn.setBackground(cBg);
        chevBtn.setClickable(true);
        applyPressScale(chevBtn);
        chevBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                expanded[0] = !expanded[0];
                try { v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
                final float start = expanded[0] ? 0f : 1f;
                final float end = expanded[0] ? 1f : 0f;
                ValueAnimator a = ValueAnimator.ofFloat(start, end);
                a.setDuration(scaleDur(240L));
                a.setInterpolator(new OvershootInterpolator(1.05f));
                a.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                    @Override
                    public void onAnimationUpdate(ValueAnimator anim) {
                        float t = Math.max(0f, Math.min(1f, (Float) anim.getAnimatedValue()));
                        float rL = innerR + (outerR - innerR) * t;
                        cBg.setCornerRadii(new float[]{rL, rL, outerR, outerR, outerR, outerR, rL, rL});
                        chevBtn.setRotation(t * 180f);
                    }
                });
                a.start();
                if (onToggleExpand != null) onToggleExpand.onReceiveValue(expanded[0]);
            }
        });
        row.addView(chevBtn, new LinearLayout.LayoutParams(YiwayDexBridge.dp(50f), h));
        return row;
    }

    /**
     * Smooth gradient transition divider between a rounded header/footer and scrolling content.
     */
    public static View createGradientFade(Context ctx, int solidColor, float heightDp, boolean topToBottom) {
        View v = new View(ctx);
        int transparent = Color.argb(0, Color.red(solidColor), Color.green(solidColor), Color.blue(solidColor));
        GradientDrawable gd = new GradientDrawable(
                topToBottom ? GradientDrawable.Orientation.TOP_BOTTOM : GradientDrawable.Orientation.BOTTOM_TOP,
                new int[]{solidColor, transparent}
        );
        v.setBackground(gd);
        v.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(heightDp)));
        return v;
    }

    /**
     * Shows a pill toast DIRECTLY OVER a BottomSheet/Dialog window so it's never hidden behind it!
     */
    public static void showOverlayToast(Object dialogOrSheet, String message, boolean isError) {
        if (message == null || message.isEmpty()) return;
        try {
            android.view.Window win = null;
            if (dialogOrSheet instanceof android.app.Dialog) {
                win = ((android.app.Dialog) dialogOrSheet).getWindow();
            }
            if (win == null) return;
            final ViewGroup decor = (ViewGroup) win.getDecorView();
            final Context ctx = decor.getContext();
            final TextView tv = new TextView(ctx);
            tv.setText(message);
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5f);
            tv.setTypeface(Typeface.DEFAULT_BOLD);
            int bgCol = isError ? 0xFFE53935 : resolveAccentColor();
            tv.setTextColor(resolveContrastOnColor(bgCol));
            tv.setPadding(YiwayDexBridge.dp(18f), YiwayDexBridge.dp(10f), YiwayDexBridge.dp(18f), YiwayDexBridge.dp(10f));
            GradientDrawable gd = new GradientDrawable();
            gd.setCornerRadius(YiwayDexBridge.dpf(20f));
            gd.setColor(bgCol);
            tv.setBackground(gd);
            if (Build.VERSION.SDK_INT >= 21) {
                tv.setElevation(YiwayDexBridge.dpf(18f));
            }
            android.widget.FrameLayout.LayoutParams lp = new android.widget.FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL
            );
            lp.bottomMargin = YiwayDexBridge.dp(34f);
            tv.setTag("ylway_overlay_toast");
            for (int i = decor.getChildCount() - 1; i >= 0; i--) {
                View ch = decor.getChildAt(i);
                if ("ylway_overlay_toast".equals(ch.getTag())) {
                    try { decor.removeView(ch); } catch (Throwable ignored) {}
                }
            }
            if (Build.VERSION.SDK_INT >= 21) {
                tv.setTranslationZ(YiwayDexBridge.dpf(32f));
            }
            tv.setAlpha(0f);
            tv.setTranslationY(YiwayDexBridge.dpf(18f));
            decor.addView(tv, lp);
            tv.bringToFront();
            tv.animate().alpha(1f).translationY(0f).setDuration(scaleDur(180L)).start();
            tv.postDelayed(new Runnable() {
                @Override
                public void run() {
                    tv.animate().alpha(0f).translationY(YiwayDexBridge.dpf(12f)).setDuration(scaleDur(180L)).withEndAction(new Runnable() {
                        @Override
                        public void run() {
                            try { decor.removeView(tv); } catch (Throwable ignored) {}
                        }
                    }).start();
                }
            }, 2200L);
        } catch (Throwable ignored) {
        }
    }

    /**
     * Pure-Java padding guard replacing Python JNI OnLayoutChangeListener (zero JNI overhead on scroll/layout!).
     */
    public static void enforceListPadding(final View lv, final int topPx, final int botPx) {
        if (lv == null) return;
        lv.setPadding(0, topPx, 0, botPx);
        lv.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
            @Override
            public void onLayoutChange(View v, int l, int t, int r, int b, int ol, int ot, int or_, int ob) {
                if (v.getPaddingTop() != topPx || v.getPaddingBottom() < botPx) {
                    v.setPadding(0, topPx, 0, Math.max(botPx, v.getPaddingBottom()));
                }
            }
        });
    }

    private static void applySheetTopRadius(View sheetContainer, float radiusDp) {
        if (sheetContainer == null) return;
        float r = YiwayDexBridge.dpf(radiusDp);
        android.graphics.drawable.Drawable bg = sheetContainer.getBackground();
        if (bg instanceof GradientDrawable) {
            ((GradientDrawable) bg).setCornerRadii(new float[]{r, r, r, r, 0f, 0f, 0f, 0f});
        }
        applyTopRoundedClip(sheetContainer, radiusDp);
    }

    /**
     * True 3-state hardware-accelerated BottomSheet drag controller:
     * - PEEK: min(contentHeight, 70% screen) with 28dp top corners & visible handleZone
     * - EXPANDED: 100% screen height, handleZone GONE, header padded under status bar, top corners flattened to 0dp
     * - DISMISSED: closed
     *
     * Separate thresholds per state:
     * - From PEEK:
     *   - up (dy < -42dp || (velY < -750dp/s && dy < -20dp)) -> EXPANDED
     *   - down (dy > 75dp || (velY > 750dp/s && dy > 24dp)) -> DISMISSED
     * - From EXPANDED:
     *   - strong/fast down ((velY > 1800dp/s && dy > 120dp) || dy > 55% screenH) -> DISMISSED immediately
     *   - normal down (dy > 48dp) -> PEEK
     *
     * Unified listener attached to both dragTarget and handleZone (zero conflicts, zero requestLayout during drag).
     */
    public static void attachTwoStageSheetDrag(
            final View dragTarget,
            final View sheetContainer,
            final View handleZone,
            final int statusBarTopPx,
            final int baseHdrTopPx,
            final int peekHeightPx,
            final int fullHeightPx,
            final Runnable onDismiss
    ) {
        if (dragTarget == null || sheetContainer == null) return;
        final boolean[] isFull = new boolean[]{false};
        final android.view.animation.DecelerateInterpolator decel = new android.view.animation.DecelerateInterpolator(2.0f);
        final int screenH = Math.max(fullHeightPx, dragTarget.getResources().getDisplayMetrics().heightPixels);

        final View.OnTouchListener unifiedTouch = new View.OnTouchListener() {
            private float downRawY = 0f;
            private android.view.VelocityTracker vt;
            private boolean dragging = false;

            private void applyFullscreenState(boolean full) {
                isFull[0] = full;
                sheetContainer.animate().cancel();
                sheetContainer.setTranslationY(0f);
                ViewGroup.LayoutParams lp = sheetContainer.getLayoutParams();
                if (lp != null) {
                    lp.height = full ? fullHeightPx : peekHeightPx;
                    sheetContainer.setLayoutParams(lp);
                }
                if (handleZone != null) {
                    handleZone.setVisibility(full ? View.GONE : View.VISIBLE);
                    handleZone.setAlpha(full ? 0f : 1f);
                }
                View outer = (sheetContainer.getParent() instanceof View) ? (View) sheetContainer.getParent() : null;
                if (outer != null) {
                    outer.setPadding(0, full ? 0 : YiwayDexBridge.dp(26f), 0, 0);
                }
                dragTarget.setPadding(
                        dragTarget.getPaddingLeft(),
                        full ? (baseHdrTopPx + statusBarTopPx) : baseHdrTopPx,
                        dragTarget.getPaddingRight(),
                        dragTarget.getPaddingBottom()
                );
                // Flatten top corners cleanly in EXPANDED (0dp) and restore in PEEK (28dp)
                applySheetTopRadius(sheetContainer, full ? 0f : 28f);
            }

            @Override
            public boolean onTouch(View v, MotionEvent ev) {
                int action = ev.getActionMasked();
                if (action == MotionEvent.ACTION_DOWN) {
                    downRawY = ev.getRawY();
                    dragging = true;
                    if (vt != null) vt.recycle();
                    vt = android.view.VelocityTracker.obtain();
                    MotionEvent rawEv = MotionEvent.obtain(ev);
                    rawEv.setLocation(ev.getRawX(), ev.getRawY());
                    vt.addMovement(rawEv);
                    rawEv.recycle();
                    sheetContainer.animate().cancel();
                    if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(true);
                    return true;
                } else if (action == MotionEvent.ACTION_MOVE && dragging) {
                    if (vt != null) {
                        MotionEvent rawEv = MotionEvent.obtain(ev);
                        rawEv.setLocation(ev.getRawX(), ev.getRawY());
                        vt.addMovement(rawEv);
                        rawEv.recycle();
                    }
                    float dy = ev.getRawY() - downRawY;
                    // Strictly hardware translationY during ACTION_MOVE (ZERO requestLayout!)
                    if (dy < 0f && !isFull[0]) {
                        sheetContainer.setTranslationY(Math.max(-YiwayDexBridge.dpf(180f), dy * 0.65f));
                    } else if (dy > 0f) {
                        sheetContainer.setTranslationY(dy);
                    } else {
                        sheetContainer.setTranslationY(0f);
                    }
                    return true;
                } else if ((action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) && dragging) {
                    dragging = false;
                    float dy = ev.getRawY() - downRawY;
                    float velY = 0f;
                    if (vt != null) {
                        vt.computeCurrentVelocity(1000);
                        velY = vt.getYVelocity();
                        vt.recycle();
                        vt = null;
                    }
                    long dClose = scaleDur(190L);
                    long dSnap = scaleDur(200L);

                    if (!isFull[0]) {
                        // State: PEEK
                        boolean goDismiss = (dy > YiwayDexBridge.dpf(75f))
                                || (velY > YiwayDexBridge.dpf(750f) && dy > YiwayDexBridge.dpf(24f));
                        boolean goExpand = (dy < -YiwayDexBridge.dpf(42f))
                                || (velY < -YiwayDexBridge.dpf(750f) && dy < -YiwayDexBridge.dpf(20f));
                        if (goDismiss) {
                            sheetContainer.animate()
                                    .translationY(Math.max(sheetContainer.getHeight(), YiwayDexBridge.dpf(500f)))
                                    .setDuration(dClose)
                                    .setInterpolator(decel)
                                    .withEndAction(onDismiss)
                                    .start();
                        } else if (goExpand) {
                            applyFullscreenState(true);
                        } else {
                            sheetContainer.animate().translationY(0f).setDuration(dSnap).setInterpolator(decel).start();
                        }
                    } else {
                        // State: EXPANDED
                        boolean directDismiss = (velY > YiwayDexBridge.dpf(1800f) && dy > YiwayDexBridge.dpf(120f))
                                || (dy > screenH * 0.55f);
                        if (directDismiss) {
                            sheetContainer.animate()
                                    .translationY(Math.max(screenH, YiwayDexBridge.dpf(700f)))
                                    .setDuration(dClose)
                                    .setInterpolator(decel)
                                    .withEndAction(onDismiss)
                                    .start();
                        } else if (dy > YiwayDexBridge.dpf(48f)) {
                            applyFullscreenState(false);
                        } else {
                            sheetContainer.animate().translationY(0f).setDuration(dSnap).setInterpolator(decel).start();
                        }
                    }
                    return true;
                }
                return false;
            }
        };

        dragTarget.setClickable(true);
        dragTarget.setOnTouchListener(unifiedTouch);
        if (handleZone != null) {
            handleZone.setClickable(true);
            handleZone.setOnTouchListener(unifiedTouch);
        }
    }

    // Legacy 5-arg overload kept for safety if any cached module calls it
    public static void attachTwoStageSheetDrag(
            final View dragTarget,
            final View sheetContainer,
            final int peekHeightPx,
            final int fullHeightPx,
            final Runnable onDismiss
    ) {
        attachTwoStageSheetDrag(dragTarget, sheetContainer, null, 0, dragTarget != null ? dragTarget.getPaddingTop() : 0, peekHeightPx, fullHeightPx, onDismiss);
    }

    /**
     * Controllable M3 Expressive wavy circular progress indicator (determinate during pull, spinning while refreshing).
     */
    public static final class WavyProgressView extends View {
        private float phase = 0f;
        private float progress = 1f;
        private boolean indeterminate = true;
        private int color;
        private ValueAnimator spinAnim;
        private final android.graphics.Paint trackP = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.Paint arcP = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.Path wavePath = new android.graphics.Path();
        private final android.graphics.RectF oval = new android.graphics.RectF();

        public WavyProgressView(Context ctx, int accentColor) {
            super(ctx);
            this.color = accentColor;
            trackP.setStyle(android.graphics.Paint.Style.STROKE);
            trackP.setStrokeWidth(YiwayDexBridge.dpf(3.2f));
            trackP.setStrokeCap(android.graphics.Paint.Cap.ROUND);
            arcP.setStyle(android.graphics.Paint.Style.STROKE);
            arcP.setStrokeWidth(YiwayDexBridge.dpf(3.8f));
            arcP.setStrokeCap(android.graphics.Paint.Cap.ROUND);
        }

        public void setAccentColor(int c) {
            this.color = c;
            invalidate();
        }

        public void setProgress(float p) {
            this.progress = Math.max(0f, Math.min(1f, p));
            invalidate();
        }

        public void setPhase(float rad) {
            this.phase = rad;
            invalidate();
        }

        public void setIndeterminate(boolean ind) {
            if (this.indeterminate == ind) return;
            this.indeterminate = ind;
            if (ind) startSpin();
            else stopSpin();
            invalidate();
        }

        private void startSpin() {
            if (spinAnim != null) return;
            spinAnim = ValueAnimator.ofFloat(0f, (float) (Math.PI * 2.0));
            spinAnim.setDuration(1250L);
            spinAnim.setRepeatCount(ValueAnimator.INFINITE);
            spinAnim.setInterpolator(new android.view.animation.LinearInterpolator());
            spinAnim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                @Override
                public void onAnimationUpdate(ValueAnimator a) {
                    phase = (Float) a.getAnimatedValue();
                    invalidate();
                }
            });
            spinAnim.start();
        }

        private void stopSpin() {
            if (spinAnim != null) {
                spinAnim.cancel();
                spinAnim = null;
            }
        }

        @Override
        protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            if (indeterminate) startSpin();
        }

        @Override
        protected void onDetachedFromWindow() {
            stopSpin();
            super.onDetachedFromWindow();
        }

        @Override
        protected void onVisibilityChanged(View changedView, int visibility) {
            super.onVisibilityChanged(changedView, visibility);
            if (visibility != View.VISIBLE) {
                stopSpin();
            } else if (indeterminate) {
                startSpin();
            }
        }

        @Override
        protected void onDraw(android.graphics.Canvas c) {
            super.onDraw(c);
            float cx = getWidth() / 2f;
            float cy = getHeight() / 2f;
            float r = Math.min(cx, cy) - YiwayDexBridge.dpf(4.5f);
            if (r <= 2f) return;

            int bgTrack = Color.argb(65, Color.red(color), Color.green(color), Color.blue(color));
            trackP.setColor(bgTrack);
            arcP.setColor(color);

            oval.set(cx - r, cy - r, cx + r, cy + r);
            float startAng = (float) Math.toDegrees(phase) - 90f;
            float sweepDeg = (indeterminate ? 230f : (25f + 225f * progress));
            float gapTrackStart = startAng + sweepDeg + 18f;
            float gapTrackSweep = Math.max(0f, 360f - sweepDeg - 36f);
            if (gapTrackSweep > 4f) {
                c.drawArc(oval, gapTrackStart, gapTrackSweep, false, trackP);
            }

            wavePath.reset();
            int steps = 56;
            float amp = YiwayDexBridge.dpf(1.9f) * (indeterminate ? 1f : Math.max(0.25f, progress));
            for (int i = 0; i <= steps; i++) {
                double deg = startAng + (sweepDeg * i / (float) steps);
                double rad = Math.toRadians(deg);
                float wr = r + (float) Math.sin(rad * 10.0 - phase * 2.0) * amp;
                float px = cx + (float) Math.cos(rad) * wr;
                float py = cy + (float) Math.sin(rad) * wr;
                if (i == 0) wavePath.moveTo(px, py);
                else wavePath.lineTo(px, py);
            }
            c.drawPath(wavePath, arcP);
        }
    }

    /**
     * Drawable for the bottom Action Dock with exact mirror top-corner geometry:
     * - cornerMode = -1f -> concave 28dp cutouts on top-left & top-right (perfect lock-and-key seam for top drawer's convex 28dp bottom corners!)
     * - cornerMode =  0f -> flat top edge
     * - cornerMode = +1f -> convex 28dp rounded top corners (when Catalog sheet rises over the list!)
     * Zero strokes, zero allocations in draw().
     */
    public static final class MorphTopDockDrawable extends android.graphics.drawable.Drawable {
        private final android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.Path path = new android.graphics.Path();
        private final android.graphics.RectF arcRect = new android.graphics.RectF();
        private final float maxRadiusPx;
        private float cornerMode = -1f; // -1=concave, +1=convex

        public MorphTopDockDrawable(int color, float radiusDp) {
            paint.setColor(color);
            paint.setStyle(android.graphics.Paint.Style.FILL);
            maxRadiusPx = YiwayDexBridge.dpf(radiusDp);
        }

        public void setColor(int color) {
            paint.setColor(color);
            invalidateSelf();
        }

        public void setCornerMode(float mode) {
            float clamped = Math.max(-1f, Math.min(1f, mode));
            if (Math.abs(clamped - cornerMode) < 0.001f) return;
            cornerMode = clamped;
            invalidateSelf();
        }

        public float getCornerMode() {
            return cornerMode;
        }

        @Override
        public void draw(android.graphics.Canvas canvas) {
            android.graphics.Rect b = getBounds();
            float w = b.width();
            float h = b.height();
            if (w <= 0f || h <= 0f) return;
            float r = Math.min(maxRadiusPx, Math.min(w * 0.45f, h * 0.8f));
            path.reset();
            if (cornerMode <= -0.001f) {
                // Exact quarter-circle concave cutouts matching convex 28dp bottom corners (lock-and-key seam)
                float rc = r * (-cornerMode);
                path.moveTo(0f, 0f);
                arcRect.set(0f, -rc, 2f * rc, rc);
                path.arcTo(arcRect, 180f, -90f, false);
                path.lineTo(w - rc, rc);
                arcRect.set(w - 2f * rc, -rc, w, rc);
                path.arcTo(arcRect, 90f, -90f, false);
                path.lineTo(w, h);
                path.lineTo(0f, h);
                path.close();
            } else if (cornerMode >= 0.001f) {
                // Exact quarter-circle convex top rounded corners
                float rc = r * cornerMode;
                path.moveTo(0f, rc);
                arcRect.set(0f, 0f, 2f * rc, 2f * rc);
                path.arcTo(arcRect, 180f, 90f, false);
                path.lineTo(w - rc, 0f);
                arcRect.set(w - 2f * rc, 0f, w, 2f * rc);
                path.arcTo(arcRect, 270f, 90f, false);
                path.lineTo(w, h);
                path.lineTo(0f, h);
                path.close();
            } else {
                path.addRect(0f, 0f, w, h, android.graphics.Path.Direction.CW);
            }
            canvas.drawPath(path, paint);
        }

        @Override
        public void setAlpha(int alpha) {
            paint.setAlpha(alpha);
            invalidateSelf();
        }

        @Override
        public void setColorFilter(android.graphics.ColorFilter colorFilter) {
            paint.setColorFilter(colorFilter);
            invalidateSelf();
        }

        @Override
        public int getOpacity() {
            return android.graphics.PixelFormat.TRANSLUCENT;
        }
    }

    public static MorphTopDockDrawable createMorphTopDockDrawable(int color, float radiusDp, float initialMode) {
        MorphTopDockDrawable d = new MorphTopDockDrawable(color, radiusDp);
        d.setCornerMode(initialMode);
        return d;
    }

    public static void setMorphTopDockMode(android.graphics.drawable.Drawable d, float mode) {
        if (d instanceof MorphTopDockDrawable) {
            ((MorphTopDockDrawable) d).setCornerMode(mode);
        }
    }

    public static View createDualDrawerHandleTouchTarget(
            final View handle,
            final ValueCallback<Float> onDeltaY,
            final ValueCallback<Float> onReleaseVelY,
            final Runnable onTap
    ) {
        if (handle == null) return null;
        final int touchSlop = android.view.ViewConfiguration.get(handle.getContext()).getScaledTouchSlop();
        handle.setClickable(true);
        handle.setOnTouchListener(new View.OnTouchListener() {
            private float downRawY = 0f;
            private boolean dragged = false;
            private android.view.VelocityTracker vt;

            @Override
            public boolean onTouch(View v, MotionEvent ev) {
                int action = ev.getActionMasked();
                if (action == MotionEvent.ACTION_DOWN) {
                    downRawY = ev.getRawY();
                    dragged = false;
                    if (vt != null) vt.recycle();
                    vt = android.view.VelocityTracker.obtain();
                    MotionEvent raw = MotionEvent.obtain(ev);
                    raw.setLocation(ev.getRawX(), ev.getRawY());
                    vt.addMovement(raw);
                    raw.recycle();
                    if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(true);
                    return true;
                } else if (action == MotionEvent.ACTION_MOVE) {
                    float dy = ev.getRawY() - downRawY;
                    if (vt != null) {
                        MotionEvent raw = MotionEvent.obtain(ev);
                        raw.setLocation(ev.getRawX(), ev.getRawY());
                        vt.addMovement(raw);
                        raw.recycle();
                    }
                    if (!dragged && Math.abs(dy) > touchSlop) {
                        dragged = true;
                    }
                    if (dragged && onDeltaY != null) {
                        onDeltaY.onReceiveValue(dy);
                    }
                    return true;
                } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                    float velY = 0f;
                    if (vt != null) {
                        vt.computeCurrentVelocity(1000);
                        velY = vt.getYVelocity();
                        vt.recycle();
                        vt = null;
                    }
                    if (!dragged) {
                        if (action == MotionEvent.ACTION_UP && onTap != null) {
                            onTap.run();
                        }
                    } else if (onReleaseVelY != null) {
                        onReleaseVelY.onReceiveValue(velY);
                    }
                    return true;
                }
                return false;
            }
        });
        return handle;
    }

    /**
     * Lightweight hardware-accelerated overscroll container:
     * - Top Pull-to-Refresh with M3 Expressive WavyProgressView (Catalog tab only).
     * - Bottom overscroll: ONLY the convex-28dp accent "End" pill (ZERO bottom spinner, View.GONE when idle).
     * - Smooth pure translationY physics with DecelerateInterpolator (ZERO requestLayout() calls during drag!).
     */
    public static final class ElasticOverscrollLayout extends android.widget.FrameLayout {
        private final View scrollChild;
        private boolean topEnabled;
        private boolean bottomEnabled = true;
        private boolean refreshing = false;
        private final ValueCallback<Boolean> onPullRefresh;
        private final WavyProgressView topWheel;
        private final android.widget.FrameLayout.LayoutParams topWheelLp;
        private final TextView topPill;
        private final android.widget.FrameLayout.LayoutParams topPillLp;
        private final TextView endPill;
        private final android.widget.FrameLayout.LayoutParams endLp;
        private final android.view.animation.DecelerateInterpolator decel = new android.view.animation.DecelerateInterpolator(2.0f);

        private String topActionLabel = "";
        private ValueCallback<Boolean> onTopAction = null;
        private ValueCallback<Boolean> onBottomAction = null;
        private int topInsetPx = 0;

        private float downY = 0f;
        private float downX = 0f;
        private int activeDir = 0; // 0=none, 1=pull down top, -1=pull up bottom
        private float currentOffset = 0f;
        private float lastRawDy = 0f;
        private boolean crossedTop = false;
        private boolean crossedTop2 = false;
        private boolean crossedBottom = false;
        private final int touchSlop;
        private ValueAnimator springAnim;

        public ElasticOverscrollLayout(
                Context ctx,
                View child,
                boolean enablePullTop,
                int accent,
                int surface,
                ValueCallback<Boolean> onRefresh
        ) {
            super(ctx);
            this.scrollChild = child;
            this.topEnabled = enablePullTop;
            this.onPullRefresh = onRefresh;
            this.touchSlop = android.view.ViewConfiguration.get(ctx).getScaledTouchSlop();
            setClipChildren(true);
            setClipToPadding(true);

            addView(child, new android.widget.FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT
            ));

            // Top pull-to-refresh wavy spinner (stage 1)
            int sz = YiwayDexBridge.dp(40f);
            topWheel = new WavyProgressView(ctx, accent);
            topWheel.setIndeterminate(false);
            topWheel.setProgress(0f);
            GradientDrawable twBg = new GradientDrawable();
            twBg.setShape(GradientDrawable.OVAL);
            twBg.setColor(surface);
            topWheel.setBackground(twBg);
            topWheel.setPadding(YiwayDexBridge.dp(3f), YiwayDexBridge.dp(3f), YiwayDexBridge.dp(3f), YiwayDexBridge.dp(3f));
            if (Build.VERSION.SDK_INT >= 21) topWheel.setElevation(YiwayDexBridge.dpf(6f));
            topWheel.setAlpha(0f);
            topWheel.setVisibility(View.GONE);
            topWheel.setTranslationY(-YiwayDexBridge.dpf(56f));
            topWheelLp = new android.widget.FrameLayout.LayoutParams(
                    sz, sz, Gravity.TOP | Gravity.CENTER_HORIZONTAL
            );
            addView(topWheel, topWheelLp);

            // Top accent action pill (stage 2 or ceiling, convex 28dp bottom corners)
            float r28 = YiwayDexBridge.dpf(28f);
            topPill = new TextView(ctx);
            topPill.setText("");
            topPill.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.5f);
            topPill.setTypeface(Typeface.DEFAULT_BOLD);
            topPill.setTextColor(resolveContrastOnColor(accent));
            topPill.setGravity(Gravity.CENTER);
            topPill.setPadding(YiwayDexBridge.dp(28f), YiwayDexBridge.dp(10f), YiwayDexBridge.dp(28f), YiwayDexBridge.dp(9f));
            GradientDrawable tpBg = new GradientDrawable();
            tpBg.setColor(accent);
            tpBg.setCornerRadii(new float[]{0f, 0f, 0f, 0f, r28, r28, r28, r28});
            topPill.setBackground(tpBg);
            topPill.setAlpha(0f);
            topPill.setVisibility(View.GONE);
            topPill.setTranslationY(-YiwayDexBridge.dpf(52f));
            topPillLp = new android.widget.FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                    Gravity.TOP | Gravity.CENTER_HORIZONTAL
            );
            addView(topPill, topPillLp);

            // Bottom accent pill with CONVEX 28dp top corners (NO spinner, GONE when idle!)
            endPill = new TextView(ctx);
            endPill.setText("End");
            endPill.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.5f);
            endPill.setTypeface(Typeface.DEFAULT_BOLD);
            endPill.setTextColor(resolveContrastOnColor(accent));
            endPill.setGravity(Gravity.CENTER);
            endPill.setPadding(YiwayDexBridge.dp(28f), YiwayDexBridge.dp(9f), YiwayDexBridge.dp(28f), YiwayDexBridge.dp(10f));
            GradientDrawable epBg = new GradientDrawable();
            epBg.setColor(accent);
            epBg.setCornerRadii(new float[]{r28, r28, r28, r28, 0f, 0f, 0f, 0f});
            endPill.setBackground(epBg);
            endPill.setAlpha(0f);
            endPill.setVisibility(View.GONE);
            endPill.setTranslationY(YiwayDexBridge.dpf(52f));
            endLp = new android.widget.FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                    Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL
            );
            addView(endPill, endLp);
        }

        private boolean hasTopAction() {
            return topActionLabel != null && !topActionLabel.isEmpty();
        }

        public void setTopEnabled(boolean enabled) {
            this.topEnabled = enabled;
            if (!enabled && refreshing) {
                finishRefresh();
            }
        }

        public void setTopAction(String label, ValueCallback<Boolean> action) {
            this.topActionLabel = label != null ? label : "";
            this.onTopAction = action;
            topPill.setText(this.topActionLabel);
        }

        public void setBottomAction(String label, ValueCallback<Boolean> action) {
            if (label != null && !label.isEmpty()) {
                endPill.setText(label);
            }
            this.onBottomAction = action;
        }

        public void setTopInsetPx(int px) {
            this.topInsetPx = Math.max(0, px);
            topPillLp.topMargin = this.topInsetPx;
            topWheelLp.topMargin = this.topInsetPx;
            topPill.setLayoutParams(topPillLp);
            topWheel.setLayoutParams(topWheelLp);
        }

        public void setBottomEnabled(boolean enabled) {
            this.bottomEnabled = enabled;
            if (!enabled && activeDir == -1) {
                activeDir = 0;
                endPill.setVisibility(View.GONE);
                endPill.setAlpha(0f);
                scrollChild.setTranslationY(0f);
            }
        }

        public void setBottomInsetPx(int px) {
            endLp.bottomMargin = Math.max(0, px);
            endPill.setLayoutParams(endLp);
        }

        public void finishRefresh() {
            refreshing = false;
            topWheel.setIndeterminate(false);
            animateToRest();
        }

        private void applyAccentToPill(TextView pill) {
            int liveAcc = resolveAccentColor();
            if (pill.getBackground() instanceof GradientDrawable) {
                ((GradientDrawable) pill.getBackground()).setColor(liveAcc);
            }
            pill.setTextColor(resolveContrastOnColor(liveAcc));
        }

        private float damp(float raw, float maxPx) {
            float a = Math.abs(raw);
            return Math.signum(raw) * maxPx * (1f - 1f / (a / (maxPx * 1.5f) + 1f));
        }

        @Override
        public boolean onInterceptTouchEvent(MotionEvent ev) {
            int action = ev.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                if (springAnim != null) {
                    springAnim.cancel();
                    springAnim = null;
                }
                downY = ev.getY();
                downX = ev.getX();
                activeDir = 0;
                crossedTop = false;
                crossedTop2 = false;
                crossedBottom = false;
                return false;
            }
            if (action == MotionEvent.ACTION_MOVE) {
                if (activeDir != 0) return true;
                float dy = ev.getY() - downY;
                float dx = ev.getX() - downX;
                if (Math.abs(dy) <= touchSlop || Math.abs(dy) < Math.abs(dx) * 1.15f) {
                    return false;
                }
                if (dy > 0f && (topEnabled || hasTopAction()) && !refreshing && !scrollChild.canScrollVertically(-1)) {
                    activeDir = 1;
                    downY = ev.getY();
                    if (topEnabled) {
                        topWheel.setScaleX(1f);
                        topWheel.setScaleY(1f);
                        topWheel.setVisibility(View.VISIBLE);
                    }
                    if (hasTopAction()) {
                        applyAccentToPill(topPill);
                        topPill.setVisibility(View.VISIBLE);
                        topPill.setAlpha(0f);
                        topPill.setTranslationY(-YiwayDexBridge.dpf(52f));
                    }
                    if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(true);
                    return true;
                }
                if (dy < 0f && bottomEnabled && !scrollChild.canScrollVertically(1)) {
                    activeDir = -1;
                    downY = ev.getY();
                    applyAccentToPill(endPill);
                    endPill.setVisibility(View.VISIBLE);
                    if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(true);
                    return true;
                }
            }
            return false;
        }

        @Override
        public boolean onTouchEvent(MotionEvent ev) {
            int action = ev.getActionMasked();
            if (activeDir == 0) {
                return super.onTouchEvent(ev);
            }
            if (action == MotionEvent.ACTION_MOVE) {
                float dy = ev.getY() - downY;
                if (activeDir == 1) {
                    float rawDy = Math.max(0f, dy);
                    lastRawDy = rawDy;
                    float d = damp(rawDy, YiwayDexBridge.dpf(120f));
                    currentOffset = d;
                    applyTopVisual(rawDy, d);
                } else {
                    float rawUpDy = Math.max(0f, -dy);
                    lastRawDy = rawUpDy;
                    float d = damp(rawUpDy, YiwayDexBridge.dpf(96f));
                    currentOffset = -d;
                    applyBottomVisual(rawUpDy, d);
                }
                return true;
            }
            if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                int dir = activeDir;
                float raw = lastRawDy;
                activeDir = 0;
                lastRawDy = 0f;
                float thresh1 = YiwayDexBridge.dpf(60f);
                float thresh2 = topEnabled ? YiwayDexBridge.dpf(135f) : YiwayDexBridge.dpf(75f);
                float botThresh = YiwayDexBridge.dpf(85f);
                if (dir == 1 && action == MotionEvent.ACTION_UP) {
                    if (hasTopAction() && raw >= thresh2) {
                        if (onTopAction != null) {
                            onTopAction.onReceiveValue(true);
                        }
                        animateToRest();
                    } else if (topEnabled && raw >= thresh1) {
                        refreshing = true;
                        topWheel.setVisibility(View.VISIBLE);
                        topWheel.setScaleX(1f);
                        topWheel.setScaleY(1f);
                        topWheel.setIndeterminate(true);
                        topPill.animate().alpha(0f).translationY(-YiwayDexBridge.dpf(52f)).setDuration(scaleDur(160L)).start();
                        scrollChild.animate().translationY(YiwayDexBridge.dpf(54f)).setDuration(scaleDur(180L)).setInterpolator(decel).start();
                        topWheel.animate().translationY(YiwayDexBridge.dpf(14f)).alpha(1f).setDuration(scaleDur(180L)).setInterpolator(decel).start();
                        if (onPullRefresh != null) onPullRefresh.onReceiveValue(true);
                        postDelayed(new Runnable() {
                            @Override
                            public void run() {
                                if (refreshing) finishRefresh();
                            }
                        }, 9000L);
                    } else {
                        animateToRest();
                    }
                } else if (dir == -1 && action == MotionEvent.ACTION_UP && onBottomAction != null && raw >= botThresh) {
                    onBottomAction.onReceiveValue(true);
                    animateToRest();
                } else {
                    animateToRest();
                }
                return true;
            }
            return true;
        }

        private void applyTopVisual(float rawDy, float dampedDist) {
            float thresh1 = YiwayDexBridge.dpf(60f);
            float thresh2 = topEnabled ? YiwayDexBridge.dpf(135f) : YiwayDexBridge.dpf(75f);
            scrollChild.setTranslationY(dampedDist * 0.65f);
            if (!topEnabled && hasTopAction()) {
                float p = Math.max(0f, Math.min(1f, (rawDy - YiwayDexBridge.dpf(12f)) / (thresh2 - YiwayDexBridge.dpf(12f))));
                topPill.setAlpha(p);
                topPill.setTranslationY(-YiwayDexBridge.dpf(42f) * (1f - p));
                if (p >= 0.95f && !crossedTop2) {
                    crossedTop2 = true;
                    try { performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
                } else if (p < 0.65f) {
                    crossedTop2 = false;
                }
                return;
            }

            float p1 = Math.max(0f, Math.min(1f, rawDy / thresh1));
            boolean inStage2 = hasTopAction() && rawDy >= thresh2;
            if (inStage2) {
                float p2 = Math.max(0f, Math.min(1f, (rawDy - thresh2) / YiwayDexBridge.dpf(28f)));
                topWheel.setAlpha(Math.max(0f, 1f - p2 * 1.4f));
                float sc = Math.max(0.7f, 1f - 0.3f * p2);
                topWheel.setScaleX(sc);
                topWheel.setScaleY(sc);
                topPill.setAlpha(Math.min(1f, 0.4f + p2 * 0.6f));
                topPill.setTranslationY(-YiwayDexBridge.dpf(36f) * (1f - p2));
                if (!crossedTop2) {
                    crossedTop2 = true;
                    try { performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
                }
            } else {
                crossedTop2 = false;
                topPill.setAlpha(0f);
                topPill.setTranslationY(-YiwayDexBridge.dpf(52f));
                topWheel.setScaleX(1f);
                topWheel.setScaleY(1f);
                topWheel.setTranslationY(-YiwayDexBridge.dpf(44f) + Math.min(dampedDist, YiwayDexBridge.dpf(86f)) * 0.78f);
                topWheel.setAlpha(Math.min(1f, p1 * 1.4f));
                topWheel.setProgress(p1);
                topWheel.setPhase(p1 * (float) (Math.PI * 1.6));
                if (p1 >= 1f && !crossedTop) {
                    crossedTop = true;
                    try { performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
                } else if (p1 < 0.85f) {
                    crossedTop = false;
                }
            }
        }

        private void applyBottomVisual(float rawUpDy, float dampedUpDist) {
            float botThresh = YiwayDexBridge.dpf(85f);
            scrollChild.setTranslationY(-dampedUpDist);
            float pShow = Math.max(0f, Math.min(1f, (rawUpDy - YiwayDexBridge.dpf(12f)) / (botThresh - YiwayDexBridge.dpf(12f))));
            endPill.setAlpha(pShow);
            endPill.setTranslationY(YiwayDexBridge.dpf(42f) * (1f - pShow));
            if (pShow >= 0.95f && !crossedBottom) {
                crossedBottom = true;
                try { performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
            } else if (pShow < 0.6f) {
                crossedBottom = false;
            }
        }

        private void animateToRest() {
            if (springAnim != null) springAnim.cancel();
            currentOffset = 0f;
            scrollChild.animate().translationY(0f).setDuration(scaleDur(220L)).setInterpolator(decel).start();
            endPill.animate().alpha(0f).translationY(YiwayDexBridge.dpf(52f)).setDuration(scaleDur(200L)).setInterpolator(decel)
                    .withEndAction(new Runnable() {
                        @Override
                        public void run() {
                            if (activeDir != -1) endPill.setVisibility(View.GONE);
                        }
                    }).start();
            topPill.animate().alpha(0f).translationY(-YiwayDexBridge.dpf(52f)).setDuration(scaleDur(200L)).setInterpolator(decel)
                    .withEndAction(new Runnable() {
                        @Override
                        public void run() {
                            if (activeDir != 1) topPill.setVisibility(View.GONE);
                        }
                    }).start();
            if (!refreshing) {
                topWheel.setIndeterminate(false);
                topWheel.animate().alpha(0f).scaleX(1f).scaleY(1f).translationY(-YiwayDexBridge.dpf(56f)).setDuration(scaleDur(200L)).setInterpolator(decel)
                        .withEndAction(new Runnable() {
                            @Override
                            public void run() {
                                if (!refreshing && activeDir != 1) topWheel.setVisibility(View.GONE);
                            }
                        }).start();
            }
        }
    }

    public static View createElasticScrollShell(
            Context ctx,
            View scrollChild,
            boolean enablePullTop,
            ValueCallback<Boolean> onPullRefresh
    ) {
        boolean dark = YiwayDexBridge.isDarkTheme();
        return new ElasticOverscrollLayout(
                ctx, scrollChild, enablePullTop, resolveAccentColor(), resolveCardSurfaceColor(dark), onPullRefresh
        );
    }

    public static void setElasticTopEnabled(View container, boolean enabled) {
        if (container instanceof ElasticOverscrollLayout) {
            ((ElasticOverscrollLayout) container).setTopEnabled(enabled);
        }
    }

    public static void setElasticTopAction(View container, String label, ValueCallback<Boolean> onTopAction) {
        if (container instanceof ElasticOverscrollLayout) {
            ((ElasticOverscrollLayout) container).setTopAction(label, onTopAction);
        }
    }

    public static void setElasticTopInset(View container, int insetPx) {
        if (container instanceof ElasticOverscrollLayout) {
            ((ElasticOverscrollLayout) container).setTopInsetPx(insetPx);
        }
    }

    public static void setElasticBottomEnabled(View container, boolean enabled) {
        if (container instanceof ElasticOverscrollLayout) {
            ((ElasticOverscrollLayout) container).setBottomEnabled(enabled);
        }
    }

    public static void setElasticBottomAction(View container, String label, ValueCallback<Boolean> onBottomAction) {
        if (container instanceof ElasticOverscrollLayout) {
            ((ElasticOverscrollLayout) container).setBottomAction(label, onBottomAction);
        }
    }

    public static void setElasticBottomInset(View container, int insetPx) {
        if (container instanceof ElasticOverscrollLayout) {
            ((ElasticOverscrollLayout) container).setBottomInsetPx(insetPx);
        }
    }

    public static void finishElasticRefresh(View container) {
        if (container instanceof ElasticOverscrollLayout) {
            ((ElasticOverscrollLayout) container).finishRefresh();
        }
    }
}

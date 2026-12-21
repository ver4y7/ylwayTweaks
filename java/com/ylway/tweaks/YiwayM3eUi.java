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

    private YiwayM3eUi() {}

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
                    v.animate().scaleX(0.975f).scaleY(0.975f).setDuration(80).start();
                } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                    v.animate().scaleX(1.0f).scaleY(1.0f).setDuration(130).start();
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
                anim.setDuration(200L);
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
        int curSize = Math.round(sizeOff + (sizeOn - sizeOff) * p);
        ViewGroup.LayoutParams lp = thumb.getLayoutParams();
        lp.width = curSize;
        lp.height = curSize;
        thumb.setLayoutParams(lp);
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
                    st.animator.setDuration(220L);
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
     * MD3 3-button segmented tab bar with NO outer card background.
     * Each button has its own pill surface; selected tab is solid accent with contrast text.
     */
    public static LinearLayout createNavTabBar(
            Context ctx,
            String[] labels,
            int initialIdx,
            final ValueCallback<Integer> onSelect
    ) {
        final int n = labels != null ? labels.length : 0;
        final boolean dark = YiwayDexBridge.isDarkTheme();
        final int accent = resolveAccentColor();
        final int textPrimary = resolveTextPrimary(dark);
        final int surface = resolveCardSurfaceColor(dark);

        final LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setBackgroundColor(Color.TRANSPARENT);

        final GroupState st = new GroupState(n, initialIdx, true);
        row.setTag(TAG_GROUP_STATE, st);

        for (int i = 0; i < n; i++) {
            final int idx = i;
            GradientDrawable bg = new GradientDrawable();
            st.backgrounds.add(bg);

            TextView btn = new TextView(ctx);
            btn.setText(labels[i]);
            btn.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13f);
            btn.setTypeface(Typeface.DEFAULT_BOLD);
            btn.setGravity(Gravity.CENTER);
            btn.setSingleLine(true);
            btn.setEllipsize(TextUtils.TruncateAt.END);
            btn.setPadding(YiwayDexBridge.dp(8f), YiwayDexBridge.dp(11f), YiwayDexBridge.dp(8f), YiwayDexBridge.dp(11f));
            btn.setBackground(bg);
            btn.setClickable(true);
            btn.setFocusable(true);
            applyPressScale(btn);
            st.itemViews.add(btn);
            st.titleViews.add(btn);

            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, YiwayDexBridge.dp(44f), 1f);
            if (i > 0) lp.leftMargin = YiwayDexBridge.dp(6f);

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
                    st.animator.setDuration(210L);
                    st.animator.setInterpolator(new OvershootInterpolator(0.85f));
                    st.animator.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                        @Override
                        public void onAnimationUpdate(ValueAnimator a) {
                            float t = (Float) a.getAnimatedValue();
                            for (int j = 0; j < st.progress.length; j++) {
                                float target = (j == idx) ? 1f : 0f;
                                st.progress[j] = Math.max(0f, Math.min(1f, start[j] + (target - start[j]) * t));
                            }
                            applyNavVisuals(st, surface, accent, textPrimary);
                        }
                    });
                    st.animator.start();
                    if (onSelect != null) {
                        onSelect.onReceiveValue(idx);
                    }
                }
            });
            row.addView(btn, lp);
        }
        applyNavVisuals(st, surface, accent, textPrimary);
        return row;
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
                                .setDuration(180L)
                                .withEndAction(onDismiss)
                                .start();
                    } else {
                        sheetRoot.animate().translationY(0f).setDuration(180L).start();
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
                anim.setDuration(260L);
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
                a.setDuration(240L);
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
     * M3 Expressive wavy circular progress indicator (like Material 3 Expressive loading ring).
     */
    public static View createM3WavyProgress(Context ctx, final int accentColor) {
        final View v = new View(ctx) {
            private float phase = 0f;
            private float progress = 1f;
            private ValueAnimator spinAnim;
            private final android.graphics.Paint trackP = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            private final android.graphics.Paint arcP = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            private final android.graphics.Path wavePath = new android.graphics.Path();

            {
                trackP.setStyle(android.graphics.Paint.Style.STROKE);
                trackP.setStrokeWidth(YiwayDexBridge.dpf(3.2f));
                trackP.setStrokeCap(android.graphics.Paint.Cap.ROUND);
                arcP.setStyle(android.graphics.Paint.Style.STROKE);
                arcP.setStrokeWidth(YiwayDexBridge.dpf(3.6f));
                arcP.setStrokeCap(android.graphics.Paint.Cap.ROUND);
            }

            @Override
            protected void onAttachedToWindow() {
                super.onAttachedToWindow();
                if (spinAnim == null) {
                    spinAnim = ValueAnimator.ofFloat(0f, (float) (Math.PI * 2.0));
                    spinAnim.setDuration(1400L);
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
            }

            @Override
            protected void onDetachedFromWindow() {
                if (spinAnim != null) {
                    spinAnim.cancel();
                    spinAnim = null;
                }
                super.onDetachedFromWindow();
            }

            @Override
            protected void onDraw(android.graphics.Canvas c) {
                super.onDraw(c);
                float cx = getWidth() / 2f;
                float cy = getHeight() / 2f;
                float r = Math.min(cx, cy) - YiwayDexBridge.dpf(4.5f);
                if (r <= 2f) return;

                int bgTrack = Color.argb(65, Color.red(accentColor), Color.green(accentColor), Color.blue(accentColor));
                trackP.setColor(bgTrack);
                arcP.setColor(accentColor);

                // Subtle static background arc
                android.graphics.RectF oval = new android.graphics.RectF(cx - r, cy - r, cx + r, cy + r);
                c.drawArc(oval, -90f, 360f, false, trackP);

                // Wavy M3 Expressive rotating arc (240° sweep)
                wavePath.reset();
                int steps = 48;
                float startAng = (float) Math.toDegrees(phase) - 90f;
                float sweepDeg = 235f * Math.max(0.15f, Math.min(1f, progress));
                float amp = YiwayDexBridge.dpf(1.85f);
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
        };
        int sz = YiwayDexBridge.dp(34f);
        v.setLayoutParams(new LinearLayout.LayoutParams(sz, sz));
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
            tv.setAlpha(0f);
            tv.setTranslationY(YiwayDexBridge.dpf(18f));
            decor.addView(tv, lp);
            tv.animate().alpha(1f).translationY(0f).setDuration(190L).start();
            tv.postDelayed(new Runnable() {
                @Override
                public void run() {
                    tv.animate().alpha(0f).translationY(YiwayDexBridge.dpf(12f)).setDuration(200L).withEndAction(new Runnable() {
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
     * Smooth 70% peek -> 100% fullscreen (fills status bar!) -> 70% -> dismiss sheet drag handler.
     */
    public static void attachTwoStageSheetDrag(
            final View dragTarget,
            final View sheetContainer,
            final int peekHeightPx,
            final int fullHeightPx,
            final Runnable onDismiss
    ) {
        if (dragTarget == null || sheetContainer == null) return;
        dragTarget.setClickable(true);
        dragTarget.setOnTouchListener(new View.OnTouchListener() {
            private float downRawY = 0f;
            private int startH = peekHeightPx;
            private float startTy = 0f;
            private boolean dragging = false;

            @Override
            public boolean onTouch(View v, MotionEvent ev) {
                int action = ev.getActionMasked();
                if (action == MotionEvent.ACTION_DOWN) {
                    downRawY = ev.getRawY();
                    startH = sheetContainer.getHeight() > 0 ? sheetContainer.getHeight() : peekHeightPx;
                    startTy = sheetContainer.getTranslationY();
                    dragging = true;
                    sheetContainer.animate().cancel();
                    if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(true);
                    return true;
                } else if (action == MotionEvent.ACTION_MOVE && dragging) {
                    float dy = ev.getRawY() - downRawY;
                    int targetH = startH - Math.round(dy);
                    if (targetH > peekHeightPx) {
                        int clampedH = Math.min(fullHeightPx, targetH);
                        ViewGroup.LayoutParams lp = sheetContainer.getLayoutParams();
                        if (lp != null) {
                            lp.height = clampedH;
                            sheetContainer.setLayoutParams(lp);
                        }
                        sheetContainer.setTranslationY(0f);
                    } else {
                        ViewGroup.LayoutParams lp = sheetContainer.getLayoutParams();
                        if (lp != null && lp.height != peekHeightPx) {
                            lp.height = peekHeightPx;
                            sheetContainer.setLayoutParams(lp);
                        }
                        sheetContainer.setTranslationY(Math.max(0f, peekHeightPx - targetH));
                    }
                    return true;
                } else if ((action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) && dragging) {
                    dragging = false;
                    float dy = ev.getRawY() - downRawY;
                    int curH = sheetContainer.getHeight();
                    float curTy = sheetContainer.getTranslationY();
                    if (curTy > YiwayDexBridge.dpf(105f) || (startH <= peekHeightPx + 10 && dy > YiwayDexBridge.dpf(120f))) {
                        sheetContainer.animate().translationY(Math.max(curH, YiwayDexBridge.dpf(400f))).setDuration(190L)
                                .withEndAction(onDismiss).start();
                    } else if (dy < -YiwayDexBridge.dpf(45f) && startH < fullHeightPx - 10) {
                        animateHeight(sheetContainer, curH, fullHeightPx);
                        sheetContainer.animate().translationY(0f).setDuration(180L).start();
                    } else if (dy > YiwayDexBridge.dpf(45f) && startH >= fullHeightPx - 40) {
                        animateHeight(sheetContainer, curH, peekHeightPx);
                        sheetContainer.animate().translationY(0f).setDuration(180L).start();
                    } else {
                        sheetContainer.animate().translationY(0f).setDuration(180L).start();
                    }
                    return true;
                }
                return false;
            }
        });
    }

    private static void animateHeight(final View v, int from, int to) {
        ValueAnimator a = ValueAnimator.ofInt(from, to);
        a.setDuration(220L);
        a.setInterpolator(new android.view.animation.DecelerateInterpolator(1.6f));
        a.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
            @Override
            public void onAnimationUpdate(ValueAnimator anim) {
                ViewGroup.LayoutParams lp = v.getLayoutParams();
                if (lp != null) {
                    lp.height = (Integer) anim.getAnimatedValue();
                    v.setLayoutParams(lp);
                }
            }
        });
        a.start();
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

    private static final class BottomNavState {
        final List<LinearLayout> items = new ArrayList<>();
        final List<GradientDrawable> pills = new ArrayList<>();
        final List<TextView> icons = new ArrayList<>();
        final List<TextView> labels = new ArrayList<>();
        final float[] progress;
        int selected;
        int accent;
        int surface;
        int textPrimary;
        int textSecondary;
        ValueAnimator animator;

        BottomNavState(int n, int sel, int acc, int surf, int tp, int ts) {
            progress = new float[n];
            selected = sel;
            accent = acc;
            surface = surf;
            textPrimary = tp;
            textSecondary = ts;
            if (sel >= 0 && sel < n) progress[sel] = 1f;
        }
    }

    /**
     * M3 Expressive pinned bottom Navigation Bar with CONVEX 28dp TOP corners.
     */
    public static View createBottomNavBar(
            Context ctx,
            String[] labels,
            String[] glyphs,
            int selectedIndex,
            final ValueCallback<Integer> onSelect
    ) {
        final int n = labels != null ? labels.length : 0;
        final boolean dark = YiwayDexBridge.isDarkTheme();
        final int surface = resolveCardSurfaceColor(dark);
        final int accent = resolveAccentColor();
        final int textPrimary = resolveTextPrimary(dark);
        final int textSecondary = resolveTextSecondary(dark);

        LinearLayout bar = new LinearLayout(ctx);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(YiwayDexBridge.dp(10f), YiwayDexBridge.dp(10f), YiwayDexBridge.dp(10f), YiwayDexBridge.dp(12f));
        float r28 = YiwayDexBridge.dpf(28f);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(surface);
        bg.setCornerRadii(new float[]{r28, r28, r28, r28, 0f, 0f, 0f, 0f});
        bg.setStroke(YiwayDexBridge.dp(0.75f), blendArgb(surface, YiwayDexBridge.isDarkTheme() ? 0xFFFFFFFF : 0xFF000000, 0.09f));
        bar.setBackground(bg);
        if (Build.VERSION.SDK_INT >= 21) {
            bar.setElevation(YiwayDexBridge.dpf(10f));
        }

        int sel = Math.max(0, Math.min(Math.max(0, n - 1), selectedIndex));
        final BottomNavState st = new BottomNavState(n, sel, accent, surface, textPrimary, textSecondary);
        bar.setTag(st);

        for (int i = 0; i < n; i++) {
            final int idx = i;
            LinearLayout item = new LinearLayout(ctx);
            item.setOrientation(LinearLayout.VERTICAL);
            item.setGravity(Gravity.CENTER);
            item.setPadding(YiwayDexBridge.dp(4f), YiwayDexBridge.dp(6f), YiwayDexBridge.dp(4f), YiwayDexBridge.dp(4f));
            item.setClickable(true);
            applyPressScale(item);

            LinearLayout pillWrap = new LinearLayout(ctx);
            pillWrap.setGravity(Gravity.CENTER);
            pillWrap.setPadding(YiwayDexBridge.dp(18f), YiwayDexBridge.dp(4f), YiwayDexBridge.dp(18f), YiwayDexBridge.dp(4f));
            GradientDrawable pillBg = new GradientDrawable();
            pillBg.setCornerRadius(YiwayDexBridge.dpf(16f));
            pillWrap.setBackground(pillBg);

            TextView gtv = new TextView(ctx);
            String gl = (glyphs != null && i < glyphs.length && glyphs[i] != null) ? glyphs[i] : "•";
            gtv.setText(gl);
            gtv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 15.5f);
            gtv.setGravity(Gravity.CENTER);
            gtv.setIncludeFontPadding(false);
            pillWrap.addView(gtv, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            item.addView(pillWrap, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, YiwayDexBridge.dp(30f)));

            TextView tv = new TextView(ctx);
            tv.setText(labels[i]);
            tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11.5f);
            tv.setTypeface(Typeface.DEFAULT_BOLD);
            tv.setGravity(Gravity.CENTER);
            tv.setSingleLine(true);
            tv.setEllipsize(TextUtils.TruncateAt.END);
            LinearLayout.LayoutParams lpT = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            lpT.topMargin = YiwayDexBridge.dp(3f);
            item.addView(tv, lpT);

            st.items.add(item);
            st.pills.add(pillBg);
            st.icons.add(gtv);
            st.labels.add(tv);

            item.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    if (st.selected == idx) return;
                    try { v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
                    animateBottomNav(st, idx);
                    if (onSelect != null) onSelect.onReceiveValue(idx);
                }
            });

            bar.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        }
        applyBottomNavVisuals(st);
        return bar;
    }

    public static void setBottomNavSelected(View bar, int idx) {
        if (bar == null || !(bar.getTag() instanceof BottomNavState)) return;
        BottomNavState st = (BottomNavState) bar.getTag();
        if (idx < 0 || idx >= st.items.size() || st.selected == idx) return;
        animateBottomNav(st, idx);
    }

    private static void animateBottomNav(final BottomNavState st, final int target) {
        if (st.animator != null) st.animator.cancel();
        st.selected = target;
        final float[] start = st.progress.clone();
        ValueAnimator anim = ValueAnimator.ofFloat(0f, 1f);
        anim.setDuration(260L);
        anim.setInterpolator(new OvershootInterpolator(0.95f));
        anim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
            @Override
            public void onAnimationUpdate(ValueAnimator a) {
                float raw = (Float) a.getAnimatedValue();
                float clamped = Math.max(0f, Math.min(1f, raw));
                for (int i = 0; i < st.progress.length; i++) {
                    float goal = (i == target) ? 1f : 0f;
                    st.progress[i] = start[i] + (goal - start[i]) * clamped;
                }
                applyBottomNavVisuals(st);
            }
        });
        st.animator = anim;
        anim.start();
    }

    private static void applyBottomNavVisuals(BottomNavState st) {
        int onAccent = resolveContrastOnColor(st.accent);
        int pillSoft = blendArgb(st.surface, st.accent, 1.0f);
        for (int i = 0; i < st.items.size(); i++) {
            float p = st.progress[i];
            int pCol = Color.argb(
                    Math.round(p * 255f),
                    Color.red(pillSoft), Color.green(pillSoft), Color.blue(pillSoft)
            );
            st.pills.get(i).setColor(pCol);
            st.icons.get(i).setTextColor(blendArgb(st.textSecondary, onAccent, p));
            st.labels.get(i).setTextColor(blendArgb(st.textSecondary, st.accent, p));
            float sx = 0.90f + 0.10f * p;
            View pill = (View) st.icons.get(i).getParent();
            pill.setScaleX(sx);
        }
    }

    /**
     * Elastic overscroll container supporting:
     * - Top Pull-to-Refresh with M3 Expressive WavyProgressView (toggleable per tab via setElasticTopEnabled)
     * - Bottom elastic "End" overscroll: wavy wheel during initial pull, convex-top accent "End" pill on deeper pull,
     *   spring return on release hiding ONLY the pill (never dismissing the sheet!).
     */
    public static final class ElasticOverscrollLayout extends android.widget.FrameLayout {
        private final View scrollChild;
        private boolean topEnabled;
        private boolean refreshing = false;
        private final int accentColor;
        private final ValueCallback<Boolean> onPullRefresh;
        private final WavyProgressView topWheel;
        private final WavyProgressView bottomWheel;
        private final TextView endPill;
        private final android.widget.FrameLayout.LayoutParams bottomLp;
        private final android.widget.FrameLayout.LayoutParams endLp;
        private int bottomInsetPx = 0;

        private float downY = 0f;
        private float downX = 0f;
        private int activeDir = 0; // 0=none, 1=pulling down at top, -1=pulling up at bottom
        private float currentOffset = 0f;
        private boolean crossedTop = false;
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
            this.accentColor = accent;
            this.onPullRefresh = onRefresh;
            this.touchSlop = android.view.ViewConfiguration.get(ctx).getScaledTouchSlop();
            setClipChildren(true);
            setClipToPadding(true);

            addView(child, new android.widget.FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT
            ));

            // Top pull-to-refresh wavy spinner inside a clean tonal circular badge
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
            topWheel.setTranslationY(-YiwayDexBridge.dpf(56f));
            android.widget.FrameLayout.LayoutParams topLp = new android.widget.FrameLayout.LayoutParams(
                    sz, sz, Gravity.TOP | Gravity.CENTER_HORIZONTAL
            );
            addView(topWheel, topLp);

            // Bottom wavy wheel (shown during initial pull while finger is held)
            bottomWheel = new WavyProgressView(ctx, accent);
            bottomWheel.setIndeterminate(false);
            bottomWheel.setProgress(0f);
            bottomWheel.setAlpha(0f);
            bottomLp = new android.widget.FrameLayout.LayoutParams(
                    YiwayDexBridge.dp(36f), YiwayDexBridge.dp(36f), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL
            );
            bottomLp.bottomMargin = YiwayDexBridge.dp(12f);
            addView(bottomWheel, bottomLp);

            // Bottom accent "End" pill with CONVEX top corners (hidden until deeper pull!)
            endPill = new TextView(ctx);
            endPill.setText("End");
            endPill.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.5f);
            endPill.setTypeface(Typeface.DEFAULT_BOLD);
            endPill.setTextColor(resolveContrastOnColor(accent));
            endPill.setGravity(Gravity.CENTER);
            endPill.setPadding(YiwayDexBridge.dp(24f), YiwayDexBridge.dp(8f), YiwayDexBridge.dp(24f), YiwayDexBridge.dp(9f));
            GradientDrawable epBg = new GradientDrawable();
            epBg.setColor(accent);
            float rTop = YiwayDexBridge.dpf(20f);
            epBg.setCornerRadii(new float[]{rTop, rTop, rTop, rTop, 0f, 0f, 0f, 0f});
            endPill.setBackground(epBg);
            endPill.setAlpha(0f);
            endPill.setTranslationY(YiwayDexBridge.dpf(56f));
            endLp = new android.widget.FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                    Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL
            );
            endLp.bottomMargin = 0;
            addView(endPill, endLp);
        }

        public void setTopEnabled(boolean enabled) {
            this.topEnabled = enabled;
            if (!enabled && refreshing) {
                finishRefresh();
            }
        }

        public void setBottomInsetPx(int px) {
            this.bottomInsetPx = Math.max(0, px);
            bottomLp.bottomMargin = this.bottomInsetPx + YiwayDexBridge.dp(10f);
            endLp.bottomMargin = this.bottomInsetPx;
            bottomWheel.setLayoutParams(bottomLp);
            endPill.setLayoutParams(endLp);
        }

        public void finishRefresh() {
            refreshing = false;
            topWheel.setIndeterminate(false);
            animateToRest();
        }

        private float damp(float raw, float maxPx) {
            float a = Math.abs(raw);
            return Math.signum(raw) * maxPx * (1f - 1f / (a / (maxPx * 1.45f) + 1f));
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
                if (dy > 0f && topEnabled && !refreshing && !scrollChild.canScrollVertically(-1)) {
                    activeDir = 1;
                    downY = ev.getY();
                    if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(true);
                    return true;
                }
                if (dy < 0f && !scrollChild.canScrollVertically(1)) {
                    activeDir = -1;
                    downY = ev.getY();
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
                    float d = Math.max(0f, damp(dy, YiwayDexBridge.dpf(118f)));
                    currentOffset = d;
                    applyTopVisual(d);
                } else {
                    float d = Math.max(0f, damp(-dy, YiwayDexBridge.dpf(120f)));
                    currentOffset = -d;
                    applyBottomVisual(d);
                }
                return true;
            }
            if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                int dir = activeDir;
                float off = currentOffset;
                activeDir = 0;
                if (dir == 1 && topEnabled && off >= YiwayDexBridge.dpf(66f) && action == MotionEvent.ACTION_UP) {
                    refreshing = true;
                    topWheel.setIndeterminate(true);
                    scrollChild.animate().translationY(YiwayDexBridge.dpf(56f)).setDuration(180L).start();
                    topWheel.animate().translationY(YiwayDexBridge.dpf(14f)).alpha(1f).setDuration(180L).start();
                    if (onPullRefresh != null) onPullRefresh.onReceiveValue(true);
                    // Safety auto-hide if callback forgets to call finishRefresh
                    postDelayed(new Runnable() {
                        @Override
                        public void run() {
                            if (refreshing) finishRefresh();
                        }
                    }, 9000L);
                } else {
                    animateToRest();
                }
                return true;
            }
            return true;
        }

        private void applyTopVisual(float dist) {
            float thresh = YiwayDexBridge.dpf(66f);
            float p = Math.max(0f, Math.min(1f, dist / thresh));
            scrollChild.setTranslationY(dist * 0.65f);
            topWheel.setTranslationY(-YiwayDexBridge.dpf(44f) + dist * 0.92f);
            topWheel.setAlpha(Math.min(1f, p * 1.4f));
            topWheel.setProgress(p);
            topWheel.setPhase(p * (float) (Math.PI * 1.6));
            if (p >= 1f && !crossedTop) {
                crossedTop = true;
                try { performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
            } else if (p < 0.85f) {
                crossedTop = false;
            }
        }

        private void applyBottomVisual(float upDist) {
            float wheelEnd = YiwayDexBridge.dpf(46f);
            float pillFull = YiwayDexBridge.dpf(78f);
            scrollChild.setTranslationY(-upDist);

            // Initial pull: show M3 wavy progress wheel (fades out once End pill rises!)
            float wProg = Math.max(0f, Math.min(1f, upDist / wheelEnd));
            float wFade = upDist <= wheelEnd ? Math.min(1f, wProg * 1.4f) : Math.max(0f, 1f - (upDist - wheelEnd) / YiwayDexBridge.dpf(26f));
            bottomWheel.setProgress(wProg);
            bottomWheel.setPhase(wProg * (float) (Math.PI * 1.8));
            bottomWheel.setAlpha(wFade);
            bottomWheel.setTranslationY(Math.max(0f, YiwayDexBridge.dpf(18f) - upDist * 0.35f));

            // Deeper pull: accent "End" pill with convex top corners slides up!
            float pShow = Math.max(0f, Math.min(1f, (upDist - YiwayDexBridge.dpf(28f)) / (pillFull - YiwayDexBridge.dpf(28f))));
            endPill.setAlpha(pShow);
            endPill.setTranslationY(YiwayDexBridge.dpf(44f) * (1f - pShow));
            if (pShow >= 0.95f && !crossedBottom) {
                crossedBottom = true;
                try { performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
            } else if (pShow < 0.6f) {
                crossedBottom = false;
            }
        }

        private void animateToRest() {
            if (springAnim != null) springAnim.cancel();
            final float startOff = currentOffset;
            final float startTy = scrollChild.getTranslationY();
            final float startWheelA = bottomWheel.getAlpha();
            final float startPillA = endPill.getAlpha();
            final float startPillTy = endPill.getTranslationY();
            final float startTopA = topWheel.getAlpha();
            final float startTopTy = topWheel.getTranslationY();

            ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
            a.setDuration(290L);
            a.setInterpolator(new OvershootInterpolator(0.75f));
            a.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                @Override
                public void onAnimationUpdate(ValueAnimator anim) {
                    float t = (Float) anim.getAnimatedValue();
                    float ct = Math.max(0f, Math.min(1f, t));
                    currentOffset = startOff * (1f - ct);
                    scrollChild.setTranslationY(startTy * (1f - t));
                    bottomWheel.setAlpha(startWheelA * (1f - ct));
                    endPill.setAlpha(startPillA * (1f - ct));
                    endPill.setTranslationY(startPillTy + (YiwayDexBridge.dpf(48f) - startPillTy) * ct);
                    if (!refreshing) {
                        topWheel.setAlpha(startTopA * (1f - ct));
                        topWheel.setTranslationY(startTopTy + (-YiwayDexBridge.dpf(56f) - startTopTy) * ct);
                    }
                }
            });
            springAnim = a;
            a.start();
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

    /**
     * Rock-solid M3 Expressive popup menu anchored below any ActionBar item or View.
     * Guarantees click delivery on ETG 13.4.6 without ActionBarMenuItemDelegate quirks.
     */
    public static void showM3PopupMenu(
            View anchor,
            String[] labels,
            boolean[] accents,
            boolean[] dangers,
            final ValueCallback<Integer> onPick
    ) {
        if (anchor == null || labels == null || labels.length == 0) return;
        try {
            final Context ctx = anchor.getContext();
            final boolean dark = YiwayDexBridge.isDarkTheme();
            final int surface = resolveCardSurfaceColor(dark);
            final int textP = resolveTextPrimary(dark);
            final int accent = resolveAccentColor();
            final int danger = 0xFFEF5350;

            LinearLayout box = new LinearLayout(ctx);
            box.setOrientation(LinearLayout.VERTICAL);
            box.setPadding(YiwayDexBridge.dp(6f), YiwayDexBridge.dp(8f), YiwayDexBridge.dp(6f), YiwayDexBridge.dp(8f));
            GradientDrawable bg = new GradientDrawable();
            bg.setColor(surface);
            bg.setCornerRadius(YiwayDexBridge.dpf(20f));
            bg.setStroke(YiwayDexBridge.dp(0.8f), blendArgb(surface, YiwayDexBridge.isDarkTheme() ? 0xFFFFFFFF : 0xFF000000, 0.12f));
            box.setBackground(bg);
            if (Build.VERSION.SDK_INT >= 21) box.setElevation(YiwayDexBridge.dpf(14f));

            final android.widget.PopupWindow pw = new android.widget.PopupWindow(
                    box,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    true
            );
            pw.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
            pw.setOutsideTouchable(true);
            if (Build.VERSION.SDK_INT >= 21) pw.setElevation(YiwayDexBridge.dpf(14f));

            for (int i = 0; i < labels.length; i++) {
                final int idx = i;
                TextView row = new TextView(ctx);
                row.setText(labels[i]);
                row.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14.5f);
                row.setTypeface(Typeface.DEFAULT_BOLD);
                boolean isD = dangers != null && i < dangers.length && dangers[i];
                boolean isA = accents != null && i < accents.length && accents[i];
                row.setTextColor(isD ? danger : (isA ? accent : textP));
                row.setPadding(YiwayDexBridge.dp(16f), YiwayDexBridge.dp(12f), YiwayDexBridge.dp(22f), YiwayDexBridge.dp(12f));
                row.setMinWidth(YiwayDexBridge.dp(196f));
                GradientDrawable rBg = new GradientDrawable();
                rBg.setCornerRadius(YiwayDexBridge.dpf(13f));
                rBg.setColor(Color.TRANSPARENT);
                GradientDrawable mask = new GradientDrawable();
                mask.setCornerRadius(YiwayDexBridge.dpf(13f));
                mask.setColor(Color.WHITE);
                if (Build.VERSION.SDK_INT >= 21) {
                    int rc = Color.argb(38, Color.red(isD ? danger : accent), Color.green(isD ? danger : accent), Color.blue(isD ? danger : accent));
                    row.setBackground(new RippleDrawable(ColorStateList.valueOf(rc), rBg, mask));
                } else {
                    row.setBackground(rBg);
                }
                row.setClickable(true);
                row.setOnClickListener(new View.OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        try { v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK); } catch (Throwable ignored) {}
                        pw.dismiss();
                        if (onPick != null) onPick.onReceiveValue(idx);
                    }
                });
                box.addView(row, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            }

            box.setPivotX(YiwayDexBridge.dpf(196f));
            box.setPivotY(0f);
            box.setScaleX(0.88f);
            box.setScaleY(0.88f);
            box.setAlpha(0f);
            pw.showAsDropDown(anchor, -YiwayDexBridge.dp(156f), YiwayDexBridge.dp(4f));
            box.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(190L).setInterpolator(new OvershootInterpolator(0.9f)).start();
        } catch (Throwable ignored) {
        }
    }

    private static void applyNavVisuals(GroupState st, int surface, int accent, int textPrimary) {
        int onAccent = resolveContrastOnColor(accent);
        float baseR = YiwayDexBridge.dpf(14f);
        float activeR = YiwayDexBridge.dpf(22f);
        for (int i = 0; i < st.itemViews.size(); i++) {
            float p = st.progress[i];
            GradientDrawable bg = st.backgrounds.get(i);
            bg.setColor(blendArgb(surface, accent, p));
            float r = baseR + (activeR - baseR) * p;
            bg.setCornerRadius(r);
            st.titleViews.get(i).setTextColor(blendArgb(textPrimary, onAccent, p));
        }
    }
}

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

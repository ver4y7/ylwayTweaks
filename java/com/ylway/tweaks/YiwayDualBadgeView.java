package com.ylway.tweaks;

import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.Context;
import android.graphics.Camera;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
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
 * Interactive 3D badge showcase for ylwayTweaks Badge module.
 * - Standard ETG Arrow uses exteraGram's real OpenGL GLIconTextureView (SupporterArrowView) with engraved #number
 * - Custom $50 & Cherry badges render true extruded 3D perspective (stacked depth layers + rim highlight + inertia fling spin)
 * - Rotating MD3 scalloped aura behind each badge (zero square dark-mode box!)
 * - Crisp twinkling 4-point star sparkles ONLY on Custom $50 & Epic Blue Cherry (none on standard arrow or Classic Cherry)
 * - Native perks & "How to get" helpers embed real SupporterPerks / SupporterFeatureCell views with icons
 */
public final class YiwayDualBadgeView {

    public static final int CHERRY_STD_COLOR = 0xFFC6284F;
    public static final int CHERRY_EPIC_COLOR = 0xFF2EA6FF;
    public static final int CHERRY_EPIC_GLOW = 0xFF56C2FF;
    public static final int CHERRY_DEV_COLOR = 0xFFE53955;

    private YiwayDualBadgeView() {}

    /**
     * Real native exteraGram OpenGL 3D arrow (SupporterArrowView: GLIconTextureView + StarParticlesView),
     * with NO engraved number on the back side (number lives only in the top-right pill).
     */
    public static FrameLayout createNative3DArrowHeader(
            Context ctx,
            Object resourcesProvider,
            String engravedNumber,
            int accentColor
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setBackgroundColor(Color.TRANSPARENT);
        root.setClipChildren(false);
        root.setClipToPadding(false);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f)
        ));
        try {
            Class<?> savCls = Class.forName("com.exteragram.messenger.components.supporter.SupporterArrowView");
            Class<?> rpCls = Class.forName("org.telegram.ui.ActionBar.Theme$ResourcesProvider");
            Constructor<?> ctor = savCls.getConstructor(Context.class, rpCls);
            View arrowView = (View) ctor.newInstance(ctx, resourcesProvider);
            root.addView(arrowView, new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    Gravity.CENTER
            ));
            return root;
        } catch (Throwable t) {
            android.util.Log.w("YiwayDualBadgeView", "SupporterArrowView fallback: " + t);
        }
        View particles = createNativeStarParticles(ctx, 28, CHERRY_EPIC_GLOW);
        if (particles != null) {
            root.addView(particles, new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f), Gravity.CENTER
            ));
        }
        Badge3DCanvas arrow = new Badge3DCanvas(
                ctx, 0, 5391059537102927631L, accentColor, accentColor, 122f, 48, false
        );
        int size = YiwayDexBridge.dp(158f);
        root.addView(arrow, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        return root;
    }

    /**
     * Instantiates exteraGram/Telegram's NATIVE StarParticlesView behind 3D badges (zero custom star drawing!),
     * tinted with the badge accent color so particles stay crisp on BOTH light and dark themes.
     */
    private static View createNativeStarParticles(Context ctx, int count, int tintColor) {
        try {
            Class<?> spvCls = Class.forName("org.telegram.ui.Components.Premium.StarParticlesView");
            Constructor<?> ctor = spvCls.getConstructor(Context.class, int.class);
            View spv = (View) ctor.newInstance(ctx, Math.max(14, count));
            try {
                Field fDrw = spvCls.getDeclaredField("drawable");
                fDrw.setAccessible(true);
                Object drw = fDrw.get(spv);
                if (drw != null) {
                    int accentKey = YiwayDexBridge.getThemeKey("key_featuredStickers_addButton", 0);
                    if (accentKey != 0) {
                        try { drw.getClass().getField("colorKey").setInt(drw, accentKey); } catch (Throwable ignored) {}
                    }
                    try { drw.getClass().getField("useGradient").setBoolean(drw, false); } catch (Throwable ignored) {}
                    try { drw.getClass().getField("useBlur").setBoolean(drw, false); } catch (Throwable ignored) {}
                    try { drw.getClass().getField("forceMaxAlpha").setBoolean(drw, true); } catch (Throwable ignored) {}
                    try { drw.getClass().getField("checkBounds").setBoolean(drw, true); } catch (Throwable ignored) {}
                    try { drw.getClass().getMethod("init").invoke(drw); } catch (Throwable ignored) {}
                    int finalTint = Color.argb(235, Color.red(tintColor), Color.green(tintColor), Color.blue(tintColor));
                    try {
                        Field fPaint = drw.getClass().getField("paint");
                        Object pObj = fPaint.get(drw);
                        if (pObj instanceof Paint) {
                            Paint p = (Paint) pObj;
                            p.setColor(finalTint);
                            p.setColorFilter(new PorterDuffColorFilter(finalTint, PorterDuff.Mode.SRC_IN));
                            p.setAlpha(235);
                        }
                    } catch (Throwable ignored) {}
                }
            } catch (Throwable ignored) {
            }
            return spv;
        } catch (Throwable ignored) {
            return null;
        }
    }

    /**
     * Smooth height+alpha spring morph for inline expandable panels so bottom buttons stay locked in place!
     */
    public static void animateExpandPanel(final View panel, final int targetHeightPx, final boolean expand) {
        if (panel == null) return;
        panel.animate().cancel();
        final int startH = panel.getVisibility() == View.VISIBLE ? panel.getHeight() : 0;
        final int endH = expand ? Math.max(1, targetHeightPx) : 0;
        if (expand) {
            ViewGroup.LayoutParams lp = panel.getLayoutParams();
            if (lp != null) {
                lp.height = startH;
                panel.setLayoutParams(lp);
            }
            panel.setAlpha(startH > 0 ? panel.getAlpha() : 0f);
            panel.setVisibility(View.VISIBLE);
        }
        final float startA = panel.getAlpha();
        final float endA = expand ? 1f : 0f;
        ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
        a.setDuration(expand ? 230L : 185L);
        a.setInterpolator(new DecelerateInterpolator(2.2f));
        a.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
            @Override
            public void onAnimationUpdate(ValueAnimator anim) {
                float t = (Float) anim.getAnimatedValue();
                ViewGroup.LayoutParams lp = panel.getLayoutParams();
                if (lp != null) {
                    lp.height = Math.round(startH + (endH - startH) * t);
                    panel.setLayoutParams(lp);
                }
                panel.setAlpha(startA + (endA - startA) * t);
            }
        });
        a.addListener(new android.animation.AnimatorListenerAdapter() {
            @Override
            public void onAnimationEnd(android.animation.Animator animation) {
                if (!expand) {
                    panel.setVisibility(View.GONE);
                } else {
                    ViewGroup.LayoutParams lp = panel.getLayoutParams();
                    if (lp != null) {
                        lp.height = ViewGroup.LayoutParams.WRAP_CONTENT;
                        panel.setLayoutParams(lp);
                    }
                    panel.setAlpha(1f);
                }
            }
        });
        a.start();
    }

    private static boolean canChildScrollUp(View root, int rawX, int rawY) {
        if (root == null || !root.isShown()) return false;
        android.graphics.Rect r = new android.graphics.Rect();
        if (!root.getGlobalVisibleRect(r) || !r.contains(rawX, rawY)) return false;
        if (root.canScrollVertically(-1)) return true;
        if (root instanceof ViewGroup) {
            ViewGroup vg = (ViewGroup) root;
            for (int i = vg.getChildCount() - 1; i >= 0; i--) {
                if (canChildScrollUp(vg.getChildAt(i), rawX, rawY)) return true;
            }
        }
        return false;
    }

    /**
     * Wraps a badge sheet card so dragging DOWN from ANY area OUTSIDE the 3D badge smoothly dismisses it
     * (unless an inner ScrollView under the finger can still scroll up),
     * while dragging INSIDE the 3D badge rotates it freely with zero gesture conflict!
     */
    public static ViewGroup wrapWithBadgeSwipeDismiss(
            Context ctx,
            final View card,
            final View badge3DRegion,
            final Runnable onDismiss
    ) {
        final android.graphics.Rect badgeRect = new android.graphics.Rect();
        final int touchSlop = android.view.ViewConfiguration.get(ctx).getScaledTouchSlop();
        final DecelerateInterpolator decel = new DecelerateInterpolator(2.0f);

        FrameLayout wrap = new FrameLayout(ctx) {
            private float downRawY = 0f;
            private float downRawX = 0f;
            private android.view.VelocityTracker vt;
            private boolean inBadge = false;
            private boolean dragging = false;

            @Override
            public boolean onInterceptTouchEvent(MotionEvent ev) {
                int action = ev.getActionMasked();
                if (action == MotionEvent.ACTION_DOWN) {
                    downRawY = ev.getRawY();
                    downRawX = ev.getRawX();
                    dragging = false;
                    inBadge = false;
                    if (vt != null) vt.recycle();
                    vt = android.view.VelocityTracker.obtain();
                    MotionEvent raw = MotionEvent.obtain(ev);
                    raw.setLocation(ev.getRawX(), ev.getRawY());
                    vt.addMovement(raw);
                    raw.recycle();
                    if (badge3DRegion != null && badge3DRegion.isShown()) {
                        badge3DRegion.getGlobalVisibleRect(badgeRect);
                        inBadge = badgeRect.contains(Math.round(downRawX), Math.round(downRawY));
                    }
                    return false;
                }
                if (action == MotionEvent.ACTION_MOVE && !inBadge) {
                    if (vt != null) {
                        MotionEvent raw = MotionEvent.obtain(ev);
                        raw.setLocation(ev.getRawX(), ev.getRawY());
                        vt.addMovement(raw);
                        raw.recycle();
                    }
                    float dy = ev.getRawY() - downRawY;
                    float dx = ev.getRawX() - downRawX;
                    if (dy > touchSlop && dy > Math.abs(dx) * 1.15f) {
                        if (canChildScrollUp(card, Math.round(ev.getRawX()), Math.round(ev.getRawY()))) {
                            return false;
                        }
                        dragging = true;
                        downRawY = ev.getRawY();
                        return true;
                    }
                }
                return false;
            }

            @Override
            public boolean onTouchEvent(MotionEvent ev) {
                if (!dragging) return super.onTouchEvent(ev);
                int action = ev.getActionMasked();
                if (action == MotionEvent.ACTION_MOVE) {
                    if (vt != null) {
                        MotionEvent raw = MotionEvent.obtain(ev);
                        raw.setLocation(ev.getRawX(), ev.getRawY());
                        vt.addMovement(raw);
                        raw.recycle();
                    }
                    float dy = Math.max(0f, ev.getRawY() - downRawY);
                    card.setTranslationY(dy);
                    return true;
                }
                if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                    dragging = false;
                    float dy = ev.getRawY() - downRawY;
                    float velY = 0f;
                    if (vt != null) {
                        vt.computeCurrentVelocity(1000);
                        velY = vt.getYVelocity();
                        vt.recycle();
                        vt = null;
                    }
                    if (dy > YiwayDexBridge.dpf(86f) || (velY > YiwayDexBridge.dpf(780f) && dy > YiwayDexBridge.dpf(26f))) {
                        card.animate()
                                .translationY(Math.max(card.getHeight(), YiwayDexBridge.dpf(420f)))
                                .setDuration(190L)
                                .setInterpolator(decel)
                                .withEndAction(onDismiss)
                                .start();
                    } else {
                        card.animate().translationY(0f).setDuration(180L).setInterpolator(decel).start();
                    }
                    return true;
                }
                return true;
            }
        };
        wrap.setBackgroundColor(Color.TRANSPARENT);
        wrap.addView(card, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        return wrap;
    }

    public static FrameLayout createCombined3DHeader(
            Context ctx,
            int account,
            long docId,
            int accentColor,
            boolean isEpicBlue,
            boolean showParticles
    ) {
        return createCombined3DHeader(ctx, account, docId, accentColor, isEpicBlue, showParticles, "");
    }

    public static FrameLayout createCherry3DHeader(
            Context ctx,
            boolean isEpicBlue,
            boolean isDev,
            boolean showParticles
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setBackgroundColor(Color.TRANSPARENT);
        root.setClipChildren(false);
        root.setClipToPadding(false);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f)
        ));
        int cTop = isDev ? 0xFFFF5252 : (isEpicBlue ? 0xFF4FC3F7 : 0xFFE53935);
        int cGlow = isDev ? 0xFFD50000 : (isEpicBlue ? 0xFF2196F3 : 0xFF9C1B31);
        if (showParticles) {
            View particles = createNativeStarParticles(ctx, 32, cGlow);
            if (particles != null) {
                root.addView(particles, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f), Gravity.CENTER
                ));
            }
        }
        Badge3DCanvas badgeView = new Badge3DCanvas(
                ctx, 0, 5305743519790665107L, cTop, cGlow, 102f,
                showParticles ? 64 : 36, false
        );
        int size = YiwayDexBridge.dp(166f);
        root.addView(badgeView, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        return root;
    }

    public static FrameLayout createJoint3DHeader(
            Context ctx,
            boolean isEpicBlue,
            boolean showParticles
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setBackgroundColor(Color.TRANSPARENT);
        root.setClipChildren(false);
        root.setClipToPadding(false);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f)
        ));
        int cTop = isEpicBlue ? 0xFF4FC3F7 : 0xFFD32F2F;
        int cGlow = isEpicBlue ? 0xFF2196F3 : 0xFF9C1B31;
        if (showParticles) {
            View particles = createNativeStarParticles(ctx, 32, cGlow);
            if (particles != null) {
                root.addView(particles, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f), Gravity.CENTER
                ));
            }
        }
        Badge3DCanvas badgeView = new Badge3DCanvas(
                ctx, 0, 5391059537102927631L, cTop, cGlow, 108f,
                showParticles ? 64 : 36, false
        );
        int size = YiwayDexBridge.dp(162f);
        root.addView(badgeView, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        return root;
    }

    public static FrameLayout createCombined3DHeader(
            Context ctx,
            int account,
            long docId,
            int accentColor,
            boolean isEpicBlue,
            boolean showParticles,
            String backNumberText
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setBackgroundColor(Color.TRANSPARENT);
        root.setClipChildren(false);
        root.setClipToPadding(false);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f)
        ));

        int glowColor = isEpicBlue ? CHERRY_EPIC_GLOW : accentColor;
        if (showParticles) {
            View particles = createNativeStarParticles(ctx, 30, glowColor);
            if (particles != null) {
                root.addView(particles, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f), Gravity.CENTER
                ));
            }
        }
        int size = YiwayDexBridge.dp(162f);
        Badge3DCanvas badgeView = new Badge3DCanvas(
                ctx, account, docId, accentColor, glowColor, 102f,
                showParticles ? 64 : 36, false
        );
        root.addView(badgeView, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        return root;
    }

    private static int darkenColorArgb(int color, float factor) {
        return Color.argb(
                255,
                Math.max(0, Math.round(Color.red(color) * factor)),
                Math.max(0, Math.round(Color.green(color) * factor)),
                Math.max(0, Math.round(Color.blue(color) * factor))
        );
    }

    public static FrameLayout createSideBySideHeader(
            Context ctx,
            int account,
            long leftDocId,
            long cherryDocId,
            int leftTint,
            boolean leftIsCustom,
            boolean cherryEpicBlue,
            boolean cherryDev,
            boolean showCherryParticles
    ) {
        return createSideBySideHeader(ctx, account, leftDocId, cherryDocId, leftTint, leftIsCustom, cherryEpicBlue, cherryDev, showCherryParticles, "", "");
    }

    public static FrameLayout createSideBySideHeader(
            Context ctx,
            int account,
            long leftDocId,
            long cherryDocId,
            int leftTint,
            boolean leftIsCustom,
            boolean cherryEpicBlue,
            boolean cherryDev,
            boolean showCherryParticles,
            String leftBackNumber,
            String cherryBackNumber
    ) {
        FrameLayout root = new FrameLayout(ctx);
        root.setBackgroundColor(Color.TRANSPARENT);
        root.setClipChildren(false);
        root.setClipToPadding(false);
        root.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(170f)
        ));

        LinearLayout row = new LinearLayout(ctx);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER);
        row.setBackgroundColor(Color.TRANSPARENT);
        row.setClipChildren(false);
        row.setClipToPadding(false);

        int cTop = cherryDev ? 0xFFFF5252 : (cherryEpicBlue ? 0xFF4FC3F7 : 0xFFE53935);
        int cGlow = cherryDev ? 0xFFD50000 : (cherryEpicBlue ? 0xFF2196F3 : 0xFF9C1B31);
        if (leftIsCustom || showCherryParticles) {
            int pTint = cherryEpicBlue ? CHERRY_EPIC_GLOW : (leftTint != 0 ? leftTint : cGlow);
            View particles = createNativeStarParticles(ctx, 32, pTint);
            if (particles != null) {
                root.addView(particles, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(170f), Gravity.CENTER
                ));
            }
        }
        int size = YiwayDexBridge.dp(136f);
        // Left: real AnimatedEmojiDrawable Custom $50 badge with beveled 3D extrusion
        Badge3DCanvas left = new Badge3DCanvas(
                ctx, account, leftDocId, leftTint, leftTint, 88f,
                leftIsCustom ? 58 : 34, false
        );
        LinearLayout.LayoutParams lpL = new LinearLayout.LayoutParams(size, size);
        lpL.rightMargin = YiwayDexBridge.dp(14f);
        row.addView(left, lpL);

        // Right: real AnimatedEmojiDrawable Cherrygram badge with beveled 3D extrusion
        Badge3DCanvas rightCherry = new Badge3DCanvas(
                ctx, account, cherryDocId, cTop, cGlow, 88f,
                showCherryParticles ? 58 : 34, false
        );
        row.addView(rightCherry, new LinearLayout.LayoutParams(size, size));

        root.addView(row, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.CENTER
        ));
        return root;
    }

    /**
     * Populates a LinearLayout with exteraGram's native SupporterPerks rows (real icons + localized text!).
     */
    public static boolean populateNativePerks(final LinearLayout target, Activity act, Object resourcesProvider) {
        return populateNativePerks(target, act, resourcesProvider, null, null, null);
    }

    public static boolean populateNativePerks(
            final LinearLayout target,
            Activity act,
            Object resourcesProvider,
            Runnable onBadgeClick,
            Runnable onNowPlayingClick,
            Runnable onEarlyBuildsClick
    ) {
        if (target == null || act == null) return false;
        try {
            Class<?> spCls = Class.forName("com.exteragram.messenger.components.supporter.SupporterPerks");
            Class<?> cbCls = Class.forName("org.telegram.messenger.Utilities$Callback");
            Class<?> rpCls = Class.forName("org.telegram.ui.ActionBar.Theme$ResourcesProvider");
            Object cb = java.lang.reflect.Proxy.newProxyInstance(
                    cbCls.getClassLoader(),
                    new Class<?>[]{cbCls},
                    new java.lang.reflect.InvocationHandler() {
                        @Override
                        public Object invoke(Object proxy, Method method, Object[] args) {
                            if ("run".equals(method.getName()) && args != null && args.length > 0 && args[0] instanceof View) {
                                View v = (View) args[0];
                                target.addView(v, new LinearLayout.LayoutParams(
                                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
                                ));
                            }
                            return null;
                        }
                    }
            );
            Method addTo = spCls.getMethod("addTo", Context.class, cbCls, rpCls, Runnable.class, Runnable.class, Runnable.class);
            addTo.invoke(null, (Context) act, cb, resourcesProvider, onBadgeClick, onNowPlayingClick, onEarlyBuildsClick);
            return target.getChildCount() > 0;
        } catch (Throwable t) {
            android.util.Log.w("YiwayDualBadgeView", "populateNativePerks failed: " + t);
            return false;
        }
    }

    /**
     * Adds a native SupporterFeatureCell row with any Telegram R.drawable icon, title, subtitle & optional click action.
     */
    public static boolean addNativeFeatureCell(
            final LinearLayout target,
            Context ctx,
            Object resourcesProvider,
            String iconName,
            String title,
            String subtitle,
            Runnable onTap
    ) {
        if (target == null || ctx == null) return false;
        try {
            Class<?> rDrawCls = Class.forName("org.telegram.messenger.R$drawable");
            int iconRes = resolveResId(ctx, rDrawCls, "drawable", iconName);
            if (iconRes == 0) iconRes = resolveResId(ctx, rDrawCls, "drawable", "msg_info");
            Class<?> cellCls = Class.forName("com.exteragram.messenger.components.supporter.SupporterFeatureCell");
            Class<?> rpCls = Class.forName("org.telegram.ui.ActionBar.Theme$ResourcesProvider");
            Constructor<?> ctor = cellCls.getConstructor(Context.class, int.class, CharSequence.class, CharSequence.class, rpCls);
            View cell = (View) ctor.newInstance(ctx, iconRes, title, subtitle, resourcesProvider);
            Method setAction = cellCls.getMethod("setAction", Runnable.class);
            setAction.invoke(cell, onTap);
            target.addView(cell, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
            ));
            return true;
        } catch (Throwable t) {
            android.util.Log.w("YiwayDualBadgeView", "addNativeFeatureCell failed: " + t);
            return false;
        }
    }

    /**
     * Adds a native SupporterFeatureCell row (with icon & right arrow >) for transferring the supporter badge.
     */
    public static boolean addNativeTransferCell(
            final LinearLayout target,
            Context ctx,
            Object resourcesProvider,
            String title,
            String subtitle,
            Runnable onTap
    ) {
        if (target == null || ctx == null) return false;
        try {
            Class<?> rDrawCls = Class.forName("org.telegram.messenger.R$drawable");
            int iconRes = resolveResId(ctx, rDrawCls, "drawable", "msg_forward");
            if (iconRes == 0) iconRes = resolveResId(ctx, rDrawCls, "drawable", "msg_share");
            Class<?> cellCls = Class.forName("com.exteragram.messenger.components.supporter.SupporterFeatureCell");
            Class<?> rpCls = Class.forName("org.telegram.ui.ActionBar.Theme$ResourcesProvider");
            Constructor<?> ctor = cellCls.getConstructor(Context.class, int.class, CharSequence.class, CharSequence.class, rpCls);
            View cell = (View) ctor.newInstance(ctx, iconRes, title, subtitle, resourcesProvider);
            Method setAction = cellCls.getMethod("setAction", Runnable.class);
            setAction.invoke(cell, onTap);
            target.addView(cell, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
            ));
            return true;
        } catch (Throwable t) {
            android.util.Log.w("YiwayDualBadgeView", "addNativeTransferCell failed: " + t);
            return false;
        }
    }

    /**
     * Invokes exteraGram's native SupporterTransfer.start(...) flow directly.
     */
    public static boolean startNativeTransfer(
            Object fragment,
            ViewGroup container,
            View anchor,
            Object resourcesProvider,
            Runnable onPicked
    ) {
        if (fragment == null) return false;
        try {
            Class<?> trCls = Class.forName("com.exteragram.messenger.components.supporter.SupporterTransfer");
            Class<?> bfCls = Class.forName("org.telegram.ui.ActionBar.BaseFragment");
            Class<?> rpCls = Class.forName("org.telegram.ui.ActionBar.Theme$ResourcesProvider");
            Method start = trCls.getMethod("start", bfCls, ViewGroup.class, View.class, rpCls, Runnable.class);
            start.invoke(null, fragment, container, anchor, resourcesProvider, onPicked != null ? onPicked : new Runnable() {
                @Override
                public void run() {}
            });
            return true;
        } catch (Throwable t) {
            android.util.Log.w("YiwayDualBadgeView", "startNativeTransfer failed: " + t);
            return false;
        }
    }

    private static int resolveResId(Context ctx, Class<?> rCls, String type, String name) {
        if (rCls != null) {
            try {
                return rCls.getField(name).getInt(null);
            } catch (Throwable ignored) {
            }
        }
        try {
            return ctx.getResources().getIdentifier(name, type, ctx.getPackageName());
        } catch (Throwable ignored) {
            return 0;
        }
    }

    private static String safeFormatAmount(Context ctx, Method getStr, Method fmtStr, int resId, String amount) {
        if (resId == 0) return "";
        try {
            if (fmtStr != null) {
                Object out = fmtStr.invoke(null, resId, new Object[]{amount});
                if (out != null) return out.toString();
            }
        } catch (Throwable ignored) {
        }
        try {
            String raw = ctx.getString(resId);
            if (raw != null) return String.format(raw, amount);
        } catch (Throwable ignored) {
        }
        try {
            if (getStr != null) {
                Object out = getStr.invoke(null, resId);
                if (out != null) return out.toString().replace("%s", amount).replace("%1$s", amount);
            }
        } catch (Throwable ignored) {
        }
        return "";
    }

    /**
     * Populates a LinearLayout with exteraGram's native SupporterFeatureCell "How to get" rows (real icons!).
     */
    public static boolean populateNativeHowToGet(LinearLayout target, Context ctx, Object resourcesProvider, boolean isCustom) {
        if (target == null || ctx == null) return false;
        try {
            Class<?> cellCls = Class.forName("com.exteragram.messenger.components.supporter.SupporterFeatureCell");
            Class<?> rpCls = Class.forName("org.telegram.ui.ActionBar.Theme$ResourcesProvider");
            Class<?> rDraw = null;
            Class<?> rStr = null;
            try { rDraw = Class.forName("org.telegram.messenger.R$drawable"); } catch (Throwable ignored) {}
            try { rStr = Class.forName("org.telegram.messenger.R$string"); } catch (Throwable ignored) {}
            Class<?> lcCls = Class.forName("org.telegram.messenger.LocaleController");
            Method getStr = lcCls.getMethod("getString", int.class);
            Method fmtStr = null;
            try {
                fmtStr = lcCls.getMethod("formatString", int.class, Object[].class);
            } catch (Throwable ignored) {
            }
            Constructor<?> ctor = null;
            try {
                ctor = cellCls.getConstructor(Context.class, int.class, CharSequence.class, CharSequence.class, rpCls);
            } catch (Throwable ignored) {
                for (Constructor<?> c : cellCls.getConstructors()) {
                    if (c.getParameterTypes().length == 5) {
                        ctor = c;
                        break;
                    }
                }
            }
            if (ctor == null) {
                android.util.Log.w("YiwayDualBadgeView", "SupporterFeatureCell 5-arg ctor not found");
                return false;
            }

            int icPay = resolveResId(ctx, rDraw, "drawable", "msg_payment_card");
            int icReact = resolveResId(ctx, rDraw, "drawable", "menu_feature_reactions");
            int icPsa = resolveResId(ctx, rDraw, "drawable", "msg_psa");

            int sMake = resolveResId(ctx, rStr, "string", "MakeDonation");
            int sDonateInfo = resolveResId(ctx, rStr, "string", "DonateAppInfo");
            int sChoose = resolveResId(ctx, rStr, "string", isCustom ? "SupporterCustomBadgeChoose" : "ReceiveBadge");
            int sChooseInfo = resolveResId(ctx, rStr, "string", isCustom ? "SupporterCustomBadgeChooseInstantInfo" : "ReceiveBadgeInstantInfo");
            int sIssues = resolveResId(ctx, rStr, "string", "DonationIssues");
            int sIssuesInfo = resolveResId(ctx, rStr, "string", "DonationIssuesInfo");

            String t1 = sMake != 0 ? String.valueOf(getStr.invoke(null, sMake)) : "Make a Donation";
            String d1 = safeFormatAmount(ctx, getStr, fmtStr, sDonateInfo, isCustom ? "$50" : "$5");

            String t2 = sChoose != 0 ? String.valueOf(getStr.invoke(null, sChoose)) : (isCustom ? "Choose Custom Badge" : "Receive Badge");
            String d2 = sChooseInfo != 0 ? String.valueOf(getStr.invoke(null, sChooseInfo)) : "";

            String t3 = sIssues != 0 ? String.valueOf(getStr.invoke(null, sIssues)) : "Issues with Donation";
            String d3 = (sIssuesInfo != 0 ? String.valueOf(getStr.invoke(null, sIssuesInfo)) : "").replace("**", "");

            Object[] rows = new Object[]{
                    ctor.newInstance(ctx, icPay, t1, d1, resourcesProvider),
                    ctor.newInstance(ctx, icReact, t2, d2, resourcesProvider),
                    ctor.newInstance(ctx, icPsa, t3, d3, resourcesProvider),
            };
            for (Object r : rows) {
                if (r instanceof View) {
                    target.addView((View) r, new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
                    ));
                }
            }
            return target.getChildCount() > 0;
        } catch (Throwable t) {
            android.util.Log.w("YiwayDualBadgeView", "populateNativeHowToGet failed: " + t);
            return false;
        }
    }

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
            if (d instanceof Drawable) return (Drawable) d;
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static void attachViewQuiet(Drawable d, View v) {
        if (d == null || v == null) return;
        try {
            d.getClass().getMethod("addView", View.class).invoke(d, v);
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
            int dy = (top + bottom) / 2 - sizePx / 2;
            canvas.translate(x, dy);
            drawable.setBounds(0, 0, sizePx, sizePx);
            boolean canOverride = false;
            try {
                canOverride = Boolean.TRUE.equals(drawable.getClass().getMethod("canOverrideColor").invoke(drawable));
            } catch (Throwable ignored) {
            }
            if (canOverride) drawable.setColorFilter(filter);
            drawable.draw(canvas);
            if (canOverride) drawable.setColorFilter(null);
            canvas.restore();
        }
    }

    /**
     * Extruded 3D perspective badge view with:
     * - Rotating MD3 scalloped halo backdrop
     * - Stacked 3D depth slices for real embossed thickness
     * - Smooth orbital auto-spin & touch fling-with-inertia rotation
     * - Crisp twinkling 4-point star sparkles (only when showSparkles == true)
     * - ZERO rectangular background box in dark theme!
     */
    private static final class Badge3DCanvas extends View {
        private final int account;
        private final long docId;
        private final int accentColor;
        private final int depthColor;
        private final int glowColor;
        private final int glowAlpha;
        private final int iconPx;
        private final boolean showScallop;

        private Drawable emojiDrawable;
        private PorterDuffColorFilter mainFilter;
        private PorterDuffColorFilter edgeFilter;
        private PorterDuffColorFilter depthFilter;
        private boolean edgeSampled = false;
        private int sampledEdgeColor = 0;
        private final Camera camera = new Camera();
        private final Matrix matrix = new Matrix();
        private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fallbackCirclePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint scallopPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private RadialGradient cachedGlowGradient;
        private float cachedGlowCx = -1f;
        private float cachedGlowCy = -1f;
        private float cachedGlowRad = -1f;
        private int cachedGlowColor = 0;
        private int cachedGlowAlpha = -1;
        private final Path scallopPath = new Path();

        private float rotY = 0f;
        private float rotX = 0f;
        private float velY = 0f;
        private float idlePhase = 0f;
        private float lastX = 0f;
        private float lastY = 0f;
        private long lastMoveMs = 0L;
        private boolean dragging = false;

        private ValueAnimator loopAnim;

        Badge3DCanvas(Context ctx, int account, long docId, int accentColor, int glowColor, float iconDp, int glowAlpha, boolean showScallop) {
            super(ctx);
            this.account = account;
            this.docId = docId;
            this.accentColor = accentColor;
            this.depthColor = darkenColor(accentColor, 0.56f);
            this.glowColor = glowColor;
            this.glowAlpha = glowAlpha;
            this.iconPx = YiwayDexBridge.dp(iconDp);
            this.showScallop = showScallop;
            this.mainFilter = new PorterDuffColorFilter(accentColor, PorterDuff.Mode.SRC_IN);
            this.edgeFilter = new PorterDuffColorFilter(darkenColor(accentColor, 0.78f), PorterDuff.Mode.SRC_IN);
            this.depthFilter = new PorterDuffColorFilter(depthColor, PorterDuff.Mode.SRC_IN);
            this.scallopPaint.setStyle(Paint.Style.FILL);
            setBackgroundColor(Color.TRANSPARENT);
            setWillNotDraw(false);
            setClickable(true);
            initDrawable();
        }

        private static int darkenColor(int color, float factor) {
            return Color.argb(
                    Color.alpha(color),
                    Math.round(Color.red(color) * factor),
                    Math.round(Color.green(color) * factor),
                    Math.round(Color.blue(color) * factor)
            );
        }

        private void initDrawable() {
            if (docId == 0L) return;
            try {
                Class<?> aedCls = Class.forName("org.telegram.ui.Components.AnimatedEmojiDrawable");
                Object d = aedCls.getMethod("make", int.class, int.class, long.class).invoke(null, account, 24, docId);
                if (d instanceof Drawable) this.emojiDrawable = (Drawable) d;
            } catch (Throwable ignored) {
            }
        }

        @Override
        protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            attachViewQuiet(emojiDrawable, this);
            startLoop();
        }

        @Override
        protected void onDetachedFromWindow() {
            if (loopAnim != null) {
                loopAnim.cancel();
                loopAnim = null;
            }
            if (emojiDrawable != null) {
                try {
                    emojiDrawable.getClass().getMethod("removeView", View.class).invoke(emojiDrawable, this);
                } catch (Throwable ignored) {
                }
            }
            super.onDetachedFromWindow();
        }

        private void startLoop() {
            if (loopAnim != null) return;
            loopAnim = ValueAnimator.ofFloat(0f, 1f);
            loopAnim.setDuration(1000L);
            loopAnim.setRepeatCount(ValueAnimator.INFINITE);
            loopAnim.setInterpolator(new LinearInterpolator());
            final long[] prevMs = new long[]{System.currentTimeMillis()};
            loopAnim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                @Override
                public void onAnimationUpdate(ValueAnimator a) {
                    long now = System.currentTimeMillis();
                    float dt = Math.min(0.05f, Math.max(0.004f, (now - prevMs[0]) / 1000f));
                    prevMs[0] = now;
                    idlePhase += dt * 1.35f;
                    if (!dragging) {
                        if (Math.abs(velY) > 1.5f) {
                            rotY += velY * dt;
                            velY *= (float) Math.pow(0.18f, dt);
                        } else {
                            // Gently return tilt X/Y to 0 while figure-8 sway runs
                            rotX *= (float) Math.pow(0.08f, dt);
                            rotY = rotY % 360f;
                            if (rotY > 180f) rotY -= 360f;
                            if (rotY < -180f) rotY += 360f;
                            rotY *= (float) Math.pow(0.12f, dt);
                        }
                    }
                    invalidate();
                }
            });
            loopAnim.start();
        }

        @Override
        public boolean onTouchEvent(MotionEvent event) {
            int action = event.getActionMasked();
            long now = System.currentTimeMillis();
            if (action == MotionEvent.ACTION_DOWN) {
                dragging = true;
                velY = 0f;
                lastX = event.getX();
                lastY = event.getY();
                lastMoveMs = now;
                if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(true);
                return true;
            } else if (action == MotionEvent.ACTION_MOVE) {
                float dx = event.getX() - lastX;
                float dy = event.getY() - lastY;
                float dt = Math.max(0.008f, (now - lastMoveMs) / 1000f);
                rotY += dx * 0.65f;
                rotX = Math.max(-42f, Math.min(42f, rotX - dy * 0.45f));
                velY = (dx * 0.65f) / dt;
                lastX = event.getX();
                lastY = event.getY();
                lastMoveMs = now;
                invalidate();
                return true;
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                dragging = false;
                if (Math.abs(velY) < 25f) {
                    velY = 420f; // Crisp tap-to-spin impulse!
                } else {
                    velY = Math.max(-720f, Math.min(720f, velY));
                }
                return true;
            }
            return super.onTouchEvent(event);
        }

        private void buildScallopPath(float r, int lobes, float amp, float phase) {
            scallopPath.reset();
            int steps = 72;
            for (int i = 0; i <= steps; i++) {
                float ang = (float) (i * Math.PI * 2.0 / steps);
                float rad = r + (float) Math.sin(ang * lobes + phase) * amp;
                float px = (float) Math.cos(ang) * rad;
                float py = (float) Math.sin(ang) * rad;
                if (i == 0) scallopPath.moveTo(px, py);
                else scallopPath.lineTo(px, py);
            }
            scallopPath.close();
        }

        /**
         * Samples the outer contour / edge pixels of a multi-color custom badge so the
         * extruded 3D side wall uses the icon's real border color (zero hollow gaps!).
         */
        private void sampleEdgeColorIfNeeded(boolean canOverride) {
            if (edgeSampled || emojiDrawable == null) return;
            if (canOverride) {
                edgeSampled = true;
                return;
            }
            try {
                int s = 32;
                android.graphics.Bitmap bmp = android.graphics.Bitmap.createBitmap(s, s, android.graphics.Bitmap.Config.ARGB_8888);
                Canvas bc = new Canvas(bmp);
                emojiDrawable.setColorFilter(null);
                emojiDrawable.setAlpha(255);
                emojiDrawable.setBounds(0, 0, s, s);
                emojiDrawable.draw(bc);
                long sr = 0, sg = 0, sb = 0, cnt = 0;
                // Check border pixels adjacent to transparency (contour!)
                for (int y = 0; y < s; y++) {
                    for (int x = 0; x < s; x++) {
                        int px = bmp.getPixel(x, y);
                        int a = Color.alpha(px);
                        if (a < 140) continue;
                        boolean isEdge = (x == 0 || y == 0 || x == s - 1 || y == s - 1);
                        if (!isEdge) {
                            if (Color.alpha(bmp.getPixel(x - 1, y)) < 80
                                    || Color.alpha(bmp.getPixel(x + 1, y)) < 80
                                    || Color.alpha(bmp.getPixel(x, y - 1)) < 80
                                    || Color.alpha(bmp.getPixel(x, y + 1)) < 80) {
                                isEdge = true;
                            }
                        }
                        if (isEdge) {
                            sr += Color.red(px);
                            sg += Color.green(px);
                            sb += Color.blue(px);
                            cnt++;
                        }
                    }
                }
                bmp.recycle();
                if (cnt > 0) {
                    int edgeCol = Color.rgb((int) (sr / cnt), (int) (sg / cnt), (int) (sb / cnt));
                    sampledEdgeColor = edgeCol;
                    edgeFilter = new PorterDuffColorFilter(darkenColor(edgeCol, 0.86f), PorterDuff.Mode.SRC_IN);
                    depthFilter = new PorterDuffColorFilter(darkenColor(edgeCol, 0.62f), PorterDuff.Mode.SRC_IN);
                    edgeSampled = true;
                }
            } catch (Throwable ignored) {
            }
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float cx = getWidth() / 2f;
            float cy = getHeight() / 2f;
            float rad = Math.min(cx, cy) * 0.94f;

            // 1. Soft circular aura (zero square box!)
            int auraCol = sampledEdgeColor != 0 ? sampledEdgeColor : glowColor;
            float safeRad = Math.max(1f, rad);
            if (cachedGlowGradient == null
                    || cachedGlowCx != cx
                    || cachedGlowCy != cy
                    || cachedGlowRad != safeRad
                    || cachedGlowColor != auraCol
                    || cachedGlowAlpha != glowAlpha) {
                int gA = Color.argb(glowAlpha, Color.red(auraCol), Color.green(auraCol), Color.blue(auraCol));
                int gZ = Color.argb(0, Color.red(auraCol), Color.green(auraCol), Color.blue(auraCol));
                cachedGlowGradient = new RadialGradient(cx, cy, safeRad, gA, gZ, Shader.TileMode.CLAMP);
                cachedGlowCx = cx;
                cachedGlowCy = cy;
                cachedGlowRad = safeRad;
                cachedGlowColor = auraCol;
                cachedGlowAlpha = glowAlpha;
                glowPaint.setShader(cachedGlowGradient);
            }
            canvas.drawCircle(cx, cy, rad, glowPaint);

            // 2. Solid extruded 3D medallion centered at z=0 with dense slices (zero hollow gaps at 90 deg!)
            float drawRotY = rotY + (dragging ? 0f : (float) Math.sin(idlePhase) * 20f);
            float drawRotX = rotX + (dragging ? 0f : (float) Math.cos(idlePhase * 0.7f) * 10f);
            float bobY = dragging ? 0f : (float) Math.sin(idlePhase * 1.6f) * YiwayDexBridge.dpf(3.2f);

            // Determine facing direction so back-to-front ordering stays exact through full 360° spin!
            double ryRad = Math.toRadians(drawRotY);
            double cosY = Math.cos(ryRad);
            boolean frontFacing = cosY >= 0.0;

            canvas.save();
            canvas.translate(cx, cy + bobY);

            int half = iconPx / 2;
            boolean canOverride = false;
            if (emojiDrawable != null) {
                try {
                    canOverride = Boolean.TRUE.equals(emojiDrawable.getClass().getMethod("canOverrideColor").invoke(emojiDrawable));
                } catch (Throwable ignored) {
                }
            }
            sampleEdgeColorIfNeeded(canOverride);

            // 3D volumetric scalloped medallion halo (6 dense layers behind the badge coin!)
            if (showScallop) {
                buildScallopPath(iconPx * 0.58f, 8, iconPx * 0.055f, idlePhase * 0.55f);
                float haloBaseZ = frontFacing ? YiwayDexBridge.dpf(9.2f) : -YiwayDexBridge.dpf(9.2f);
                float haloStep = YiwayDexBridge.dpf(0.85f);
                for (int hl = 5; hl >= 0; hl--) {
                    canvas.save();
                    camera.save();
                    camera.setLocation(0f, 0f, -9f);
                    camera.rotateX(drawRotX);
                    camera.rotateY(drawRotY);
                    camera.translate(0f, 0f, haloBaseZ + (frontFacing ? hl * haloStep : -hl * haloStep));
                    camera.getMatrix(matrix);
                    camera.restore();
                    canvas.concat(matrix);
                    int shade = 34 + (5 - hl) * 10;
                    scallopPaint.setColor(Color.argb(Math.min(82, shade), Color.red(accentColor), Color.green(accentColor), Color.blue(accentColor)));
                    canvas.drawPath(scallopPath, scallopPaint);
                    canvas.restore();
                }
            }

            // Solid stacked extrusion: 23 dense layers from -halfDepth to +halfDepth (step ~0.58dp -> ZERO hollow gap!)
            int halfCount = 11;
            float sliceStep = YiwayDexBridge.dpf(0.58f);
            int start = frontFacing ? halfCount : -halfCount;
            int end = frontFacing ? -halfCount : halfCount;
            int dir = frontFacing ? -1 : 1;

            for (int layer = start; frontFacing ? (layer >= end) : (layer <= end); layer += dir) {
                canvas.save();
                camera.save();
                camera.setLocation(0f, 0f, -9f);
                camera.rotateX(drawRotX);
                camera.rotateY(drawRotY);
                camera.translate(0f, 0f, layer * sliceStep);
                camera.getMatrix(matrix);
                camera.restore();
                canvas.concat(matrix);

                if (emojiDrawable != null) {
                    // Subtle bevel/chamfer on the 3 outermost front/back slices (0.93 -> 0.97 -> 0.99 -> 1.0)
                    int edgeDist = Math.min(layer + halfCount, halfCount - layer);
                    float bevelScale = edgeDist == 0 ? 0.93f : (edgeDist == 1 ? 0.97f : (edgeDist == 2 ? 0.99f : 1.0f));
                    if (bevelScale < 0.999f) {
                        canvas.scale(bevelScale, bevelScale);
                    }
                    emojiDrawable.setBounds(-half, -half, half, half);
                    boolean isFrontFace = (layer == -halfCount);
                    boolean isBackFace = (layer == halfCount);
                    if (isFrontFace) {
                        emojiDrawable.setAlpha(255);
                        emojiDrawable.setColorFilter(canOverride ? mainFilter : null);
                    } else if (isBackFace) {
                        emojiDrawable.setAlpha(255);
                        emojiDrawable.setColorFilter(canOverride ? mainFilter : edgeFilter);
                    } else {
                        // Solid opaque side wall in icon contour/edge color with gentle shading
                        float t = (layer + halfCount) / (float) (2 * halfCount); // 0=front, 1=back
                        emojiDrawable.setAlpha(255);
                        emojiDrawable.setColorFilter(t < 0.55f ? edgeFilter : depthFilter);
                    }
                    emojiDrawable.draw(canvas);
                } else if (layer == -halfCount) {
                    fallbackCirclePaint.setColor(accentColor);
                    canvas.drawCircle(0, 0, half * 0.65f, fallbackCirclePaint);
                }
                canvas.restore();
            }
            if (emojiDrawable != null) {
                emojiDrawable.setColorFilter(null);
                emojiDrawable.setAlpha(255);
            }
            canvas.restore();
        }
    }
}

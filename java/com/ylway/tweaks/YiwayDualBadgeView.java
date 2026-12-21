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
     * Extruded 3D standard arrow WITHOUT sparkles and WITHOUT backdrop halo,
     * with engraved #number on the BACK side (smaller, badge-accent colored, seeded offset & tilt!).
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
        Badge3DCanvas arrow = new Badge3DCanvas(
                ctx, 0, 5391059537102927631L, accentColor, accentColor, 122f,
                48, false, false, engravedNumber != null ? engravedNumber : ""
        );
        int size = YiwayDexBridge.dp(158f);
        root.addView(arrow, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        return root;
    }

    /**
     * Instantiates exteraGram/Telegram's NATIVE StarParticlesView behind 3D badges (zero custom star drawing!).
     */
    private static View createNativeStarParticles(Context ctx, int count) {
        try {
            Class<?> spvCls = Class.forName("org.telegram.ui.Components.Premium.StarParticlesView");
            Constructor<?> ctor = spvCls.getConstructor(Context.class, int.class);
            View spv = (View) ctor.newInstance(ctx, Math.max(12, count));
            try {
                Field fDrw = spvCls.getDeclaredField("drawable");
                fDrw.setAccessible(true);
                Object drw = fDrw.get(spv);
                if (drw != null) {
                    try { drw.getClass().getField("useGradient").setBoolean(drw, false); } catch (Throwable ignored) {}
                    try { drw.getClass().getField("useBlur").setBoolean(drw, false); } catch (Throwable ignored) {}
                    try { drw.getClass().getField("forceMaxAlpha").setBoolean(drw, true); } catch (Throwable ignored) {}
                    try { drw.getClass().getField("checkBounds").setBoolean(drw, true); } catch (Throwable ignored) {}
                    try { drw.getClass().getMethod("init").invoke(drw); } catch (Throwable ignored) {}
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

    /**
     * Wraps a badge sheet card so dragging DOWN from ANY area OUTSIDE the 3D badge smoothly dismisses it,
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
            private long downTime = 0L;
            private boolean inBadge = false;
            private boolean dragging = false;

            @Override
            public boolean onInterceptTouchEvent(MotionEvent ev) {
                int action = ev.getActionMasked();
                if (action == MotionEvent.ACTION_DOWN) {
                    downRawY = ev.getRawY();
                    downRawX = ev.getRawX();
                    downTime = ev.getEventTime();
                    dragging = false;
                    inBadge = false;
                    if (badge3DRegion != null && badge3DRegion.isShown()) {
                        badge3DRegion.getGlobalVisibleRect(badgeRect);
                        inBadge = badgeRect.contains(Math.round(downRawX), Math.round(downRawY));
                    }
                    return false;
                }
                if (action == MotionEvent.ACTION_MOVE && !inBadge) {
                    float dy = ev.getRawY() - downRawY;
                    float dx = ev.getRawX() - downRawX;
                    if (dy > touchSlop && dy > Math.abs(dx) * 1.15f) {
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
                    float dy = Math.max(0f, ev.getRawY() - downRawY);
                    card.setTranslationY(dy);
                    return true;
                }
                if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                    dragging = false;
                    float dy = ev.getRawY() - downRawY;
                    long dt = Math.max(1L, ev.getEventTime() - downTime);
                    float velY = (dy / dt) * 1000f;
                    if (dy > YiwayDexBridge.dpf(92f) || (velY > YiwayDexBridge.dpf(850f) && dy > YiwayDexBridge.dpf(32f))) {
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
            View particles = createNativeStarParticles(ctx, 28);
            if (particles != null) {
                root.addView(particles, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(178f), Gravity.CENTER
                ));
            }
        }
        // Clean 3D badge WITHOUT scalloped backdrop halo and WITHOUT custom star particles!
        Badge3DCanvas badgeView = new Badge3DCanvas(
                ctx, account, docId, accentColor, glowColor, 122f,
                showParticles ? 78 : 42, false, false, backNumberText
        );
        int size = YiwayDexBridge.dp(158f);
        root.addView(badgeView, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        return root;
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

        if (leftIsCustom || showCherryParticles) {
            View particles = createNativeStarParticles(ctx, 32);
            if (particles != null) {
                root.addView(particles, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, YiwayDexBridge.dp(170f), Gravity.CENTER
                ));
            }
        }
        int size = YiwayDexBridge.dp(134f);
        // Clean 3D icons WITHOUT scalloped backdrop halo and WITHOUT custom star particles!
        Badge3DCanvas left = new Badge3DCanvas(
                ctx, account, leftDocId, leftTint, leftTint, 94f,
                leftIsCustom ? 72 : 42, false, false, leftBackNumber
        );
        LinearLayout.LayoutParams lpL = new LinearLayout.LayoutParams(size, size);
        lpL.rightMargin = YiwayDexBridge.dp(14f);
        row.addView(left, lpL);

        int cherryColor = cherryDev ? CHERRY_DEV_COLOR : (cherryEpicBlue ? CHERRY_EPIC_COLOR : CHERRY_STD_COLOR);
        int cherryGlow = cherryEpicBlue ? CHERRY_EPIC_GLOW : cherryColor;
        Badge3DCanvas right = new Badge3DCanvas(
                ctx, account, cherryDocId, cherryColor, cherryGlow, 94f,
                showCherryParticles ? 82 : 40, false, false, cherryBackNumber
        );
        row.addView(right, new LinearLayout.LayoutParams(size, size));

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
            addTo.invoke(null, (Context) act, cb, resourcesProvider, null, null, null);
            return target.getChildCount() > 0;
        } catch (Throwable t) {
            android.util.Log.w("YiwayDualBadgeView", "populateNativePerks failed: " + t);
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
        private final boolean showSparkles;
        private final boolean showScallop;
        private final String backNumberText;
        private final Paint backNumPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        private Drawable emojiDrawable;
        private PorterDuffColorFilter mainFilter;
        private PorterDuffColorFilter edgeFilter;
        private PorterDuffColorFilter depthFilter;
        private boolean edgeSampled = false;
        private int sampledEdgeColor = 0;
        private final Camera camera = new Camera();
        private final Matrix matrix = new Matrix();
        private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint scallopPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint sparklePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path scallopPath = new Path();
        private final Path starPath = new Path();

        // Sparkle seeds (angle, radius factor, size dp, phase)
        private final float[][] sparkles = new float[][]{
                {0.35f, 0.86f, 6.2f, 0.0f},
                {1.45f, 0.92f, 4.4f, 1.3f},
                {2.25f, 0.84f, 5.8f, 2.1f},
                {3.05f, 0.94f, 4.8f, 3.0f},
                {3.92f, 0.82f, 6.8f, 4.2f},
                {4.85f, 0.91f, 4.6f, 5.0f},
                {5.55f, 0.85f, 5.5f, 0.8f},
        };

        private float rotY = 0f;
        private float rotX = 0f;
        private float velY = 0f;
        private float idlePhase = 0f;
        private float lastX = 0f;
        private float lastY = 0f;
        private long lastMoveMs = 0L;
        private boolean dragging = false;

        private ValueAnimator loopAnim;

        Badge3DCanvas(Context ctx, int account, long docId, int accentColor, int glowColor, float iconDp, int glowAlpha, boolean showSparkles, boolean showScallop) {
            this(ctx, account, docId, accentColor, glowColor, iconDp, glowAlpha, showSparkles, showScallop, "");
        }

        Badge3DCanvas(Context ctx, int account, long docId, int accentColor, int glowColor, float iconDp, int glowAlpha, boolean showSparkles, boolean showScallop, String backNumberText) {
            super(ctx);
            this.account = account;
            this.docId = docId;
            this.accentColor = accentColor;
            this.depthColor = darkenColor(accentColor, 0.56f);
            this.glowColor = glowColor;
            this.glowAlpha = glowAlpha;
            this.iconPx = YiwayDexBridge.dp(iconDp);
            this.showSparkles = showSparkles;
            this.showScallop = showScallop;
            this.backNumberText = backNumberText != null ? backNumberText.trim() : "";
            this.backNumPaint.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            this.backNumPaint.setTextAlign(Paint.Align.CENTER);
            // Smaller, badge-accent colored, seeded offset & tilt on the back!
            this.backNumPaint.setTextSize(YiwayDexBridge.dpf(Math.max(8.5f, iconDp * 0.095f)));
            this.backNumPaint.setColor(accentColor);
            this.backNumPaint.setShadowLayer(YiwayDexBridge.dpf(1.5f), 0f, YiwayDexBridge.dpf(0.6f), 0x88000000);
            this.mainFilter = new PorterDuffColorFilter(accentColor, PorterDuff.Mode.SRC_IN);
            this.edgeFilter = new PorterDuffColorFilter(darkenColor(accentColor, 0.78f), PorterDuff.Mode.SRC_IN);
            this.depthFilter = new PorterDuffColorFilter(depthColor, PorterDuff.Mode.SRC_IN);
            this.scallopPaint.setStyle(Paint.Style.FILL);
            this.sparklePaint.setStyle(Paint.Style.FILL);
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

        private void drawFourPointStar(Canvas c, float x, float y, float r, float alpha) {
            if (alpha <= 0.02f) return;
            sparklePaint.setColor(Color.argb(
                    Math.min(255, Math.round(alpha * 255f)),
                    Color.red(glowColor), Color.green(glowColor), Color.blue(glowColor)
            ));
            float inner = r * 0.28f;
            starPath.reset();
            starPath.moveTo(x, y - r);
            starPath.lineTo(x + inner, y - inner);
            starPath.lineTo(x + r, y);
            starPath.lineTo(x + inner, y + inner);
            starPath.lineTo(x, y + r);
            starPath.lineTo(x - inner, y + inner);
            starPath.lineTo(x - r, y);
            starPath.lineTo(x - inner, y - inner);
            starPath.close();
            c.drawPath(starPath, sparklePaint);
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
            int auraCol = (sampledEdgeColor != 0 && !showSparkles) ? sampledEdgeColor : glowColor;
            int gA = Color.argb(glowAlpha, Color.red(auraCol), Color.green(auraCol), Color.blue(auraCol));
            int gZ = Color.argb(0, Color.red(auraCol), Color.green(auraCol), Color.blue(auraCol));
            glowPaint.setShader(new RadialGradient(cx, cy, Math.max(1f, rad), gA, gZ, Shader.TileMode.CLAMP));
            canvas.drawCircle(cx, cy, rad, glowPaint);

            // 2. Crisp twinkling sparkles (ONLY when showSparkles == true!)
            if (showSparkles) {
                for (float[] sp : sparkles) {
                    float tw = (float) ((Math.sin(idlePhase * 2.2f + sp[3]) + 1.0) * 0.5);
                    float ang = sp[0] + (float) Math.sin(idlePhase * 0.4f + sp[3]) * 0.14f;
                    float dist = rad * sp[1];
                    float sx = cx + (float) Math.cos(ang) * dist;
                    float sy = cy + (float) Math.sin(ang) * dist;
                    drawFourPointStar(canvas, sx, sy, YiwayDexBridge.dpf(sp[2]) * (0.55f + 0.6f * tw), 0.28f + 0.72f * tw);
                }
            }

            // 3. Solid extruded 3D medallion centered at z=0 with dense slices (zero hollow gaps at 90 deg!)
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
                    Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
                    p.setColor(accentColor);
                    canvas.drawCircle(0, 0, half * 0.65f, p);
                }
                canvas.restore();
            }
            if (emojiDrawable != null) {
                emojiDrawable.setColorFilter(null);
                emojiDrawable.setAlpha(255);
            }

            // Random-looking (seeded by badge number) engraved number on the BACK side of EVERY badge!
            if (!frontFacing && !backNumberText.isEmpty()) {
                int numColor = sampledEdgeColor != 0 ? sampledEdgeColor : accentColor;
                backNumPaint.setColor(numColor);
                int seed = backNumberText.hashCode();
                float offX = ((seed & 0xFF) / 255f - 0.5f) * iconPx * 0.28f;
                float offY = (((seed >> 8) & 0xFF) / 255f - 0.5f) * iconPx * 0.24f;
                float tilt = (((seed >> 16) & 0xFF) / 255f - 0.5f) * 32f;
                canvas.save();
                camera.save();
                camera.setLocation(0f, 0f, -9f);
                camera.rotateX(drawRotX);
                camera.rotateY(drawRotY);
                camera.translate(0f, 0f, (halfCount + 1.2f) * sliceStep);
                camera.getMatrix(matrix);
                camera.restore();
                canvas.concat(matrix);
                canvas.scale(-1f, 1f);
                canvas.translate(offX, offY);
                canvas.rotate(tilt);
                Paint.FontMetrics fm = backNumPaint.getFontMetrics();
                float textY = -(fm.ascent + fm.descent) / 2f;
                canvas.drawText(backNumberText, 0f, textY, backNumPaint);
                canvas.restore();
            }
            canvas.restore();
        }
    }
}

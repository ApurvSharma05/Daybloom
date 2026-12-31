package app.wellbeing.local;

import android.app.Activity;
import android.app.AlertDialog;
import android.appwidget.AppWidgetManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

public final class MainActivity extends Activity {
    private static final int CHOOSE_FILE = 1;
    private LinearLayout content;
    private TextView status;
    private boolean busy;
    private boolean resumed;
    private final Runnable refreshPairedPc = () -> {
        if (PcConnection.paired(this)) refresh(null, true);
    };

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(getColor(R.color.page));
        if (Build.VERSION.SDK_INT >= 30) {
            scroll.setOnApplyWindowInsetsListener((view, insets) -> {
                var bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        content = column();
        content.setPadding(dp(20), dp(20), dp(20), dp(24));
        scroll.addView(content);
        setContentView(scroll);
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        render(PcConnection.cached(this), null);
        if (PcConnection.paired(this)) refresh(null);
    }

    @Override protected void onPause() {
        resumed = false;
        content.removeCallbacks(refreshPairedPc);
        super.onPause();
    }

    private void render(PcSummary current, String notice) {
        content.removeAllViews();
        LinearLayout title = new LinearLayout(this);
        title.setGravity(Gravity.CENTER_VERTICAL);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.mipmap.ic_launcher);
        title.addView(logo, new LinearLayout.LayoutParams(dp(42), dp(42)));
        TextView brand = label("Wellbeing for PC", 24, R.color.ink, true);
        brand.setPadding(dp(10), 0, 0, 0);
        title.addView(brand);
        add(content, title, 0);

        if (current == null) {
            LinearLayout setup = card();
            add(setup, label("Connect your Windows PC", 20, R.color.ink, true), 0);
            add(setup, label("Open Wellbeing on your PC and go to Settings → Android companion. Turn on sharing, then transfer the pairing file to this phone.", 15, R.color.muted, false), 8);
            add(setup, label("Keep both devices on the same Wi-Fi. You can also open a snapshot exported from your PC.", 14, R.color.muted, false), 8);
            add(setup, button("Open Wellbeing file", true, v -> chooseFile()), 16);
            add(content, setup, 17);
        } else {
            FrameLayout chart = new FrameLayout(this);
            ImageView ring = new ImageView(this);
            ring.setImageBitmap(UsageRing.draw(current, 640));
            ring.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            chart.addView(ring, new FrameLayout.LayoutParams(-1, dp(216)));
            LinearLayout center = column();
            center.setGravity(Gravity.CENTER);
            boolean today = current.date().equals(java.time.LocalDate.now());
            center.addView(label(today ? "TODAY" : current.dateLabel(), 13, R.color.muted, true), -2, -2);
            TextView total = label(PcSummary.duration(current.today()), 35, R.color.ink, true);
            total.setGravity(Gravity.CENTER);
            total.setMaxLines(1);
            total.setAutoSizeTextTypeUniformWithConfiguration(14, 35, 1, android.util.TypedValue.COMPLEX_UNIT_SP);
            center.addView(total, new LinearLayout.LayoutParams(dp(166), dp(49)));
            center.addView(label("PC screen time", 14, R.color.muted, false), -2, -2);
            chart.addView(center, new FrameLayout.LayoutParams(-1, -2, Gravity.CENTER));
            add(content, chart, 16);

            LinearLayout comparison = new LinearLayout(this);
            comparison.addView(metric("Yesterday", current.yesterday()), new LinearLayout.LayoutParams(0, -2, 1));
            comparison.addView(metric("Last 7 days", current.week()), new LinearLayout.LayoutParams(0, -2, 1));
            add(content, comparison, 14);

            LinearLayout apps = card();
            add(apps, label("Most used on the PC", 17, R.color.ink, true), 0);
            if (current.today() == 0) add(apps, label("No PC activity recorded for this day.", 14, R.color.muted, false), 9);
            long other = current.otherSeconds();
            for (int i = 0; i < current.apps().size() + (other > 0 ? 1 : 0); i++) {
                boolean remainder = i == current.apps().size();
                PcSummary.AppTime app = remainder ? new PcSummary.AppTime("Other", other) : current.apps().get(i);
                LinearLayout row = new LinearLayout(this);
                row.setGravity(Gravity.CENTER_VERTICAL);
                View dot = new View(this);
                GradientDrawable swatch = new GradientDrawable();
                swatch.setShape(GradientDrawable.OVAL);
                swatch.setColor(UsageRing.COLORS[remainder ? 3 : i]);
                dot.setBackground(swatch);
                row.addView(dot, new LinearLayout.LayoutParams(dp(10), dp(10)));
                TextView name = label(app.name(), 15, R.color.ink, false);
                name.setPadding(dp(10), 0, 0, 0);
                row.addView(name, new LinearLayout.LayoutParams(0, -2, 1));
                TextView time = label(PcSummary.duration(app.seconds()), 14, R.color.muted, true);
                time.setPadding(dp(8), 0, 0, 0);
                row.addView(time);
                add(apps, row, 10);
            }
            add(content, apps, 12);
        }

        status = label(notice != null ? notice : PcConnection.syncLabel(this), 13, R.color.muted, false);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (current != null && notice == null && !PcConnection.paired(this)) status.setText("Imported snapshot");
        add(content, status, 14);
        if (PcConnection.paired(this)) {
            add(content, button("Refresh from PC", true, v -> refresh(null)), 8);
            add(content, button("Disconnect PC", false, v -> confirmDisconnect()), 6);
        } else if (current != null) {
            add(content, button("Open another Wellbeing file", true, v -> chooseFile()), 8);
        }
        AppWidgetManager widgets = getSystemService(AppWidgetManager.class);
        if (widgets != null && widgets.isRequestPinAppWidgetSupported()) {
            add(content, button("Add home screen widget", false,
                    v -> {
                        String[] labels = java.util.Arrays.stream(WellbeingWidget.SIZES)
                                .map(WellbeingWidget.Size::label).toArray(String[]::new);
                        new AlertDialog.Builder(this).setTitle("Choose widget size")
                                .setItems(labels, (dialog, index) -> {
                                    var provider = WellbeingWidget.SIZES[index].provider();
                                    widgets.requestPinAppWidget(new ComponentName(this, provider), null, null);
                                }).show();
                    }), 8);
        } else {
            add(content, label("Add the Wellbeing for PC widget from your Android home screen.", 13, R.color.muted, false), 12);
        }
        add(content, button("Widget theme packs", false,
                v -> startActivity(new Intent(this, WidgetThemesActivity.class))), 7);
    }

    private void chooseFile() {
        if (busy) return;
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        picker.addCategory(Intent.CATEGORY_OPENABLE);
        picker.setType("*/*");
        startActivityForResult(picker, CHOOSE_FILE);
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == CHOOSE_FILE && result == RESULT_OK && data != null && data.getData() != null) {
            refresh(data.getData());
        }
    }

    private void refresh(Uri file) {
        refresh(file, false);
    }

    private void refresh(Uri file, boolean automatic) {
        if (busy) return;
        content.removeCallbacks(refreshPairedPc);
        busy = true;
        if (!automatic) status.setText(file == null ? "Connecting to the PC…" : "Opening Wellbeing file…");
        PcConnection.WORK.execute(() -> {
            PcSummary result;
            String message;
            try {
                result = file == null ? PcConnection.sync(this) : PcConnection.importFile(this, file);
                message = null;
            } catch (Exception failure) {
                result = PcConnection.cached(this);
                message = file == null ? "PC unavailable. " + PcConnection.syncLabel(this) :
                        "Couldn’t open this file or reach the PC. Check that sharing is on and both devices are on the same Wi-Fi.";
            }
            PcSummary latest = result;
            String notice = message;
            runOnUiThread(() -> {
                busy = false;
                if (!isDestroyed()) {
                    boolean paired = PcConnection.paired(this);
                    if (file != null || paired) render(latest, notice);
                    if (resumed && paired) content.postDelayed(refreshPairedPc, notice == null ? 60_000 : 15_000);
                }
                WellbeingWidget.paintAll(this);
            });
        });
    }

    private void confirmDisconnect() {
        if (busy) return;
        new AlertDialog.Builder(this).setTitle("Disconnect this PC?")
                .setMessage("The pairing and cached summary will be cleared from this phone.")
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Disconnect", (dialog, which) -> {
                    PcConnection.clear(this);
                    content.removeCallbacks(refreshPairedPc);
                    render(null, null);
                    WellbeingWidget.paintAll(this);
                }).show();
    }

    private LinearLayout column() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        return layout;
    }

    private LinearLayout metric(String title, long seconds) {
        LinearLayout metric = column();
        metric.setGravity(Gravity.CENTER);
        metric.addView(label(PcSummary.duration(seconds), 24, R.color.ink, true), -2, -2);
        metric.addView(label(title, 14, R.color.muted, false), -2, -2);
        return metric;
    }

    private LinearLayout card() {
        LinearLayout layout = column();
        layout.setPadding(dp(16), dp(15), dp(16), dp(15));
        GradientDrawable background = background(R.color.surface);
        background.setStroke(dp(1), getColor(R.color.line));
        layout.setBackground(background);
        return layout;
    }

    private GradientDrawable background(int color) {
        GradientDrawable background = new GradientDrawable();
        background.setColor(getColor(color));
        background.setCornerRadius(dp(12));
        return background;
    }

    private TextView label(String value, int size, int color, boolean medium) {
        TextView text = new TextView(this);
        text.setText(value);
        text.setTextSize(size);
        text.setTextColor(getColor(color));
        if (medium) text.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return text;
    }

    private Button button(String value, boolean primary, View.OnClickListener action) {
        Button button = new Button(this);
        button.setText(value);
        button.setAllCaps(false);
        button.setTextColor(getColor(primary ? R.color.on_accent : R.color.accent));
        button.setMinHeight(dp(48));
        button.setBackground(new RippleDrawable(ColorStateList.valueOf(0x227B639C),
                background(primary ? R.color.accent : R.color.soft), null));
        button.setOnClickListener(action);
        return button;
    }

    private void add(LinearLayout container, View view, int top) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(top);
        container.addView(view, params);
    }

    private int dp(int pixels) {
        return Math.round(pixels * getResources().getDisplayMetrics().density);
    }
}

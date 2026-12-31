package app.wellbeing.local;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public final class WidgetThemesActivity extends Activity {
    private static final int SAVE_THEME = 1;
    private LinearLayout content;
    private String savingId;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null) savingId = state.getString("savingId");
        ScrollView root = new ScrollView(this);
        root.setBackgroundColor(getColor(R.color.page));
        if (Build.VERSION.SDK_INT >= 30) {
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                var bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(20), dp(14), dp(20), dp(20));
        root.addView(content);
        setContentView(root);
        render();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putString("savingId", savingId);
        super.onSaveInstanceState(state);
    }

    private void render() {
        content.removeAllViews();
        String active = WidgetTheme.activeId(this);
        add(content, button("‹ Back", this::finish), 0);
        add(content, label("Widget themes", 28, getColor(R.color.ink), true), 9);
        add(content, label("Choose how PC screen time looks on your home screen.", 14, getColor(R.color.muted), false), 3);
        Button system = button("System theme", () -> apply("system"));
        system.setEnabled(!"system".equals(active));
        add(content, system, 6);

        PcSummary data = PcConnection.cached(this);
        if (data == null) {
            add(content, label("Preview with sample activity", 13, getColor(R.color.muted), false), 8);
            data = new PcSummary(java.time.LocalDate.now(), 13320, 0, 0, Arrays.asList(
                    new PcSummary.AppTime("Visual Studio Code", 6240),
                    new PcSummary.AppTime("Google Chrome", 4440),
                    new PcSummary.AppTime("Spotify", 2640)));
        }
        for (WidgetTheme theme : WidgetTheme.catalog(this).values()) {
            add(content, label(theme.name(), 19, getColor(R.color.ink), true), 12);
            add(content, label(theme.description(), 13, getColor(R.color.muted), false), 1);
            FrameLayout card = new FrameLayout(this);
            var sample = WellbeingWidget.chart(this, theme, data, 4, 2, 168);
            card.addView(sample.apply(this, card), new FrameLayout.LayoutParams(-1, dp(168)));
            card.setContentDescription(theme.name() + " sample chart");
            add(content, card, 6);

            boolean installed = WidgetTheme.installed(this, theme.id()) != null;
            LinearLayout actions = new LinearLayout(this);
            Button use = button(active.equals(theme.id()) ? "Applied" : installed ? "Apply" : "Install", () -> {
                if (installed) apply(theme.id());
                else {
                    WidgetTheme.install(this, theme);
                    render();
                }
            });
            use.setEnabled(!active.equals(theme.id()));
            actions.addView(use, new LinearLayout.LayoutParams(0, -2, 1));
            actions.addView(button("Download pack", () -> saveTheme(theme.id())), new LinearLayout.LayoutParams(0, -2, 1));
            add(content, actions, 3);
        }
    }

    private void apply(String id) {
        WidgetTheme.apply(this, id);
        render();
    }

    private void saveTheme(String id) {
        savingId = id;
        Intent file = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        file.addCategory(Intent.CATEGORY_OPENABLE);
        file.setType("application/json");
        file.putExtra(Intent.EXTRA_TITLE, id + ".wellbeing-theme.json");
        startActivityForResult(file, SAVE_THEME);
    }

    @Override protected void onActivityResult(int request, int result, Intent file) {
        super.onActivityResult(request, result, file);
        if (request != SAVE_THEME || result != RESULT_OK || file == null || file.getData() == null) return;
        WidgetTheme theme = WidgetTheme.catalog(this).get(savingId);
        if (theme == null) return;
        try (OutputStream output = getContentResolver().openOutputStream(file.getData())) {
            if (output == null) throw new IllegalStateException();
            output.write(theme.pack().toString(2).getBytes(StandardCharsets.UTF_8));
            Toast.makeText(this, "Theme pack saved", Toast.LENGTH_SHORT).show();
        } catch (Exception ignored) {
            Toast.makeText(this, "Couldn’t save the theme pack", Toast.LENGTH_SHORT).show();
        }
    }

    private TextView label(String text, int size, int color, boolean bold) {
        TextView label = new TextView(this);
        label.setText(text);
        label.setTextSize(size);
        label.setTextColor(color);
        if (bold) label.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return label;
    }

    private Button button(String caption, Runnable action) {
        Button button = new Button(this);
        button.setText(caption);
        button.setAllCaps(false);
        button.setTextColor(getColor(R.color.accent));
        button.setOnClickListener(view -> action.run());
        return button;
    }

    private void add(LinearLayout container, android.view.View view, int top) {
        LinearLayout.LayoutParams bounds = new LinearLayout.LayoutParams(-1, -2);
        bounds.topMargin = dp(top);
        container.addView(view, bounds);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}

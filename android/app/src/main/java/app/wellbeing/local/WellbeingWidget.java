package app.wellbeing.local;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.View;
import android.widget.RemoteViews;

public class WellbeingWidget extends AppWidgetProvider {
    // Each fixed grid entry needs a distinct provider. Keep the original ID for existing 4 × 2 widgets.
    public static final class W1x1 extends WellbeingWidget {}
    public static final class W2x1 extends WellbeingWidget {}
    public static final class W3x1 extends WellbeingWidget {}
    public static final class W4x1 extends WellbeingWidget {}
    public static final class W1x2 extends WellbeingWidget {}
    public static final class W2x2 extends WellbeingWidget {}
    public static final class W3x2 extends WellbeingWidget {}

    record Size(int columns, int rows, Class<? extends WellbeingWidget> provider) {
        String label() {
            int apps = maxItems(columns, rows) - 1;
            return columns + " × " + rows + "    " + (apps == 0 ? "PC total" :
                    apps == 1 ? "Total + top app" : "Total + top " + apps + " apps");
        }
    }

    private static int maxItems(int columns, int rows) {
        return rows == 1 ? columns : columns == 1 ? 2 : 4;
    }

    static final Size[] SIZES = {
            new Size(1, 1, W1x1.class), new Size(2, 1, W2x1.class),
            new Size(3, 1, W3x1.class), new Size(4, 1, W4x1.class),
            new Size(1, 2, W1x2.class), new Size(2, 2, W2x2.class),
            new Size(3, 2, W3x2.class), new Size(4, 2, WellbeingWidget.class)
    };
    private static final int[] GLASS_BARS = {0xffded2ff, 0xff49aeff, 0xff62efce, 0xffffb390};

    @Override public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        paintAll(context);
        if (!PcConnection.paired(context) || !PcConnection.WIDGET_SYNC.compareAndSet(false, true)) return;
        PendingResult pending = goAsync();
        PcConnection.WORK.execute(() -> {
            try {
                PcConnection.sync(context);
            } catch (Exception ignored) {
                // Keep the last snapshot with its original sync timestamp while the PC is offline.
            } finally {
                try {
                    paintAll(context);
                } finally {
                    PcConnection.WIDGET_SYNC.set(false);
                    pending.finish();
                }
            }
        });
    }

    @Override public void onAppWidgetOptionsChanged(Context context, AppWidgetManager manager, int id, Bundle options) {
        paintAll(context);
    }

    static void paintAll(Context context) {
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        WidgetTheme theme = WidgetTheme.installed(context, WidgetTheme.activeId(context));
        PcSummary data = PcConnection.cached(context);
        PendingIntent open = PendingIntent.getActivity(context, 0, new Intent(context, MainActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        String description = data == null ? null : "PC · " + data.dateLabel() + " · " +
                (PcConnection.paired(context) ? PcConnection.syncLabel(context) : "Imported snapshot");
        for (Size size : SIZES) {
            ComponentName component = new ComponentName(context, size.provider());
            for (int id : manager.getAppWidgetIds(component)) {
                int height = manager.getAppWidgetOptions(id).getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT);
                RemoteViews views = chart(context, theme, data, size.columns(), size.rows(), height);
                views.setContentDescription(R.id.widget_root, description);
                views.setOnClickPendingIntent(R.id.widget_root, open);
                manager.updateAppWidget(id, views);
            }
        }
    }

    static RemoteViews chart(Context context, WidgetTheme theme, PcSummary data,
                            int columns, int rows, int height) {
        RemoteViews views = new RemoteViews(context.getPackageName(), R.layout.wellbeing_widget);
        boolean glass = theme != null && "glass".equals(theme.id());
        if (glass) views.setImageViewResource(R.id.widget_background, R.drawable.widget_glass);
        else if (theme != null) views.setImageViewBitmap(R.id.widget_background, theme.background());
        else views.setImageViewResource(R.id.widget_background, R.drawable.widget_surface);
        int ink = theme == null ? context.getColor(R.color.ink) : theme.ink();
        views.setTextColor(R.id.widget_empty, ink);
        views.setTextViewText(R.id.widget_empty, context.getString(
                columns == 1 ? R.string.widget_connect_short : R.string.widget_connect));
        views.setViewVisibility(R.id.widget_empty, data == null ? View.VISIBLE : View.GONE);
        views.removeAllViews(R.id.widget_bars);
        if (data == null) return views;

        float density = context.getResources().getDisplayMetrics().density;
        if (columns == 1 && rows == 1) {
            int pad = Math.round(4 * density);
            views.setViewPadding(R.id.widget_bars, pad, pad, pad, pad);
            RemoteViews ring = new RemoteViews(context.getPackageName(), R.layout.widget_ring);
            ring.setImageViewBitmap(R.id.usage_ring, UsageRing.draw(data, 192));
            ring.setTextViewText(R.id.ring_duration, PcSummary.duration(data.today()));
            ring.setTextColor(R.id.ring_duration, ink);
            views.addView(R.id.widget_bars, ring);
            return views;
        }
        if (height <= 0) height = rows == 1 ? 52 : 110;
        int limit = maxItems(columns, rows);
        boolean inline = columns >= 3 && height < limit * 28 + 8;
        int count = Math.min(1 + data.apps().size(), limit);
        if (inline) count = Math.min(count, Math.max(1, (height - 6) / 16));
        int layout = columns == 1 ? R.layout.widget_stat : inline ? R.layout.widget_inline : R.layout.widget_bar;
        int x = Math.round(density * (columns == 1 ? 5 : columns == 2 ? 10 : 16));
        int y = Math.round(density * (height < 64 ? 2 : inline ? 4 : 8));
        views.setViewPadding(R.id.widget_bars, x, y, x, y);
        int barColor = theme == null ? context.getColor(R.color.accent) : ink;
        String total = columns <= 2 || inline ? "Total" : context.getString(R.string.widget_total);
        for (int i = 0; i < count; i++) {
            String name = i == 0 ? total : data.apps().get(i - 1).name();
            long seconds = i == 0 ? data.today() : data.apps().get(i - 1).seconds();
            if (columns <= 2 && name.equals("Visual Studio Code")) name = "VS Code";
            RemoteViews row = new RemoteViews(context.getPackageName(), layout);
            row.setTextViewText(R.id.app_name, name);
            row.setTextViewText(R.id.app_duration, PcSummary.duration(seconds));
            if (columns == 2 || (columns > 1 && height < count * 27 + 16)) {
                row.setTextViewTextSize(R.id.app_name, TypedValue.COMPLEX_UNIT_SP, 11);
                row.setTextViewTextSize(R.id.app_duration, TypedValue.COMPLEX_UNIT_SP, 11);
            }
            row.setTextColor(R.id.app_name, ink);
            row.setTextColor(R.id.app_duration, ink);
            Bitmap bar = Bitmap.createBitmap(768, 14, Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(bar);
            Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
            paint.setColor((ink & 0xffffff) | 0x38000000);
            canvas.drawRoundRect(0, 0, 768, 14, 7, 7, paint);
            paint.setColor(glass ? GLASS_BARS[i] : barColor);
            canvas.drawRoundRect(0, 0, 768f * Math.min(data.today(), seconds) / Math.max(1, data.today()), 14, 7, 7, paint);
            row.setImageViewBitmap(R.id.app_bar, bar);
            views.addView(R.id.widget_bars, row);
        }
        return views;
    }
}

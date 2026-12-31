package app.wellbeing.local;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;

final class UsageRing {
    static final int[] COLORS = {0xff4988f7, 0xffef6454, 0xfff6b52a, 0xff1aa677};

    static Bitmap draw(PcSummary data, int size) {
        Bitmap image = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(image);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setStyle(Paint.Style.STROKE);
        float stroke = size * .042f;
        paint.setStrokeWidth(stroke);
        RectF bounds = new RectF(stroke, stroke, size - stroke, size - stroke);
        if (data.today() == 0) {
            paint.setColor(0x50868796);
            canvas.drawOval(bounds, paint);
            return image;
        }
        float angle = -90;
        long remaining = data.today();
        for (int i = 0; i <= data.apps().size() && remaining > 0; i++) {
            boolean other = i == data.apps().size();
            long seconds = other ? remaining : Math.min(remaining, data.apps().get(i).seconds());
            if (seconds == 0) continue;
            remaining -= seconds;
            float sweep = 360f * seconds / data.today();
            float gap = seconds == data.today() ? 0 : Math.min(2, sweep / 4);
            paint.setColor(COLORS[other ? 3 : i]);
            canvas.drawArc(bounds, angle + gap / 2, sweep - gap, false, paint);
            angle += sweep;
        }
        return image;
    }
}

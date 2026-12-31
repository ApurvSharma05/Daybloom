package app.wellbeing.local;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.InputStream;
import java.util.Map;
import java.util.TreeMap;

record WidgetTheme(String id, String name, String description, int surface, int ink, int muted,
                   int border, int top, int bottom, double opacity, JSONObject pack) {
    static final int MAX_BYTES = 4096;

    static WidgetTheme read(JSONObject pack) throws JSONException {
        String id = pack.getString("id"), name = pack.getString("name"), description = pack.getString("description");
        if (!"wellbeing-widget-theme".equals(pack.getString("type")) || pack.getInt("version") != 1
                || !id.matches("[a-z][a-z0-9-]{0,23}") || id.matches("system|light|dark|con|prn|aux|nul|com[1-9]|lpt[1-9]")
                || name.trim().isEmpty() || name.length() > 30 || description.length() > 100
                || name.chars().anyMatch(Character::isISOControl) || description.chars().anyMatch(Character::isISOControl)) {
            throw new JSONException("Invalid widget theme");
        }
        JSONArray hero = pack.getJSONArray("hero");
        double opacity = pack.getDouble("opacity");
        if (hero.length() != 3 || opacity < .85 || opacity > 1 || !Double.isFinite(opacity)) {
            throw new JSONException("Invalid widget finish");
        }
        int ink = color(pack.getString("ink")), muted = color(pack.getString("muted"));
        int surface = color(pack.getString("surface")), top = color(hero.getString(0)), bottom = color(hero.getString(2));
        for (int background : new int[]{surface, top, color(hero.getString(1)), bottom, color(pack.getString("hover"))}) {
            for (int foreground : new int[]{ink, muted}) {
                double a = luminance(background), b = luminance(foreground);
                if ((Math.max(a, b) + .05) / (Math.min(a, b) + .05) < 4.5) throw new JSONException("Not enough text contrast");
            }
        }
        return new WidgetTheme(id, name, description, surface, ink, muted, color(pack.getString("border")),
                top, bottom, opacity, pack);
    }

    private static int color(String hex) throws JSONException {
        if (!hex.matches("#[0-9A-Fa-f]{6}")) throw new JSONException("Invalid widget color");
        return Color.parseColor(hex);
    }

    private static double luminance(int color) {
        return .2126 * linear(Color.red(color)) + .7152 * linear(Color.green(color)) + .0722 * linear(Color.blue(color));
    }

    private static double linear(int channel) {
        double value = channel / 255.0;
        return value <= .04045 ? value / 12.92 : Math.pow((value + .055) / 1.055, 2.4);
    }

    static Map<String, WidgetTheme> catalog(Context context) {
        Map<String, WidgetTheme> themes = new TreeMap<>();
        try {
            for (String file : context.getAssets().list("")) {
                if (!file.endsWith(".json")) continue;
                try (InputStream input = context.getAssets().open(file)) {
                    WidgetTheme theme = read(PcConnection.readJson(input, MAX_BYTES));
                    themes.put(theme.id(), theme);
                } catch (Exception ignored) {
                    // Ignore unrelated or damaged assets.
                }
            }
        } catch (Exception ignored) {
            // Locally installed packs still work if the catalog is unavailable.
        }
        for (String key : preferences(context).getAll().keySet()) {
            if (!key.startsWith("pack:")) continue;
            WidgetTheme theme = installed(context, key.substring(5));
            if (theme != null) themes.put(theme.id(), theme);
        }
        return themes;
    }

    static WidgetTheme installed(Context context, String id) {
        try {
            if ("glass".equals(id)) {
                try (InputStream input = context.getAssets().open("glass.json")) {
                    return read(PcConnection.readJson(input, MAX_BYTES));
                }
            }
            return read(new JSONObject(preferences(context).getString("pack:" + id, "{}")));
        } catch (Exception ignored) {
            return null;
        }
    }

    static void install(Context context, WidgetTheme theme) {
        preferences(context).edit().putString("pack:" + theme.id(), theme.pack().toString()).apply();
    }

    static String activeId(Context context) {
        return preferences(context).getString("active", "glass");
    }

    static void apply(Context context, String id) {
        preferences(context).edit().putString("active", id).apply();
        WellbeingWidget.paintAll(context);
    }

    private static SharedPreferences preferences(Context context) {
        return context.getSharedPreferences("widget-themes", Context.MODE_PRIVATE);
    }

    Bitmap background() {
        Bitmap bitmap = Bitmap.createBitmap(320, 184, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bitmap);
        RectF frame = new RectF(1, 1, 319, 183);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        int alpha = Math.round((float) opacity * 255);
        paint.setShader(new LinearGradient(0, 0, 320, 184, (top & 0xffffff) | (alpha << 24),
                (bottom & 0xffffff) | (alpha << 24), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(frame, 27, 27, paint);
        paint.setShader(null);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(2);
        paint.setColor(border);
        canvas.drawRoundRect(frame, 27, 27, paint);
        return bitmap;
    }
}

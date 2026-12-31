package app.wellbeing.local;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.time.format.FormatStyle;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

record PcSummary(LocalDate date, long today, long yesterday, long week, List<AppTime> apps) {
    record AppTime(String name, long seconds) {}

    long otherSeconds() {
        return Math.max(0, today - apps.stream().mapToLong(AppTime::seconds).sum());
    }

    static PcSummary read(JSONObject json) throws JSONException {
        if (!"wellbeing-pc-summary".equals(json.getString("type")) || json.getInt("version") != 1) {
            throw new JSONException("This file is not a Wellbeing PC summary.");
        }
        JSONArray rows = json.getJSONArray("apps");
        if (rows.length() > 3) throw new JSONException("Unexpected app list size.");
        List<AppTime> apps = new ArrayList<>();
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.getJSONObject(i);
            String name = row.getString("name").trim();
            if (name.isEmpty() || name.length() > 200) throw new JSONException("Invalid app name.");
            apps.add(new AppTime(name, seconds(row, "seconds")));
        }
        return new PcSummary(LocalDate.parse(json.getString("date")), seconds(json, "today_seconds"),
                seconds(json, "yesterday_seconds"), seconds(json, "week_seconds"), Collections.unmodifiableList(apps));
    }

    private static long seconds(JSONObject json, String field) throws JSONException {
        long value = json.getLong(field);
        if (value < 0 || value > 8 * 24 * 3600) throw new JSONException("Time outside the expected range.");
        return value;
    }

    String dateLabel() {
        return date.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM));
    }

    static String duration(long seconds) {
        if (seconds > 0 && seconds < 60) return seconds + "s";
        long hours = seconds / 3600;
        long minutes = seconds / 60 % 60;
        return hours > 0 ? hours + "h " + minutes + "m" : minutes + "m";
    }
}

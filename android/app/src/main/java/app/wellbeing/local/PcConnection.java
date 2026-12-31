package app.wellbeing.local;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.format.FormatStyle;
import java.util.Base64;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManagerFactory;

final class PcConnection {
    static final ExecutorService WORK = Executors.newSingleThreadExecutor();
    static final AtomicBoolean WIDGET_SYNC = new AtomicBoolean();
    private static final int MAX_BYTES = 16_384;

    private PcConnection() {}

    static boolean paired(Context context) {
        return preferences(context).contains("pairing");
    }

    static synchronized void clear(Context context) {
        preferences(context).edit().clear().apply();
    }

    static PcSummary cached(Context context) {
        try {
            return PcSummary.read(new JSONObject(preferences(context).getString("summary", "{}")));
        } catch (Exception ignored) {
            return null;
        }
    }

    static String syncLabel(Context context) {
        long timestamp = preferences(context).getLong("synced", 0);
        if (timestamp == 0) return "Waiting for first sync";
        String time = DateTimeFormatter.ofLocalizedDateTime(FormatStyle.SHORT)
                .withZone(ZoneId.systemDefault()).format(Instant.ofEpochMilli(timestamp));
        return "Synced " + time;
    }

    static PcSummary importFile(Context context, Uri uri) throws Exception {
        JSONObject json;
        try (InputStream input = context.getContentResolver().openInputStream(uri)) {
            json = readJson(input, MAX_BYTES);
        }
        if ("wellbeing-pc-summary".equals(json.optString("type"))) {
            PcSummary summary = PcSummary.read(json);
            if (paired(context)) throw new IOException("Disconnect before importing a snapshot.");
            preferences(context).edit().putString("summary", json.toString()).remove("synced").apply();
            return summary;
        }
        return sync(context, json, true);
    }

    static PcSummary sync(Context context) throws Exception {
        return sync(context, new JSONObject(preferences(context).getString("pairing", "{}")), false);
    }

    private static PcSummary sync(Context context, JSONObject pairing, boolean savePairing) throws Exception {
        if (!"wellbeing-pc-pairing".equals(pairing.getString("type")) || pairing.getInt("version") != 1) {
            throw new IOException("Choose the pairing file from Wellbeing on your PC.");
        }
        String host = pairing.getString("host");
        int port = pairing.getInt("port");
        String token = pairing.getString("token");
        if (!privateAddress(host) || port < 1024 || port > 65535 || !token.matches("[A-Za-z0-9_-]{43}")) {
            throw new IOException("Invalid PC connection details.");
        }

        byte[] encoded = Base64.getDecoder().decode(pairing.getString("certificate"));
        X509Certificate certificate = (X509Certificate) CertificateFactory.getInstance("X.509")
                .generateCertificate(new ByteArrayInputStream(encoded));
        certificate.checkValidity();
        KeyStore trusted = KeyStore.getInstance(KeyStore.getDefaultType());
        trusted.load(null);
        trusted.setCertificateEntry("wellbeing-pc", certificate);
        TrustManagerFactory trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        trust.init(trusted);
        SSLContext tls = SSLContext.getInstance("TLS");
        tls.init(null, trust.getTrustManagers(), null);

        HttpsURLConnection connection = (HttpsURLConnection) new URL("https", host, port, "/summary").openConnection();
        connection.setSSLSocketFactory(tls.getSocketFactory());
        connection.setInstanceFollowRedirects(false);
        connection.setConnectTimeout(2500);
        connection.setReadTimeout(4000);
        connection.setRequestProperty("Authorization", "Bearer " + token);
        try {
            try (InputStream input = connection.getInputStream()) {
                JSONObject json = readJson(input, MAX_BYTES);
                PcSummary result = PcSummary.read(json);
                save(context, pairing.toString(), json.toString(), savePairing);
                return result;
            }
        } finally {
            connection.disconnect();
        }
    }

    private static synchronized void save(Context context, String pairing, String summary, boolean savePairing) throws IOException {
        SharedPreferences state = preferences(context);
        if (!savePairing && !Objects.equals(state.getString("pairing", null), pairing)) {
            throw new IOException("The PC was disconnected.");
        }
        SharedPreferences.Editor settings = state.edit();
        if (savePairing) settings.putString("pairing", pairing);
        settings.putString("summary", summary).putLong("synced", System.currentTimeMillis()).apply();
    }

    static JSONObject readJson(InputStream input, int maxBytes) throws Exception {
        if (input == null) throw new IOException("Unable to open the file.");
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[1024];
        for (int count; (count = input.read(buffer)) != -1; ) {
            if (bytes.size() + count > maxBytes) throw new IOException("This file is too large.");
            bytes.write(buffer, 0, count);
        }
        return new JSONObject(new String(bytes.toByteArray(), StandardCharsets.UTF_8));
    }

    private static boolean privateAddress(String host) {
        String[] parts = host.split("\\.", -1);
        if (parts.length != 4) return false;
        int[] ip = new int[4];
        for (int i = 0; i < parts.length; i++) {
            if (!parts[i].matches("0|[1-9][0-9]{0,2}")) return false;
            ip[i] = Integer.parseInt(parts[i]);
            if (ip[i] > 255) return false;
        }
        return ip[0] == 10 || (ip[0] == 172 && ip[1] >= 16 && ip[1] <= 31) || (ip[0] == 192 && ip[1] == 168);
    }

    private static SharedPreferences preferences(Context context) {
        return context.getSharedPreferences("pc", Context.MODE_PRIVATE);
    }
}

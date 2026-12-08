package com.chema6785.kobra4;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Base64;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** The Kobra 4 Server on the PC: where it is, its password, and requests to it. */
final class Server {
    static final int DISCOVERY_PORT = 8764;  // k4server.DISCOVERY_PORT
    private static String lastGood = null;
    private static long lastGoodAt = 0;

    private Server() {}

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("kobra4", Context.MODE_PRIVATE);
    }

    static String home(Context c) { return clean(prefs(c).getString("home", "")); }
    static String away(Context c) { return clean(prefs(c).getString("away", "")); }
    static String password(Context c) { return prefs(c).getString("password", ""); }
    static boolean configured(Context c) { return !home(c).isEmpty() || !away(c).isEmpty(); }
    static boolean notificationsOn(Context c) { return prefs(c).getBoolean("notifications", true); }

    static String clean(String url) {
        url = url == null ? "" : url.trim();
        while (url.endsWith("/")) url = url.substring(0, url.length() - 1);
        if (!url.isEmpty() && !url.startsWith("http://") && !url.startsWith("https://")) url = "http://" + url;
        return url;
    }

    /** The page's login cookie (k4server.auth_cookie_value): HMAC-SHA256 of "kobra4-server" with the password. */
    static String cookie(String password) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(password.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            byte[] out = mac.doFinal("kobra4-server".getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder();
            for (byte b : out) hex.append(String.format("%02x", b & 0xff));
            return hex.toString();
        } catch (Exception e) {
            return "";
        }
    }

    /** The address that answers now: the home one first (quick), then the away one (Tailscale). Null if none. */
    static synchronized String reachable(Context c) {
        if (lastGood != null && System.currentTimeMillis() - lastGoodAt < 60_000) return lastGood;
        String[] bases = {home(c), away(c)};
        int[] timeouts = {1500, 5000};
        for (int i = 0; i < bases.length; i++) {
            if (bases[i].isEmpty()) continue;
            try {
                HttpURLConnection conn = open(bases[i] + "/manifest.json", "", "GET", timeouts[i]);
                int code = conn.getResponseCode();
                conn.disconnect();
                if (code == 200) {
                    lastGood = bases[i];
                    lastGoodAt = System.currentTimeMillis();
                    return lastGood;
                }
            } catch (IOException ignored) {
            }
        }
        lastGood = null;
        return null;
    }

    static synchronized void forget() {
        lastGood = null;
    }

    static HttpURLConnection open(String url, String password, String method, int timeoutMs) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setRequestMethod(method);
        conn.setConnectTimeout(timeoutMs);
        conn.setReadTimeout(Math.max(timeoutMs, 30_000));
        if (password != null && !password.isEmpty()) {
            String auth = Base64.encodeToString((":" + password).getBytes(StandardCharsets.UTF_8), Base64.NO_WRAP);
            conn.setRequestProperty("Authorization", "Basic " + auth);
        }
        return conn;
    }

    static byte[] read(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return out.toByteArray();
    }

    /** GET base+path with the password. Throws with the server's message when it answers with an error. */
    static byte[] get(Context c, String base, String path) throws IOException {
        HttpURLConnection conn = open(base + path, password(c), "GET", 8000);
        try {
            int code = conn.getResponseCode();
            if (code == 401) throw new IOException("Contraseña incorrecta");
            if (code >= 400) throw new IOException(errorOf(conn));
            return read(conn.getInputStream());
        } finally {
            conn.disconnect();
        }
    }

    /** POST a JSON body to base+path with the password. */
    static byte[] post(Context c, String base, String path, String json) throws IOException {
        HttpURLConnection conn = open(base + path, password(c), "POST", 8000);
        try {
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/json");
            try (java.io.OutputStream out = conn.getOutputStream()) {
                out.write(json.getBytes(StandardCharsets.UTF_8));
            }
            int code = conn.getResponseCode();
            if (code == 401) throw new IOException("Contraseña incorrecta");
            if (code >= 400) throw new IOException(errorOf(conn));
            return read(conn.getInputStream());
        } finally {
            conn.disconnect();
        }
    }

    static JSONObject getJson(Context c, String base, String path) throws IOException {
        try {
            return new JSONObject(new String(get(c, base, path), StandardCharsets.UTF_8));
        } catch (org.json.JSONException e) {
            throw new IOException("Respuesta no válida del PC");
        }
    }

    static String errorOf(HttpURLConnection conn) {
        try {
            InputStream err = conn.getErrorStream();
            if (err != null) {
                JSONObject o = new JSONObject(new String(read(err), StandardCharsets.UTF_8));
                return o.optString("error", "Error " + conn.getResponseCode());
            }
            return "Error " + conn.getResponseCode();
        } catch (Exception e) {
            return "Error del PC";
        }
    }

    /** A Kobra 4 Server found on the home network. */
    static final class Found {
        String name, home, away, version;

        @Override
        public String toString() {
            return name + " (" + home.replace("http://", "") + ")";
        }
    }

    /** Asks the home network who runs Kobra 4 Server (k4server.Discovery). Run it off the main thread. */
    static List<Found> discover(int timeoutMs) {
        List<Found> found = new ArrayList<>();
        try (DatagramSocket socket = new DatagramSocket()) {
            socket.setBroadcast(true);
            socket.setSoTimeout(500);
            byte[] ask = "KOBRA4?".getBytes(StandardCharsets.US_ASCII);
            socket.send(new DatagramPacket(ask, ask.length, InetAddress.getByName("255.255.255.255"), DISCOVERY_PORT));
            long end = System.currentTimeMillis() + timeoutMs;
            byte[] buf = new byte[1024];
            while (System.currentTimeMillis() < end) {
                DatagramPacket packet = new DatagramPacket(buf, buf.length);
                try {
                    socket.receive(packet);
                } catch (SocketTimeoutException e) {
                    continue;
                }
                try {
                    JSONObject o = new JSONObject(new String(packet.getData(), 0, packet.getLength(), StandardCharsets.UTF_8));
                    if (!o.optBoolean("kobra4")) continue;
                    Found f = new Found();
                    f.name = o.optString("name", "PC");
                    f.home = "http://" + packet.getAddress().getHostAddress() + ":" + o.optInt("port", 8765);
                    f.away = o.optString("remote", "");
                    f.version = o.optString("version", "");
                    boolean dup = false;
                    for (Found g : found) dup |= g.home.equals(f.home);
                    if (!dup) found.add(f);
                } catch (org.json.JSONException ignored) {
                }
            }
        } catch (IOException ignored) {
        }
        return found;
    }

    static String minutes(int m) {
        if (m < 0) return "";
        return m >= 60 ? (m / 60) + " h " + (m % 60) + " min" : m + " min";
    }
}

package com.chema6785.kobra4;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

/**
 * Anycubic Cloud straight from the phone, for when the PC is off: the printer, its ACE, the G-codes already in the
 * cloud, and printing one of them. The token is copied from Kobra 4 Server (/api/cloud/token) whenever the app reaches
 * it. A port of the parts of tools/kobra4_server/anycubic_cloud.py (itself a port of the fork's AnycubicCloud.cpp)
 * that this needs.
 */
final class Cloud {
    private static final String API_ROOT = "https://cloud-universe.anycubic.com/p/p/workbench/api";
    private static final String AUTH_ORIGIN = "https://uc.makeronline.com";
    private static final String APP_ID = "f9b3528877c94d5c9c5af32245db46ef";
    private static final String APP_SECRET = "0cf75926606049a3937f56b0373b99fb";
    private static final String WEB_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            + "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36";
    private static final int SLOT_EMPTY = 2;
    private static String userToken = "";
    private static boolean web = false;

    static class CloudException extends Exception {
        CloudException(String message) { super(message); }
    }

    private Cloud() {}

    static SharedPreferences prefs(Context c) { return Server.prefs(c); }
    static String token(Context c) { return prefs(c).getString("cloud_token", ""); }
    static boolean ready(Context c) { return !token(c).isEmpty(); }

    /** Keeps the token the PC uses (called when the app reaches Kobra 4 Server). */
    static void copyFromServer(Context c, String base) {
        try {
            JSONObject o = new JSONObject(new String(Server.get(c, base, "/api/cloud/token"), StandardCharsets.UTF_8));
            String t = o.optString("token", "").replaceAll("[\\s\"]", "");
            if (t.isEmpty()) return;
            synchronized (Cloud.class) {
                if (!t.equals(token(c))) userToken = "";
            }
            prefs(c).edit().putString("cloud_token", t).putString("cloud_printer", o.optString("printer", "")).apply();
            // The camera page too, to open it with the PC off (served by MainActivity under its https address)
            byte[] page = Server.get(c, base, "/camera");
            java.io.File tmp = new java.io.File(c.getFilesDir(), "camera.html.tmp");
            try (java.io.FileOutputStream out = new java.io.FileOutputStream(tmp)) {
                out.write(page);
            }
            tmp.renameTo(cameraPage(c));
        } catch (Exception ignored) {  // an older PC version: nothing to copy
        }
        copySaved(c, base);
        try {
            String maps = prefs(c).getString("spool_maps", "[]");
            if (new JSONArray(maps).length() > 0) {
                Server.post(c, base, "/api/spools", new JSONObject().put("items", new JSONArray(maps)).toString());
                prefs(c).edit().remove("spool_maps").apply();
            }
            JSONObject sp = Server.getJson(c, base, "/api/spools");
            prefs(c).edit().putString("spools_left", sp.optJSONObject("left") == null ? "{}" : sp.getJSONObject("left").toString()).apply();
        } catch (Exception ignored) {
        }
        copyStock(c, base);
        Spoolman.copyFromServer(c, base);
    }

    /** Spoolman's stock and shopping list as the PC saw it (GET /api/stock), to look at it with the PC off. */
    private static void copyStock(Context c, String base) {
        try {
            JSONObject stock = Server.getJson(c, base, "/api/stock");
            if (stock.optBoolean("none")) {
                new java.io.File(c.getFilesDir(), "stock.json").delete();
                return;
            }
            JSONObject out = new JSONObject();
            for (String k : new String[]{"groups", "shopping", "low", "t", "offline"})
                if (stock.has(k)) out.put(k, stock.get(k));
            java.io.File tmp = new java.io.File(c.getFilesDir(), "stock.json.tmp");
            try (java.io.FileOutputStream f = new java.io.FileOutputStream(tmp)) {
                f.write(out.toString().getBytes(StandardCharsets.UTF_8));
            }
            tmp.renameTo(new java.io.File(c.getFilesDir(), "stock.json"));
        } catch (Exception ignored) {
        }
    }

    /** The stock copied from the PC the last time ({} without Spoolman). */
    static JSONObject stockCache(Context c) {
        try (java.io.FileInputStream in = new java.io.FileInputStream(new java.io.File(c.getFilesDir(), "stock.json"))) {
            return new JSONObject(new String(Server.read(in), StandardCharsets.UTF_8));
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    /** "Mis impresiones" that are also in the Anycubic cloud, with a small picture, to print them with the PC off. */
    private static void copySaved(Context c, String base) {
        try {
            JSONObject all = Server.getJson(c, base, "/api/saved");
            JSONArray items = all.optJSONArray("items"), out = new JSONArray();
            JSONObject old = savedCache(c), pics = new JSONObject();
            JSONArray oldItems = old.optJSONArray("items");
            for (int i = 0; oldItems != null && i < oldItems.length(); i++) {
                JSONObject o = oldItems.optJSONObject(i);
                if (o != null && o.has("img")) pics.put(o.optString("id"), o.optString("img"));
            }
            for (int i = 0; items != null && i < items.length(); i++) {
                JSONObject x = items.optJSONObject(i);
                if (x == null || x.optLong("cloud", 0) == 0) continue;
                JSONObject y = new JSONObject();
                for (String k : new String[]{"id", "name", "gcode", "summary", "label", "grams", "cost", "cloud", "paint", "usage", "pinned"})
                    if (x.has(k)) y.put(k, x.get(k));
                String id = x.optString("id");
                if (pics.has(id)) y.put("img", pics.getString(id));
                else if (x.optBoolean("preview")) {
                    String img = smallPicture(Server.get(c, base, "/api/saved/" + URLEncoder.encode(id, "UTF-8") + "/preview.png"));
                    if (!img.isEmpty()) y.put("img", img);
                }
                out.put(y);
            }
            java.io.File tmp = new java.io.File(c.getFilesDir(), "saved.json.tmp");
            try (java.io.FileOutputStream f = new java.io.FileOutputStream(tmp)) {
                f.write(new JSONObject().put("items", out).put("t", System.currentTimeMillis() / 1000).toString()
                        .getBytes(StandardCharsets.UTF_8));
            }
            tmp.renameTo(new java.io.File(c.getFilesDir(), "saved.json"));
        } catch (Exception ignored) {
        }
    }

    private static String smallPicture(byte[] png) {
        try {
            android.graphics.Bitmap b = android.graphics.BitmapFactory.decodeByteArray(png, 0, png.length);
            if (b == null) return "";
            int w = 160, h = Math.max(1, b.getHeight() * w / Math.max(1, b.getWidth()));
            android.graphics.Bitmap s = android.graphics.Bitmap.createScaledBitmap(b, w, h, true);
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            s.compress(android.graphics.Bitmap.CompressFormat.JPEG, 75, out);
            return "data:image/jpeg;base64," + android.util.Base64.encodeToString(out.toByteArray(), android.util.Base64.NO_WRAP);
        } catch (Exception e) {
            return "";
        }
    }

    /** {"items": [...], "t"} as copied from the PC the last time, or empty. */
    static JSONObject savedCache(Context c) {
        try (java.io.FileInputStream in = new java.io.FileInputStream(new java.io.File(c.getFilesDir(), "saved.json"))) {
            return new JSONObject(new String(Server.read(in), StandardCharsets.UTF_8));
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    /** Grams left on each spool ({"slot": grams}), as the PC counted them the last time the app reached it. */
    static JSONObject spoolsLeft(Context c) {
        try {
            return new JSONObject(prefs(c).getString("spools_left", "{}"));
        } catch (JSONException e) {
            return new JSONObject();
        }
    }

    static java.io.File cameraPage(Context c) {
        return new java.io.File(c.getFilesDir(), "camera.html");
    }

    /** The Agora credentials of one camera viewing session (as Jobs.camera on the PC). */
    static JSONObject camera(Context c) throws CloudException {
        JSONObject st = status(c);
        try {
            Object answer = call(c, "POST", "/work/operation/sendOrder", new JSONObject().put("order_id", 1001)
                    .put("printer_id", idValue(st.getString("id"))).put("shengwang_rtc_support", true));
            JSONObject agora = answer instanceof JSONObject ? ((JSONObject) answer).optJSONObject("shengwang") : null;
            JSONObject out = new JSONObject();
            for (String k : new String[]{"appid", "channel", "rtc_token", "client_uid", "encryption_mode", "encryption_key",
                    "encryption_kdf_salt"}) {
                if (agora == null || agora.isNull(k)) throw new CloudException("La nube no dio acceso a la cámara");
                out.put(k, agora.get(k));
            }
            return out;
        } catch (JSONException e) {
            throw new CloudException("La nube no dio acceso a la cámara");
        }
    }

    // ---- Requests ----

    private static String md5(String s) throws CloudException {
        try {
            StringBuilder hex = new StringBuilder();
            for (byte b : MessageDigest.getInstance("MD5").digest(s.getBytes(StandardCharsets.UTF_8)))
                hex.append(String.format("%02x", b & 0xff));
            return hex.toString();
        } catch (Exception e) {
            throw new CloudException("MD5 no disponible");
        }
    }

    private static Object request(String method, String endpoint, JSONObject body, boolean asWeb, String user)
            throws CloudException {
        String version = asWeb ? "1.0.0" : "V3.0.0";
        String ts = String.valueOf(System.currentTimeMillis());
        String nonce = UUID.randomUUID().toString();
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(API_ROOT + endpoint).openConnection();
            conn.setRequestMethod(method);
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(30000);
            conn.setRequestProperty("Xx-Device-Type", asWeb ? "web" : "pcf");
            conn.setRequestProperty("Xx-Is-Cn", "1");
            conn.setRequestProperty("Xx-Nonce", nonce);
            conn.setRequestProperty("Xx-Signature", md5(APP_ID + ts + version + APP_SECRET + nonce + APP_ID));
            conn.setRequestProperty("Xx-Timestamp", ts);
            conn.setRequestProperty("Xx-Version", version);
            conn.setRequestProperty("Content-Type", "application/json");
            conn.setRequestProperty("XX-LANGUAGE", "US");
            if (!user.isEmpty()) conn.setRequestProperty("XX-Token", user);
            if (asWeb) {
                conn.setRequestProperty("User-Agent", WEB_USER_AGENT);
                conn.setRequestProperty("Origin", AUTH_ORIGIN);
            }
            if ("POST".equals(method)) {
                conn.setDoOutput(true);
                try (OutputStream out = conn.getOutputStream()) {
                    out.write((body == null ? "{}" : body.toString()).getBytes(StandardCharsets.UTF_8));
                }
            }
            int code = conn.getResponseCode();
            InputStream in = code >= 400 ? conn.getErrorStream() : conn.getInputStream();
            String text = in == null ? "" : new String(Server.read(in), StandardCharsets.UTF_8);
            JSONObject answer;
            try {
                answer = new JSONObject(text);
            } catch (JSONException e) {
                throw new CloudException(code >= 400 ? "HTTP " + code : "Respuesta no válida de Anycubic Cloud");
            }
            if (answer.isNull("data")) {
                String msg = answer.optString("msg", "");
                throw new CloudException(msg.isEmpty() ? "Anycubic Cloud rechazó la petición" : msg);
            }
            return answer.get("data");
        } catch (IOException e) {
            throw new CloudException("No se puede conectar con Anycubic Cloud. ¿Hay internet?");
        } catch (JSONException e) {
            throw new CloudException("Respuesta no válida de Anycubic Cloud");
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /** A web token is tried as it is; a Slicer Next one is exchanged for a user token (as Client.login). */
    private static synchronized void login(Context c) throws CloudException {
        if (!userToken.isEmpty()) return;
        String pasted = token(c);
        if (pasted.isEmpty())
            throw new CloudException("La app aún no tiene el token de Anycubic: abre la app una vez con el PC encendido.");
        try {
            request("GET", "/user/profile/userInfo", null, true, pasted);
            web = true;
            userToken = pasted;
            return;
        } catch (CloudException ignored) {
        }
        Object data;
        try {
            JSONObject body = new JSONObject().put("device_type", "pcf").put("access_token", pasted);
            data = request("POST", "/v3/public/loginWithAccessToken", body, false, "");
        } catch (JSONException | CloudException e) {
            throw new CloudException("Anycubic rechazó el token. Abre la app con el PC encendido para copiar el nuevo.");
        }
        String t = data instanceof JSONObject ? ((JSONObject) data).optString("token", "") : "";
        if (t.isEmpty()) throw new CloudException("Anycubic no devolvió un token de usuario");
        web = false;
        userToken = t;
    }

    private static Object call(Context c, String method, String endpoint, JSONObject body) throws CloudException {
        login(c);
        try {
            return request(method, endpoint, body, web, userToken);
        } catch (CloudException e) {
            synchronized (Cloud.class) {
                userToken = "";  // the session may have ended: the next call logs in again
            }
            throw e;
        }
    }

    // ---- Printer ----

    private static JSONObject printer(Context c) throws CloudException {
        Object data = call(c, "GET", "/work/printer/getPrinters", null);
        JSONArray list = data instanceof JSONArray ? (JSONArray) data : new JSONArray();
        String wanted = prefs(c).getString("cloud_printer", "");
        for (int i = 0; i < list.length(); i++) {
            JSONObject p = list.optJSONObject(i);
            if (p != null && !wanted.isEmpty() && (wanted.equals(p.optString("name")) || wanted.equals(p.optString("id"))))
                return p;
        }
        if (list.length() == 1 && list.optJSONObject(0) != null) return list.optJSONObject(0);  // as choose_printer
        throw new CloudException(list.length() == 0 ? "Tu cuenta de Anycubic no tiene impresoras"
                : "No sé qué impresora usar: elígela en Kobra 4 Server del PC y abre la app con él encendido.");
    }

    private static int num(Object v, int fallback) {
        try {
            return (int) Math.round(Double.parseDouble(String.valueOf(v)));
        } catch (Exception e) {
            return fallback;
        }
    }

    private static JSONArray slots(JSONObject info) throws JSONException {
        JSONArray out = new JSONArray();
        Object boxes = info.opt("multi_color_box");
        JSONArray units = boxes instanceof JSONArray ? (JSONArray) boxes : new JSONArray();
        if (boxes instanceof JSONObject) units.put(boxes);
        for (int u = 0; u < units.length(); u++) {
            JSONObject box = units.optJSONObject(u);
            JSONArray list = box == null ? null : box.optJSONArray("slots");
            if (list == null) continue;
            for (int i = 0; i < list.length(); i++) {
                JSONObject s = list.optJSONObject(i);
                if (s == null) continue;
                JSONArray col = s.optJSONArray("color");
                int[] rgb = {0, 0, 0};
                if (col != null && col.length() >= 3)
                    for (int k = 0; k < 3; k++) rgb[k] = Math.max(0, Math.min(255, num(col.opt(k), 0)));
                out.put(new JSONObject().put("slot", u * 4 + num(s.opt("index"), 0) + 1)
                        .put("loaded", num(s.opt("edit_status"), SLOT_EMPTY) != SLOT_EMPTY)
                        .put("type", s.optString("type", ""))
                        .put("color", String.format("#%02X%02X%02X", rgb[0], rgb[1], rgb[2])));
            }
        }
        return out;
    }

    /** With the printer off the cloud keeps the last readings (even "drying"): blank them and mark the units offline. */
    private static JSONArray aceUnits(JSONObject info, boolean online) throws JSONException {
        Object boxes = info.opt("multi_color_box");
        JSONArray units = boxes instanceof JSONArray ? (JSONArray) boxes : new JSONArray(), out = new JSONArray();
        if (boxes instanceof JSONObject) units.put(boxes);
        for (int i = 0; i < units.length(); i++) {
            JSONObject box = units.optJSONObject(i);
            if (box == null) continue;
            JSONObject d = box.optJSONObject("drying_status");
            if (!online) { box = new JSONObject().putOpt("id", box.opt("id")); d = null; }
            out.put(new JSONObject().put("id", num(box.opt("id"), i)).put("index", i).put("temp", num(box.opt("temp"), -1))
                    .put("humidity", num(box.opt("humidity"), -1)).put("drying", d != null && num(d.opt("status"), 0) == 1)
                    .put("dry_temp", d == null ? 0 : num(d.opt("target_temp"), 0))
                    .put("dry_remain", d == null ? 0 : num(d.opt("remain_time"), 0)).put("offline", !online));
        }
        return out;
    }

    /** Starts drying ACE unit `index` (0-based) at temp °C for minutes, or stops it with minutes 0 (as ace_drying_order). */
    static void dry(Context c, int index, int temp, int minutes) throws CloudException {
        if (minutes > 0 && (temp < 35 || temp > 70 || minutes < 30 || minutes > 24 * 60))
            throw new CloudException("Temperatura entre 35 y 70 °C y tiempo entre 30 min y 24 h");
        JSONObject st = status(c);
        if (!st.optBoolean("online")) throw new CloudException("La impresora está apagada o sin conexión");
        try {
            JSONObject unit = st.getJSONArray("ace").optJSONObject(index);
            if (unit == null) throw new CloudException("Ese ACE no existe");
            boolean on = minutes > 0;
            JSONObject drying = new JSONObject().put("duration", on ? minutes : 0).put("remain_time", JSONObject.NULL)
                    .put("status", on ? 1 : 0).put("target_temp", on ? temp : 0);
            call(c, "POST", "/work/operation/sendOrder", new JSONObject().put("order_id", 1207)
                    .put("printer_id", idValue(st.getString("id"))).put("project_id", 0)
                    .put("data", new JSONObject().put("multi_color_box", new JSONArray().put(
                            new JSONObject().put("id", unit.getInt("id")).put("drying_status", drying)))));
        } catch (JSONException e) {
            throw new CloudException(e.getMessage());
        }
    }

    /** Sets the material and colour of ACE slot `slot` (1-based), as the printer's screen does (ace_slot_order). */
    static void setSlot(Context c, int slot, String type, String colour) throws CloudException {
        if (type == null || type.trim().isEmpty() || type.length() > 20) throw new CloudException("Material no válido");
        JSONObject st = status(c);
        try {
            JSONObject unit = st.getJSONArray("ace").optJSONObject((slot - 1) / 4);
            if (slot < 1 || unit == null) throw new CloudException("Esa ranura no existe");
            call(c, "POST", "/work/operation/sendOrder", new JSONObject().put("order_id", 1211)
                    .put("printer_id", idValue(st.getString("id"))).put("project_id", 0)
                    .put("data", new JSONObject().put("multi_color_box", new JSONArray().put(new JSONObject()
                            .put("id", unit.getInt("id")).put("slots", new JSONArray().put(new JSONObject()
                                    .put("index", (slot - 1) % 4).put("type", type.trim()).put("color", rgbArray(rgb(colour)))))))));
        } catch (JSONException e) {
            throw new CloudException(e.getMessage());
        }
    }

    /** print_status 2 and 3 are a finished and a cancelled job (anycubic_cloud.JOB_DONE); any other is one under way. */
    private static boolean running(int status) { return status != 2 && status != 3; }

    /** A status that is not documented: the printer levels and calibrates before preheating (anycubic_cloud.job_state). */
    private static boolean preparing(int status) { return running(status) && status != 1 && (status < 4 || status > 6); }

    static final String BY_HAND = "a mano";

    /** Why a job was cancelled, "" when it was not or the printer did not say (anycubic_cloud.cancel_reason). */
    private static String cancelReason(JSONObject project) {
        String reason = project.isNull("reason") ? "" : project.optString("reason").trim();
        if (num(project.opt("print_status"), 0) != 3 || reason.isEmpty() || reason.equals("0")) return "";
        String low = reason.toLowerCase(java.util.Locale.ROOT);
        if (low.startsWith("user initiated")) return BY_HAND;
        if (low.startsWith("foreign object detected")) return "la impresora vio algo en la cama: comprueba que está limpia y sin piezas";
        if (low.startsWith("nozzle size mismatch")) return "la boquilla que tiene puesta la impresora no es la del archivo: revisa su tamaño";
        return reason;
    }

    /** The printer's last jobs, newest first: [{"name", "state", "ok", "t", "progress", "reason"}]. */
    static JSONArray history(Context c) throws CloudException {
        try {
            String id = printer(c).optString("id");
            Object projects = call(c, "GET", "/work/project/getProjects?page=1&limit=20", null);
            JSONArray list = projects instanceof JSONArray ? (JSONArray) projects : new JSONArray(), out = new JSONArray();
            for (int i = 0; i < list.length(); i++) {
                JSONObject pr = list.optJSONObject(i);
                if (pr == null || !id.equals(pr.optString("printer_id"))) continue;
                int st = num(pr.opt("print_status"), 0);
                boolean running = running(st);
                int t = num(pr.opt("end_time"), 0);
                if (t <= 0) t = num(pr.opt("create_time"), 0);
                String reason = cancelReason(pr);
                String cancelled = reason.isEmpty() ? "cancelada o fallida" : BY_HAND.equals(reason) ? "cancelada a mano" : "cancelada: " + reason;
                out.put(new JSONObject().put("reason", reason).put("name", pr.optString("gcode_name").replaceAll("(?i)\\.gcode$", ""))
                        .put("state", running ? (preparing(st) ? "preparando" : "en marcha") : st == 2 ? "terminada" : cancelled)
                        .put("ok", st == 2).put("running", running).put("t", t).put("progress", num(pr.opt("progress"), -1))
                        .put("image", pr.optString("img", "").startsWith("https://") ? pr.optString("img") : ""));
            }
            return out;
        } catch (JSONException e) {
            throw new CloudException("Respuesta no válida de Anycubic Cloud");
        }
    }

    /** The printer as the phone page shows it: name, state, temperatures, ACE slots and the running job. */
    static JSONObject status(Context c) throws CloudException {
        try {
            JSONObject p = printer(c);
            String id = p.optString("id");
            Object data = call(c, "GET", "/v2/printer/info?id=" + URLEncoder.encode(id, "UTF-8"), null);
            JSONObject info = data instanceof JSONObject ? (JSONObject) data : new JSONObject();
            JSONObject par = info.optJSONObject("parameter");
            boolean busy = num(p.opt("is_printing"), 0) == 2, online = num(p.opt("device_status"), 0) == 1;
            JSONObject out = new JSONObject().put("id", id).put("name", p.optString("name"))
                    .put("online", online).put("busy", busy)
                    .put("nozzle", par == null ? -1 : num(par.opt("curr_nozzle_temp"), -1))
                    .put("bed", par == null ? -1 : num(par.opt("curr_hotbed_temp"), -1))
                    .put("slots", slots(info)).put("ace", aceUnits(info, online));
            JSONObject left = spoolsLeft(c);
            JSONArray sl = out.getJSONArray("slots");
            for (int i = 0; i < sl.length(); i++) {
                String k = String.valueOf(sl.getJSONObject(i).getInt("slot"));
                if (left.has(k)) sl.getJSONObject(i).put("left", left.getInt(k));
            }
            if (busy) {
                Object projects = call(c, "GET", "/work/project/getProjects?page=1&limit=10", null);
                JSONArray list = projects instanceof JSONArray ? (JSONArray) projects : new JSONArray();
                for (int i = 0; i < list.length(); i++) {
                    JSONObject pr = list.optJSONObject(i);
                    if (pr == null || !id.equals(pr.optString("printer_id"))) continue;
                    int st = num(pr.opt("print_status"), 0);
                    if (running(st)) {
                        out.put("job", new JSONObject().put("id", pr.optString("id")).put("name", pr.optString("gcode_name"))
                                .put("progress", num(pr.opt("progress"), -1)).put("paused", num(pr.opt("pause"), 0) != 0)
                                .put("state", preparing(st) ? "preparando" : "en marcha")
                                .put("remain_minutes", num(pr.opt("remain_time"), -1)));
                    }
                    break;
                }
            }
            return out;
        } catch (JSONException | java.io.UnsupportedEncodingException e) {
            throw new CloudException("Respuesta no válida de Anycubic Cloud");
        }
    }

    /** Pause, resume or stop the running job. */
    static void control(Context c, String action) throws CloudException {
        int order = "pause".equals(action) ? 2 : "resume".equals(action) ? 3 : "stop".equals(action) ? 4 : 0;
        if (order == 0) throw new CloudException("Acción desconocida");
        JSONObject st = status(c);
        JSONObject job = st.optJSONObject("job");
        if (job == null) throw new CloudException("La impresora no tiene ningún trabajo en marcha");
        try {
            call(c, "POST", "/work/operation/sendOrder", new JSONObject().put("order_id", order)
                    .put("printer_id", idValue(st.optString("id"))).put("project_id", idValue(job.optString("id")))
                    .put("data", JSONObject.NULL).put("ams_info", JSONObject.NULL).put("settings", JSONObject.NULL));
        } catch (JSONException e) {
            throw new CloudException(e.getMessage());
        }
    }

    private static Object idValue(String v) {
        try {
            return Long.parseLong(v);
        } catch (NumberFormatException e) {
            return v;
        }
    }

    // ---- Files ----

    /** The newest files of the user's Anycubic cloud (as file_summary). */
    static JSONArray files(Context c) throws CloudException {
        try {
            Object data = call(c, "POST", "/work/index/files", new JSONObject().put("page", 1).put("limit", 30));
            JSONArray list = data instanceof JSONArray ? (JSONArray) data : new JSONArray(), out = new JSONArray();
            for (int i = 0; i < list.length(); i++) {
                JSONObject d = list.optJSONObject(i);
                if (d == null) continue;
                String name = d.optString("old_filename", "");
                if (name.isEmpty()) name = d.optString("filename", "");
                String low = name.toLowerCase();
                JSONObject f = new JSONObject().put("id", num(d.opt("id"), 0)).put("name", name)
                        .put("size", num(d.opt("size"), 0)).put("time", num(d.opt("time"), 0))
                        .put("printable", low.endsWith(".gcode") || (!d.isNull("gcode_id") && !d.optString("gcode_id").isEmpty()));
                for (String k : new String[]{"thumbnail", "url"})
                    if (d.optString(k, "").startsWith("https://")) f.put(k, d.optString(k));
                out.put(f);
            }
            return out;
        } catch (JSONException e) {
            throw new CloudException("Respuesta no válida de Anycubic Cloud");
        }
    }

    /** The filaments of a G-code in the cloud, from the ACE header the fork writes (first 256 KB only). */
    private static JSONArray paintInfo(String url) {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(url).openConnection();
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(30000);
            conn.setRequestProperty("Range", "bytes=0-262143");
            InputStream in = conn.getInputStream();
            byte[] buf = new byte[262144];
            int n = 0, r;
            while (n < buf.length && (r = in.read(buf, n, buf.length - n)) > 0) n += r;
            in.close();
            for (String line : new String(buf, 0, n, StandardCharsets.UTF_8).split("\n")) {
                if (line.startsWith("; paint_info = ")) return new JSONArray(line.substring(15).trim());
            }
        } catch (Exception ignored) {
        } finally {
            if (conn != null) conn.disconnect();
        }
        return new JSONArray();
    }

    private static int[] rgb(String hex) {
        String t = hex.startsWith("#") ? hex.substring(1) : hex;
        try {
            return new int[]{Integer.parseInt(t.substring(0, 2), 16), Integer.parseInt(t.substring(2, 4), 16),
                    Integer.parseInt(t.substring(4, 6), 16)};
        } catch (Exception e) {
            return new int[]{0, 0, 0};
        }
    }

    private static JSONArray rgbArray(int[] c) {
        return new JSONArray().put(c[0]).put(c[1]).put(c[2]);
    }

    /** Pairs each filament of the G-code with a loaded ACE slot of the same material (as auto_slot_mapping). */
    static JSONArray mapping(JSONArray paint, JSONArray slots, int preferSlot) throws CloudException, JSONException {
        List<JSONObject> loaded = new ArrayList<>();
        for (int i = 0; i < slots.length(); i++) if (slots.getJSONObject(i).optBoolean("loaded")) loaded.add(slots.getJSONObject(i));
        JSONArray out = new JSONArray();
        if (paint.length() == 0) {  // no ACE header: the chosen slot, if any
            if (preferSlot <= 0) return out;
            for (JSONObject s : loaded)
                if (s.getInt("slot") == preferSlot) {
                    int[] c = rgb(s.optString("color"));
                    out.put(new JSONObject().put("paint_index", 0).put("ams_index", preferSlot - 1)
                            .put("material_type", s.optString("type")).put("paint_color", rgbArray(c)).put("ams_color", rgbArray(c)));
                    return out;
                }
            throw new CloudException("La ranura " + preferSlot + " del ACE está vacía");
        }
        Set<Integer> used = new HashSet<>();
        for (int i = 0; i < paint.length(); i++) {
            JSONObject p = paint.getJSONObject(i);
            String material = p.optString("material_type", "").toUpperCase();
            JSONArray pc = p.optJSONArray("paint_color");
            int[] colour = pc != null && pc.length() >= 3 ? new int[]{pc.optInt(0), pc.optInt(1), pc.optInt(2)} : new int[]{0, 0, 0};
            JSONObject choice = null;
            if (preferSlot > 0 && paint.length() == 1) {
                for (JSONObject s : loaded) if (s.getInt("slot") == preferSlot) choice = s;
                if (choice == null) throw new CloudException("La ranura " + preferSlot + " del ACE está vacía");
            } else {
                long best = Long.MAX_VALUE;
                for (int pass = 0; pass < 2 && choice == null; pass++) {
                    for (JSONObject s : loaded) {
                        String type = s.optString("type").toUpperCase();
                        boolean same = pass == 0 ? type.equals(material)
                                : type.split(" ")[0].equals(material.split(" ")[0]);  // "PLA Silk" still feeds "PLA"
                        if (!same || used.contains(s.getInt("slot"))) continue;
                        int[] c = rgb(s.optString("color"));
                        long d = 0;
                        for (int k = 0; k < 3; k++) d += (long) (c[k] - colour[k]) * (c[k] - colour[k]);
                        if (d < best) {
                            best = d;
                            choice = s;
                        }
                    }
                }
            }
            if (choice == null) {
                StringBuilder have = new StringBuilder();
                for (JSONObject s : loaded) have.append(have.length() > 0 ? ", " : "").append(s.getInt("slot")).append(":").append(s.optString("type"));
                throw new CloudException("No hay ninguna ranura del ACE con " + material + ". Ranuras cargadas: "
                        + (have.length() > 0 ? have : "ninguna"));
            }
            used.add(choice.getInt("slot"));
            out.put(new JSONObject().put("paint_index", p.optInt("paint_index", 0)).put("ams_index", choice.getInt("slot") - 1)
                    .put("material_type", choice.optString("type").isEmpty() ? material : choice.optString("type"))
                    .put("paint_color", rgbArray(colour)).put("ams_color", rgbArray(rgb(choice.optString("color")))));
        }
        return out;
    }

    /** Prints a G-code that is already in the cloud (it stays there). Returns the slots used, as text. */
    static String print(Context c, int fileId, String url, int preferSlot, boolean level, boolean vibration, boolean flow)
            throws CloudException {
        return print(c, fileId, url, null, null, "", preferSlot, level, vibration, flow, true);
    }

    static final String SHORT = "⚠️ Filamento justo";

    /** paint: the G-code's filaments when known (saved prints), else read from url. usage ([{"type","grams"}]) and
     * name: to check the grams left on the spools (unless force) and to tell the PC which slots it used. */
    static String print(Context c, long fileId, String url, JSONArray paint, JSONArray usage, String name, int preferSlot,
                        boolean level, boolean vibration, boolean flow, boolean force) throws CloudException {
        JSONObject st = status(c);
        if (!st.optBoolean("online")) throw new CloudException("La impresora «" + st.optString("name") + "» no está conectada");
        if (st.optBoolean("busy")) throw new CloudException("La impresora «" + st.optString("name") + "» está ocupada con otra impresión");
        try {
            JSONArray slots = st.getJSONArray("slots");
            if (paint == null) paint = url == null || url.isEmpty() ? new JSONArray() : paintInfo(url);
            JSONArray map = slots.length() == 0 ? new JSONArray() : mapping(paint, slots, preferSlot);
            if (!force && usage != null) {
                String short_ = shortage(c, map, usage);
                if (!short_.isEmpty()) throw new CloudException(SHORT + ": " + short_ + ".");
            }
            JSONObject data = new JSONObject().put("filetype", 0).put("file_key", "").put("file_name", "")
                    .put("task_settings", new JSONObject().put("ai_detect", 0).put("camera_timelapse", 0).put("auto_leveling", level ? 1 : 0)
                            .put("vibration_compensation", vibration ? 1 : 0).put("flow_calibration", flow ? 1 : 0))
                    .put("file_id", fileId).put("hollow_param", JSONObject.NULL).put("is_delete_file", 0).put("matrix", "")
                    .put("project_type", 1).put("punching_param", JSONObject.NULL).put("slice_param", JSONObject.NULL)
                    .put("slice_size", JSONObject.NULL).put("template_id", 0);
            Object ams = JSONObject.NULL;
            if (map.length() > 0) {
                JSONArray box = new JSONArray();
                for (int i = 0; i < map.length(); i++) {
                    JSONObject m = map.getJSONObject(i);
                    box.put(new JSONObject().put("ams_color", m.get("ams_color")).put("ams_index", m.getInt("ams_index"))
                            .put("filament_used", 0.0).put("material_type", m.getString("material_type"))
                            .put("paint_color", m.get("paint_color")).put("paint_index", m.getInt("paint_index")));
                }
                ams = new JSONObject().put("ams_box_mapping", box).put("use_ams", true);
            }
            JSONObject order = new JSONObject().put("order_id", 1).put("printer_id", idValue(st.getString("id")))
                    .put("project_id", 0).put("data", data).put("ams_info", ams).put("settings", JSONObject.NULL);
            for (int attempt = 1; ; attempt++) {
                try {
                    call(c, "POST", "/work/operation/sendOrder", order);
                    break;
                } catch (CloudException e) {
                    boolean notReady = "No slicer found".equals(e.getMessage()) || "No file found".equals(e.getMessage());
                    if (!notReady || attempt >= 40) throw e;
                    try {
                        Thread.sleep(3000);
                    } catch (InterruptedException ie) {
                        throw e;
                    }
                }
            }
            rememberSlots(c, name, map);
            StringBuilder used = new StringBuilder();
            for (int i = 0; i < map.length(); i++) used.append(i > 0 ? ", " : "").append("ranura ").append(map.getJSONObject(i).getInt("ams_index") + 1);
            return used.length() > 0 ? used.toString() : "sin ACE";
        } catch (JSONException e) {
            throw new CloudException("No se pudo preparar la orden: " + e.getMessage());
        }
    }

    /** Slots without enough grams left for a print, as text ("" when fine or the spools are not counted). */
    private static String shortage(Context c, JSONArray map, JSONArray usage) throws JSONException {
        JSONObject left = spoolsLeft(c);
        if (left.length() == 0) return "";
        java.util.Map<String, Integer> sameType = new java.util.HashMap<>();
        for (int i = 0; i < map.length(); i++) {
            String type = map.getJSONObject(i).optString("material_type").toUpperCase();
            sameType.put(type, sameType.getOrDefault(type, 0) + 1);
        }
        java.util.TreeMap<Integer, Double> need = new java.util.TreeMap<>();
        for (int i = 0; i < map.length(); i++) {
            JSONObject m = map.getJSONObject(i);
            String type = m.optString("material_type").toUpperCase();
            double g = 0;
            for (int k = 0; k < usage.length(); k++) {
                JSONObject u = usage.getJSONObject(k);
                String ut = u.optString("type").toUpperCase();
                if (ut.equals(type) || ut.split(" ")[0].equals(type.split(" ")[0])) g += u.optDouble("grams", 0);
            }
            if (map.length() == 1) {  // one filament: all the grams
                g = 0;
                for (int k = 0; k < usage.length(); k++) g += usage.getJSONObject(k).optDouble("grams", 0);
            } else g /= Math.max(1, sameType.get(type));
            int slot = m.getInt("ams_index") + 1;
            need.put(slot, need.getOrDefault(slot, 0.0) + g);
        }
        StringBuilder out = new StringBuilder();
        for (java.util.Map.Entry<Integer, Double> e : need.entrySet()) {
            String k = String.valueOf(e.getKey());
            if (left.has(k) && e.getValue() > left.getInt(k))
                out.append(out.length() > 0 ? "; " : "").append(String.format(java.util.Locale.ROOT,
                        "la ranura %d necesita ~%.0f g y le quedan ~%d g", e.getKey(), e.getValue(), left.getInt(k)));
        }
        return out.toString();
    }

    /** Notes which slot fed each filament, for the PC to take the grams off the right spool later. */
    private static void rememberSlots(Context c, String name, JSONArray map) {
        if (name == null || name.isEmpty() || map.length() == 0) return;
        try {
            JSONObject m = new JSONObject();
            for (int i = 0; i < map.length(); i++)
                m.put(String.valueOf(map.getJSONObject(i).getInt("paint_index")), map.getJSONObject(i).getInt("ams_index") + 1);
            JSONArray list = new JSONArray(prefs(c).getString("spool_maps", "[]"));
            list.put(new JSONObject().put("name", name).put("t", System.currentTimeMillis() / 1000).put("map", m));
            while (list.length() > 50) list.remove(0);
            prefs(c).edit().putString("spool_maps", list.toString()).apply();
        } catch (JSONException ignored) {
        }
    }
}

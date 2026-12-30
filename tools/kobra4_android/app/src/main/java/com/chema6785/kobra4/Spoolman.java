package com.chema6785.kobra4;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Spoolman through Home Assistant straight from the phone, for when the PC is off: adding a spool read by NFC and the
 * stock. Off unless the user turns it on in the app's settings; then the HA address and token are copied from Kobra 4
 * Server (/api/ha/access) whenever the app reaches it. A port of the parts of tools/kobra4_server/homeassist.py (the
 * ingress session) and nfc_spools.py that this needs: if you change one, look at the other.
 */
final class Spoolman {
    static final String DEFAULT_ADDON = "2c829f0e_spoolman_ingress";  // homeassist.SPOOLMAN_ADDON
    private static final long SESSION_AGE_MS = 600_000;  // homeassist.SESSION_AGE
    private static final double SAME_COLOUR = 60;  // homeassist.SAME_COLOUR
    private static final double LOW_STOCK = 250;
    private static String entry = "", session = "";
    private static long sessionAt = 0;

    private Spoolman() {}

    static boolean enabled(Context c) { return Server.prefs(c).getBoolean("ha_on", false); }
    static boolean ready(Context c) {
        return enabled(c) && !(Server.prefs(c).getString("ha_token", "").isEmpty() && direct(c).isEmpty());
    }

    /** Spoolman's own address when it runs without Home Assistant (homeassist.direct_url), else "". */
    private static String direct(Context c) { return Server.prefs(c).getString("spoolman_url", "").replaceAll("/+$", ""); }

    /** Keeps (or, with the setting off, forgets) the HA access the PC uses. Called when the app reaches the PC. */
    static void copyFromServer(Context c, String base) {
        sendLinks(c, base);
        if (!enabled(c)) {
            forget(c);
            return;
        }
        try {
            JSONObject o = Server.getJson(c, base, "/api/ha/access");
            if (o.optString("token").isEmpty() && o.optString("spoolman").isEmpty()) {
                forget(c);
                return;
            }
            Server.prefs(c).edit().putString("ha_url", o.optString("url")).putString("ha_token", o.optString("token"))
                    .putString("ha_addon", o.optString("addon", DEFAULT_ADDON))
                    .putString("spoolman_url", o.optString("spoolman")).apply();
        } catch (Exception ignored) {  // an older PC version
        }
    }

    private static final long LINK_AGE_MS = 3 * 86400_000L;  // spools.MAP_AGE: the spool may be out by then

    /** Slot -> Spoolman spool links made with the PC off, for the PC to keep (POST /api/spoolman/link) when the app
     * reaches it: the PC is who knows which spool is in each slot. */
    static synchronized void queueLink(Context c, int slot, int spoolId, boolean weighed) throws Exception {
        JSONArray out = new JSONArray();
        JSONArray old = new JSONArray(Server.prefs(c).getString("spool_links", "[]"));
        for (int i = 0; i < old.length(); i++)
            if (old.getJSONObject(i).optInt("slot") != slot) out.put(old.getJSONObject(i));
        out.put(new JSONObject().put("slot", slot).put("spool", spoolId).put("t", System.currentTimeMillis()).put("weighed", weighed));
        Server.prefs(c).edit().putString("spool_links", out.toString()).apply();
    }

    private static synchronized void sendLinks(Context c, String base) {
        try {
            JSONArray links = new JSONArray(Server.prefs(c).getString("spool_links", "[]")), keep = new JSONArray();
            for (int i = 0; i < links.length(); i++) {
                JSONObject l = links.getJSONObject(i);
                if (System.currentTimeMillis() - l.optLong("t") > LINK_AGE_MS) continue;
                try {
                    // "t": when it was put in, so that the PC also counts what was printed since then
                    Server.post(c, base, "/api/spoolman/link", new JSONObject().put("slot", l.getInt("slot")).put("spool", l.getInt("spool"))
                            .put("t", l.optLong("t") / 1000).put("weighed", l.optBoolean("weighed")).toString());
                } catch (java.io.IOException e) {
                    if (!(e.getMessage() + "").contains("no está en Spoolman")) keep.put(l);  // PC or Spoolman unreachable: later
                }
            }
            Server.prefs(c).edit().putString("spool_links", keep.toString()).apply();
        } catch (Exception ignored) {
        }
    }

    static void forget(Context c) {
        Server.prefs(c).edit().remove("ha_url").remove("ha_token").remove("ha_addon").remove("spoolman_url").apply();
        synchronized (Spoolman.class) {
            session = "";
        }
    }

    private static final int CONNECT_TRIES = 3;  // homeassist.CONNECT_TRIES
    private static final long[] RETRY_WAIT_MS = {2000, 5000};  // homeassist.RETRY_WAIT

    /** Nabu Casa now and then drops a connection while it opens: try again before giving up. */
    private static HaSocket open(String url) throws IOException {
        for (int attempt = 1; ; attempt++) {
            try {
                return new HaSocket(url, 20000);
            } catch (IOException e) {
                if (attempt >= CONNECT_TRIES) throw e;
                try {
                    Thread.sleep(RETRY_WAIT_MS[attempt - 1]);
                } catch (InterruptedException i) {
                    throw e;
                }
            }
        }
    }

    /** (entry, session) of the Spoolman add-on's ingress. */
    private static synchronized String[] ingress(Context c, boolean fresh) throws Exception {
        if (fresh || session.isEmpty() || System.currentTimeMillis() - sessionAt > SESSION_AGE_MS) {
            String addon = Server.prefs(c).getString("ha_addon", DEFAULT_ADDON);
            JSONArray r;
            try (HaSocket ws = open(Server.prefs(c).getString("ha_url", ""))) {
                r = ws.run(Server.prefs(c).getString("ha_token", ""),
                        new JSONObject().put("type", "supervisor/api").put("endpoint", "/addons/" + addon + "/info").put("method", "get"),
                        new JSONObject().put("type", "supervisor/api").put("endpoint", "/ingress/session").put("method", "post"));
            } catch (IOException e) {
                throw new Exception("No se pudo hablar con Home Assistant: " + e.getMessage());
            }
            JSONObject info = r.optJSONObject(0), sess = r.optJSONObject(1);
            String e = info == null ? "" : info.optString("ingress_entry", info.optString("ingress_url", ""));
            String s = sess == null ? "" : sess.optString("session", "");
            if (e.isEmpty() || s.isEmpty())
                throw new Exception("El complemento Spoolman no tiene acceso por ingress (¿está instalado y en marcha?)");
            entry = e.replaceAll("/+$", "");
            session = s;
            sessionAt = System.currentTimeMillis();
        }
        return new String[]{entry, session};
    }

    /** Spoolman's REST API (path after /api/v1): the parsed JSON answer (JSONObject, JSONArray or null). */
    static Object call(Context c, String method, String path, JSONObject body) throws Exception {
        if (!ready(c)) throw new Exception("Activa \"Spoolman sin el PC\" en ⚙️ Ajustes y abre la app una vez con el PC encendido");
        String url = Server.prefs(c).getString("ha_url", "").replaceAll("/+$", "");
        String own = direct(c);  // Spoolman without Home Assistant: straight to it, no ingress
        int dropped = 0;
        for (int attempt = 0; ; ) {
            String[] ing = own.isEmpty() ? ingress(c, attempt > 0) : new String[]{"", ""};
            HttpURLConnection conn = (HttpURLConnection) new URL((own.isEmpty() ? url + ing[0] : own) + "/api/v1" + path).openConnection();
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(20000);
            conn.setRequestMethod(method);
            if (own.isEmpty()) conn.setRequestProperty("Cookie", "ingress_session=" + ing[1]);
            conn.setRequestProperty("User-Agent", "Kobra4App");
            if (body != null) {
                conn.setDoOutput(true);
                conn.setRequestProperty("Content-Type", "application/json");
                try (OutputStream o = conn.getOutputStream()) {
                    o.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int code;
            try {
                code = conn.getResponseCode();
            } catch (IOException e) {  // a dropped connection: again, but never a change twice
                if (!"GET".equals(method) || ++dropped >= CONNECT_TRIES)
                    throw new Exception("No se pudo hablar con Spoolman" + (own.isEmpty() ? "" : " en " + own + " (¿estás en casa o en Tailscale?)") + ": " + e.getMessage());
                Thread.sleep(RETRY_WAIT_MS[dropped - 1]);
                continue;
            }
            if ((code == 401 || code == 403) && attempt == 0 && own.isEmpty()) {  // the session expired
                attempt = 1;
                continue;
            }
            if (code >= 400) throw new Exception("Spoolman respondió " + code);
            String text = new String(Server.read(conn.getInputStream()), StandardCharsets.UTF_8).trim();
            if (text.isEmpty()) return null;
            return text.startsWith("[") ? new JSONArray(text) : new JSONObject(text);
        }
    }

    private static JSONArray list(Context c, String path) throws Exception {
        Object o = call(c, "GET", path, null);
        return o instanceof JSONArray ? (JSONArray) o : new JSONArray();
    }

    // ---- the same rules as homeassist.py and nfc_spools.py ----

    static String hex(String colour) {
        String t = colour == null ? "" : colour.replaceFirst("^#", "");
        return t.length() >= 6 ? "#" + t.substring(0, 6).toUpperCase(Locale.ROOT) : "";
    }

    static double distance(String a, String b) {
        int[] x = rgb(a), y = rgb(b);
        double mean = (x[0] + y[0]) / 2.0;
        return Math.sqrt((2 + mean / 256) * sq(x[0] - y[0]) + 4 * sq(x[1] - y[1]) + (2 + (255 - mean) / 256) * sq(x[2] - y[2]));
    }

    private static double sq(double v) { return v * v; }

    private static int[] rgb(String colour) {
        String t = hex(colour);
        if (t.isEmpty()) return new int[]{0, 0, 0};
        return new int[]{Integer.parseInt(t.substring(1, 3), 16), Integer.parseInt(t.substring(3, 5), 16), Integer.parseInt(t.substring(5, 7), 16)};
    }

    static String materialKey(String material) {
        String m = material == null ? "" : material.toUpperCase(Locale.ROOT).trim().split(" ")[0];
        return (m.isEmpty() ? "PLA" : m).replace("PLA+", "PLA");
    }

    static double density(String material) {
        switch (materialKey(material)) {
            case "PETG": return 1.27;
            case "ABS": return 1.04;
            case "ASA": return 1.07;
            case "TPU": return 1.21;
            case "PA": return 1.14;
            case "PC": return 1.20;
            default: return 1.24;
        }
    }

    /** nfc_spools.ANYCUBIC_COLOURS: Anycubic's own colour names by the exact colour its tags carry. */
    private static final String[] ANYCUBIC_COLOURS = {
        "212721", "Black", "EFF0F1", "White", "FFFFFF", "White", "B1B3B3", "Grey", "97999B", "Grey",
        "7E868A", "Dark Grey", "75787B", "Texture Grey", "8A8D8F", "Texture Silver", "CE3845", "Red", "C8102E", "Red",
        "E10600", "Bright Red", "F3E500", "Yellow", "FFC196", "Peach Pink", "FF7F32", "Orange", "FF8DA1", "Pink",
        "FB637E", "Pink", "CF4F80", "Magenta", "6A6DCD", "Purple", "5B618F", "Interstellar Violet", "23A3C7", "Cyan",
        "009CBD", "Tropical Turquoise", "003594", "Blue", "0084D4", "Lake Blue", "89A84F", "Spring Leaf",
        "009639", "Green", "75CB5D", "Green Flash", "43523B", "Forest Green", "78D64B", "Lime Green", "D4B996", "Beige",
        "927968", "Brown", "A9754F", "Peanut Brown", "F9DFB9", "Cream",
    };

    /** nfc_spools.official_name */
    static String officialName(String colour) {
        String h = colour == null ? "" : colour.replace("#", "").toUpperCase(Locale.ROOT);
        for (int i = 0; i < ANYCUBIC_COLOURS.length; i += 2) if (ANYCUBIC_COLOURS[i].equals(h)) return ANYCUBIC_COLOURS[i + 1];
        return "";
    }

    /** homeassist.same_colour: two Anycubic colours with different names never count as one. */
    static boolean sameColour(String a, String b) {
        String na = officialName(a), nb = officialName(b);
        if (!na.isEmpty() && !nb.isEmpty()) return na.equals(nb);
        return distance(a, b) < SAME_COLOUR;
    }

    /** nfc_spools.colour_name */
    static String colourName(String colour) {
        int[] c = rgb(colour);
        double r = c[0] / 255.0, g = c[1] / 255.0, b = c[2] / 255.0;
        double max = Math.max(r, Math.max(g, b)), min = Math.min(r, Math.min(g, b)), light = (max + min) / 2, d = max - min;
        double sat = d == 0 ? 0 : light <= 0.5 ? d / (max + min) : d / (2 - max - min);
        double hue = 0;
        if (d != 0) {
            if (max == r) hue = ((g - b) / d) % 6;
            else if (max == g) hue = (b - r) / d + 2;
            else hue = (r - g) / d + 4;
            hue *= 60;
            if (hue < 0) hue += 360;
        }
        if (sat < 0.15 || light < 0.08 || light > 0.94) return light < 0.2 ? "Negro" : light > 0.85 ? "Blanco" : "Gris";
        String name = "Rojo";
        int[] starts = {0, 15, 45, 70, 170, 200, 255, 310, 345};
        String[] names = {"Rojo", "Naranja", "Amarillo", "Verde", "Azul claro", "Azul", "Morado", "Rosa", "Rojo"};
        for (int i = 0; i < starts.length; i++) if (hue >= starts[i]) name = names[i];
        return "Naranja".equals(name) && light < 0.35 ? "Marrón" : name;
    }

    /** homeassist.spool_view */
    static JSONObject view(JSONObject spool) throws Exception {
        JSONObject fil = spool.optJSONObject("filament");
        if (fil == null) fil = new JSONObject();
        JSONObject vendor = fil.optJSONObject("vendor");
        String name = ((vendor == null ? "" : vendor.optString("name")) + " " + fil.optString("name")).trim();
        double left = spool.has("remaining_weight") && !spool.isNull("remaining_weight") ? spool.optDouble("remaining_weight")
                : spool.optDouble("initial_weight", 0) - spool.optDouble("used_weight", 0);
        String colour = hex(fil.optString("color_hex"));
        return new JSONObject().put("id", spool.optInt("id")).put("name", name.isEmpty() ? "Bobina " + spool.optInt("id") : name)
                .put("material", fil.optString("material", "PLA")).put("color", colour.isEmpty() ? "#FFFFFF" : colour)
                .put("left", Math.round(Math.max(0, Double.isNaN(left) ? 0 : left)))
                .put("archived", spool.optBoolean("archived"));
    }

    /** Adds the spool of a tag the app read (AceTag JSON, plus "left": grams, empty for a full spool) to Spoolman, or
     * finds it when the tag was added before: {"spool": view, "created": bool}. nfc_spools.add */
    static JSONObject addTag(Context c, JSONObject tag, String leftText) throws Exception {
        String uid = tag.optString("uid").toUpperCase(Locale.ROOT).replaceAll("[^0-9A-F]", "");
        String material = tag.optString("material").replaceAll("[^\\w+\\- ]", "").trim();
        if (uid.isEmpty() || material.isEmpty()) throw new Exception("La etiqueta no trae el material o su número");
        String colour = hex(tag.optString("color"));
        if (colour.isEmpty()) colour = "#FFFFFF";
        int weight = tag.optInt("weight", 1000);
        if (weight <= 0 || weight > 5000) weight = 1000;
        double diameter = tag.optDouble("diameter", 1.75);
        if (!(diameter >= 1.0 && diameter <= 3.0)) diameter = 1.75;
        Double left = null;
        if (leftText != null && !leftText.trim().isEmpty()) {
            try {
                left = Math.max(0, Math.min(weight, Double.parseDouble(leftText.trim().replace(",", "."))));
            } catch (NumberFormatException e) {
                throw new Exception("Escribe los gramos que le quedan, por ejemplo 1000");
            }
        }

        String marker = "NFC " + uid;
        JSONArray spools = list(c, "/spool?allow_archived=true");
        for (int i = 0; i < spools.length(); i++) {
            JSONObject s = spools.getJSONObject(i);
            JSONObject extra = s.optJSONObject("extra");
            String tagged = extra == null ? "" : extra.optString("nfc", "").replace("\"", "");
            if (uid.equals(tagged) || s.optString("comment").contains(marker))
                return new JSONObject().put("spool", view(s)).put("created", false);
        }

        JSONObject vendor = null;
        JSONArray vendors = list(c, "/vendor");
        for (int i = 0; i < vendors.length() && vendor == null; i++)
            if ("anycubic".equalsIgnoreCase(vendors.getJSONObject(i).optString("name").trim())) vendor = vendors.getJSONObject(i);
        if (vendor == null) vendor = (JSONObject) call(c, "POST", "/vendor", new JSONObject().put("name", "Anycubic"));

        JSONObject filament = null;
        JSONArray filaments = list(c, "/filament");
        for (int i = 0; i < filaments.length() && filament == null; i++) {
            JSONObject f = filaments.getJSONObject(i);
            JSONObject v = f.optJSONObject("vendor");
            if (v != null && "anycubic".equalsIgnoreCase(v.optString("name").trim())
                    && material.equalsIgnoreCase(f.optString("material").trim())
                    && (officialName(colour).isEmpty() ? distance(f.optString("color_hex"), colour) < SAME_COLOUR / 2
                        : colour.equalsIgnoreCase(hex(f.optString("color_hex")))))
                filament = f;
        }
        if (filament == null) {
            String official = officialName(colour);
            JSONObject body = new JSONObject().put("name", material + " " + (official.isEmpty() ? colourName(colour) : official))
                    .put("vendor_id", vendor.getInt("id"))
                    .put("material", material).put("color_hex", colour.substring(1)).put("density", density(material))
                    .put("diameter", diameter).put("weight", weight);
            String sku = tag.optString("sku").replaceAll("[^\\w\\-]", "");
            if (!sku.isEmpty()) body.put("article_number", sku.length() > 24 ? sku.substring(0, 24) : sku);
            JSONArray nozzle = tag.optJSONArray("nozzle"), bed = tag.optJSONArray("bed");
            if (nozzle != null && nozzle.optInt(0) > 0 && nozzle.optInt(0) <= nozzle.optInt(1) && nozzle.optInt(1) <= 500)
                body.put("settings_extruder_temp", (nozzle.optInt(0) + nozzle.optInt(1)) / 2);
            if (bed != null && bed.optInt(0) > 0 && bed.optInt(0) <= bed.optInt(1) && bed.optInt(1) <= 500)
                body.put("settings_bed_temp", (bed.optInt(0) + bed.optInt(1)) / 2);
            filament = (JSONObject) call(c, "POST", "/filament", body);
        }

        boolean extraField = false;
        try {
            JSONArray fields = list(c, "/field/spool");
            for (int i = 0; i < fields.length(); i++) if ("nfc".equals(fields.getJSONObject(i).optString("key"))) extraField = true;
            if (!extraField) {
                call(c, "POST", "/field/spool/nfc", new JSONObject().put("name", "Etiqueta NFC").put("field_type", "text"));
                extraField = true;
            }
        } catch (Exception ignored) {  // an older Spoolman: the comment is enough
        }
        JSONObject body = new JSONObject().put("filament_id", filament.getInt("id")).put("initial_weight", weight).put("comment", marker);
        if (left != null) body.put("remaining_weight", left);
        if (extraField) body.put("extra", new JSONObject().put("nfc", JSONObject.quote(uid)));
        JSONObject spool = (JSONObject) call(c, "POST", "/spool", body);
        return new JSONObject().put("spool", view(spool)).put("created", true);
    }

    /** Spoolman's spools grouped by material + colour, as homeassist.stock_summary (for the "sin PC" page). */
    static JSONObject stock(Context c) throws Exception {
        JSONArray spools = list(c, "/spool?allow_archived=false");
        List<JSONObject> views = new ArrayList<>();
        for (int i = 0; i < spools.length(); i++) {
            JSONObject v = view(spools.getJSONObject(i));
            if (!v.optBoolean("archived")) views.add(v);
        }
        views.sort((a, b) -> Long.compare(b.optLong("left"), a.optLong("left")));
        List<JSONObject> groups = new ArrayList<>();
        for (JSONObject v : views) {
            JSONObject into = null;
            for (JSONObject g : groups)
                if (g.getString("_key").equals(materialKey(v.getString("material")))
                        && sameColour(g.getString("color"), v.getString("color"))) into = g;
            if (into != null) {
                into.put("grams", into.getLong("grams") + v.getLong("left"));
            } else {
                groups.add(new JSONObject().put("_key", materialKey(v.getString("material"))).put("material", v.getString("material"))
                        .put("color", v.getString("color")).put("name", v.getString("name")).put("grams", v.getLong("left")));
            }
        }
        groups.sort((a, b) -> {
            int m = a.optString("material").toUpperCase(Locale.ROOT).compareTo(b.optString("material").toUpperCase(Locale.ROOT));
            return m != 0 ? m : a.optString("color").compareTo(b.optString("color"));
        });
        JSONArray all = new JSONArray(), shopping = new JSONArray();
        for (JSONObject g : groups) {
            g.remove("_key");
            g.put("low", g.getLong("grams") < LOW_STOCK);
            all.put(g);
            if (g.getBoolean("low")) shopping.put(g);
        }
        return new JSONObject().put("groups", all).put("shopping", shopping).put("low", LOW_STOCK)
                .put("t", System.currentTimeMillis() / 1000).put("live", true);
    }
}

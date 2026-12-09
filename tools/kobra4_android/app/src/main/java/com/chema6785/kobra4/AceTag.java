package com.chema6785.kobra4;

import java.nio.charset.StandardCharsets;

/**
 * The RFID tag of an Anycubic spool (the ones the ACE reads: MIFARE Ultralight / NTAG), from its pages 4-31.
 * The layout is the one the community worked out from tag dumps (as SimplyPrint and the ACE-RFID and
 * anycubic-nfc-filament projects describe it); this reader is written from that description:
 * page 4 "7B 00 vv 00" (vv the version), pages 5-8 SKU, 10-13 brand and 15-18 material (ASCII, zero padded),
 * page 20 colour as alpha, blue, green, red, pages 24 and 29 nozzle and bed temperature (min, max: 16-bit little
 * endian), page 30 diameter (hundredths of mm) and length (m), page 31 weight (g, 32-bit little endian).
 */
final class AceTag {
    /** Pages read: 4 to 31, 4 bytes each. */
    static final int FIRST_PAGE = 4, PAGES = 28;

    String uid = "", sku = "", brand = "", material = "", color = "#FFFFFF";
    int version, nozzleMin, nozzleMax, bedMin, bedMax, lengthM, weightG;
    double diameter;

    /** The tag of `data` (pages 4-31) with the chip's `uid` (hex), or null when it is not an Anycubic spool tag. */
    static AceTag parse(byte[] data, String uid) {
        if (data == null || data.length < PAGES * 4) return null;
        if ((data[0] & 0xFF) != 0x7B || data[1] != 0 || data[3] != 0) return null;
        AceTag t = new AceTag();
        t.uid = uid == null ? "" : uid;
        t.version = data[2] & 0xFF;
        t.sku = text(data, page(5), 16);
        t.brand = text(data, page(10), 16);
        t.material = text(data, page(15), 16);
        if (t.material.isEmpty()) return null;
        int c = page(20);
        String rgb = String.format("%02X%02X%02X", data[c + 3] & 0xFF, data[c + 2] & 0xFF, data[c + 1] & 0xFF);
        t.color = "#" + ("010101".equals(rgb) ? "000000" : rgb);  // black is written as 01 01 01
        t.nozzleMin = u16(data, page(24));
        t.nozzleMax = u16(data, page(24) + 2);
        t.bedMin = u16(data, page(29));
        t.bedMax = u16(data, page(29) + 2);
        int d = u16(data, page(30));
        t.diameter = d > 0 ? d / 100.0 : 1.75;
        t.lengthM = u16(data, page(30) + 2);
        long w = u16(data, page(31)) | ((long) u16(data, page(31) + 2) << 16);
        t.weightG = w > 0 && w <= 5000 ? (int) w : 1000;
        return t;
    }

    private static int page(int n) {
        return (n - FIRST_PAGE) * 4;
    }

    private static int u16(byte[] b, int at) {
        return (b[at] & 0xFF) | ((b[at + 1] & 0xFF) << 8);
    }

    private static String text(byte[] b, int at, int len) {
        int end = at;
        while (end < at + len && b[end] != 0) end++;
        StringBuilder s = new StringBuilder();
        for (char ch : new String(b, at, end - at, StandardCharsets.US_ASCII).toCharArray())
            if (ch >= 0x20 && ch < 0x7F) s.append(ch);
        return s.toString().trim();
    }

    static String hex(byte[] id) {
        StringBuilder s = new StringBuilder();
        if (id != null) for (byte b : id) s.append(String.format("%02X", b & 0xFF));
        return s.toString();
    }

    private static String quote(String s) {
        StringBuilder q = new StringBuilder("\"");
        for (char ch : s.toCharArray()) {
            if (ch == '"' || ch == '\\') q.append('\\');
            q.append(ch);
        }
        return q.append('"').toString();
    }

    /** The JSON the page gets (window.k4Tag) and sends on to the server. */
    String toJson() {
        return "{\"uid\":" + quote(uid) + ",\"version\":" + version + ",\"sku\":" + quote(sku) + ",\"brand\":" +
                quote(brand) + ",\"material\":" + quote(material) + ",\"color\":" + quote(color) + ",\"nozzle\":[" +
                nozzleMin + "," + nozzleMax + "],\"bed\":[" + bedMin + "," + bedMax + "],\"diameter\":" + diameter +
                ",\"length\":" + lengthM + ",\"weight\":" + weightG + "}";
    }
}

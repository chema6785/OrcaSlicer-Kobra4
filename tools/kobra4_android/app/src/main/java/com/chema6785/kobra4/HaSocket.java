package com.chema6785.kobra4;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Base64;

import javax.net.ssl.SNIHostName;
import javax.net.ssl.SSLParameters;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

/**
 * Home Assistant's WebSocket API, just enough to run a few commands with a long-lived token: a port of the WebSocket
 * of tools/kobra4_server/homeassist.py (RFC 6455 by hand, as Android has no WebSocket client without libraries).
 */
final class HaSocket implements AutoCloseable {
    private static final SecureRandom RANDOM = new SecureRandom();
    private final Socket socket;
    private final InputStream in;
    private final OutputStream out;

    /** Connects to `url` (the HA address, https://… or http://…) and opens /api/websocket. */
    HaSocket(String url, int timeoutMs) throws IOException {
        URI uri = URI.create(url.replaceAll("/+$", ""));
        boolean secure = "https".equalsIgnoreCase(uri.getScheme());
        String host = uri.getHost();
        if (host == null) throw new IOException("La dirección de Home Assistant no es válida");
        int port = uri.getPort() > 0 ? uri.getPort() : secure ? 443 : 80;
        Socket plain = new Socket();
        plain.connect(new InetSocketAddress(host, port), timeoutMs);
        plain.setSoTimeout(timeoutMs);
        if (secure) {
            SSLSocket tls = (SSLSocket) ((SSLSocketFactory) SSLSocketFactory.getDefault()).createSocket(plain, host, port, true);
            SSLParameters params = tls.getSSLParameters();
            params.setServerNames(java.util.Collections.singletonList(new SNIHostName(host)));
            params.setEndpointIdentificationAlgorithm("HTTPS");  // check the certificate is for this host
            tls.setSSLParameters(params);
            tls.startHandshake();
            socket = tls;
        } else {
            socket = plain;
        }
        in = socket.getInputStream();
        out = socket.getOutputStream();
        byte[] nonce = new byte[16];
        RANDOM.nextBytes(nonce);
        String hostPort = uri.getPort() > 0 ? host + ":" + uri.getPort() : host;
        String path = (uri.getRawPath() == null ? "" : uri.getRawPath()) + "/api/websocket";
        out.write(("GET " + path + " HTTP/1.1\r\nHost: " + hostPort + "\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                + "Sec-WebSocket-Key: " + Base64.getEncoder().encodeToString(nonce) + "\r\nSec-WebSocket-Version: 13\r\n"
                + "User-Agent: Kobra4App\r\n\r\n").getBytes(StandardCharsets.ISO_8859_1));
        out.flush();
        ByteArrayOutputStream head = new ByteArrayOutputStream();
        while (!head.toString("ISO-8859-1").contains("\r\n\r\n")) {
            int b = in.read();
            if (b < 0) throw new IOException("Home Assistant cerró la conexión");
            head.write(b);
        }
        String status = head.toString("ISO-8859-1").split("\r\n", 2)[0];
        if (!status.contains(" 101 ")) throw new IOException("Home Assistant no aceptó la conexión: " + status);
    }

    /** A masked client frame (every client frame must be masked). */
    static byte[] frame(byte[] data, int opcode) {
        ByteArrayOutputStream f = new ByteArrayOutputStream();
        f.write(0x80 | opcode);
        int n = data.length;
        if (n < 126) {
            f.write(0x80 | n);
        } else if (n < 65536) {
            f.write(0x80 | 126);
            f.write(n >> 8);
            f.write(n);
        } else {
            f.write(0x80 | 127);
            for (int i = 7; i >= 0; i--) f.write((int) ((long) n >> (8 * i)));
        }
        byte[] mask = new byte[4];
        RANDOM.nextBytes(mask);
        f.write(mask, 0, 4);
        for (int i = 0; i < n; i++) f.write(data[i] ^ mask[i % 4]);
        return f.toByteArray();
    }

    private void readFully(byte[] buf) throws IOException {
        int got = 0;
        while (got < buf.length) {
            int n = in.read(buf, got, buf.length - got);
            if (n < 0) throw new EOFException("Home Assistant cerró la conexión");
            got += n;
        }
    }

    /** The next text message as JSON (pings answered, fragments joined). */
    JSONObject recv() throws Exception {
        ByteArrayOutputStream payload = new ByteArrayOutputStream();
        int first = -1;
        while (true) {
            byte[] h = new byte[2];
            readFully(h);
            int opcode = h[0] & 0x0F;
            long n = h[1] & 0x7F;
            if (n == 126) {
                byte[] b = new byte[2];
                readFully(b);
                n = ((b[0] & 0xFF) << 8) | (b[1] & 0xFF);
            } else if (n == 127) {
                byte[] b = new byte[8];
                readFully(b);
                n = 0;
                for (byte x : b) n = (n << 8) | (x & 0xFF);
            }
            if (n > 16 * 1024 * 1024) throw new IOException("Mensaje de Home Assistant demasiado grande");
            byte[] mask = null;
            if ((h[1] & 0x80) != 0) {
                mask = new byte[4];
                readFully(mask);
            }
            byte[] data = new byte[(int) n];
            readFully(data);
            if (mask != null) for (int i = 0; i < data.length; i++) data[i] ^= mask[i % 4];
            if (opcode == 8) throw new IOException("Home Assistant cerró la conexión");
            if (opcode == 9) {  // ping → pong
                out.write(frame(data, 10));
                out.flush();
                continue;
            }
            if (opcode >= 8) continue;
            if (first < 0) first = opcode;
            payload.write(data, 0, data.length);
            if ((h[0] & 0x80) != 0) {
                if (first == 1 || first == 2) return new JSONObject(payload.toString("UTF-8"));
                payload.reset();
                first = -1;
            }
        }
    }

    void send(JSONObject message) throws IOException {
        out.write(frame(message.toString().getBytes(StandardCharsets.UTF_8), 1));
        out.flush();
    }

    /** Logs in with `token` and runs `calls` in order; their results. */
    JSONArray run(String token, JSONObject... calls) throws Exception {
        JSONObject msg = recv();
        if ("auth_required".equals(msg.optString("type"))) {
            send(new JSONObject().put("type", "auth").put("access_token", token));
            msg = recv();
        }
        if (!"auth_ok".equals(msg.optString("type")))
            throw new Exception("Home Assistant no aceptó el token (créalo en tu perfil → Seguridad → Tokens de acceso de larga duración)");
        JSONArray results = new JSONArray();
        for (int i = 0; i < calls.length; i++) {
            send(new JSONObject(calls[i].toString()).put("id", i + 1));
            do {
                msg = recv();
            } while (msg.optInt("id") != i + 1 || !"result".equals(msg.optString("type")));
            if (!msg.optBoolean("success")) {
                JSONObject err = msg.optJSONObject("error");
                throw new Exception("Home Assistant: " + (err == null ? "error" : err.optString("message", err.optString("code", "error"))));
            }
            results.put(msg.opt("result") == null ? JSONObject.NULL : msg.opt("result"));
        }
        return results;
    }

    @Override
    public void close() {
        try {
            out.write(frame(new byte[0], 8));
            out.flush();
        } catch (IOException ignored) {
        }
        try {
            socket.close();
        } catch (IOException ignored) {
        }
    }
}

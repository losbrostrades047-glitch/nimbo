package es.nimbo.movil;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;

/** Internet sin pasar por el PC: el modelo de lenguaje, con la clave del usuario, y unas pocas webs públicas. */
final class Cerebro {
    private static final List<String> WEBS = Arrays.asList("api.open-meteo.com", "geocoding-api.open-meteo.com", "es.wikipedia.org", "news.google.com");
    private Cerebro() { }

    static String proveedor(String clave) {
        return clave.startsWith("gsk_") ? "Groq" : clave.startsWith("sk-or-") ? "OpenRouter" : clave.startsWith("AIza") || clave.startsWith("AQ.") ? "Gemini" : "";
    }

    private static String base(String clave) {
        switch (proveedor(clave)) {
            case "Groq": return "https://api.groq.com/openai/v1";
            case "OpenRouter": return "https://openrouter.ai/api/v1";
            default: return "https://generativelanguage.googleapis.com/v1beta/openai";
        }
    }

    static HttpURLConnection preparar(String clave, String ruta) throws IOException { return abrir(base(clave) + ruta, clave); }

    static HttpURLConnection abrir(String url, String clave) throws IOException {
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        h.setInstanceFollowRedirects(clave == null);
        h.setConnectTimeout(8000);
        h.setReadTimeout(40000);
        h.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android) Asistente/4");
        if (clave != null) h.setRequestProperty("Authorization", "Bearer " + clave);
        return h;
    }

    /** Sin cuerpo pide; con cuerpo envía. Cada línea se entrega según llega. */
    static void pedir(HttpURLConnection h, String cuerpo, Enlace.Linea linea) throws IOException {
        if (cuerpo != null) {
            byte[] b = cuerpo.getBytes(StandardCharsets.UTF_8);
            h.setDoOutput(true);
            h.setRequestProperty("Content-Type", "application/json");
            h.setFixedLengthStreamingMode(b.length);
            try (OutputStream o = h.getOutputStream()) { o.write(b); }
        }
        int c = h.getResponseCode();
        boolean mala = c == 401 || c == 403;
        if (c == 400 && h.getErrorStream() != null) {       // Google dice así que la clave no vale
            try (BufferedReader r = new BufferedReader(new InputStreamReader(h.getErrorStream(), StandardCharsets.UTF_8))) {
                for (String l; (l = r.readLine()) != null;) mala |= l.contains("API key") || l.contains("API_KEY");
            }
        }
        if (c != 200) throw new Enlace.Fallo(c, mala ? "La clave de la IA no vale. Revísala en Ajustes." : c == 429 ? "Se ha agotado por ahora el uso gratuito de la IA. Espera un poco."
            : c == 404 || c == 400 ? "modelo" : "La IA no responde ahora mismo.");
        try (BufferedReader r = new BufferedReader(new InputStreamReader(h.getInputStream(), StandardCharsets.UTF_8))) {
            for (String l; (l = r.readLine()) != null;) if (!l.isEmpty()) linea.llega(l);
        }
    }

    static String web(String url) throws IOException {
        URL u = new URL(url);
        if (!"https".equals(u.getProtocol()) || !WEBS.contains(u.getHost()) || u.getPort() != -1 || u.getUserInfo() != null) throw new IOException("web no permitida");
        HttpURLConnection h = abrir(url, null);
        try {
            if (h.getResponseCode() != 200) throw new Enlace.Fallo(h.getResponseCode(), "no");
            try (InputStream i = h.getInputStream()) {
                java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
                byte[] b = new byte[16384];
                for (int n; (n = i.read(b)) > 0 && o.size() < 600000;) o.write(b, 0, n);
                return o.toString("UTF-8");
            }
        } finally { h.disconnect(); }
    }
}

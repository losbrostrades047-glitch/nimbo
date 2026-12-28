package es.nimbo.movil;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.Mac;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** Conexión cifrada con el PC. Solo se fía del certificado visto al emparejar. Sin nada de Android, para poder probarla en el PC. */
final class Enlace {
    static final int PUERTO = 8800;
    static final int VUELTAS = 100000;

    interface Linea { void llega(String linea); }

    static final class Fallo extends IOException {
        final int codigo;
        Fallo(int codigo, String mensaje) { super(mensaje); this.codigo = codigo; }
    }

    static final class Datos {
        String llave, huella, direcciones;
    }

    /** Acepta un único certificado; con huella vacía (al emparejar) lo apunta para comprobarlo después con el código. */
    private static final class Guardian implements X509TrustManager {
        final String huella;
        volatile String vista = "";
        Guardian(String huella) { this.huella = huella; }
        @Override public void checkClientTrusted(X509Certificate[] c, String t) throws CertificateException { throw new CertificateException(); }
        @Override public void checkServerTrusted(X509Certificate[] c, String t) throws CertificateException {
            try { vista = hex(MessageDigest.getInstance("SHA-256").digest(c[0].getEncoded())); }
            catch (java.security.NoSuchAlgorithmException e) { throw new CertificateException(e); }
            if (!huella.isEmpty() && !huella.equals(vista)) throw new CertificateException("Este no es tu PC.");
        }
        @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
    }

    static String hex(byte[] b) {
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format("%02x", x));
        return s.toString();
    }

    static String prueba(String codigo, String nonce, String huella, String quien) throws Exception {
        String limpio = codigo.toUpperCase(java.util.Locale.ROOT).replaceAll("[^A-Z0-9]", "");
        byte[] clave = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
            .generateSecret(new PBEKeySpec(limpio.toCharArray(), nonce.getBytes(StandardCharsets.UTF_8), VUELTAS, 256)).getEncoded();
        Mac m = Mac.getInstance("HmacSHA256");
        m.init(new SecretKeySpec(clave, "HmacSHA256"));
        return hex(m.doFinal((quien + "|" + nonce + "|" + huella).getBytes(StandardCharsets.UTF_8)));
    }

    private static HttpsURLConnection abrir(String direccion, String ruta, Guardian g, int espera) throws Exception {
        SSLContext c = SSLContext.getInstance("TLS");
        c.init(null, new TrustManager[] { g }, null);
        HttpsURLConnection h = (HttpsURLConnection) new URL("https://" + conPuerto(direccion) + ruta).openConnection();
        h.setSSLSocketFactory(c.getSocketFactory());
        h.setHostnameVerifier((nombre, sesion) -> true);   // lo que cuenta es la huella, no el nombre
        h.setInstanceFollowRedirects(false);
        h.setUseCaches(false);
        h.setConnectTimeout(3000);
        h.setReadTimeout(espera);
        h.setRequestProperty("Connection", "close");
        return h;
    }

    static String conPuerto(String d) {
        d = d.trim().replaceFirst("^https?://", "").replaceAll("/.*$", "");
        return d.contains(":") ? d : d + ":" + PUERTO;
    }

    private static void escribir(HttpsURLConnection h, String cuerpo) throws IOException {
        byte[] b = cuerpo.getBytes(StandardCharsets.UTF_8);
        h.setRequestMethod("POST");
        h.setDoOutput(true);
        h.setFixedLengthStreamingMode(b.length);    // así no se repite sola una orden si se corta
        h.setRequestProperty("Content-Type", "application/json");
        try (OutputStream o = h.getOutputStream()) { o.write(b); }
    }

    private static String campo(String json, String nombre) {
        Matcher m = Pattern.compile("\"" + nombre + "\"\\s*:\\s*\"([^\"\\\\]*)\"").matcher(json);
        return m.find() ? m.group(1) : "";
    }

    private static String todo(InputStream i) throws IOException {
        if (i == null) return "";
        StringBuilder s = new StringBuilder();
        try (BufferedReader r = new BufferedReader(new InputStreamReader(i, StandardCharsets.UTF_8))) {
            for (String l; (l = r.readLine()) != null && s.length() < 200000;) s.append(l).append('\n');
        }
        return s.toString();
    }

    static Datos emparejar(String direccion, String codigo, String nombre) throws Exception {
        // Primero solo se mira el certificado; la prueba lo ata al código
        Guardian g = new Guardian("");
        SSLContext c = SSLContext.getInstance("TLS");
        c.init(null, new TrustManager[] { g }, null);
        String[] d = conPuerto(direccion).split(":");
        try (Socket s = new Socket()) {
            s.connect(new InetSocketAddress(d[0], Integer.parseInt(d[1])), 4000);
            s.setSoTimeout(8000);
            try (javax.net.ssl.SSLSocket t = (javax.net.ssl.SSLSocket) c.getSocketFactory().createSocket(s, d[0], s.getPort(), true)) { t.startHandshake(); }
        }
        byte[] azar = new byte[16];
        new SecureRandom().nextBytes(azar);
        String nonce = hex(azar), huella = g.vista;
        HttpsURLConnection h = abrir(direccion, "/movil/emparejar", new Guardian(huella), 15000);
        escribir(h, "{\"nonce\":\"" + nonce + "\",\"prueba\":\"" + prueba(codigo, nonce, huella, "movil") + "\",\"nombre\":\""
            + nombre.replaceAll("[^\\p{L}\\p{N} ._-]", "") + "\"}");
        if (h.getResponseCode() != 200) throw new Fallo(h.getResponseCode(), "Ese código no vale o ha caducado. Pide otro en el PC.");
        String r = todo(h.getInputStream());
        if (!MessageDigest.isEqual(campo(r, "prueba").getBytes(StandardCharsets.UTF_8), prueba(codigo, nonce, huella, "pc").getBytes(StandardCharsets.UTF_8)))
            throw new Fallo(0, "Ese equipo no ha demostrado ser tu PC.");
        Datos x = new Datos();
        x.llave = campo(r, "llave");
        x.huella = huella;
        x.direcciones = campo(r, "direcciones");
        return x;
    }

    /** La primera dirección donde contesta el PC. */
    static String alcanzable(List<String> direcciones) {
        for (String d : direcciones) {
            String[] p = conPuerto(d).split(":");
            try (Socket s = new Socket()) {
                s.connect(new InetSocketAddress(p[0], Integer.parseInt(p[1])), 2000);
                return d;
            } catch (IOException | NumberFormatException e) { /* la siguiente */ }
        }
        return null;
    }

    static HttpsURLConnection preparar(String direccion, String huella, String llave, String ruta) throws Exception {
        HttpsURLConnection h = abrir(direccion, ruta, new Guardian(huella), 90000);
        h.setRequestProperty("Authorization", "Bearer " + llave);
        return h;
    }

    static void pedir(HttpsURLConnection h, String cuerpo, Linea linea) throws IOException {
        if (cuerpo != null) escribir(h, cuerpo);
        int codigo = h.getResponseCode();
        if (codigo != 200) {
            String error = campo(todo(h.getErrorStream()), "error");
            throw new Fallo(codigo, error.isEmpty() ? "El PC no ha podido hacerlo." : error);
        }
        try (BufferedReader r = new BufferedReader(new InputStreamReader(h.getInputStream(), StandardCharsets.UTF_8))) {
            for (String l; (l = r.readLine()) != null;) if (!l.isEmpty()) linea.llega(l);
        }
    }

    static void bajar(HttpsURLConnection h, java.io.File destino) throws IOException {
        if (h.getResponseCode() != 200) throw new Fallo(h.getResponseCode(), "El PC no tiene la versión nueva.");
        long total = 0;
        try (InputStream i = h.getInputStream(); OutputStream o = new java.io.FileOutputStream(destino)) {
            byte[] b = new byte[16384];
            for (int n; (n = i.read(b)) > 0;) {
                total += n;
                if (total > 50_000_000) throw new IOException("demasiado grande");
                o.write(b, 0, n);
            }
        }
        if (total != h.getContentLengthLong()) throw new IOException("incompleta");
    }

    /** Pregunta en la red de casa dónde está Nimbo. */
    static List<String> buscar() {
        List<String> hallados = new ArrayList<>();
        byte[] saludo = "NIMBO?".getBytes(StandardCharsets.US_ASCII);
        try (DatagramSocket s = new DatagramSocket()) {
            s.setBroadcast(true);
            s.setSoTimeout(400);
            for (int vuelta = 0; vuelta < 4 && hallados.isEmpty(); vuelta++) {
                for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                    if (!n.isUp() || n.isLoopback()) continue;
                    for (InterfaceAddress a : n.getInterfaceAddresses()) {
                        InetAddress b = a.getBroadcast();
                        if (b == null) continue;
                        try { s.send(new DatagramPacket(saludo, saludo.length, b, PUERTO)); } catch (IOException e) { /* otra red */ }
                    }
                }
                try {
                    for (;;) {
                        DatagramPacket p = new DatagramPacket(new byte[32], 32);
                        s.receive(p);
                        String ip = p.getAddress().getHostAddress();
                        if (new String(p.getData(), 0, p.getLength(), StandardCharsets.US_ASCII).equals("NIMBO!") && !hallados.contains(ip)) hallados.add(ip);
                    }
                } catch (IOException e) { /* se acabó la espera */ }
            }
        } catch (IOException e) { /* sin red */ }
        return hallados;
    }
}

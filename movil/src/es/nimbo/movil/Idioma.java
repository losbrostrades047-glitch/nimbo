package es.nimbo.movil;

import android.content.Context;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** Los textos de las notificaciones en el idioma elegido. La lista es la misma que usa la página. */
final class Idioma {
    private static final List<String> ORDEN = Arrays.asList("es", "en", "fr", "pt", "de", "it");
    private static String cargado = "es";
    private static Map<String, String> textos = new HashMap<>();

    private Idioma() { }

    static String actual(Context c) {
        String i = Avisos.guardado(c).getString("idioma", "");
        if (i.isEmpty()) i = Locale.getDefault().getLanguage();
        return ORDEN.contains(i) ? i : i.equals("ca") || i.equals("gl") || i.equals("eu") ? "es" : "en";
    }

    static Locale lugar(Context c) {
        switch (actual(c)) {
            case "en": return Locale.UK;
            case "fr": return Locale.FRANCE;
            case "pt": return new Locale("pt", "PT");
            case "de": return Locale.GERMANY;
            case "it": return Locale.ITALY;
            default: return new Locale("es", "ES");
        }
    }

    static synchronized String tr(Context c, String texto) {
        String i = actual(c);
        if (i.equals("es")) return texto;
        if (!i.equals(cargado)) {
            Map<String, String> m = new HashMap<>();
            int n = ORDEN.indexOf(i);
            try (BufferedReader r = new BufferedReader(new InputStreamReader(c.getAssets().open("idiomas.tsv"), StandardCharsets.UTF_8))) {
                for (String l; (l = r.readLine()) != null; ) {
                    String[] f = l.split("\t");
                    if (f.length == 6 && !l.startsWith("#")) m.put(f[0], f[n]);
                }
            } catch (java.io.IOException e) { return texto; }
            textos = m;
            cargado = i;
        }
        String t = textos.get(texto);
        return t == null ? texto : t;
    }
}

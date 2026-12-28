package es.nimbo.movil;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.database.Cursor;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.net.Uri;
import android.os.BatteryManager;
import android.provider.AlarmClock;
import android.provider.CalendarContract.Instances;
import android.provider.ContactsContract.CommonDataKinds.Phone;
import java.text.Normalizer;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Lo que Nimbo hace con el propio móvil. Los contactos no salen de aquí: ni al PC ni a internet. */
final class Telefono {
    static final class No extends Exception { No(String m) { super(m); } }
    private Telefono() { }

    static String plano(String s) {
        return Normalizer.normalize(s, Normalizer.Form.NFD).replaceAll("\\p{M}", "").toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9 ]", " ").replaceAll(" +", " ").trim();
    }

    static JSONObject hacer(Principal p, String que, JSONObject d) throws No, JSONException {
        JSONObject r = new JSONObject();
        switch (que) {
            case "contactos": return r.put("lista", contactos(p, d.getString("nombre")));
            case "llamar": {
                Uri u = Uri.fromParts("tel", numero(d), null);
                abrir(p, new Intent(p.permiso(Manifest.permission.CALL_PHONE) ? Intent.ACTION_CALL : Intent.ACTION_DIAL, u), "Este móvil no puede llamar.");
                return r;
            }
            case "whatsapp": {      // deja el mensaje escrito: lo envía el usuario
                String n = numero(d).replaceAll("^\\+|^00", "");
                if (n.matches("[6-9]\\d{8}")) n = "34" + n;
                abrir(p, new Intent(Intent.ACTION_VIEW, new Uri.Builder().scheme("whatsapp").authority("send").appendQueryParameter("phone", n)
                    .appendQueryParameter("text", d.optString("texto")).build()), "No encuentro WhatsApp en este móvil.");
                return r;
            }
            case "sms":
                abrir(p, new Intent(Intent.ACTION_SENDTO, Uri.fromParts("smsto", numero(d), null)).putExtra("sms_body", d.optString("texto")), "Este móvil no puede enviar SMS.");
                return r;
            case "linterna": linterna(p, d.getBoolean("si")); return r;
            case "bateria": {
                BatteryManager b = p.getSystemService(BatteryManager.class);
                return r.put("nivel", b.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)).put("carga", b.isCharging());
            }
            case "alarma":
                abrir(p, new Intent(AlarmClock.ACTION_SET_ALARM).putExtra(AlarmClock.EXTRA_HOUR, d.getInt("hora")).putExtra(AlarmClock.EXTRA_MINUTES, d.getInt("minuto"))
                    .putExtra(AlarmClock.EXTRA_MESSAGE, "Nimbo").putExtra(AlarmClock.EXTRA_SKIP_UI, true), "No encuentro el reloj de este móvil.");
                return r;
            case "temporizador":
                abrir(p, new Intent(AlarmClock.ACTION_SET_TIMER).putExtra(AlarmClock.EXTRA_LENGTH, d.getInt("segundos")).putExtra(AlarmClock.EXTRA_MESSAGE, "Nimbo")
                    .putExtra(AlarmClock.EXTRA_SKIP_UI, true), "No encuentro el reloj de este móvil.");
                return r;
            case "mapa":
                abrir(p, new Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(d.getString("sitio")))), "No encuentro una app de mapas.");
                return r;
            case "app": return r.put("nombre", app(p, plano(d.getString("nombre"))));
            case "recordar":
                if (android.os.Build.VERSION.SDK_INT >= 33 && !p.permiso(Manifest.permission.POST_NOTIFICATIONS)) throw new No("Necesito permiso de notificaciones para poder avisarle.");
                return r.put("id", Timbre.poner(p, d.getLong("cuando"), d.getString("texto"), d.optBoolean("llamar"), d.optBoolean("diario")));
            case "recordatorios": return r.put("lista", Timbre.lista(p));
            case "olvidar": Timbre.quitar(p, d.getLong("id")); return r;
            case "citas": return r.put("lista", citas(p, d.optBoolean("pedir")));
            case "web":
                try { return r.put("texto", Cerebro.web(d.getString("url"))); } catch (java.io.IOException e) { throw new No("No tengo internet ahora mismo."); }
            default: throw new No("Eso no sé hacerlo.");
        }
    }

    /** Lo que queda hoy en el calendario del móvil. Sin «pedir», no molesta con el permiso. */
    private static JSONArray citas(Principal p, boolean pedir) throws No, JSONException {
        String permiso = Manifest.permission.READ_CALENDAR;
        if (p.checkSelfPermission(permiso) != PackageManager.PERMISSION_GRANTED && !(pedir && p.permiso(permiso))) throw new No("sin permiso");
        java.util.Calendar fin = java.util.Calendar.getInstance();
        fin.set(java.util.Calendar.HOUR_OF_DAY, 23); fin.set(java.util.Calendar.MINUTE, 59);
        Uri.Builder u = Instances.CONTENT_URI.buildUpon();
        android.content.ContentUris.appendId(u, System.currentTimeMillis());
        android.content.ContentUris.appendId(u, fin.getTimeInMillis());
        JSONArray l = new JSONArray();
        try (Cursor c = p.getContentResolver().query(u.build(), new String[] { Instances.TITLE, Instances.BEGIN, Instances.ALL_DAY }, Instances.VISIBLE + "=1", null, Instances.BEGIN)) {
            while (c != null && c.moveToNext() && l.length() < 12)
                l.put(new JSONObject().put("titulo", c.isNull(0) ? "Sin título" : c.getString(0)).put("hora", c.getInt(2) == 1 ? "" : new java.text.SimpleDateFormat("HH:mm", Locale.ROOT).format(new java.util.Date(c.getLong(1)))));
        }
        return l;
    }

    private static String numero(JSONObject d) throws No, JSONException {
        String n = d.getString("numero").replaceAll("[^0-9+]", "");
        if (!n.matches("\\+?\\d{3,15}")) throw new No("Ese número no me cuadra.");
        return n;
    }

    private static void abrir(Context c, Intent i, String fallo) throws No {
        try { c.startActivity(i); }
        catch (android.content.ActivityNotFoundException | SecurityException e) { throw new No(fallo); }
    }

    private static void linterna(Context c, boolean si) throws No {
        CameraManager m = c.getSystemService(CameraManager.class);
        try {
            for (String id : m.getCameraIdList())
                if (Boolean.TRUE.equals(m.getCameraCharacteristics(id).get(CameraCharacteristics.FLASH_INFO_AVAILABLE))) { m.setTorchMode(id, si); return; }
        } catch (CameraAccessException | IllegalArgumentException e) { throw new No("La cámara está ocupada y no me deja usar la linterna."); }
        throw new No("Este móvil no tiene linterna.");
    }

    private static String app(Context c, String busca) throws No {
        PackageManager pm = c.getPackageManager();
        ResolveInfo mejor = null;
        int puntos = 0;
        for (ResolveInfo x : pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) {
            String n = plano(x.loadLabel(pm).toString());
            int v = n.equals(busca) ? 3 : n.startsWith(busca + " ") ? 2 : (" " + n + " ").contains(" " + busca + " ") ? 1 : 0;
            if (v > puntos) { puntos = v; mejor = x; }
        }
        Intent i = mejor == null ? null : pm.getLaunchIntentForPackage(mejor.activityInfo.packageName);
        if (i == null) throw new No("No encuentro esa app en el móvil.");
        abrir(c, i, "No he podido abrirla.");
        return mejor.loadLabel(pm).toString();
    }

    private static JSONArray contactos(Principal p, String nombre) throws No, JSONException {
        if (!p.permiso(Manifest.permission.READ_CONTACTS)) throw new No("Sin permiso para ver los contactos no sé a quién llamar.");
        String b = plano(nombre).replaceFirst("^(mi|la|el) ", "");
        String otro = b.equals("madre") ? "mama" : b.equals("mama") ? "madre" : b.equals("padre") ? "papa" : b.equals("papa") ? "padre" : b;
        JSONArray[] niveles = { new JSONArray(), new JSONArray() };
        Set<String> vistos = new HashSet<>();
        try (Cursor c = p.getContentResolver().query(Phone.CONTENT_URI, new String[] { Phone.DISPLAY_NAME, Phone.NUMBER, Phone.TYPE }, null, null, Phone.DISPLAY_NAME)) {
            while (c != null && c.moveToNext()) {
                if (c.getString(0) == null || c.getString(1) == null) continue;
                String n = plano(c.getString(0)), num = c.getString(1).replaceAll("[^0-9+]", "");
                boolean igual = n.equals(b) || n.equals(otro), casi = !b.isEmpty();
                for (String parte : b.split(" ")) casi &= (" " + n).contains(" " + parte);
                if (!igual && !casi || !vistos.add(n + num.substring(Math.max(0, num.length() - 9)))) continue;
                niveles[igual ? 0 : 1].put(new JSONObject().put("nombre", c.getString(0)).put("numero", num)
                    .put("tipo", Phone.getTypeLabel(p.getResources(), c.getInt(2), "").toString()));
            }
        }
        JSONArray buenos = niveles[0].length() > 0 ? niveles[0] : niveles[1], salida = new JSONArray();
        for (int i = 0; i < Math.min(5, buenos.length()); i++) salida.put(buenos.get(i));
        return salida;
    }
}

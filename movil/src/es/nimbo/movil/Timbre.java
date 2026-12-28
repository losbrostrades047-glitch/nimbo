package es.nimbo.movil;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Person;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Las llamadas entrantes de Nimbo y los recordatorios del propio móvil, que funcionan sin PC y con la app cerrada. */
public final class Timbre extends BroadcastReceiver {
    private static final String RECHAZAR = "es.nimbo.movil.RECHAZAR", PERDIDA = "es.nimbo.movil.PERDIDA", TOCA = "es.nimbo.movil.TOCA";
    private static final int FIJO = PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT;

    @Override public void onReceive(Context c, Intent i) {
        String a = String.valueOf(i.getAction());
        if (a.equals(RECHAZAR)) colgar(c, "No contestaste a Nimbo");
        else if (a.equals(PERDIDA) && i.getLongExtra("id", 0) == sonando(c)) colgar(c, "Llamada perdida de Nimbo");
        else if (a.equals(TOCA)) toca(c, i.getLongExtra("id", 0));
    }

    // ----- Llamada -----

    /** La que está sonando (0: ninguna). Solo esa puede salir con el móvil bloqueado. */
    static long sonando(Context c) { return Avisos.guardado(c).getLong("suena", 0); }
    static String motivo(Context c) { return Avisos.guardado(c).getString("motivo", ""); }

    private static PendingIntent orden(Context c, String accion, long id) {
        return PendingIntent.getBroadcast(c, accion.equals(TOCA) ? (int) id : 0, new Intent(c, Timbre.class).setAction(accion).putExtra("id", id), FIJO);
    }

    static synchronized void llamar(Context c, long id, String texto) {
        colgar(c, "Llamada perdida de Nimbo");
        Avisos.canales(c);
        Avisos.guardado(c).edit().putLong("suena", id).putString("motivo", texto).commit();
        PendingIntent ver = PendingIntent.getActivity(c, 3, new Intent(c, Principal.class).setAction(Principal.LLAMADA).putExtra("id", id), FIJO);
        PendingIntent si = PendingIntent.getActivity(c, 4, new Intent(c, Principal.class).setAction(Principal.CONTESTAR).putExtra("id", id), FIJO);
        PendingIntent no = orden(c, RECHAZAR, id);
        Notification.Builder b = new Notification.Builder(c, "llamada").setSmallIcon(R.drawable.micro).setColor(0xFF1D7FA6).setContentTitle("Nimbo").setContentText(Idioma.tr(c, "Te está llamando"))
            .setCategory(Notification.CATEGORY_CALL).setVisibility(Notification.VISIBILITY_PUBLIC).setOngoing(true).setFullScreenIntent(ver, true).setContentIntent(ver);
        if (Build.VERSION.SDK_INT >= 31) b.setStyle(Notification.CallStyle.forIncomingCall(new Person.Builder().setName("Nimbo").setImportant(true).build(), no, si));
        else b.addAction(new Notification.Action.Builder(null, Idioma.tr(c, "Rechazar"), no).build()).addAction(new Notification.Action.Builder(null, Idioma.tr(c, "Contestar"), si).build());
        Notification n = b.build();
        n.flags |= Notification.FLAG_INSISTENT;
        c.getSystemService(NotificationManager.class).notify(Avisos.LLAMADA, n);
        despertar(c, System.currentTimeMillis() + 45000, orden(c, PERDIDA, id), false);
        Principal p = Principal.actual;
        if (p != null) p.suena(id);
    }

    /** Deja de sonar. Con título, lo que Nimbo quería decir se queda como notificación. */
    static synchronized void colgar(Context c, String titulo) {
        if (sonando(c) == 0) return;
        Avisos.guardado(c).edit().remove("suena").commit();
        c.getSystemService(AlarmManager.class).cancel(orden(c, PERDIDA, 0));
        c.getSystemService(NotificationManager.class).cancel(Avisos.LLAMADA);
        if (titulo != null) Avisos.normal(c, (int) (System.currentTimeMillis() % 1000000000L) + 10, "aviso", titulo, motivo(c), Notification.CATEGORY_MISSED_CALL);
        Principal p = Principal.actual;
        if (p != null) p.dejoDeSonar(titulo != null);
    }

    static void posponer(Context c) throws JSONException {
        if (sonando(c) == 0) return;
        String m = motivo(c);
        colgar(c, null);
        poner(c, System.currentTimeMillis() + 300000, m, true, false);
    }

    // ----- Recordatorios -----

    private static void despertar(Context c, long cuando, PendingIntent p, boolean visible) {
        AlarmManager m = c.getSystemService(AlarmManager.class);
        try {
            if (visible) m.setAlarmClock(new AlarmManager.AlarmClockInfo(cuando, PendingIntent.getActivity(c, 0, new Intent(c, Principal.class), FIJO)), p);
            else m.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, cuando, p);
        } catch (SecurityException e) { m.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, cuando, p); }   // sin permiso de alarmas exactas: puede retrasarse
    }

    static synchronized JSONArray lista(Context c) {
        try { return new JSONArray(Avisos.guardado(c).getString("recordatorios", "[]")); } catch (JSONException e) { return new JSONArray(); }
    }

    static synchronized long poner(Context c, long cuando, String texto, boolean llamar, boolean diario) throws JSONException {
        SharedPreferences g = Avisos.guardado(c);
        long id = g.getLong("numero", 1000) + 1;
        JSONArray l = lista(c).put(new JSONObject().put("id", id).put("cuando", cuando).put("texto", texto).put("llamar", llamar).put("diario", diario));
        g.edit().putLong("numero", id).putString("recordatorios", l.toString()).commit();
        despertar(c, cuando, orden(c, TOCA, id), true);
        return id;
    }

    static synchronized JSONObject quitar(Context c, long id) {
        JSONArray l = lista(c), quedan = new JSONArray();
        JSONObject fuera = null;
        for (int i = 0; i < l.length(); i++) {
            JSONObject x = l.optJSONObject(i);
            if (x != null && x.optLong("id") == id) fuera = x; else quedan.put(x);
        }
        Avisos.guardado(c).edit().putString("recordatorios", quedan.toString()).commit();
        c.getSystemService(AlarmManager.class).cancel(orden(c, TOCA, id));
        return fuera;
    }

    private static void toca(Context c, long id) {
        JSONObject x = quitar(c, id);
        if (x == null) return;
        Avisos.canales(c);
        String texto = x.optString("texto");
        boolean tarde = System.currentTimeMillis() - x.optLong("cuando") > 600000;
        try {
            if (x.optBoolean("diario")) {
                java.util.Calendar k = java.util.Calendar.getInstance();
                k.setTimeInMillis(x.optLong("cuando"));
                do k.add(java.util.Calendar.DAY_OF_MONTH, 1); while (k.getTimeInMillis() <= System.currentTimeMillis());
                poner(c, k.getTimeInMillis(), texto, x.optBoolean("llamar"), true);
            }
        } catch (JSONException e) { /* no puede pasar */ }
        if (x.optBoolean("llamar") && !tarde) llamar(c, id, texto);
        else Avisos.normal(c, (int) id, tarde ? "aviso" : "alarma", tarde ? "Se me pasó la hora de avisarte" : "Nimbo: es la hora", texto, Notification.CATEGORY_ALARM);
        Principal p = Principal.actual;
        if (p != null) p.cambio();
    }

    /** Android borra las alarmas al apagarse o al actualizar la app: se vuelven a poner. */
    static void reponer(Context c) {
        Avisos.guardado(c).edit().remove("suena").commit();
        JSONArray l = lista(c);
        for (int i = 0; i < l.length(); i++) {
            JSONObject x = l.optJSONObject(i);
            if (x != null) despertar(c, Math.max(x.optLong("cuando"), System.currentTimeMillis() + 3000), orden(c, TOCA, x.optLong("id")), true);
        }
    }
}

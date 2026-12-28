package es.nimbo.movil;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.Ringtone;
import android.media.RingtoneManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import java.util.List;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONArray;
import org.json.JSONObject;

/** Espera los avisos y alarmas del PC y los saca como notificaciones, aunque la app esté cerrada. */
public final class Avisos extends Service {
    private volatile boolean vivo;
    private volatile HttpsURLConnection abierta;
    private Thread hilo;
    private final Object pausa = new Object();
    private ConnectivityManager.NetworkCallback red;
    static final String PARAR = "es.nimbo.movil.PARAR";
    static final int LLAMADA = 2, BUSCAR = 3;
    private static final Handler reloj = new Handler(Looper.getMainLooper());
    private Ringtone tono;
    private int volumenPrevio = -1;

    static SharedPreferences guardado(Context c) { return c.getSharedPreferences("nimbo", MODE_PRIVATE); }

    static void ajustar(Context c) {
        SharedPreferences g = guardado(c);
        Intent i = new Intent(c, Avisos.class);
        try {
            if (g.getBoolean("avisos", false) && !g.getString("llave", "").isEmpty()) c.startForegroundService(i);
            else c.stopService(i);
        } catch (IllegalStateException | SecurityException e) { /* Android no deja ahora: se reintenta al abrir la app */ }
    }

    static void canales(Context c) {
        NotificationManager n = c.getSystemService(NotificationManager.class);
        NotificationChannel fijo = new NotificationChannel("enlace", Idioma.tr(c, "Conexión con el PC"), NotificationManager.IMPORTANCE_MIN);
        fijo.setShowBadge(false);
        NotificationChannel alarma = new NotificationChannel("alarma", Idioma.tr(c, "Alarmas y recordatorios"), NotificationManager.IMPORTANCE_HIGH);
        alarma.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM), new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build());
        alarma.enableVibration(true);
        NotificationChannel llamada = new NotificationChannel("llamada", Idioma.tr(c, "Llamadas de Nimbo"), NotificationManager.IMPORTANCE_HIGH);
        llamada.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE), new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).build());
        llamada.setVibrationPattern(new long[] { 0, 800, 700, 800, 700 });
        llamada.enableVibration(true);
        NotificationChannel buscar = new NotificationChannel("buscar", Idioma.tr(c, "Encontrar el móvil"), NotificationManager.IMPORTANCE_HIGH);
        buscar.setSound(null, null);
        n.createNotificationChannel(llamada);
        n.createNotificationChannel(buscar);
        n.createNotificationChannel(fijo);
        n.createNotificationChannel(alarma);
        n.createNotificationChannel(new NotificationChannel("aviso", Idioma.tr(c, "Avisos de Nimbo"), NotificationManager.IMPORTANCE_DEFAULT));
    }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int f, int id) {
        canales(this);
        Notification n = new Notification.Builder(this, "enlace").setSmallIcon(R.drawable.micro).setContentTitle(Idioma.tr(this, "Nimbo te avisa aquí"))
            .setContentIntent(abrir()).setOngoing(true).build();
        try {
            if (Build.VERSION.SDK_INT >= 34) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_REMOTE_MESSAGING);
            else startForeground(1, n);
        } catch (RuntimeException e) { stopSelf(); return START_NOT_STICKY; }
        String accion = i == null ? null : i.getAction();
        if (PARAR.equals(accion)) callarTono();
        if (vivo && accion == null) synchronized (pausa) { pausa.notifyAll(); }     // al abrir la app, prueba ya
        if (!vivo) {
            vivo = true;
            red = new ConnectivityManager.NetworkCallback() {
                @Override public void onAvailable(Network n) { reconectar(); }
            };
            // Solo sirve para reconectar antes: sin ello, se reintenta cada pocos minutos
            try { getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(red); } catch (RuntimeException e) { red = null; }
            hilo = new Thread(this::mirar, "avisos");
            hilo.start();
        }
        return START_STICKY;
    }

    /** Ha cambiado la red (wifi, datos o Tailscale): la conexión de antes ya no vale. */
    private void reconectar() {
        HttpsURLConnection h = abierta;
        if (h != null) new Thread(h::disconnect).start();
        synchronized (pausa) { pausa.notifyAll(); }
    }

    @Override public void onDestroy() {
        vivo = false;
        callarTono();
        if (red != null) getSystemService(ConnectivityManager.class).unregisterNetworkCallback(red);
        synchronized (pausa) { pausa.notifyAll(); }
        HttpsURLConnection h = abierta;
        if (h != null) new Thread(h::disconnect).start();
        super.onDestroy();
    }

    private PendingIntent abrir() {
        return PendingIntent.getActivity(this, 0, new Intent(this, Principal.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private void mirar() {
        SharedPreferences g = guardado(this);
        long espera = 5000;
        while (vivo) {
            boolean bien = false;
            try {
                List<String> d = Principal.direcciones(g);
                String donde = Enlace.alcanzable(d);
                if (donde != null) {
                    HttpsURLConnection h = abierta = Enlace.preparar(donde, g.getString("huella", "-"), g.getString("llave", ""), "/movil/avisos/" + g.getLong("hasta", 0));
                    StringBuilder s = new StringBuilder();
                    Enlace.pedir(h, null, s::append);
                    if (!vivo) return;
                    JSONObject r = new JSONObject(s.toString());
                    JSONArray a = r.getJSONArray("avisos");
                    for (int i = 0; i < a.length(); i++) sacar(a.getJSONObject(i));
                    g.edit().putLong("hasta", r.getLong("hasta")).apply();
                    bien = true;
                }
            } catch (Enlace.Fallo e) {
                if (e.codigo == 401) { stopSelf(); return; }     // desconectado desde el PC
            } catch (Exception e) { /* PC apagado o sin red: se reintenta */ }
            abierta = null;
            if (bien) { espera = 5000; continue; }
            synchronized (pausa) {
                try { if (vivo) pausa.wait(espera); } catch (InterruptedException e) { return; }
            }
            espera = Math.min(espera * 2, 60000);
        }
    }

    private PendingIntent orden(String accion) {
        return PendingIntent.getService(this, 0, new Intent(this, Avisos.class).setAction(accion), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    /** Suena fuerte aunque esté en silencio, para encontrarlo. Se calla solo al medio minuto. */
    private void buscar() {
        callarTono();
        AudioManager a = getSystemService(AudioManager.class);
        tono = RingtoneManager.getRingtone(this, RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM));
        if (tono != null) {
            try {
                volumenPrevio = a.getStreamVolume(AudioManager.STREAM_ALARM);
                a.setStreamVolume(AudioManager.STREAM_ALARM, a.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0);
            } catch (SecurityException e) { volumenPrevio = -1; }
            tono.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build());
            if (Build.VERSION.SDK_INT >= 28) tono.setLooping(true);
            tono.play();
        }
        getSystemService(NotificationManager.class).notify(BUSCAR, new Notification.Builder(this, "buscar").setSmallIcon(R.drawable.micro).setContentTitle(Idioma.tr(this, "Aquí estoy")).setContentText(Idioma.tr(this, "Me estabas buscando desde el PC"))
            .setVisibility(Notification.VISIBILITY_PUBLIC).setOngoing(true).setContentIntent(orden(PARAR)).addAction(new Notification.Action.Builder(null, Idioma.tr(this, "Ya lo tengo"), orden(PARAR)).build()).build());
        Ringtone este = tono;
        new Handler(Looper.getMainLooper()).postDelayed(() -> { if (tono == este) callarTono(); }, 30000);
    }

    private void callarTono() {
        if (tono != null) { tono.stop(); tono = null; }
        if (volumenPrevio >= 0) {
            try { getSystemService(AudioManager.class).setStreamVolume(AudioManager.STREAM_ALARM, volumenPrevio, 0); } catch (SecurityException e) { /* no molestar */ }
            volumenPrevio = -1;
        }
        getSystemService(NotificationManager.class).cancel(BUSCAR);
    }

    private void sacar(JSONObject a) throws org.json.JSONException {
        boolean urgente = a.optBoolean("urgente"), tarde = System.currentTimeMillis() - a.getLong("id") > 180000;
        String texto = a.getString("texto"), tipo = a.optString("tipo");
        long id = a.getLong("id");
        if (tipo.equals("buscar")) { if (!tarde) reloj.post(() -> { if (vivo) buscar(); }); return; }
        if (a.optBoolean("llamar") && !tarde) { Timbre.llamar(this, id, texto); return; }
        normal(this, (int) (id % 1000000000L) + 10, urgente && !tarde ? "alarma" : "aviso", tipo.equals("nota") ? "Desde tu PC" : urgente ? tarde ? "Nimbo te avisó antes" : "Nimbo: es la hora" : "Nimbo", texto,
            urgente ? Notification.CATEGORY_ALARM : Notification.CATEGORY_MESSAGE);
    }

    static void normal(Context c, int id, String canal, String titulo, String texto, String clase) {
        Notification publica = new Notification.Builder(c, "aviso").setSmallIcon(R.drawable.micro).setContentTitle("Nimbo").setContentText(Idioma.tr(c, "Tienes un aviso")).build();
        c.getSystemService(NotificationManager.class).notify(id, new Notification.Builder(c, canal).setSmallIcon(R.drawable.micro).setColor(0xFF1D7FA6)
            .setContentTitle(Idioma.tr(c, titulo)).setContentText(Idioma.tr(c, texto)).setStyle(new Notification.BigTextStyle().bigText(texto)).setCategory(clase)
            .setVisibility(Notification.VISIBILITY_PRIVATE).setPublicVersion(publica).setAutoCancel(true)
            .setContentIntent(PendingIntent.getActivity(c, 0, new Intent(c, Principal.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT)).build());
    }
}

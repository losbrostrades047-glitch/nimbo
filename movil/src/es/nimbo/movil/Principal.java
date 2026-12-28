package es.nimbo.movil;

import android.Manifest;
import android.app.Activity;
import android.app.KeyguardManager;
import android.app.NotificationManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.Settings;
import android.util.Base64;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.File;
import java.net.HttpURLConnection;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

public final class Principal extends Activity {
    private static final String PAGINA = "file:///android_asset/index.html";
    static final String HABLAR = "es.nimbo.movil.HABLAR";
    static final String LLAMADA = "es.nimbo.movil.LLAMADA", CONTESTAR = "es.nimbo.movil.CONTESTAR";
    static volatile Principal actual;
    private volatile boolean delante;
    private final Map<Integer, CompletableFuture<Boolean>> permisos = new ConcurrentHashMap<>();
    private int pedidos = 100;
    private TextToSpeech habla;
    private boolean hablaLista;
    private final List<Runnable> esperanVoz = new ArrayList<>();
    private AudioFocusRequest foco;
    private WebView web;
    private SharedPreferences guardado;
    private SpeechRecognizer oido;
    private static volatile String ultima = "";
    private boolean lista;
    private Intent pendiente;
    private final ExecutorService hilos = Executors.newCachedThreadPool();
    private final Map<String, HttpURLConnection> abiertas = new ConcurrentHashMap<>();

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        guardado = getSharedPreferences("nimbo", MODE_PRIVATE);
        if (b == null) pendiente = getIntent();
        Avisos.canales(this);
        actual = this;
        if (b == null) tapar(getIntent());
        web = new WebView(this);
        web.setBackgroundColor(0xFF02070F);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccess(false);
        s.setTextZoom(100);
        web.setWebViewClient(new WebViewClient() {
            // La página es solo la de la app: nada de fuera llega a cargarse aquí
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !PAGINA.equals(r.getUrl().toString()); }
            @Override public void onPageFinished(WebView v, String url) {
                lista = true;
                if (pendiente != null) { Intent i = pendiente; pendiente = null; atender(i); }
            }
        });
        web.addJavascriptInterface(new Puente(), "Puente");
        setContentView(web);
        web.loadUrl(PAGINA);
    }

    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        tapar(i);
        if (lista) atender(i); else pendiente = i;
    }

    /** Asistente, widget, atajos y texto compartido. Lo compartido solo se escribe en la caja: lo envía el usuario. */
    private void atender(Intent i) {
        String a = String.valueOf(i.getAction());
        if (a.equals(LLAMADA) || a.equals(CONTESTAR)) {
            long id = i.getLongExtra("id", 0);
            if (id == 0 || id != Timbre.sonando(this)) { sobreBloqueo(false); web.setAlpha(1); return; }     // ya no suena, o la pide otra app
            web.evaluateJavascript("window.nativo&&nativo('llamada'," + id + ")", r -> web.setAlpha(1));
            if (a.equals(CONTESTAR)) descolgar();
        }
        else if (a.equals(Intent.ACTION_ASSIST) || a.equals(HABLAR)) avisar("asistente", null);
        else if (a.equals("es.nimbo.movil.LLAMAR")) avisar("llamar", null);
        else if (a.equals("es.nimbo.movil.HOY")) avisar("vista", "hoy");
        else if (a.equals("es.nimbo.movil.PC")) avisar("vista", "pc");
        else if (a.equals(Intent.ACTION_SEND)) {
            CharSequence t = i.getCharSequenceExtra(Intent.EXTRA_TEXT);
            if (t != null) avisar("compartido", t.toString().substring(0, Math.min(t.length(), 900)));
        }
    }

    // ----- Llamadas -----

    /** Con el móvil bloqueado solo se enseña la llamada que está sonando: lo demás se tapa hasta que esté pintada. */
    private void tapar(Intent i) {
        String a = String.valueOf(i.getAction());
        boolean llamada = (a.equals(LLAMADA) || a.equals(CONTESTAR)) && Timbre.sonando(this) != 0 && i.getLongExtra("id", 0) == Timbre.sonando(this);
        if (llamada && web != null) web.setAlpha(0);
        sobreBloqueo(llamada);
    }

    private void sobreBloqueo(boolean si) {
        if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(si); setTurnScreenOn(si); return; }
        int f = WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON;
        if (si) getWindow().addFlags(f); else getWindow().clearFlags(f);
    }

    void suena(long id) { runOnUiThread(() -> { if (delante) avisar("llamada", id); }); }

    void dejoDeSonar(boolean sinContestar) {
        runOnUiThread(() -> { if (sinContestar) { avisar("colgada", null); sobreBloqueo(false); } });
    }

    /** Descuelga. Si el móvil está bloqueado, antes hay que desbloquearlo: así nadie más habla con Nimbo. */
    private void descolgar() {
        long id = Timbre.sonando(this);
        if (id == 0) { avisar("colgada", null); return; }
        KeyguardManager k = getSystemService(KeyguardManager.class);
        Timbre.colgar(this, null);
        if (!k.isKeyguardLocked()) { sobreBloqueo(false); avisar("descolgada", id); return; }
        k.requestDismissKeyguard(this, new KeyguardManager.KeyguardDismissCallback() {
            @Override public void onDismissSucceeded() { sobreBloqueo(false); avisar("descolgada", id); }
            @Override public void onDismissCancelled() { avisar("colgada", null); sobreBloqueo(false); }
            @Override public void onDismissError() { onDismissCancelled(); }
        });
    }

    private void enLlamada(boolean si) {
        AudioManager a = getSystemService(AudioManager.class);
        if (si) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            foco = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setOnAudioFocusChangeListener(x -> { }).build();
            a.requestAudioFocus(foco);
        } else {
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            if (foco != null) { a.abandonAudioFocusRequest(foco); foco = null; }
        }
    }

    /** Pide un permiso y espera la respuesta. Solo desde un hilo secundario. */
    boolean permiso(String cual) {
        if (checkSelfPermission(cual) == PackageManager.PERMISSION_GRANTED) return true;
        CompletableFuture<Boolean> f = new CompletableFuture<>();
        runOnUiThread(() -> { int n = ++pedidos; permisos.put(n, f); requestPermissions(new String[] { cual }, n); });
        try { return f.get(2, TimeUnit.MINUTES); } catch (Exception e) { return false; }
    }

    void cambio() { avisar("cambio", null); }

    // ----- La voz del propio móvil, para cuando el PC no interviene -----

    private void conVoz(Runnable hacer) {
        if (hablaLista) { hacer.run(); return; }
        esperanVoz.add(hacer);
        if (habla != null) return;
        habla = new TextToSpeech(this, estado -> runOnUiThread(() -> {
            hablaLista = estado == TextToSpeech.SUCCESS;
            if (hablaLista) {
                habla.setLanguage(Idioma.lugar(this));
                elegirVoz(guardado.getString("voz", ""));
                habla.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override public void onStart(String id) { }
                    @Override public void onDone(String id) { hecho(id, true); }
                    @Override public void onError(String id) { hecho(id, false); }
                });
            }
            List<Runnable> cola = new ArrayList<>(esperanVoz);
            esperanVoz.clear();
            for (Runnable r : cola) r.run();
            if (!hablaLista) habla = null;
        }));
    }

    /** Algunos motores de voz fallan al dar la lista. */
    private Set<Voice> vocesDelMovil() {
        try { Set<Voice> v = habla.getVoices(); return v == null ? new java.util.HashSet<>() : v; } catch (RuntimeException e) { return new java.util.HashSet<>(); }
    }

    private void elegirVoz(String nombre) {
        for (Voice v : vocesDelMovil()) if (v.getName().equals(nombre)) habla.setVoice(v);
    }

    private void hecho(String id, boolean bien) {
        if (!id.startsWith("f")) { avisar("dicho", null); return; }
        hilos.execute(() -> {
            File f = new File(getCacheDir(), "voz-" + id + ".wav");
            String audio = "";
            try { if (bien) audio = Base64.encodeToString(java.nio.file.Files.readAllBytes(f.toPath()), Base64.NO_WRAP); } catch (java.io.IOException e) { /* se queda sin voz */ }
            f.delete();
            voz(id.substring(1), audio);
        });
    }

    private void voz(String id, String audio) {
        try { avisar("voz", new JSONObject().put("id", id).put("audio", audio)); } catch (org.json.JSONException e) { /* no puede pasar */ }
    }

    private void decir(String texto) {
        conVoz(() -> { if (!hablaLista || habla.speak(texto, TextToSpeech.QUEUE_FLUSH, null, "nimbo") != TextToSpeech.SUCCESS) avisar("dicho", null); });
    }

    @Override @SuppressWarnings("deprecation") public void onBackPressed() {
        web.evaluateJavascript("window.atras?atras():false", r -> { if (!"true".equals(r)) moveTaskToBack(true); });
    }

    @Override protected void onResume() { super.onResume(); delante = true; Avisos.ajustar(this); if (lista) avisar("vuelve", null); }
    @Override protected void onPause() { delante = false; callarOido(); avisar("pausa", null); super.onPause(); }

    @Override protected void onDestroy() {
        if (actual == this) actual = null;
        if (habla != null) habla.shutdown();
        callarOido();
        for (HttpURLConnection h : abiertas.values()) hilos.execute(h::disconnect);
        hilos.shutdown();
        web.destroy();
        super.onDestroy();
    }

    /** Llama a window.nativo(que, dato). Todo va entre comillas de JSON: nada recibido se ejecuta. */
    private void avisar(String que, Object dato) {
        String valor = dato == null ? "null" : dato instanceof Number ? dato.toString()
            : JSONObject.quote(dato.toString()).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029");
        runOnUiThread(() -> { if (!isDestroyed()) web.evaluateJavascript("window.nativo&&nativo('" + que + "'," + valor + ")", null); });
    }

    private void contestar(String id, String que, String dato) {
        try { avisar("red", new JSONObject().put("id", id).put("que", que).put("dato", dato)); }
        catch (org.json.JSONException e) { /* no puede pasar */ }
    }

    static List<String> direcciones(SharedPreferences guardado) {
        List<String> d = new ArrayList<>();
        if (!ultima.isEmpty()) d.add(ultima);
        for (String x : guardado.getString("direcciones", "").split(",")) if (!x.isEmpty() && !d.contains(x)) d.add(x);
        return d;
    }

    // ----- Oído -----

    private void escuchar() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] { Manifest.permission.RECORD_AUDIO }, 1);
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) { avisar("oido_error", "Este móvil no tiene reconocimiento de voz. Escríbeme."); return; }
        callarOido();
        oido = SpeechRecognizer.createSpeechRecognizer(this);
        oido.setRecognitionListener(new RecognitionListener() {
            private String texto(Bundle b) {
                ArrayList<String> t = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                return t == null || t.isEmpty() ? "" : t.get(0);
            }
            @Override public void onReadyForSpeech(Bundle b) { avisar("oido", "listo"); }
            @Override public void onBeginningOfSpeech() { }
            @Override public void onRmsChanged(float db) { avisar("nivel", Math.max(0f, Math.min(1f, db / 10f))); }
            @Override public void onBufferReceived(byte[] b) { }
            @Override public void onEndOfSpeech() { avisar("oido", "fin"); }
            @Override public void onPartialResults(Bundle b) { avisar("oido_parcial", texto(b)); }
            @Override public void onResults(Bundle b) { avisar("oido_final", texto(b)); }
            @Override public void onEvent(int t, Bundle b) { }
            @Override public void onError(int e) {
                boolean nada = e == SpeechRecognizer.ERROR_NO_MATCH || e == SpeechRecognizer.ERROR_SPEECH_TIMEOUT || e == SpeechRecognizer.ERROR_CLIENT;
                avisar("oido_error", nada ? "" : e == SpeechRecognizer.ERROR_NETWORK || e == SpeechRecognizer.ERROR_NETWORK_TIMEOUT
                    ? "El reconocimiento de voz necesita internet." : "No he podido escucharte. Inténtalo otra vez.");
            }
        });
        oido.startListening(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, Idioma.lugar(this).toLanguageTag())
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, getPackageName()));
    }

    private void callarOido() {
        if (oido != null) { oido.destroy(); oido = null; }
    }

    @Override public void onRequestPermissionsResult(int n, String[] p, int[] r) {
        boolean si = r.length > 0 && r[0] == PackageManager.PERMISSION_GRANTED;
        CompletableFuture<Boolean> f = permisos.remove(n);
        if (f != null) { f.complete(si); return; }
        if (n == 2) { poner(si); return; }
        if (si) escuchar();
        else avisar("oido_error", "Sin permiso de micrófono no te oigo. Puedes escribirme.");
    }

    private void poner(boolean si) {
        guardado.edit().putBoolean("avisos", si).apply();
        Avisos.ajustar(this);
        avisar("avisos", si ? "si" : "no");
    }

    /** Lo único que la página puede pedir al móvil. La llave del PC no sale de aquí. */
    private final class Puente {
        @JavascriptInterface public boolean emparejado() { return !guardado.getString("llave", "").isEmpty(); }
        @JavascriptInterface public String modelo() { return Build.MANUFACTURER + " " + Build.MODEL; }
        @JavascriptInterface public void escuchar() { runOnUiThread(Principal.this::escuchar); }
        @JavascriptInterface public void parar() { runOnUiThread(Principal.this::callarOido); }

        @JavascriptInterface public void vibrar(int ms) {
            Vibrator v = getSystemService(Vibrator.class);
            if (v != null) v.vibrate(VibrationEffect.createOneShot(Math.max(1, Math.min(ms, 200)), VibrationEffect.DEFAULT_AMPLITUDE));
        }

        @JavascriptInterface public void abrir(String url) {
            if (url.startsWith("https://")) runOnUiThread(() -> {
                try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (android.content.ActivityNotFoundException e) { /* sin navegador */ }
            });
        }

        @JavascriptInterface public void buscar() { hilos.execute(() -> avisar("hallados", String.join(",", Enlace.buscar()))); }

        @JavascriptInterface public void emparejar(String direccion, String codigo) {
            hilos.execute(() -> {
                try {
                    Enlace.Datos d = Enlace.emparejar(direccion, codigo, modelo());
                    ultima = direccion;
                    guardado.edit().putString("llave", d.llave).putString("huella", d.huella)
                        .putString("direcciones", direccion + "," + d.direcciones).apply();
                    avisar("emparejado", "");
                } catch (Enlace.Fallo e) { avisar("no_emparejado", e.getMessage()); }
                catch (Exception e) { avisar("no_emparejado", "No encuentro a Nimbo en esa dirección. ¿Está encendido el PC y en el mismo wifi?"); }
            });
        }

        @JavascriptInterface public void olvidar() { ultima = ""; guardado.edit().remove("llave").remove("huella").remove("direcciones").remove("hasta").remove("avisos").apply(); Avisos.ajustar(Principal.this); }

        @JavascriptInterface public void contestar() { runOnUiThread(Principal.this::descolgar); }
        @JavascriptInterface public void rechazar() { runOnUiThread(() -> Timbre.colgar(Principal.this, "No contestaste a Nimbo")); }
        @JavascriptInterface public void posponer() { runOnUiThread(() -> { try { Timbre.posponer(Principal.this); } catch (org.json.JSONException e) { /* no puede pasar */ } sobreBloqueo(false); }); }
        @JavascriptInterface public String motivo() { return Timbre.motivo(Principal.this); }

        // La clave entra, pero la página no puede volver a leerla
        @JavascriptInterface public String proveedor() { return Cerebro.proveedor(Caja.leer(guardado)); }
        @JavascriptInterface public String ponerClave(String clave) {
            clave = clave.trim();
            if (!clave.isEmpty() && (Cerebro.proveedor(clave).isEmpty() || !clave.matches("[\\x21-\\x7e]{20,300}"))) return "";
            return Caja.guardar(guardado, clave) ? Cerebro.proveedor(clave) : "";
        }
        /** Pregunta al modelo de lenguaje directamente. Cuerpo nulo: la lista de modelos. */
        @JavascriptInterface public void ia(String id, String cuerpo) {
            hilos.execute(() -> {
                try {
                    HttpURLConnection h = Cerebro.preparar(Caja.leer(guardado), cuerpo == null ? "/models" : "/chat/completions");
                    abiertas.put(id, h);
                    Cerebro.pedir(h, cuerpo, l -> Principal.this.contestar(id, "linea", l));
                    Principal.this.contestar(id, "fin", "");
                } catch (Enlace.Fallo e) { Principal.this.contestar(id, "error", e.getMessage()); }
                catch (Exception e) { Principal.this.contestar(id, "error", "No tengo internet ahora mismo."); }
                finally { abiertas.remove(id); }
            });
        }

        @JavascriptInterface public void sintetizar(String id, String texto) {
            runOnUiThread(() -> conVoz(() -> {
                File f = new File(getCacheDir(), "voz-f" + id + ".wav");
                if (!hablaLista || habla.synthesizeToFile(texto, null, f, "f" + id) != TextToSpeech.SUCCESS) voz(id, "");
            }));
        }
        @JavascriptInterface public void voces() {
            runOnUiThread(() -> conVoz(() -> {
                org.json.JSONArray l = new org.json.JSONArray();
                if (hablaLista) for (Voice v : vocesDelMovil())
                    if (v.getLocale().getLanguage().equals(Idioma.actual(Principal.this)) && (!Idioma.actual(Principal.this).equals("es") || v.getLocale().getCountry().equals("ES")) && !v.isNetworkConnectionRequired() && (v.getFeatures() == null || !v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED))) l.put(v.getName());
                avisar("voces", l);
            }));
        }
        @JavascriptInterface public void ponerIdioma(String idioma, String local) {
            if (idioma.equals(guardado.getString("idioma", ""))) return;
            guardado.edit().putString("idioma", idioma).apply();
            runOnUiThread(() -> { if (hablaLista) habla.setLanguage(Idioma.lugar(Principal.this)); Avisos.canales(Principal.this); });
        }
        @JavascriptInterface public void copiar(String texto) {
            runOnUiThread(() -> getSystemService(android.content.ClipboardManager.class).setPrimaryClip(android.content.ClipData.newPlainText("Nimbo", texto)));
        }
        @JavascriptInterface public void ponerVoz(String nombre) { guardado.edit().putString("voz", nombre).apply(); runOnUiThread(() -> conVoz(() -> { if (hablaLista) elegirVoz(nombre); })); }
        @JavascriptInterface public void enLlamada(boolean si) { runOnUiThread(() -> Principal.this.enLlamada(si)); }
        @JavascriptInterface public void decir(String texto) { runOnUiThread(() -> Principal.this.decir(texto)); }
        @JavascriptInterface public void callarVoz() { runOnUiThread(() -> { if (habla != null) habla.stop(); }); }

        /** Funciones del propio móvil: contactos, llamar, linterna, alarma… */
        @JavascriptInterface public void movil(String id, String que, String datos) {
            hilos.execute(() -> {
                JSONObject r;
                try {
                    try { r = Telefono.hacer(Principal.this, que, new JSONObject(datos)); }
                    catch (Telefono.No e) { r = new JSONObject().put("error", e.getMessage()); }
                    catch (RuntimeException e) { r = new JSONObject().put("error", "El móvil no me ha dejado hacerlo."); }
                    avisar("movil", new JSONObject().put("id", id).put("r", r));
                } catch (org.json.JSONException e) { /* la página siempre manda datos válidos */ }
            });
        }

        /** Lo que Android tiene limitado y haría que los avisos o las llamadas fallaran. */
        @JavascriptInterface public String limites() {
            String s = "";
            if (Build.VERSION.SDK_INT >= 34 && !getSystemService(NotificationManager.class).canUseFullScreenIntent()) s += "pantalla ";
            if (!getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName())) s += "bateria";
            return s.trim();
        }
        /** Por qué se cerró la última vez, si se cerró sola. Se dice una vez. */
        @JavascriptInterface public String fallo() {
            String f = guardado.getString("fallo", "");
            if (!f.isEmpty()) guardado.edit().remove("fallo").apply();
            return f;
        }
        @JavascriptInterface public void quitarLimite(String cual) {
            runOnUiThread(() -> {
                try {
                    startActivity(new Intent(cual.equals("pantalla") ? "android.settings.MANAGE_APP_USE_FULL_SCREEN_INTENT" : Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.fromParts("package", getPackageName(), null)));
                } catch (android.content.ActivityNotFoundException e) { avisar("tostada", "Búscalo en los ajustes de Android, en Aplicaciones, Nimbo."); }
            });
        }

        @JavascriptInterface public boolean avisos() { return guardado.getBoolean("avisos", false); }
        @JavascriptInterface public void ponerAvisos(boolean si) {
            runOnUiThread(() -> {
                if (si && Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
                    requestPermissions(new String[] { Manifest.permission.POST_NOTIFICATIONS }, 2);
                else poner(si);
            });
        }

        @JavascriptInterface public int version() {
            try { android.content.pm.PackageInfo i = getPackageManager().getPackageInfo(getPackageName(), 0); return Build.VERSION.SDK_INT >= 28 ? (int) i.getLongVersionCode() : i.versionCode; }
            catch (Exception e) { return 0; }
        }

        /** Baja del PC la versión nueva. Android comprueba la firma y pide permiso antes de instalarla. */
        @JavascriptInterface public void actualizar() {
            hilos.execute(() -> {
                try {
                    String d = Enlace.alcanzable(direcciones(guardado));
                    if (d == null) throw new java.io.IOException();
                    Enlace.bajar(Enlace.preparar(d, guardado.getString("huella", "-"), guardado.getString("llave", ""), "/movil/app"), Paquete.archivo(Principal.this));
                    runOnUiThread(() -> {
                        try {
                            startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(Paquete.URI, "application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
                            avisar("actualizar", "");
                        } catch (android.content.ActivityNotFoundException e) { avisar("actualizar", "Este móvil no deja instalarla desde aquí."); }
                    });
                } catch (Exception e) { avisar("actualizar", "No he podido bajar la versión nueva del PC."); }
            });
        }

        @JavascriptInterface public void recordar(String direcciones) {
            if (!direcciones.matches("[0-9.,:]{7,200}")) return;
            if (!direcciones.equals(guardado.getString("direcciones", ""))) guardado.edit().putString("direcciones", direcciones).apply();
        }

        @JavascriptInterface public void pedir(String id, String ruta, String cuerpo) {
            hilos.execute(() -> {
                try {
                    String d = Enlace.alcanzable(direcciones(guardado));
                    if (d == null) { Principal.this.contestar(id, "sin_pc", ""); return; }
                    ultima = d;
                    HttpsURLConnection h = Enlace.preparar(d, guardado.getString("huella", "-"), guardado.getString("llave", ""), ruta);
                    abiertas.put(id, h);
                    Enlace.pedir(h, cuerpo, l -> Principal.this.contestar(id, "linea", l));
                    Principal.this.contestar(id, "fin", "");
                } catch (Enlace.Fallo e) { Principal.this.contestar(id, e.codigo == 401 ? "fuera" : "error", e.getMessage()); }
                catch (javax.net.ssl.SSLException e) { Principal.this.contestar(id, "error", "La conexión con el PC no es segura. Vuelve a emparejar el móvil."); }
                catch (Exception e) { Principal.this.contestar(id, "error", "Se ha cortado la conexión con el PC."); }
                finally { abiertas.remove(id); }
            });
        }

        @JavascriptInterface public void cancelar(String id) {
            HttpURLConnection h = abiertas.remove(id);
            if (h != null) hilos.execute(h::disconnect);
        }
    }
}

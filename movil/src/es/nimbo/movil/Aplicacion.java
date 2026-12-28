package es.nimbo.movil;

import android.app.Application;
import android.os.Build;

/** Si algo falla de verdad, apaga los avisos y apunta el motivo: así la app siempre se puede volver a abrir. */
public final class Aplicacion extends Application {
    @Override public void onCreate() {
        super.onCreate();
        Thread.UncaughtExceptionHandler deSerie = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((hilo, e) -> {
            try {
                Throwable c = e;
                while (c.getCause() != null && c.getCause() != c) c = c.getCause();
                StackTraceElement donde = null;
                for (StackTraceElement x : c.getStackTrace()) if (x.getClassName().startsWith("es.nimbo")) { donde = x; break; }
                String m = "Android " + Build.VERSION.SDK_INT + ", " + c.getClass().getSimpleName() + ": " + c.getMessage() + (donde == null ? "" : " (" + donde.getFileName() + ":" + donde.getLineNumber() + ")");
                Avisos.guardado(this).edit().putBoolean("avisos", false).putString("fallo", m.substring(0, Math.min(400, m.length()))).commit();
            } finally { if (deSerie != null) deSerie.uncaughtException(hilo, e); }
        });
    }
}

package es.nimbo.movil;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Al encender el móvil o actualizar la app, los avisos siguen si estaban activados. */
public final class Encendido extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        if (Intent.ACTION_BOOT_COMPLETED.equals(i.getAction()) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(i.getAction())) { Timbre.reponer(c); Avisos.ajustar(c); }
    }
}

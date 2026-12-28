package es.nimbo.movil;

import android.app.PendingIntent;
import android.content.Intent;
import android.os.Build;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

/** Botón de los ajustes rápidos: abre Nimbo ya escuchando. */
public final class Boton extends TileService {
    @Override public void onStartListening() {
        Tile t = getQsTile();
        if (t != null) { t.setState(Tile.STATE_INACTIVE); t.updateTile(); }
    }

    @Override @SuppressWarnings("deprecation") public void onClick() {
        Intent i = new Intent(this, Principal.class).setAction(Principal.HABLAR).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Runnable abrir = () -> {
            if (Build.VERSION.SDK_INT >= 34) startActivityAndCollapse(PendingIntent.getActivity(this, 2, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
            else startActivityAndCollapse(i);
        };
        if (isLocked()) unlockAndRun(abrir); else abrir.run();
    }
}

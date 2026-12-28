package es.nimbo.movil;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;

/** Enseña al instalador de Android un único archivo: la versión nueva de la app. */
public final class Paquete extends ContentProvider {
    static final Uri URI = Uri.parse("content://es.nimbo.movil.paquete/Nimbo.apk");
    static File archivo(Context c) { return new File(c.getCacheDir(), "Nimbo.apk"); }

    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri u) { return "application/vnd.android.package-archive"; }
    @Override public ParcelFileDescriptor openFile(Uri u, String modo) throws FileNotFoundException {
        if (!URI.equals(u) || !"r".equals(modo)) throw new FileNotFoundException();
        return ParcelFileDescriptor.open(archivo(getContext()), ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public Cursor query(Uri u, String[] p, String s, String[] a, String o) {
        MatrixCursor c = new MatrixCursor(new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE });
        c.addRow(new Object[] { "Nimbo.apk", archivo(getContext()).length() });
        return c;
    }
    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] a) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}

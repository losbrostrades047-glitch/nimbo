package es.nimbo.movil;

import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Guarda la clave de la IA cifrada con el almacén seguro de Android. */
final class Caja {
    private Caja() { }

    private static SecretKey llave() throws GeneralSecurityException, java.io.IOException {
        KeyStore k = KeyStore.getInstance("AndroidKeyStore");
        k.load(null);
        if (k.getKey("nimbo", null) instanceof SecretKey) return (SecretKey) k.getKey("nimbo", null);
        KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder("nimbo", KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return g.generateKey();
    }

    static boolean guardar(SharedPreferences p, String secreto) {
        if (secreto.isEmpty()) { p.edit().remove("ia").apply(); return true; }
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, llave());
            byte[] iv = c.getIV(), d = c.doFinal(secreto.getBytes(StandardCharsets.UTF_8)), t = Arrays.copyOf(iv, iv.length + d.length);
            System.arraycopy(d, 0, t, iv.length, d.length);
            p.edit().putString("ia", Base64.encodeToString(t, Base64.NO_WRAP)).apply();
            return true;
        } catch (GeneralSecurityException | java.io.IOException e) { return false; }
    }

    static String leer(SharedPreferences p) {
        String s = p.getString("ia", "");
        if (s.isEmpty()) return "";
        try {
            byte[] t = Base64.decode(s, Base64.NO_WRAP);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, llave(), new GCMParameterSpec(128, t, 0, 12));
            return new String(c.doFinal(t, 12, t.length - 12), StandardCharsets.UTF_8);
        } catch (GeneralSecurityException | java.io.IOException | RuntimeException e) { return ""; }
    }
}

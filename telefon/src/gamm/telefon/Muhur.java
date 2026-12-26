package gamm.telefon;

import android.util.Base64;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.zip.Inflater;
import javax.crypto.Cipher;
import javax.crypto.spec.*;
import org.json.JSONObject;

/** Bilgisayardan gelen mühürlü haberi açar (gamm/core/muhur.py ile aynı biçim). */
final class Muhur {
  private Muhur() {}
  static JSONObject ac(String k, String z, String i) throws Exception {
    byte[] b = Base64.decode(z, Base64.URL_SAFE), a = Base64.decode(k, Base64.URL_SAFE); Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
    c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(a, "AES"), new GCMParameterSpec(128, Arrays.copyOf(b, 12))); c.updateAAD(("gamm|" + i + "|p").getBytes(StandardCharsets.UTF_8));
    Inflater f = new Inflater(); f.setInput(c.doFinal(b, 12, b.length - 12)); ByteArrayOutputStream o = new ByteArrayOutputStream(); byte[] t = new byte[1024];
    for (int n; !f.finished() && (n = f.inflate(t)) > 0 && o.size() < 20000; ) o.write(t, 0, n);
    f.end(); return new JSONObject(o.toString("UTF-8"));
  }
}

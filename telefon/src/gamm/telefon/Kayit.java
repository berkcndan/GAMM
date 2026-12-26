package gamm.telefon;

import android.content.Context;
import android.content.SharedPreferences;

/** Eşleşme bilgisi: yalnızca bu telefonda, uygulamanın kendi alanında durur (yedeklenmez). */
final class Kayit {
  static final String SAYFA = "https://berkcndan.github.io/GAMM/ara/";
  private Kayit() {}
  static SharedPreferences al(Context c) { return c.getSharedPreferences("gamm", Context.MODE_PRIVATE); }
  static boolean var(Context c) { return !al(c).getString("k", "").isEmpty(); }
  /** #k=…&t=…&b=… biçimini denetler; uygunsa saklar. */
  static boolean yaz(Context c, String parca) {
    String k = bul(parca, "k", "[\\w-]{43}"), t = bul(parca, "t", "[A-Za-z0-9]{10,64}"), b = bul(parca, "b", "[\\w-]{10,64}");
    if (k == null || t == null || b == null) return false;
    al(c).edit().clear().putString("k", k).putString("t", t).putString("b", b).apply(); return true;
  }
  static void unut(Context c) { al(c).edit().clear().commit(); }
  static String bul(String s, String ad, String kalip) {
    if (s != null) for (String p : s.split("&")) if (p.startsWith(ad + "=") && p.substring(ad.length() + 1).matches(kalip)) return p.substring(ad.length() + 1);
    return null;
  }
  static String anahtar(Context c) { return "k=" + al(c).getString("k", "") + "&t=" + al(c).getString("t", ""); }
}

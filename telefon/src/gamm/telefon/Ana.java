package gamm.telefon;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.webkit.WebView;
import android.widget.*;

/** Eşleşme ve izinler. */
public class Ana extends Activity {
  private WebView hat; private String yeni;
  @Override protected void onCreate(Bundle b) { super.onCreate(b); Dinle.kanallar(this); gelen(getIntent()); }
  @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); gelen(i); }
  @Override protected void onResume() { super.onResume(); if (hat == null) ciz(); }
  private void gelen(Intent i) {
    Uri u = i.getData(); if (u == null || !"gamm".equals(u.getScheme())) return; i.setData(null); String p = u.getEncodedFragment();
    if (Kayit.bul(p, "k", "[\\w-]{43}") == null || Kayit.bul(p, "b", "[\\w-]{10,64}") == null) { Toast.makeText(this, "Bu eşleşme bağlantısı geçersiz.", Toast.LENGTH_LONG).show(); return; }
    new AlertDialog.Builder(this).setTitle("GAMM ile eşleşilsin mi?").setMessage("Yalnızca kendi bilgisayarındaki GAMM'ın karekodunu okuttuysan devam et.").setNegativeButton("Hayır", null).setPositiveButton("Eşleş", (d, w) -> { yeni = p; cokme = 0; esle(); }).show();
  }
  private int cokme;
  private void esle() { hat = Hat.kur(this, this::oldu); setContentView(hat); hat.loadUrl(Kayit.SAYFA + "#k=" + Kayit.bul(yeni, "k", ".+") + "&t=" + Kayit.bul(yeni, "t", "[A-Za-z0-9]{10,64}")); }
  private void oldu(String ne) {
    if ("coktu".equals(ne)) { WebView w = hat; hat = null; ciz(); if (w != null) w.destroy(); if (cokme++ < 2 && yeni != null) esle(); else Toast.makeText(this, "Sayfa açılamadı. Play Store'dan Android System WebView'i güncelleyip yeniden dene.", Toast.LENGTH_LONG).show(); return; }
    if ("eslesti".equals(ne) && yeni != null && Kayit.yaz(this, yeni)) { startForegroundService(new Intent(this, Dinle.class).putExtra("yenile", true)); Toast.makeText(this, "Eşleşti.", Toast.LENGTH_SHORT).show(); }
    if ("eslesti".equals(ne) || "bitti".equals(ne)) new Handler(Looper.getMainLooper()).postDelayed(() -> { if (hat != null) hat.destroy(); hat = null; yeni = null; ciz(); }, "bitti".equals(ne) ? 5000 : 600);
  }
  @SuppressLint("BatteryLife") private void ciz() {
    LinearLayout l = Gorunum.kutu(this, LinearLayout.VERTICAL, 24); l.addView(Gorunum.kure(this, 110)); l.addView(Gorunum.yazi(this, "GAMM", 28, 0xffece8e1)); boolean var = Kayit.var(this); boolean izin = true;
    l.addView(Gorunum.yazi(this, var ? "Eşleşti. GAMM aradığında telefonun çalar, sen de onu arayabilirsin." : "Bilgisayarındaki GAMM'da Panel > GAMM > Beni ara > Telefonu eşle de, karekodu telefonunun kamerasıyla okut ve açılan sayfada \"Uygulamayla eşle\"ye bas.", 16, 0xffa8a49b));
    if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) { izin = false; ekle(l, "Bildirime izin ver", () -> requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1)); }
    if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) { izin = false; ekle(l, "Mikrofona izin ver", () -> requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 2)); }
    if (Build.VERSION.SDK_INT >= 34 && !getSystemService(NotificationManager.class).canUseFullScreenIntent()) { izin = false; ekle(l, "Tam ekran çalmaya izin ver", () -> ayar(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT)); }
    if (!getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName())) { izin = false; ekle(l, "Pil kısıtlamasını kaldır", () -> ayar(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS)); }
    if (var) { android.widget.Button b = Gorunum.dugme(this, "GAMM'ı ara", 0xff3f9d64, () -> startActivity(new Intent(this, Cagri.class).putExtra("ne", "giden"))); b.setTextSize(20); b.setMinWidth(Gorunum.dp(this, 230)); l.addView(b); }
    if (var && izin) { l.addView(Gorunum.yazi(this, "Her şey hazır.", 16, 0xff7fc8a0)); l.addView(Gorunum.dugme(this, "Çalmayı dene", 0xff23262e, () -> { Toast.makeText(this, "Ekranı kilitle, 5 saniye sonra çalacak.", Toast.LENGTH_LONG).show(); Context x = getApplicationContext(); new Handler(Looper.getMainLooper()).postDelayed(() -> Dinle.cal(x, "0000000000000000"), 5000); })); }
    if (var) l.addView(Gorunum.dugme(this, "Eşleşmeyi unut", 0xff23262e, () -> new AlertDialog.Builder(this).setTitle("Eşleşme unutulsun mu?").setMessage("GAMM bu telefonu artık arayamaz. İstersen karekodla yeniden eşlersin.").setNegativeButton("Hayır", null).setPositiveButton("Unut", (q, w) -> { Kayit.unut(this); stopService(new Intent(this, Dinle.class)); ciz(); }).show()));
    l.addView(Gorunum.yazi(this, "Sürüm " + BuildConfig.SURUM, 13, 0xff6d6a63)); ScrollView s = new ScrollView(this); s.setFillViewport(true); s.addView(l); setContentView(s); if (var) Dinle.baslat(this);
  }
  private void ekle(LinearLayout l, String s, Runnable r) { l.addView(Gorunum.dugme(this, s, 0xffb4622b, r)); }
  private void ayar(String ne) { try { startActivity(new Intent(ne, Uri.parse("package:" + getPackageName()))); } catch (ActivityNotFoundException e) { startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()))); } }
  @Override public void onRequestPermissionsResult(int k, String[] p, int[] r) { if (r.length > 0 && r[0] != PackageManager.PERMISSION_GRANTED && !shouldShowRequestPermissionRationale(p[0])) ayar(Settings.ACTION_APPLICATION_DETAILS_SETTINGS); ciz(); }
}

package gamm.telefon;

import android.Manifest;
import android.animation.*;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.media.AudioManager;
import android.os.*;
import android.view.*;
import android.webkit.WebView;
import android.widget.*;

/** Gelen arama ekranı: kilit ekranının üstünde açılır. Açınca aynı pencerede konuşulur. */
public class Cagri extends Activity {
  private String c; private WebView hat; private boolean konusma; private PowerManager.WakeLock yakin; private Button hop; private final Handler el = new Handler(Looper.getMainLooper()); private final Runnable gec = () -> { if (!konusma) finishAndRemoveTask(); };
  @Override protected void onCreate(Bundle b) { super.onCreate(b); getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); gelen(getIntent()); }
  @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); if ("kapat".equals(i.getStringExtra("ne"))) { kapat(); return; } if (konusma) return; setIntent(i); gelen(i); }

  private void gelen(Intent i) {
    c = i.getStringExtra("c"); String ne = i.getStringExtra("ne"); surum = i.getStringExtra("v"); if ("giden".equals(ne) && Kayit.var(this)) { c = "giden"; ac(); return; } if (c == null || !Kayit.var(this)) { finishAndRemoveTask(); return; }
    if ("ac".equals(ne)) { ac(); return; } if ("red".equals(ne)) { red(); return; } if ("don".equals(ne) || "kapat".equals(ne)) { Dinle.gorusme(this, ""); finishAndRemoveTask(); return; }
    LinearLayout l = Gorunum.kutu(this, LinearLayout.VERTICAL, 24), d = Gorunum.kutu(this, LinearLayout.HORIZONTAL, 0); View k = Gorunum.kure(this, 170);
    ObjectAnimator a = ObjectAnimator.ofPropertyValuesHolder(k, PropertyValuesHolder.ofFloat("scaleX", 1f, 1.08f), PropertyValuesHolder.ofFloat("scaleY", 1f, 1.08f)); a.setDuration(650); a.setRepeatCount(ValueAnimator.INFINITE); a.setRepeatMode(ValueAnimator.REVERSE); a.start();
    l.addView(k); l.addView(Gorunum.yazi(this, "GAMM arıyor", 30, 0xffece8e1)); l.addView(Gorunum.yazi(this, "Efendim, sizinle konuşmak istiyor.", 17, 0xffa8a49b)); View bos = new View(this); l.addView(bos, new LinearLayout.LayoutParams(1, Gorunum.dp(this, 90)));
    d.addView(Gorunum.dugme(this, "Reddet", 0xffc8453b, this::red)); d.addView(Gorunum.dugme(this, "Aç", 0xff3f9d64, this::ac)); l.addView(d); setContentView(l); el.removeCallbacks(gec); el.postDelayed(gec, 62000);
  }
  private void sus() { getSystemService(NotificationManager.class).cancel(Dinle.NC); }
  private String surum;
  private void ac() {
    sus(); if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) { requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1); return; }
    konusma = true; AudioManager s = getSystemService(AudioManager.class); s.setMode(AudioManager.MODE_IN_COMMUNICATION); setVolumeControlStream(AudioManager.STREAM_VOICE_CALL);
    PowerManager p = getSystemService(PowerManager.class); if (yakin == null && p.isWakeLockLevelSupported(PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK)) { yakin = p.newWakeLock(PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK, "gamm:yakin"); yakin.acquire(3600000); }
    LinearLayout l = Gorunum.kutu(this, LinearLayout.VERTICAL, 0); hat = Hat.kur(this, this::oldu); l.addView(hat, new LinearLayout.LayoutParams(-1, 0, 1)); hop = Gorunum.dugme(this, "Hoparlör", 0xff23262e, () -> ses(!hoparlor)); l.addView(hop); View alt = new View(this); l.addView(alt, new LinearLayout.LayoutParams(1, Gorunum.dp(this, 24))); setContentView(l); ses(false); hat.loadUrl(Kayit.SAYFA + ("giden".equals(c) ? "#ara=1&" : "#c=" + c + "&ac=1" + ("2".equals(surum) ? "&v=2" : "") + "&") + Kayit.anahtar(this)); Dinle.gorusme(this, c);
  }
  /** Sayfaya kapattır (bilgisayara haber gider), sonra ekranı kapat. */
  private void kapat() { if (hat != null) hat.evaluateJavascript("globalThis.gammKapat && gammKapat()", null); el.postDelayed(this::finishAndRemoveTask, 1500); }
  private boolean hoparlor;
  @SuppressWarnings("deprecation") private void ses(boolean ac) { hoparlor = ac; getSystemService(AudioManager.class).setSpeakerphoneOn(ac); if (hop != null) hop.setText(ac ? "Ahizeye al" : "Hoparlör"); if (yakin != null) { if (ac && yakin.isHeld()) yakin.release(); else if (!ac && !yakin.isHeld()) yakin.acquire(3600000); } }
  private void red() { sus(); konusma = true; hat = Hat.kur(this, this::oldu); setContentView(hat); hat.loadUrl(Kayit.SAYFA + "#c=" + c + "&" + Kayit.anahtar(this) + "&red=1"); el.postDelayed(this::finishAndRemoveTask, 6000); }
  private int cokme; private boolean baglandi;
  private void oldu(String ne) {
    if ("coktu".equals(ne)) { WebView w = hat; hat = null; if (w != null) { if (w.getParent() instanceof ViewGroup) ((ViewGroup) w.getParent()).removeView(w); w.destroy(); } if (cokme++ < 1 && !isFinishing()) ac(); else finishAndRemoveTask(); return; }
    if ("kamera".equals(ne)) ses(true);      // kameraya bakarken telefon kulakta değildir
    if ("bitti".equals(ne)) el.postDelayed(this::finishAndRemoveTask, "giden".equals(c) && !baglandi ? 6000 : 1600); if ("konusma".equals(ne)) baglandi = true;
  }
  @Override public void onRequestPermissionsResult(int k, String[] p, int[] r) { if (k == Hat.KAMERA) { Hat.sonuc(r.length > 0 && r[0] == PackageManager.PERMISSION_GRANTED); return; } if (r.length > 0 && r[0] == PackageManager.PERMISSION_GRANTED) ac(); else { Toast.makeText(this, "Mikrofon izni olmadan konuşamayız.", Toast.LENGTH_LONG).show(); finishAndRemoveTask(); } }
  @Override public void onBackPressed() { if (!konusma) { sus(); super.onBackPressed(); } }      // görüşme yanlışlıkla kapanmasın
  @Override protected void onDestroy() { el.removeCallbacksAndMessages(null); if (hat != null) hat.destroy(); if (yakin != null && yakin.isHeld()) yakin.release(); if (konusma) { Dinle.gorusme(this, ""); AudioManager s = getSystemService(AudioManager.class); s.setMode(AudioManager.MODE_NORMAL); } super.onDestroy(); }
}

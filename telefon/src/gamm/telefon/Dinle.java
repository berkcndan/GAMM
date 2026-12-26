package gamm.telefon;

import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.media.*;
import android.net.*;
import android.os.*;
import android.util.Log;
import java.io.*;
import java.net.*;
import org.json.JSONObject;

/** Arka planda GAMM'ın bildirim kanalını dinler; arama gelince telefonu çaldırır. */
public class Dinle extends Service {
  static final String BEKLE = "bekle", CAGRI = "cagri", HABER = "haber", GORUSME = "gorusme"; static final int NB = 1, NC = 2; static volatile boolean bagli;
  private volatile boolean dur; private volatile HttpURLConnection hat; private Thread is_; private ConnectivityManager.NetworkCallback ag;

  /** Görüşme sürerken kalıcı bildirim: ana ekrana dönünce de konuşulur, buradan dönülür ya da kapatılır. */
  static void gorusme(Context c, String kimlik) { try { c.startForegroundService(new Intent(c, Dinle.class).putExtra("gorusme", kimlik == null ? "" : kimlik)); } catch (RuntimeException e) { Log.w("gamm", "görüşme bildirimi: " + e); } }
  private String konusan = "";
  private Notification suren() {
    PendingIntent don = git(this, konusan, "don", 4), kapat = git(this, konusan, "kapat", 5);
    Notification.Builder b = new Notification.Builder(this, GORUSME).setSmallIcon(R.drawable.bildirim).setContentTitle("GAMM ile görüşüyorsun").setContentText("Dönmek için dokun").setUsesChronometer(true).setCategory(Notification.CATEGORY_CALL).setContentIntent(don).setOngoing(true);
    if (Build.VERSION.SDK_INT >= 31) b.setStyle(Notification.CallStyle.forOngoingCall(new Person.Builder().setName("GAMM ile görüşüyorsun").setImportant(true).build(), kapat)); else b.addAction(new Notification.Action.Builder(null, "Kapat", kapat).build());
    return b.build();
  }
  static void baslat(Context c) { if (Kayit.var(c)) c.startForegroundService(new Intent(c, Dinle.class)); }
  @Override public IBinder onBind(Intent i) { return null; }

  static void kanallar(Context c) {
    NotificationManager n = c.getSystemService(NotificationManager.class);
    NotificationChannel b = new NotificationChannel(BEKLE, "Aramayı bekleme", NotificationManager.IMPORTANCE_MIN); b.setShowBadge(false);
    NotificationChannel g = new NotificationChannel(CAGRI, "Gelen arama", NotificationManager.IMPORTANCE_HIGH);
    g.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE), new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build());
    g.enableVibration(true); g.setVibrationPattern(new long[]{0, 900, 700, 900, 700}); g.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
    n.createNotificationChannel(b); n.createNotificationChannel(g); NotificationChannel s = new NotificationChannel(GORUSME, "Süren görüşme", NotificationManager.IMPORTANCE_DEFAULT); s.setSound(null, null); n.createNotificationChannel(s); n.createNotificationChannel(new NotificationChannel(HABER, "Hatırlatma ve haber", NotificationManager.IMPORTANCE_HIGH));
  }

  @Override public int onStartCommand(Intent i, int f, int id) {
    kanallar(this); if (i != null && i.hasExtra("gorusme")) konusan = i.getStringExtra("gorusme"); boolean kon = !konusan.isEmpty();
    Notification n = kon ? suren() : new Notification.Builder(this, BEKLE).setSmallIcon(R.drawable.bildirim).setContentTitle("GAMM aramanı bekliyor").setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, Ana.class), PendingIntent.FLAG_IMMUTABLE)).setOngoing(true).build();
    int tur = Build.VERSION.SDK_INT >= 34 ? ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE : 0; if (kon && Build.VERSION.SDK_INT >= 30) tur |= ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE;
    try { if (tur != 0) startForeground(NB, n, tur); else startForeground(NB, n); } catch (RuntimeException e) { Log.w("gamm", "mikrofon hizmeti: " + e); if (Build.VERSION.SDK_INT >= 34) startForeground(NB, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE); else startForeground(NB, n); }
    if (!Kayit.var(this)) { stopSelf(); return START_NOT_STICKY; }
    if (is_ == null) {
      is_ = new Thread(this::dongu, "gamm-dinle"); is_.start();
      ag = new ConnectivityManager.NetworkCallback() { @Override public void onAvailable(Network x) { kes(); } };      // ağ değişti: ölü bağlantıda bekleme
      getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(ag);
    } else if (i != null && i.getBooleanExtra("yenile", false)) kes();
    return START_STICKY;
  }

  private void kes() { final HttpURLConnection h = hat; Thread t = is_; if (h != null) new Thread(h::disconnect).start(); if (t != null) t.interrupt(); }

  private void dongu() {
    long bekle = 2000; String son = null;
    while (!dur) {
      try {
        String b = Kayit.al(this).getString("b", ""); if (b.isEmpty()) return;
        HttpURLConnection h = hat = (HttpURLConnection) new URL(BuildConfig.NTFY + b + "/json?since=" + (son == null ? String.valueOf(System.currentTimeMillis() / 1000 - 60) : son)).openConnection();
        h.setConnectTimeout(15000); h.setReadTimeout(100000);
        if (h.getResponseCode() != 200) throw new IOException("durum " + h.getResponseCode());
        bagli = true; bekle = 2000;
        try (BufferedReader r = new BufferedReader(new InputStreamReader(h.getInputStream(), "UTF-8"))) {
          for (String s; !dur && (s = r.readLine()) != null; ) { JSONObject o = new JSONObject(s); if ("message".equals(o.optString("event"))) { son = o.getString("id"); geldi(o); } }
        }
      } catch (Exception e) { Log.i("gamm", "hat: " + e); }
      bagli = false;
      try { if (!dur) Thread.sleep(bekle); } catch (InterruptedException e) { bekle = 1000; }
      bekle = Math.min(bekle * 2, 60000);
    }
  }

  private void geldi(JSONObject o) {
    long yas = System.currentTimeMillis() / 1000 - o.optLong("time"); String click = o.optString("click"), c = click.startsWith(Kayit.SAYFA + "#") ? Kayit.bul(click.substring(Kayit.SAYFA.length() + 1), "c", "[0-9a-f]{16}") : null;
    if (c != null) { if (yas < 70) cal(this, c, Kayit.bul(click.substring(Kayit.SAYFA.length() + 1), "v", "[0-9]") ); return; }
    if (click.startsWith(Kayit.SAYFA + "#")) { String p = click.substring(Kayit.SAYFA.length() + 1), z = Kayit.bul(p, "m", "[\\w-]{40,4000}"), k = Kayit.bul(p, "i", "[0-9a-f]{16}"); if (z != null && k != null) try { JSONObject h = Muhur.ac(Kayit.al(this).getString("k", ""), z, k); o.put("title", h.getString("b")).put("message", h.getString("y")); if (h.optInt("unut") == 1) { Kayit.unut(this); dur = true; new Handler(Looper.getMainLooper()).post(this::stopSelf); } } catch (Exception e) { Log.w("gamm", "haber açılamadı: " + e); return; } }
    if (yas < 12 * 3600) getSystemService(NotificationManager.class).notify(o.optString("id").hashCode(), new Notification.Builder(this, HABER).setSmallIcon(R.drawable.bildirim).setContentTitle(o.optString("title", "GAMM")).setContentText(o.optString("message")).setStyle(new Notification.BigTextStyle().bigText(o.optString("message"))).setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, Ana.class), PendingIntent.FLAG_IMMUTABLE)).setAutoCancel(true).build());
  }

  static void cal(Context x, String c) { cal(x, c, ""); }
  static void cal(Context x, String c, String v) {
    kanallar(x); PendingIntent ekran = git(x, c, "", 1, v), ac = git(x, c, "ac", 2, v), red = git(x, c, "red", 3); Person kim = new Person.Builder().setName("GAMM").setImportant(true).build();
    Notification.Builder n = new Notification.Builder(x, CAGRI).setSmallIcon(R.drawable.bildirim).setContentTitle("GAMM arıyor").setContentText("Sizinle konuşmak istiyor").setCategory(Notification.CATEGORY_CALL).setOngoing(true).setVisibility(Notification.VISIBILITY_PUBLIC).setTimeoutAfter(60000).setContentIntent(ekran).setFullScreenIntent(ekran, true).addPerson(kim);
    if (Build.VERSION.SDK_INT >= 31) n.setStyle(Notification.CallStyle.forIncomingCall(kim, red, ac)); else n.addAction(new Notification.Action.Builder(null, "Reddet", red).build()).addAction(new Notification.Action.Builder(null, "Aç", ac).build());
    Notification b = n.build(); b.flags |= Notification.FLAG_INSISTENT;      // açılana ya da süre dolana kadar çalar
    x.getSystemService(NotificationManager.class).notify(NC, b);
  }
  private static PendingIntent git(Context x, String c, String ne, int no) { return git(x, c, ne, no, ""); }
  private static PendingIntent git(Context x, String c, String ne, int no, String v) { return PendingIntent.getActivity(x, no, new Intent(x, Cagri.class).putExtra("c", c).putExtra("ne", ne).putExtra("v", v).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT); }

  @Override public void onDestroy() { dur = true; bagli = false; kes(); if (ag != null) getSystemService(ConnectivityManager.class).unregisterNetworkCallback(ag); super.onDestroy(); }
}

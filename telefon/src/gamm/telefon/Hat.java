package gamm.telefon;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.net.Uri;
import android.webkit.*;
import java.io.IOException;
import java.util.*;

/** Konuşma sayfası. Dosyaları uygulamanın içinden gelir; başka hiçbir adrese gidilemez. */
final class Hat {
  interface Olay { void oldu(String ne); }
  private static final Map<String, String> TUR = Map.of("html", "text/html", "js", "text/javascript", "css", "text/css");
  static final int KAMERA = 7; private static PermissionRequest bekleyen;
  private Hat() {}
  /** Kamera ilk açıldığında Android'in kendi izni sorulur; cevap buraya gelir. */
  static void sonuc(boolean verildi) { PermissionRequest r = bekleyen; bekleyen = null; if (r != null) { if (verildi) r.grant(r.getResources()); else r.deny(); } }
  @SuppressLint({"SetJavaScriptEnabled", "JavascriptInterface"})
  static WebView kur(Activity a, Olay o) {
    WebView w = new WebView(a); WebSettings s = w.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true); s.setMediaPlaybackRequiresUserGesture(false); s.setAllowFileAccess(false); s.setAllowContentAccess(false); s.setGeolocationEnabled(false);
    w.setBackgroundColor(0xff0b0c0f); w.addJavascriptInterface(new Object() { @JavascriptInterface public void oldu(String ne) { a.runOnUiThread(() -> o.oldu(ne)); } }, "GammTelefon");
    w.setWebViewClient(new WebViewClient() {
      @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {      // sayfa süreci ölürse uygulama kapanmasın: bir kez yeniden kur, olmazsa bitir
        android.util.Log.w("gamm", "sayfa süreci kapandı, çöktü=" + d.didCrash()); a.runOnUiThread(() -> o.oldu("coktu")); return true;
      }
      @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !r.getUrl().toString().startsWith(Kayit.SAYFA); }
      @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
        Uri u = r.getUrl(); String y = u.toString(); if (!y.startsWith(Kayit.SAYFA)) return null;
        String d = u.getPath().substring(u.getPath().lastIndexOf('/') + 1); if (d.isEmpty()) d = "index.html";
        try { return new WebResourceResponse(TUR.getOrDefault(d.substring(d.lastIndexOf('.') + 1), "text/plain"), "utf-8", a.getAssets().open("ara/" + d)); }
        catch (IOException e) { return new WebResourceResponse("text/plain", "utf-8", 404, "Yok", Map.of(), null); }
      }
    });
    w.setWebChromeClient(new WebChromeClient() { @Override public void onPermissionRequest(PermissionRequest r) { a.runOnUiThread(() -> {
      List<String> ne = Arrays.asList(r.getResources()); boolean video = ne.contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE);
      if (!r.getOrigin().toString().startsWith("https://berkcndan.github.io") || !Set.of(PermissionRequest.RESOURCE_AUDIO_CAPTURE, PermissionRequest.RESOURCE_VIDEO_CAPTURE).containsAll(ne)) { r.deny(); return; }
      if (video && a.checkSelfPermission(android.Manifest.permission.CAMERA) != android.content.pm.PackageManager.PERMISSION_GRANTED) { sonuc(false); bekleyen = r; a.requestPermissions(new String[]{android.Manifest.permission.CAMERA}, KAMERA); } else r.grant(r.getResources());
    }); } });
    return w;
  }
}

package dk.srvlab.jarvis.mobile;

import android.app.Service;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.hardware.display.DisplayManager;
import android.view.SurfaceControlViewHost;
import android.view.Display;

/** Synthetic, test-only OS-isolation probe; no app bridge or user data. */
public class WidgetSeparatePackageProbeService extends Service {
  private static boolean suffixConfigured;
  private WebView view;
  private SurfaceControlViewHost host;
  private boolean revoked;
  @Override public IBinder onBind(Intent intent) {
    return new Messenger(new Handler(Looper.getMainLooper(), msg -> {
      try {
        int expectedUid = getPackageManager().getPackageUid("dk.srvlab.jarvis.mobile.bridgefixture", 0);
        if (msg.sendingUid != expectedUid) return true;
      } catch (PackageManager.NameNotFoundException missingHost) {
        return true;
      }
      if (msg.what == 99) {
        android.os.Process.killProcess(android.os.Process.myPid());
        return true;
      }
      Messenger reply = msg.replyTo;
      if (msg.what == 3) {
        revoked = true;
        releaseView();
        respond(reply, "closed");
        return true;
      }
      if (revoked) {
        respond(reply, "closed");
        return true;
      }
      if (view != null) {
        respond(reply, "already_started");
        return true;
      }
      try {
        if (!suffixConfigured) {
          WebView.setDataDirectorySuffix("jarvis-isolated-probe");
          suffixConfigured = true;
        }
        WebView w = new WebView(this);
        view = w;
        w.getSettings().setJavaScriptEnabled(true);
        w.getSettings().setAllowFileAccess(false);
        w.getSettings().setAllowContentAccess(false);
        w.getSettings().setSupportMultipleWindows(false);
        w.getSettings().setJavaScriptCanOpenWindowsAutomatically(false);
        w.setWebViewClient(new WebViewClient() {
          @Override public boolean shouldOverrideUrlLoading(WebView page, android.webkit.WebResourceRequest request) { return true; }
          @SuppressWarnings("deprecation")
          @Override public boolean shouldOverrideUrlLoading(WebView page, String url) { return true; }
          @Override public void onPageFinished(WebView page, String url) {
            page.evaluateJavascript("document.title", value -> respond(reply, "\"ready\"".equals(value) ? "ready" : "js_not_ready"));
          }
        });
        IBinder hostToken = msg.getData().getBinder("hostToken");
        if (hostToken != null) {
          Display display = ((DisplayManager) getSystemService(DISPLAY_SERVICE)).getDisplay(msg.getData().getInt("displayId"));
          host = new SurfaceControlViewHost(this, display, hostToken);
          host.setView(w, 320, 320);
        }
        int port = msg.getData().getInt("port");
        String url = "http://127.0.0.1:" + port + "/fixture";
        String attack = msg.getData().getString("attack", "websocket");
        String action;
        switch (attack) {
          case "image": action = "let i=document.createElement('img');i.src='" + url + "';document.body.appendChild(i)"; break;
          case "fetch": action = "fetch('" + url + "').catch(()=>{})"; break;
          case "xhr": action = "let x=new XMLHttpRequest();x.open('GET','" + url + "');x.send()"; break;
          case "iframe": action = "let f=document.createElement('iframe');f.src='" + url + "';document.body.appendChild(f)"; break;
          case "navigation": action = "setTimeout(()=>location.href='" + url + "',500)"; break;
          default: action = "new WebSocket('ws://127.0.0.1:" + port + "/fixture')";
        }
        w.loadDataWithBaseURL(null, "<html><head><title>starting</title><style>html,body{background:#00ff00}</style></head><body><script>document.title='ready';" + action + ";</script></body></html>", "text/html", "UTF-8", null);
      } catch (Throwable error) {
        android.util.Log.e("WidgetIsolationProbe", "synthetic fixture startup", error);
        respond(reply, "error:" + error.getClass().getSimpleName());
      }
      return true;
    })).getBinder();
  }
  private void respond(Messenger reply, String status) {
    if (revoked && "ready".equals(status)) return;
    Message result = Message.obtain();
    Bundle data = new Bundle();
    data.putString("status", status);
    data.putInt("uid", android.os.Process.myUid());
    data.putBoolean("internet", checkSelfPermission(android.Manifest.permission.INTERNET) == PackageManager.PERMISSION_GRANTED);
    if (host != null && "ready".equals(status)) data.putParcelable("surface", host.getSurfacePackage());
    result.setData(data);
    try { reply.send(result); } catch (Exception ignored) { }
  }
  @Override public void onDestroy() {
    releaseView();
    super.onDestroy();
  }
  private void releaseView() {
    if (view != null) { view.stopLoading(); view.destroy(); view = null; }
    if (host != null) { host.release(); host = null; }
  }
}

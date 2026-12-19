package dk.srvlab.jarvis.mobile;

import android.app.Service;
import android.content.Intent;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;

/** Synthetic foreign UID receives a forwarded handle and tries to use it. */
public class WidgetForwardedBinderProbe extends Service {
  @Override public IBinder onBind(Intent intent) {
    return new Messenger(new Handler(Looper.getMainLooper(), message -> {
      try {
        IBinder target = message.getData().getBinder("target");
        Message forwarded = Message.obtain();
        forwarded.replyTo = message.replyTo;
        new Messenger(target).send(forwarded);
        new Messenger(message.getData().getBinder("ack")).send(Message.obtain());
      } catch (Exception ignored) { }
      return true;
    })).getBinder();
  }
}

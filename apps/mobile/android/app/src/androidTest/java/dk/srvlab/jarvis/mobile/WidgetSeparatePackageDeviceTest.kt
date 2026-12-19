package dk.srvlab.jarvis.mobile

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Message
import android.os.Messenger
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.net.InetAddress
import java.net.ServerSocket
import java.net.SocketTimeoutException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class WidgetSeparatePackageDeviceTest {
  private fun attempt(attack: String) {
    val ctx = InstrumentationRegistry.getInstrumentation().context
    val server = ServerSocket(0, 4, InetAddress.getByName("127.0.0.1"))
    server.soTimeout = 10000
    val reached = CountDownLatch(1)
    val ready = CountDownLatch(1)
    var result: Bundle? = null
    val worker = thread {
      try { server.accept().use { reached.countDown() } }
      catch (_: SocketTimeoutException) { } catch (_: java.io.IOException) { }
    }
    val connection = object : ServiceConnection {
      override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
        val reply = Messenger(Handler(Looper.getMainLooper()) { msg -> result = msg.data; ready.countDown(); true })
        val request = Message.obtain().apply {
          data = Bundle().apply { putInt("port", server.localPort); putString("attack", attack) }
          replyTo = reply
        }
        Messenger(binder).send(request)
      }
      override fun onServiceDisconnected(name: ComponentName?) { }
    }
    val intent = Intent().setClassName(ctx.packageName, WidgetSeparatePackageProbeService::class.java.name)
    var bound = false
    try {
      bound = ctx.bindService(intent, connection, Context.BIND_AUTO_CREATE)
      assertTrue("isolated service did not bind", bound)
      assertTrue("isolated WebView did not reply", ready.await(25, TimeUnit.SECONDS))
      assertEquals("separate-package WebView could not execute JS: $attack", "ready", result?.getString("status"))
      assertNotEquals("probe unexpectedly shares the app UID", android.os.Process.myUid(), result?.getInt("uid"))
      assertFalse("isolated service has INTERNET permission", result?.getBoolean("internet") ?: true)
      assertFalse("separate-package WebView reached server: $attack", reached.await(3, TimeUnit.SECONDS))
    } finally {
      if (bound) ctx.unbindService(connection)
      server.close()
      worker.join(11000)
    }
  }
  @Test fun separatePackageWebViewExecutesJsWithoutNetwork() {
    for (attack in listOf("image", "fetch", "xhr", "websocket", "iframe", "navigation")) attempt(attack)
  }
}

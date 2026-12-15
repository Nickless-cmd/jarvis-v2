package dk.srvlab.jarvis.mobile

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Message
import android.os.Messenger
import android.view.SurfaceControlViewHost
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.widget.FrameLayout
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

/** Synthetic cross-package surface experiment; no product IPC or document data. */
@RunWith(AndroidJUnit4::class)
class WidgetSeparateSurfaceDeviceTest {
  private fun surfaceLifecycle(revokeFirst: Boolean) {
    val instrumentation = InstrumentationRegistry.getInstrumentation()
    val testContext = instrumentation.context
    val activity = instrumentation.startActivitySync(Intent(instrumentation.targetContext, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    val surfaceReady = CountDownLatch(1)
    lateinit var surface: SurfaceView
    instrumentation.runOnMainSync {
      surface = SurfaceView(activity)
      surface.setZOrderOnTop(true)
      surface.holder.addCallback(object : SurfaceHolder.Callback {
        override fun surfaceCreated(holder: SurfaceHolder) { surfaceReady.countDown() }
        override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) { }
        override fun surfaceDestroyed(holder: SurfaceHolder) { }
      })
      activity.addContentView(surface, FrameLayout.LayoutParams(320, 320))
    }
    assertTrue("host surface unavailable", surfaceReady.await(10, TimeUnit.SECONDS))
    val response = CountDownLatch(1)
    val died = CountDownLatch(1)
    var result: Bundle? = null
    var remote: IBinder? = null
    val connection = object : ServiceConnection {
      override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
        remote = binder
        binder?.linkToDeath({
          Handler(Looper.getMainLooper()).post { surface.visibility = android.view.View.INVISIBLE; died.countDown() }
        }, 0)
        val reply = Messenger(Handler(Looper.getMainLooper()) { msg -> result = msg.data; response.countDown(); true })
        val request = Message.obtain().apply {
          data = Bundle().apply {
            putInt("port", 9)
            putBinder("hostToken", surface.hostToken)
            putInt("displayId", activity.display!!.displayId)
          }
          replyTo = reply
        }
        Messenger(binder).send(request)
      }
      override fun onServiceDisconnected(name: ComponentName?) { }
    }
    val intent = Intent().setClassName(testContext.packageName, WidgetSeparatePackageProbeService::class.java.name)
    var bound = false
    try {
      bound = testContext.bindService(intent, connection, Context.BIND_AUTO_CREATE)
      assertTrue("separate service did not bind", bound)
      assertTrue("service did not return surface", response.await(20, TimeUnit.SECONDS))
      assertEquals("ready", result?.getString("status"))
      assertFalse(result?.getBoolean("internet") ?: true)
      val child = result?.getParcelable("surface", SurfaceControlViewHost.SurfacePackage::class.java)
        ?: throw AssertionError("no remote surface")
      instrumentation.runOnMainSync { surface.setChildSurfacePackage(child) }
      Thread.sleep(1500)
      val location = IntArray(2)
      instrumentation.runOnMainSync { surface.getLocationOnScreen(location) }
      val image = instrumentation.uiAutomation.takeScreenshot()
      val pixel = image.getPixel(location[0] + 160, location[1] + 160)
      image.recycle()
      assertTrue("remote green surface was not visible", Color.green(pixel) > 200 && Color.red(pixel) < 60 && Color.blue(pixel) < 60)
      val duplicate = CountDownLatch(1)
      var duplicateResult: Bundle? = null
      val duplicateReply = Messenger(Handler(Looper.getMainLooper()) { msg -> duplicateResult = msg.data; duplicate.countDown(); true })
      Messenger(remote).send(Message.obtain().apply { replyTo = duplicateReply })
      assertTrue("duplicate request did not return", duplicate.await(5, TimeUnit.SECONDS))
      assertEquals("already_started", duplicateResult?.getString("status"))
      assertNull("duplicate request returned a surface", duplicateResult?.getParcelable("surface", SurfaceControlViewHost.SurfacePackage::class.java))
      val forwarded = CountDownLatch(1)
      val foreignReply = CountDownLatch(1)
      val forwarder = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
          val reply = Messenger(Handler(Looper.getMainLooper()) { foreignReply.countDown(); true })
          val ack = Messenger(Handler(Looper.getMainLooper()) { forwarded.countDown(); true })
          Messenger(binder).send(Message.obtain().apply {
            data = Bundle().apply { putBinder("target", remote); putBinder("ack", ack.binder) }
            replyTo = reply
          })
        }
        override fun onServiceDisconnected(name: ComponentName?) { }
      }
      val forwarderIntent = Intent().setClassName(testContext.packageName, WidgetForwardedBinderProbe::class.java.name)
      val forwarderBound = testContext.bindService(forwarderIntent, forwarder, Context.BIND_AUTO_CREATE)
      assertTrue("foreign probe did not bind", forwarderBound)
      try {
        assertTrue("foreign probe did not forward handle", forwarded.await(5, TimeUnit.SECONDS))
        assertFalse("foreign UID used a forwarded handle", foreignReply.await(2, TimeUnit.SECONDS))
      } finally { testContext.unbindService(forwarder) }
      if (revokeFirst) {
        val closed = CountDownLatch(1)
        var closeResult: Bundle? = null
        val closeReply = Messenger(Handler(Looper.getMainLooper()) { msg -> closeResult = msg.data; closed.countDown(); true })
        Messenger(remote).send(Message.obtain().apply { what = 3; replyTo = closeReply })
        assertTrue("revoke did not return", closed.await(5, TimeUnit.SECONDS))
        assertEquals("closed", closeResult?.getString("status"))
        instrumentation.runOnMainSync { surface.visibility = android.view.View.INVISIBLE }
        Thread.sleep(500)
        val revokedImage = instrumentation.uiAutomation.takeScreenshot()
        val revokedPixel = revokedImage.getPixel(location[0] + 160, location[1] + 160)
        revokedImage.recycle()
        assertFalse("revoked surface remained visible", Color.green(revokedPixel) > 200 && Color.red(revokedPixel) < 60 && Color.blue(revokedPixel) < 60)
        val afterRevoke = CountDownLatch(1)
        var revokedResult: Bundle? = null
        val revokedReply = Messenger(Handler(Looper.getMainLooper()) { msg -> revokedResult = msg.data; afterRevoke.countDown(); true })
        Messenger(remote).send(Message.obtain().apply { replyTo = revokedReply })
        assertTrue("request after revoke did not return", afterRevoke.await(5, TimeUnit.SECONDS))
        assertEquals("closed", revokedResult?.getString("status"))
        assertNull("request after revoke returned a surface", revokedResult?.getParcelable("surface", SurfaceControlViewHost.SurfacePackage::class.java))
      }
      Messenger(remote).send(Message.obtain().apply { what = 99 })
      assertTrue("client did not observe remote process death", died.await(10, TimeUnit.SECONDS))
      Thread.sleep(500)
      val afterDeath = instrumentation.uiAutomation.takeScreenshot()
      val afterPixel = afterDeath.getPixel(location[0] + 160, location[1] + 160)
      afterDeath.recycle()
      assertFalse("dead remote surface remained visible", Color.green(afterPixel) > 200 && Color.red(afterPixel) < 60 && Color.blue(afterPixel) < 60)
    } finally {
      if (bound) testContext.unbindService(connection)
      instrumentation.runOnMainSync { activity.finish() }
    }
  }
  @Test fun explicitRevokeAndProcessDeathCloseSurface() = surfaceLifecycle(true)
  @Test fun processDeathClosesVisibleSurface() = surfaceLifecycle(false)
}

package dk.srvlab.jarvis.mobile

import android.webkit.WebView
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

/** Local fixture only; not a React Native or physical-device test. */
@RunWith(AndroidJUnit4::class)
class WidgetNetworkIsolationDeviceTest {
  private fun attempt(control: Boolean, attack: String = "mixed"): Boolean {
    val instrumentation = InstrumentationRegistry.getInstrumentation()
    val server = ServerSocket(0, 4, InetAddress.getByName("127.0.0.1"))
    server.soTimeout = 5000
    val reached = CountDownLatch(1)
    val worker = thread {
      try {
        server.accept().use { socket ->
          reached.countDown()
          socket.getOutputStream().write("HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok".toByteArray())
        }
      } catch (_: SocketTimeoutException) { } catch (_: java.io.IOException) { }
    }
    var web: WebView? = null
    try {
      instrumentation.runOnMainSync {
        val view = if (control) WebView(instrumentation.targetContext) else IsolatedWidgetView(instrumentation.targetContext)
        web = view
        view.settings.javaScriptEnabled = true
        if (control) view.webViewClient = android.webkit.WebViewClient()
        val url = "http://127.0.0.1:${server.localPort}/fixture"
        val action = when (attack) {
          "image" -> "let i=document.createElement('img');i.src='$url';document.body.appendChild(i)"
          "fetch" -> "fetch('$url').catch(()=>{})"
          "xhr" -> "let x=new XMLHttpRequest();x.open('GET','$url');x.send()"
          "websocket" -> "new WebSocket('ws://127.0.0.1:${server.localPort}/fixture')"
          "iframe" -> "let f=document.createElement('iframe');f.src='$url';document.body.appendChild(f)"
          "navigation" -> "location.href='$url'"
          else -> "let i=document.createElement('img');i.src='$url';document.body.appendChild(i);fetch('$url').catch(()=>{})"
        }
        val html = "<html><body><script>$action</script></body></html>"
        if (view is IsolatedWidgetView) view.showDocument(html)
        else view.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
      }
      return reached.await(if (control) 10 else 4, TimeUnit.SECONDS)
    } finally {
      instrumentation.runOnMainSync { if (web is IsolatedWidgetView) (web as IsolatedWidgetView).closeView() else { web?.stopLoading(); web?.destroy() } }
      server.close()
      worker.join(6000)
    }
  }

  @Test fun ordinaryWebViewReachesLoopback() { assertTrue("positive control did not reach server", attempt(true)) }
  @Test fun protectedWebViewCannotReachLoopback() { assertFalse("widget reached server", attempt(false)) }

  @Test fun eachOrdinaryNetworkPathReachesServer() {
    for (attack in listOf("image", "fetch", "xhr", "websocket", "iframe", "navigation")) {
      assertTrue("positive control did not reach server: $attack", attempt(true, attack))
    }
  }

  @Test fun nativeViewBlocksSelectedPathsButNotWebsocket() {
    for (attack in listOf("image", "fetch", "xhr", "iframe", "navigation")) {
      assertTrue("positive control did not reach server: $attack", attempt(true, attack))
      assertFalse("protected widget reached server: $attack", attempt(false, attack))
    }
    // This is a regression proof of the known bypass, not a safety assertion.
    assertTrue("WebSocket bypass was not reproduced", attempt(false, "websocket"))
  }

  @Test fun viewCannotBeLoadedTwiceOrAfterClose() {
    val instrumentation = InstrumentationRegistry.getInstrumentation()
    instrumentation.runOnMainSync {
      val view = IsolatedWidgetView(instrumentation.targetContext)
      view.showDocument("<p>first</p>")
      try { view.showDocument("<p>second</p>"); fail("second load accepted") }
      catch (_: IllegalStateException) { }
      view.closeView()
      view.closeView()
      try { view.showDocument("<p>third</p>"); fail("load after close accepted") }
      catch (_: IllegalStateException) { }
    }
  }
}

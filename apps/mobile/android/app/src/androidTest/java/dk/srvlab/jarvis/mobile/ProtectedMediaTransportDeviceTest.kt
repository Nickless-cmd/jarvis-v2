package dk.srvlab.jarvis.mobile

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.BridgeReactContext
import java.io.File
import java.lang.reflect.Proxy
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import okhttp3.OkHttpClient
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import kotlin.concurrent.thread
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

/** Android module calls and Promise callbacks; this does not exercise the JS bridge. */
@RunWith(AndroidJUnit4::class)
class ProtectedMediaTransportDeviceTest {
  private class Captured {
    var result: Any? = null
    var rejection: String? = null
    val promise: Promise = Proxy.newProxyInstance(Promise::class.java.classLoader, arrayOf(Promise::class.java)) { _, method, args ->
      when (method.name) {
        "resolve" -> result = args?.get(0)
        "reject" -> rejection = args?.get(0) as? String
      }
      null
    } as Promise
  }

  @Test fun transitionAndInvalidationClearFilesAndClosedGateRejects() {
    val ctx = BridgeReactContext(InstrumentationRegistry.getInstrumentation().targetContext)
    val dir = File(ctx.cacheDir, "jarvis-protected-media-native")
    assertTrue(dir.mkdirs() || dir.isDirectory)
    val previous = File(dir, "protected-instrumentation.bin")
    previous.writeText("fixture")
    val module = ProtectedMediaTransportModule(ctx)
    val begin = Captured()
    module.beginScopeTransition(begin.promise)
    assertNull(begin.rejection)
    assertFalse(previous.exists())
    val activate = Captured()
    module.activateScope(begin.result as Double, "https://example.test/", "fixture", activate.promise)
    assertNull(activate.rejection)
    val download = Captured()
    module.download("https://example.test/", "https://example.test/a", "fixture", 1024.0, ".bin", download.promise)
    assertEquals("PROTECTED_DOWNLOAD_UNAVAILABLE", download.rejection)
    val delivered = File(dir, "protected-instrumentation.bin")
    delivered.writeText("fixture")
    module.invalidate()
    assertFalse(delivered.exists())
    val after = Captured()
    module.beginScopeTransition(after.promise)
    assertEquals("PROTECTED_SCOPE_FAILED", after.rejection)
  }

  @Test fun androidSocketCancellationRemovesPartialFile() {
    val ctx = InstrumentationRegistry.getInstrumentation().targetContext
    val dir = File(ctx.cacheDir, "isolated-queue-test")
    val certificate = HeldCertificate.Builder().addSubjectAlternativeName("127.0.0.1").build()
    val serverCertificates = HandshakeCertificates.Builder().heldCertificate(certificate).build()
    val clientCertificates = HandshakeCertificates.Builder().addTrustedCertificate(certificate.certificate).build()
    val server = serverCertificates.sslContext().serverSocketFactory.createServerSocket(0, 1, java.net.InetAddress.getByName("127.0.0.1"))
    val started = CountDownLatch(1)
    val release = CountDownLatch(1)
    val worker = thread {
      try {
        server.accept().use { socket ->
          val input = socket.getInputStream().bufferedReader()
          while (!input.readLine().isNullOrEmpty()) { }
          socket.getOutputStream().write("HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\nx".toByteArray())
          socket.getOutputStream().flush()
          started.countDown()
          release.await(10, TimeUnit.SECONDS)
        }
      } catch (_: Exception) { /* closed by test cleanup */ }
    }
    val client = OkHttpClient.Builder().sslSocketFactory(clientCertificates.sslSocketFactory(), clientCertificates.trustManager).build()
    val queue = ScopedMediaQueue(client, dir, 1, 2)
    val done = CountDownLatch(1)
    var failed = false
    val base = "https://127.0.0.1:${server.localPort}/"
    try {
      val ticket = queue.beginTransition(true)
      queue.activateScope(ticket, base, "fixture")
      queue.submit(base, base + "test", "fixture", 200000, ".bin", object : ScopedMediaQueue.Completion {
        override fun success(file: File) { done.countDown() }
        override fun failure() { failed = true; done.countDown() }
      })
      assertTrue("server did not start", started.await(10, TimeUnit.SECONDS))
      queue.beginTransition(false)
      assertTrue("request did not finish", done.await(10, TimeUnit.SECONDS))
      assertTrue("revoked request succeeded", failed)
      assertTrue("partial file retained", dir.listFiles()?.isEmpty() != false)
    } finally {
      release.countDown()
      queue.close()
      server.close()
      worker.join(10000)
    }
  }

}

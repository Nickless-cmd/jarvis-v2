package dk.srvlab.jarvis.mobile

import android.net.Uri
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.module.annotations.ReactModule
import java.io.File
import okhttp3.OkHttpClient

@ReactModule(name = "ProtectedMediaTransport")
class ProtectedMediaTransportModule(private val ctx: ReactApplicationContext) : ReactContextBaseJavaModule(ctx) {
  override fun getName(): String = "ProtectedMediaTransport"
  // Generic files and APKs are separate capabilities. The image route below
  // is owner-checked by the API and still goes through the full scope fence.
  private val lifecycleCancellationVerified = false
  private val queue = ScopedMediaQueue(OkHttpClient(), File(ctx.cacheDir, "jarvis-protected-media-native"), 2, 8)

  @ReactMethod
  fun beginScopeTransition(promise: Promise) {
    try { promise.resolve(queue.beginTransition(true).toDouble()) }
    catch (_: Exception) { promise.reject("PROTECTED_SCOPE_FAILED", "Beskyttede filer er ikke tilgængelige") }
  }

  @ReactMethod
  fun activateScope(ticket: Double, base: String, token: String, promise: Promise) {
    try {
      if (!ticket.isFinite() || ticket < 1 || ticket > 9007199254740991.0 || ticket != kotlin.math.floor(ticket)) throw IllegalArgumentException()
      queue.activateScope(ticket.toLong(), base, token)
      promise.resolve(null)
    } catch (_: Exception) { promise.reject("PROTECTED_SCOPE_FAILED", "Beskyttede filer er ikke tilgængelige") }
  }

  @ReactMethod
  fun invalidateScope(promise: Promise) {
    try {
      queue.beginTransition(false)
      promise.resolve(null)
    } catch (_: Exception) {
      promise.reject("PROTECTED_SCOPE_FAILED", "Beskyttede filer kunne ikke ryddes sikkert")
    }
  }

  @ReactMethod
  fun download(base: String, address: String, token: String, maxBytes: Double, suffix: String, promise: Promise) {
    val target = runCatching { java.net.URI(address) }.getOrNull()
    val image = target != null && target.rawQuery == null && target.rawFragment == null &&
      target.rawPath?.matches(Regex("/attachments/image/[A-Za-z0-9_-]{1,160}")) == true &&
      suffix in setOf(".bin", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif")
    if (!image) {
      promise.reject("PROTECTED_DOWNLOAD_UNAVAILABLE", "Beskyttet filtransport er ikke tilgængelig")
      return
    }
    queue.submit(base, address, token, maxBytes.toLong(), suffix, object : ScopedMediaQueue.Completion {
      override fun success(file: File) { promise.resolve(Uri.fromFile(file).toString()) }
      override fun failure() { promise.reject("PROTECTED_DOWNLOAD_FAILED", "Beskyttet fil kunne ikke hentes sikkert") }
    })
  }

  @ReactMethod
  fun downloadVerified(base: String, address: String, token: String, maxBytes: Double, suffix: String, sha256: String, promise: Promise) {
    if (!lifecycleCancellationVerified) {
      promise.reject("PROTECTED_DOWNLOAD_UNAVAILABLE", "Beskyttet filtransport er ikke tilgængelig")
      return
    }
    queue.submitVerified(base, address, token, maxBytes.toLong(), suffix, sha256, object : ScopedMediaQueue.Completion {
      override fun success(file: File) { promise.resolve(Uri.fromFile(file).toString()) }
      override fun failure() { promise.reject("PROTECTED_DOWNLOAD_FAILED", "Beskyttet fil kunne ikke hentes sikkert") }
    })
  }

  override fun invalidate() {
    try { queue.close() } finally { super.invalidate() }
  }
}

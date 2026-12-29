package dk.srvlab.jarvis.mobile

import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import android.net.Uri
import android.system.Os
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.facebook.react.bridge.BridgeReactContext
import com.facebook.react.bridge.Promise
import java.io.File
import java.lang.reflect.Proxy
import java.nio.ByteBuffer
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

/** Real Android extractor, muxer and registered Promise method. No microphone or network. */
@RunWith(AndroidJUnit4::class)
class VoiceClipDeviceTest {
  private val ctx = BridgeReactContext(InstrumentationRegistry.getInstrumentation().targetContext)
  private val audio = File(ctx.cacheDir, "Audio").apply { check(mkdirs() || isDirectory) }
  private val module = BubblePackage().getModule("VoiceClip", ctx) as VoiceClipModule
  private fun recording() = File(audio, "recording-${UUID.randomUUID()}.m4a")

  private fun call(uri: String, startMs: Double, fail: Boolean = false): String? {
    val done = CountDownLatch(1)
    var resolved: String? = null
    var rejected: String? = null
    val promise = Proxy.newProxyInstance(Promise::class.java.classLoader, arrayOf(Promise::class.java)) { _, method, args ->
      when (method.name) {
        "resolve" -> { resolved = args?.get(0) as? String; done.countDown() }
        "reject" -> { rejected = args?.get(0) as? String; done.countDown() }
      }
      null
    } as Promise
    module.trim(uri, startMs, promise)
    assertTrue(done.await(10, TimeUnit.SECONDS))
    if (fail) {
      assertEquals("VOICE_CLIP_FAILED", rejected)
      assertNull(resolved)
    } else {
      assertNull(rejected)
      assertNotNull(resolved)
    }
    return resolved
  }

  private fun bytes(hex: String) = hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray()

  private fun fixture(file: File) {
    // AAC-LC stereo silence, generated locally with ffmpeg anullsrc at 44.1 kHz.
    // The first frames carry a distinguishable encoder tag to detect pre-roll.
    val tagged = bytes("de02004c61766336322e31312e31303000422008c11838")
    val silence = bytes("211004608c1c")
    val format = MediaFormat.createAudioFormat(MediaFormat.MIMETYPE_AUDIO_AAC, 44100, 2)
    format.setByteBuffer("csd-0", ByteBuffer.wrap(bytes("1210")))
    val muxer = MediaMuxer(file.path, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
    try {
      val audioIndex = muxer.addTrack(format)
      muxer.start()
      val info = MediaCodec.BufferInfo()
      repeat(48) { index ->
        val data = if (index < 11) tagged else silence
        info.set(0, data.size, index * 1024L * 1000000 / 44100, MediaCodec.BUFFER_FLAG_KEY_FRAME)
        muxer.writeSampleData(audioIndex, ByteBuffer.wrap(data), info)
      }
      muxer.stop()
    } finally {
      muxer.release()
    }
  }

  @Test fun trimDropsEveryFrameBeforeBoundaryAndRebasesTimeline() {
    val source = recording()
    var output: File? = null
    try {
      fixture(source)
      val uri = Uri.parse(requireNotNull(call(Uri.fromFile(source).toString(), 250.0)))
      assertEquals("file", uri.scheme)
      val result = File(requireNotNull(uri.path))
      output = result
      assertTrue(source.exists())
      assertNotEquals(source, result)
      assertEquals(ctx.cacheDir, result.parentFile)
      val reader = MediaExtractor()
      try {
        reader.setDataSource(result.path)
        assertEquals(1, reader.trackCount)
        reader.selectTrack(0)
        assertEquals(0L, reader.sampleTime)
        val buffer = ByteBuffer.allocateDirect(1024)
        var frames = 0
        do {
          buffer.clear()
          assertEquals(6, reader.readSampleData(buffer, 0))
          frames++
        } while (reader.advance())
        assertEquals(37, frames)
      } finally {
        reader.release()
      }
    } finally {
      source.delete()
      output?.delete()
      module.invalidate()
    }
  }

  @Test fun rejectsInvalidOffsetsForeignPathsLinksAndDamagedRecordings() {
    val source = recording()
    val link = recording()
    try {
      fixture(source)
      val uri = Uri.fromFile(source).toString()
      call(uri, -1.0, fail = true)
      call(uri, Double.NaN, fail = true)
      call(uri, 5000.0, fail = true)
      call("content://other/recording.m4a", 100.0, fail = true)
      call(Uri.fromFile(File(ctx.filesDir, source.name)).toString(), 100.0, fail = true)
      Os.symlink(source.path, link.path)
      call(Uri.fromFile(link).toString(), 100.0, fail = true)
      source.writeText("not a real recording")
      call(uri, 100.0, fail = true)
    } finally {
      link.delete()
      source.delete()
      module.invalidate()
    }
  }
}

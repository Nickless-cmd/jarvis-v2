package dk.srvlab.jarvis.mobile

import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import android.net.Uri
import android.os.Process
import android.system.Os
import android.system.OsConstants
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.module.annotations.ReactModule
import java.io.File
import java.nio.ByteBuffer
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import kotlin.math.ceil

/** Upload only the part of an Expo microphone recording belonging to this turn.
 * JS deletes both the original and the returned clip. Never return the original on error. */
@ReactModule(name = "VoiceClip")
class VoiceClipModule(private val ctx: ReactApplicationContext) : ReactContextBaseJavaModule(ctx) {
  override fun getName() = "VoiceClip"

  private val worker = ThreadPoolExecutor(1, 1, 10, TimeUnit.SECONDS, ArrayBlockingQueue<Runnable>(1))
    .apply { allowCoreThreadTimeOut(true) }

  @ReactMethod
  fun trim(uri: String, startMs: Double, promise: Promise) {
    try {
      worker.execute {
        var pending: File? = null
        try {
          check(!worker.isShutdown)
          require(startMs.isFinite() && startMs >= 0 && startMs <= 86_400_000)
          val source = recording(uri)
          val clip = File.createTempFile("voice-clip-", ".m4a", ctx.cacheDir)
          pending = clip
          remux(source, clip, ceil(startMs * 1000).toLong())
          check(!worker.isShutdown && clip.length() > 0)
          promise.resolve(Uri.fromFile(clip).toString())
          pending = null
        } catch (_: Exception) {
          promise.reject("VOICE_CLIP_FAILED", "Afbrydelsen kunne ikke klippes sikkert.")
        } finally {
          pending?.delete()
        }
      }
    } catch (_: RejectedExecutionException) {
      promise.reject("VOICE_CLIP_UNAVAILABLE", "Lydklip er ikke tilgængelige lige nu.")
    }
  }

  override fun invalidate() {
    worker.shutdown()
    super.invalidate()
  }

  private fun recording(value: String): File {
    val uri = Uri.parse(value)
    require(uri.scheme == "file" && uri.authority.isNullOrEmpty() && uri.query == null && uri.fragment == null)
    val file = File(requireNotNull(uri.path))
    val audio = File(ctx.cacheDir, "Audio")
    require(file.parentFile == audio && RECORDING.matches(file.name))
    require(file.canonicalFile == File(File(ctx.cacheDir.canonicalFile, "Audio"), file.name))
    return file
  }

  private fun remux(source: File, output: File, startUs: Long) {
    val fd = Os.open(source.path, OsConstants.O_RDONLY or OsConstants.O_NOFOLLOW or OsConstants.O_NONBLOCK, 0)
    try {
      val stat = Os.fstat(fd)
      require(OsConstants.S_ISREG(stat.st_mode) && stat.st_uid == Process.myUid() && stat.st_nlink == 1L)
      require(stat.st_size in 12L..25L * 1024 * 1024)
      val box = ByteArray(4)
      require(Os.pread(fd, box, 0, 4, 4L) == 4 && box.contentEquals("ftyp".toByteArray()))
      val input = MediaExtractor()
      try {
        input.setDataSource(fd)
        require(input.trackCount == 1)
        val track = input.getTrackFormat(0)
        require(track.getString(MediaFormat.KEY_MIME) == MediaFormat.MIMETYPE_AUDIO_AAC)
        input.selectTrack(0)
        require(input.sampleTrackIndex == 0)
        val target = Math.addExact(input.sampleTime, startUs)
        // Android may seek to a frame *before* the requested boundary. Never
        // copy that frame, even when it overlaps the start of the interruption.
        if (target > 0) input.seekTo(target, MediaExtractor.SEEK_TO_PREVIOUS_SYNC)
        while (input.sampleTrackIndex == 0 && input.sampleTime < target) {
          check(!worker.isShutdown && input.advance())
        }
        check(input.sampleTrackIndex == 0)
        writeClip(input, track, output)
      } finally {
        input.release()
      }
    } finally {
      Os.close(fd)
    }
  }

  private fun writeClip(input: MediaExtractor, track: MediaFormat, output: File) {
    // Rebuild just the AAC configuration. Duration, encoder delay and any
    // metadata of the original recording do not belong to the new clip.
    val format = MediaFormat.createAudioFormat(
      MediaFormat.MIMETYPE_AUDIO_AAC, track.getInteger(MediaFormat.KEY_SAMPLE_RATE),
      track.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
    )
    format.setByteBuffer("csd-0", requireNotNull(track.getByteBuffer("csd-0")))
    val muxer = MediaMuxer(output.path, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
    try {
      val index = muxer.addTrack(format)
      muxer.start()
      val firstUs = input.sampleTime
      val buffer = ByteBuffer.allocateDirect(64 * 1024)
      val info = MediaCodec.BufferInfo()
      var previousUs = -1L
      do {
        check(!worker.isShutdown && input.sampleTrackIndex == 0)
        check(input.sampleFlags and MediaExtractor.SAMPLE_FLAG_ENCRYPTED == 0)
        val timeUs = input.sampleTime - firstUs
        check(timeUs > previousUs)
        previousUs = timeUs
        buffer.clear()
        val bytes = input.readSampleData(buffer, 0)
        check(bytes in 1..buffer.capacity())
        info.set(0, bytes, timeUs, MediaCodec.BUFFER_FLAG_KEY_FRAME)
        muxer.writeSampleData(index, buffer, info)
      } while (input.advance())
      muxer.stop()
    } finally {
      muxer.release()
    }
  }

  companion object {
    private val RECORDING = Regex("recording-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\\.m4a")
  }
}

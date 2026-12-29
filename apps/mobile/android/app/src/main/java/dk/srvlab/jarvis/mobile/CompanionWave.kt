package dk.srvlab.jarvis.mobile

import android.graphics.*
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import java.util.concurrent.Executors
import android.view.View
import com.facebook.react.uimanager.SimpleViewManager
import com.facebook.react.uimanager.ThemedReactContext
import com.facebook.react.uimanager.annotations.ReactProp
import kotlin.math.*

class CompanionWaveManager : SimpleViewManager<CompanionWave>() {
  override fun getName() = "JarvisCompanionWave"
  override fun createViewInstance(context: ThemedReactContext) = CompanionWave(context)
  @ReactProp(name = "compact")
  fun setCompact(view: CompanionWave, value: Boolean) { view.compact = value; view.invalidate() }
  @ReactProp(name = "moving")
  fun setMoving(view: CompanionWave, value: Boolean) { view.moving = value; view.invalidate() }
}

// Companion v1 canvas, in density-independent units. Never send a frame
// over the JS bridge. Android stops drawing detached or hidden views.
class CompanionWave(context: ThemedReactContext) : View(context) {
  var moving = false
  var compact = false
  private companion object {
    val worker = Executors.newSingleThreadExecutor { job -> Thread(job, "CompanionWave") }
    val main = Handler(Looper.getMainLooper())
  }

  // UI owns the displayed frame. A single worker owns the canvas, shaders
  // and paths. Keep one more frame between display and reuse for RenderThread.
  private var frame: Bitmap? = null
  private var previous: Bitmap? = null
  private var spare: Bitmap? = null
  private var pending = false
  private var animatedFrame = false
  private var generation = 0
  private val surface = Canvas()
  private val texture = Paint(Paint.FILTER_BITMAP_FLAG)
  private val bounds = Rect()
  private val path = Path()
  private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
    xfermode = PorterDuffXfermode(PorterDuff.Mode.ADD)
  }
  // Share the x-dependent terms across all 42 curves.
  private val steps = 96
  private val sin1 = DoubleArray(steps+1)
  private val cos1 = DoubleArray(steps+1)
  private val sin2 = DoubleArray(steps+1)
  private val cos2 = DoubleArray(steps+1)
  private val drift = DoubleArray(steps+1)
  private val envelope = DoubleArray(steps+1) {
    val u = 2.0 * it / steps - 1
    exp(-4.6*u*u)
  }
  private val matrix = Matrix()
  private val glow = RadialGradient(0f,0f,1f,0x7012816e,0x00005555,Shader.TileMode.CLAMP)
  private val ramp = LinearGradient(0f,0f,1f,0f,
    intArrayOf(0,0x1f23bc99,0x3263eecb,0x22348cdd,0),
    floatArrayOf(0f,.33f,.52f,.72f,1f), Shader.TileMode.CLAMP)
  override fun onDraw(canvas: Canvas) {
    super.onDraw(canvas)
    frame?.let {
      bounds.set(0,0,width,height)
      canvas.drawBitmap(it, null, bounds, texture)
    }
    if (pending || !isAttachedToWindow || !isShown || windowVisibility != VISIBLE) return
    val d = resources.displayMetrics.density
    val w = width/d
    val h = height/d
    if (w <= 0 || h <= 0) return
    // A single texture per frame. Thousands of additive drawLines segments
    // cost more than 20ms on the S24 render thread even for the tiny ribbon.
    val density = min(d, if (compact) .75f else 1.6f)
    val pixels = ceil(w*density).toInt().coerceIn(1, 1200)
    val rows = ceil(h*density).toInt().coerceAtLeast(1)
    if (!moving && !animatedFrame && frame?.width == pixels && frame?.height == rows) return
    val reuse = spare
    spare = null
    pending = true
    val ticket = generation
    val animate = moving
    val start = SystemClock.uptimeMillis()
    val t = if (animate) start / 1000.0 else .71
    worker.execute {
      val image = reuse?.takeIf { it.width == pixels && it.height == rows }
          ?: Bitmap.createBitmap(pixels, rows, Bitmap.Config.ARGB_8888)
      image.eraseColor(Color.TRANSPARENT)
      surface.setBitmap(image)
      surface.scale(pixels/w, rows/h)
      drawWave(surface, w, h, t)
      surface.setBitmap(null)
      // Publish only completed frames. Never build a backlog when scrolling.
      main.postAtTime({
        pending = false
        if (ticket == generation && isAttachedToWindow) {
          spare = previous
          previous = frame
          frame = image
          animatedFrame = animate
        }
        if (isAttachedToWindow) invalidate()
      }, if (animate) start + 33L else start)
    }
  }

  override fun onDetachedFromWindow() {
    generation++
    frame = null
    previous = null
    spare = null
    super.onDetachedFromWindow()
  }

  private fun drawWave(canvas: Canvas, w: Float, h: Float, t: Double) {
    val mid = h*.51
    val amp = h*.205*(1+.11*sin(2*t))
    val cx = w/2
    matrix.setScale((amp*2.7).toFloat(),(amp*2.7).toFloat())
    matrix.postTranslate(cx,mid.toFloat())
    glow.setLocalMatrix(matrix)
    paint.style = Paint.Style.FILL
    paint.shader = glow
    canvas.drawRect(0f,0f,w,h,paint)
    matrix.setScale(w,1f)
    ramp.setLocalMatrix(matrix)
    paint.shader = ramp
    paint.style = Paint.Style.STROKE
    val phase = sin(t*.72)*.75
    for (j in 0..steps) {
      val u = 2.0*j/steps - 1
      val z = u*10 + phase
      val scale = amp*envelope[j]
      sin1[j] = scale*sin(z)
      cos1[j] = scale*cos(z)
      sin2[j] = .43*scale*sin(z*1.6-t)
      cos2[j] = .43*scale*cos(z*1.6-t)
      drift[j] = mid + .33*scale*cos(5*u+t*1.3)
    }
    for (i in 0..41) {
      val k = i/41.0
      val a = .9+.28*cos(t+k*4)
      val c1 = a*cos(3.1*k-1.6)
      val s1 = a*sin(3.1*k-1.6)
      val c2 = cos(4*k)
      val s2 = sin(4*k)
      paint.strokeWidth = if (i%8 == 0) 1.55f else .65f
      path.rewind()
      for (j in 0..steps) {
        val x = w*j/steps
        val y = (drift[j]+sin1[j]*c1+cos1[j]*s1+sin2[j]*c2+cos2[j]*s2).toFloat()
        if (j == 0) path.moveTo(x,y) else path.lineTo(x,y)
      }
      canvas.drawPath(path,paint)
    }
    paint.shader = null
    paint.style = Paint.Style.FILL
    for (i in 0..75) {
      val u = sin(i*41.0)*.9
      paint.color = Color.argb(((.34+.29*sin(i+t))*255).toInt(),114,245,219)
      canvas.drawCircle((cx*(1+u)+4*sin(t+i)).toFloat(),
        (mid+amp*(1.56*cos(i*71.0)+.18*sin(i+t))*(1-u*u)).toFloat(),
        (.45+.49*(1+sin(i*7.0))).toFloat(),paint)
    }
  }
  override fun onWindowVisibilityChanged(visibility: Int) {
    super.onWindowVisibilityChanged(visibility)
    if (visibility == VISIBLE) invalidate()
  }
}

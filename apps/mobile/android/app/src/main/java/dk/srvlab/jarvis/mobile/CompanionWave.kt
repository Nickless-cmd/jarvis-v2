package dk.srvlab.jarvis.mobile

import android.graphics.*
import android.os.SystemClock
import android.view.View
import com.facebook.react.uimanager.SimpleViewManager
import com.facebook.react.uimanager.ThemedReactContext
import com.facebook.react.uimanager.annotations.ReactProp
import kotlin.math.*

class CompanionWaveManager : SimpleViewManager<CompanionWave>() {
  override fun getName() = "JarvisCompanionWave"
  override fun createViewInstance(context: ThemedReactContext) = CompanionWave(context)
  @ReactProp(name = "moving")
  fun setMoving(view: CompanionWave, value: Boolean) { view.moving = value; view.invalidate() }
}

// Companion v1 canvas, in density-independent units. Never send a frame
// over the JS bridge. Android stops drawing detached or hidden views.
class CompanionWave(context: ThemedReactContext) : View(context) {
  var moving = false
  private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
    xfermode = PorterDuffXfermode(PorterDuff.Mode.ADD)
  }
  // Share the x-dependent terms across all 42 curves. Draw two batches of
  // line segments instead of tessellating a separate changing Path per curve.
  private val steps = 96
  private val sin1 = DoubleArray(steps+1)
  private val cos1 = DoubleArray(steps+1)
  private val sin2 = DoubleArray(steps+1)
  private val cos2 = DoubleArray(steps+1)
  private val drift = DoubleArray(steps+1)
  private val bright = FloatArray(6 * steps * 4)
  private val fine = FloatArray(36 * steps * 4)
  private val envelope = DoubleArray(steps+1) {
    val u = 2.0 * it / steps - 1
    exp(-4.6*u*u)
  }
  private val matrix = Matrix()
  private val glow = RadialGradient(0f,0f,1f,0x7012816e,0x00005555,Shader.TileMode.CLAMP)
  private val ramp = LinearGradient(0f,0f,1f,0f,
    intArrayOf(0,0x1f23bc99,0x3263eecb,0x22348cdd,0),
    floatArrayOf(0f,.33f,.52f,.72f,1f), Shader.TileMode.CLAMP)
  private var last = 0L
  override fun onDraw(canvas: Canvas) {
    super.onDraw(canvas)
    val d = resources.displayMetrics.density
    val w = width/d
    val h = height/d
    if (w <= 0 || h <= 0) return
    val now = SystemClock.uptimeMillis()
    if (now - last >= 31L) last = now
    val t = if (moving) last / 1000.0 else .71
    val mid = h*.51
    val amp = h*.205*(1+.11*sin(2*t))
    val cx = w/2
    val layer = canvas.saveLayer(0f,0f,width.toFloat(),height.toFloat(),null)
    canvas.scale(d,d)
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
    var thickIndex = 0
    var thinIndex = 0
    for (i in 0..41) {
      val k = i/41.0
      val a = .9+.28*cos(t+k*4)
      val c1 = a*cos(3.1*k-1.6)
      val s1 = a*sin(3.1*k-1.6)
      val c2 = cos(4*k)
      val s2 = sin(4*k)
      val thick = i%8 == 0
      val lines = if (thick) bright else fine
      var cursor = if (thick) thickIndex else thinIndex
      for (j in 0..steps) {
        val x = w*j/steps
        val y = (drift[j]+sin1[j]*c1+cos1[j]*s1+sin2[j]*c2+cos2[j]*s2).toFloat()
        if (j > 0) {
          lines[cursor++] = x
          lines[cursor++] = y
        }
        if (j < steps) {
          lines[cursor++] = x
          lines[cursor++] = y
        }
      }
      if (thick) thickIndex = cursor else thinIndex = cursor
    }
    paint.strokeWidth = 1.55f
    canvas.drawLines(bright,paint)
    paint.strokeWidth = .65f
    canvas.drawLines(fine,paint)
    paint.shader = null
    paint.style = Paint.Style.FILL
    for (i in 0..75) {
      val u = sin(i*41.0)*.9
      paint.color = Color.argb(((.34+.29*sin(i+t))*255).toInt(),114,245,219)
      canvas.drawCircle((cx*(1+u)+4*sin(t+i)).toFloat(),
        (mid+amp*(1.56*cos(i*71.0)+.18*sin(i+t))*(1-u*u)).toFloat(),
        (.45+.49*(1+sin(i*7.0))).toFloat(),paint)
    }
    canvas.restoreToCount(layer)
    if (moving && isShown && windowVisibility == VISIBLE) postInvalidateDelayed(32)
  }
  override fun onWindowVisibilityChanged(visibility: Int) {
    super.onWindowVisibilityChanged(visibility)
    if (visibility == VISIBLE) invalidate()
  }
}

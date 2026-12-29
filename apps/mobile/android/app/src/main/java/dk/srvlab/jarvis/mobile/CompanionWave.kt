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
  private val path = Path()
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
    for (i in 0..41) {
      val k = i/41.0
      val a = .9+.28*cos(t+k*4)
      paint.strokeWidth = if (i%8 == 0) 1.55f else .65f
      path.rewind()
      for (x in 0..ceil(w.toDouble()).toInt() step 2) {
        val u = x/cx-1.0
        val z = u*10+phase
        val y = mid+amp*exp(-4.6*u*u)*(sin(z+3.1*k-1.6)*a+.43*sin(z*1.6-t+4*k)+.33*cos(5*u+t*1.3))
        if (x==0) path.moveTo(0f,y.toFloat()) else path.lineTo(x.toFloat(),y.toFloat())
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
    canvas.restoreToCount(layer)
    if (moving && isShown && windowVisibility == VISIBLE) postInvalidateDelayed(32)
  }
  override fun onWindowVisibilityChanged(visibility: Int) {
    super.onWindowVisibilityChanged(visibility)
    if (visibility == VISIBLE) invalidate()
  }
}

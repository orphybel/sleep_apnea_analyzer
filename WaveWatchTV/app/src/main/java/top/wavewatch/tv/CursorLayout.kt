package top.wavewatch.tv

import android.content.Context
import android.os.SystemClock
import android.util.AttributeSet
import android.view.Choreographer
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.animation.AccelerateInterpolator
import android.webkit.WebView
import android.widget.FrameLayout
import android.widget.ImageView
import kotlin.math.sqrt

/**
 * Root container that turns a D-pad / TV remote into a virtual mouse pointer over
 * a [WebView]. This lets the user navigate arbitrary websites that were never
 * designed for directional focus:
 *
 *  - Arrow keys move an on-screen cursor (with acceleration while held).
 *  - When the cursor reaches a screen edge, further movement scrolls the page.
 *  - OK / Enter dispatches a real touch event to the WebView at the cursor, so
 *    links, buttons and video controls behave exactly like a tap.
 *  - Back navigates WebView history; Menu opens the options callback.
 *
 * The [WebView] itself is made non-focusable so the browser's own directional
 * focus engine never competes with the cursor.
 */
class CursorLayout @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyle: Int = 0
) : FrameLayout(context, attrs, defStyle) {

    var webView: WebView? = null
    /** Invoked when the Menu key is pressed. */
    var onMenu: (() -> Unit)? = null
    /** Invoked when Back is pressed and there is no page to go back to. */
    var onExit: (() -> Unit)? = null

    private val density = resources.displayMetrics.density
    private val cursorSize = (48 * density).toInt()

    private val cursor: ImageView = ImageView(context).apply {
        setImageResource(R.drawable.ic_cursor)
        layoutParams = LayoutParams(cursorSize, cursorSize)
        alpha = 1f
    }

    // Cursor hotspot position in pixels (top-left of the arrow tip).
    private var cursorX = 0f
    private var cursorY = 0f

    // Directions currently held. Bit flags: 1=left 2=up 4=right 8=down.
    private var heldDirs = 0
    private var pressStartMs = 0L
    private var running = false
    private var lastFrameNs = 0L

    private var centerDownMs = 0L
    private var longPressHandled = false
    private val longPressMs = 500L

    private val baseSpeed = 600f * density      // px per second at press start
    private val maxSpeed = 2600f * density      // px per second when fully ramped
    private val rampMillis = 900f               // time to reach max speed
    private val accelInterpolator = AccelerateInterpolator(1.4f)

    private val idleHideMs = 3500L
    private val hideRunnable = Runnable { fadeCursor(false) }

    private val frameCallback = object : Choreographer.FrameCallback {
        override fun doFrame(frameTimeNanos: Long) {
            step(frameTimeNanos)
            if (running) Choreographer.getInstance().postFrameCallback(this)
        }
    }

    init {
        setWillNotDraw(false)
        // Cursor is always the top-most child.
        addView(cursor)
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        // Children from the XML layout are inflated after this view's constructor,
        // so raise the cursor above them once the layout is sized.
        cursor.bringToFront()
        if (oldw == 0 && oldh == 0) {
            cursorX = w / 2f
            cursorY = h / 2f
            positionCursor()
        }
        keepCursorInBounds()
    }

    private fun positionCursor() {
        cursor.translationX = cursorX
        cursor.translationY = cursorY
    }

    private fun keepCursorInBounds() {
        if (width == 0 || height == 0) return
        cursorX = cursorX.coerceIn(0f, (width - 1).toFloat())
        cursorY = cursorY.coerceIn(0f, (height - 1).toFloat())
        positionCursor()
    }

    // ---------------------------------------------------------------------
    // Key handling
    // ---------------------------------------------------------------------

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val code = event.keyCode
        when (code) {
            KeyEvent.KEYCODE_DPAD_LEFT,
            KeyEvent.KEYCODE_DPAD_UP,
            KeyEvent.KEYCODE_DPAD_RIGHT,
            KeyEvent.KEYCODE_DPAD_DOWN -> {
                handleDirection(code, event.action)
                return true
            }

            KeyEvent.KEYCODE_DPAD_CENTER,
            KeyEvent.KEYCODE_ENTER,
            KeyEvent.KEYCODE_NUMPAD_ENTER,
            KeyEvent.KEYCODE_BUTTON_A -> {
                if (event.action == KeyEvent.ACTION_DOWN) {
                    if (event.repeatCount == 0) {
                        centerDownMs = SystemClock.uptimeMillis()
                        longPressHandled = false
                        dispatchPointer(MotionEvent.ACTION_DOWN)
                        cursor.animate().scaleX(0.8f).scaleY(0.8f).setDuration(60).start()
                        wake()
                    } else if (!longPressHandled &&
                        SystemClock.uptimeMillis() - centerDownMs >= longPressMs
                    ) {
                        // Hold OK to open the menu (for remotes without a Menu key).
                        longPressHandled = true
                        dispatchPointer(MotionEvent.ACTION_CANCEL)
                        cursor.animate().scaleX(1f).scaleY(1f).setDuration(90).start()
                        onMenu?.invoke()
                    }
                } else if (event.action == KeyEvent.ACTION_UP) {
                    if (!longPressHandled) dispatchPointer(MotionEvent.ACTION_UP)
                    cursor.animate().scaleX(1f).scaleY(1f).setDuration(90).start()
                    longPressHandled = false
                }
                return true
            }

            KeyEvent.KEYCODE_BACK -> {
                if (event.action == KeyEvent.ACTION_UP) {
                    val wv = webView
                    if (wv != null && wv.canGoBack()) wv.goBack() else onExit?.invoke()
                }
                return true
            }

            KeyEvent.KEYCODE_MENU -> {
                if (event.action == KeyEvent.ACTION_UP) onMenu?.invoke()
                return true
            }
        }
        return super.dispatchKeyEvent(event)
    }

    private fun dirFlag(keyCode: Int): Int = when (keyCode) {
        KeyEvent.KEYCODE_DPAD_LEFT -> 1
        KeyEvent.KEYCODE_DPAD_UP -> 2
        KeyEvent.KEYCODE_DPAD_RIGHT -> 4
        KeyEvent.KEYCODE_DPAD_DOWN -> 8
        else -> 0
    }

    private fun handleDirection(keyCode: Int, action: Int) {
        val flag = dirFlag(keyCode)
        if (action == KeyEvent.ACTION_DOWN) {
            if (heldDirs == 0) pressStartMs = SystemClock.uptimeMillis()
            heldDirs = heldDirs or flag
            wake()
            startLoop()
        } else if (action == KeyEvent.ACTION_UP) {
            heldDirs = heldDirs and flag.inv()
            if (heldDirs == 0) pressStartMs = 0L
        }
    }

    private fun startLoop() {
        if (running) return
        running = true
        lastFrameNs = 0L
        Choreographer.getInstance().postFrameCallback(frameCallback)
    }

    private fun step(frameTimeNanos: Long) {
        if (heldDirs == 0) {
            running = false
            return
        }
        val dt = if (lastFrameNs == 0L) 0f else (frameTimeNanos - lastFrameNs) / 1_000_000_000f
        lastFrameNs = frameTimeNanos

        var dx = 0f
        var dy = 0f
        if (heldDirs and 1 != 0) dx -= 1f
        if (heldDirs and 4 != 0) dx += 1f
        if (heldDirs and 2 != 0) dy -= 1f
        if (heldDirs and 8 != 0) dy += 1f

        val len = sqrt((dx * dx + dy * dy).toDouble()).toFloat()
        if (len == 0f) return
        dx /= len
        dy /= len

        val held = (SystemClock.uptimeMillis() - pressStartMs).coerceAtLeast(0)
        val ramp = accelInterpolator.getInterpolation((held / rampMillis).coerceIn(0f, 1f))
        val speed = baseSpeed + (maxSpeed - baseSpeed) * ramp
        val move = speed * dt

        moveCursor(dx * move, dy * move)
        wake()
    }

    private fun moveCursor(dx: Float, dy: Float) {
        val maxX = (width - 1).toFloat()
        val maxY = (height - 1).toFloat()

        val proposedX = cursorX + dx
        val proposedY = cursorY + dy
        val clampedX = proposedX.coerceIn(0f, maxX)
        val clampedY = proposedY.coerceIn(0f, maxY)

        val overflowX = proposedX - clampedX
        val overflowY = proposedY - clampedY

        cursorX = clampedX
        cursorY = clampedY
        positionCursor()

        if (overflowX != 0f || overflowY != 0f) {
            webView?.scrollBy(overflowX.toInt(), overflowY.toInt())
        }
    }

    // ---------------------------------------------------------------------
    // Pointer dispatch
    // ---------------------------------------------------------------------

    private fun dispatchPointer(action: Int) {
        val wv = webView ?: return
        val now = SystemClock.uptimeMillis()
        val ev = MotionEvent.obtain(now, now, action, cursorX, cursorY, 0)
        ev.source = android.view.InputDevice.SOURCE_TOUCHSCREEN
        wv.dispatchTouchEvent(ev)
        ev.recycle()
    }

    // ---------------------------------------------------------------------
    // Cursor visibility
    // ---------------------------------------------------------------------

    private fun wake() {
        fadeCursor(true)
        removeCallbacks(hideRunnable)
        postDelayed(hideRunnable, idleHideMs)
    }

    private fun fadeCursor(visible: Boolean) {
        val target = if (visible) 1f else 0f
        if (cursor.alpha == target) return
        cursor.animate().alpha(target).setDuration(200).start()
    }

    /** Recenters and reveals the cursor; useful after navigation. */
    fun resetCursor() {
        cursorX = width / 2f
        cursorY = height / 2f
        cursor.bringToFront()
        positionCursor()
        wake()
    }

    override fun onDetachedFromWindow() {
        removeCallbacks(hideRunnable)
        running = false
        super.onDetachedFromWindow()
    }
}

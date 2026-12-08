package com.droiddeck.launcher.session

import android.os.Handler
import android.os.Looper
import android.view.HapticFeedbackConstants
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.Window
import com.termux.x11.input.InputStub

/**
 * RossDesk: moving a window on an X11 desktop (Xfce, MATE, Cinnamon) with four fingers. Rest four fingers on the
 * window and hold them still for half a second: the tablet buzzes, and the window is picked up (Alt and the left
 * button pressed where the fingers are, which all three desktops take as "move this window"). Then drag, with as many
 * fingers as you like; lift them all to put it down. Fingers that move before the half second is up are an ordinary
 * gesture and go to the X window as before.
 *
 * It sits in front of the X window's own touch handling (a wrapper round its Window.Callback), so nothing in the X
 * window itself changes.
 */
object X11WindowMove {
    private const val TAG = "RossDeskX11Move"
    private const val FINGERS = 4
    private const val HOLD_MS = 500L
    private const val STILL_DP = 24f

    /** Puts the wrapper in front of the X window's touch handling (once per window). */
    fun attach(activity: com.termux.x11.MainActivity) {
        val window = activity.window ?: return
        val current = window.callback ?: return
        if (current is Wrapper) return
        window.callback = Wrapper(activity, current)
    }

    private class Wrapper(val activity: com.termux.x11.MainActivity, val inner: Window.Callback) : Window.Callback by inner {
        private enum class State { IDLE, HOLDING, MOVING, SPENT }

        private val handler = Handler(Looper.getMainLooper())
        private var state = State.IDLE
        private var startX = 0f
        private var startY = 0f
        private var lastEvent: MotionEvent? = null
        // while moving: the finger the pointer follows, where it was, and the X pointer's place
        private var lead = -1
        private var leadX = 0f
        private var leadY = 0f
        private var xPos = 0f
        private var yPos = 0f

        private val pickUp = Runnable { if (state == State.HOLDING) start() }

        override fun dispatchTouchEvent(event: MotionEvent): Boolean {
            if (event.getToolType(0) != MotionEvent.TOOL_TYPE_FINGER) return inner.dispatchTouchEvent(event)
            when (state) {
                State.IDLE -> {
                    if (event.actionMasked == MotionEvent.ACTION_POINTER_DOWN && event.pointerCount == FINGERS) {
                        state = State.HOLDING
                        startX = centreX(event); startY = centreY(event)
                        remember(event)
                        handler.postDelayed(pickUp, HOLD_MS)
                    }
                    return inner.dispatchTouchEvent(event)
                }
                State.HOLDING -> {
                    remember(event)
                    val still = activity.resources.displayMetrics.density * STILL_DP
                    val moved = event.actionMasked == MotionEvent.ACTION_MOVE && event.pointerCount == FINGERS &&
                        (Math.abs(centreX(event) - startX) > still || Math.abs(centreY(event) - startY) > still)
                    val changed = event.actionMasked != MotionEvent.ACTION_MOVE || event.pointerCount != FINGERS
                    if (moved || changed) {
                        handler.removeCallbacks(pickUp)
                        state = if (event.actionMasked == MotionEvent.ACTION_UP || event.actionMasked == MotionEvent.ACTION_CANCEL)
                            State.IDLE else State.SPENT
                    }
                    return inner.dispatchTouchEvent(event)
                }
                State.SPENT -> {
                    // an ordinary gesture with four fingers: left alone until every finger is up
                    if (event.actionMasked == MotionEvent.ACTION_UP || event.actionMasked == MotionEvent.ACTION_CANCEL) state = State.IDLE
                    return inner.dispatchTouchEvent(event)
                }
                State.MOVING -> {
                    drag(event)
                    return true
                }
            }
        }

        private fun remember(event: MotionEvent) {
            lastEvent?.recycle()
            lastEvent = MotionEvent.obtain(event)
        }

        private fun centreX(e: MotionEvent): Float { var s = 0f; for (i in 0 until e.pointerCount) s += e.getX(i); return s / e.pointerCount }
        private fun centreY(e: MotionEvent): Float { var s = 0f; for (i in 0 until e.pointerCount) s += e.getY(i); return s / e.pointerCount }

        /** Half a second still: the X window lets go of the touch, and the window under the fingers is picked up. */
        private fun start() {
            val event = lastEvent ?: return
            val view = runCatching { activity.lorieView }.getOrNull() ?: return
            // the X window forgets the touch it had (no click, no scroll left half done)
            val cancel = MotionEvent.obtain(event).apply { action = MotionEvent.ACTION_CANCEL }
            runCatching { inner.dispatchTouchEvent(cancel) }
            cancel.recycle()
            state = State.MOVING
            lead = event.getPointerId(0)
            leadX = event.getX(0); leadY = event.getY(0)
            val at = toScreen(centreX(event), centreY(event)) ?: run { state = State.SPENT; return }
            xPos = at[0]; yPos = at[1]
            runCatching {
                view.sendMouseEvent(xPos, yPos, InputStub.BUTTON_UNDEFINED, false, false)
                view.sendKeyEvent(0, KeyEvent.KEYCODE_ALT_LEFT, true)
                view.sendMouseEvent(0f, 0f, InputStub.BUTTON_LEFT, true, true)
            }.onFailure { android.util.Log.w(TAG, "couldn't pick the window up", it) }
            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS, HapticFeedbackConstants.FLAG_IGNORE_VIEW_SETTING)
            android.util.Log.i(TAG, "picked up at ${xPos.toInt()},${yPos.toInt()}")
        }

        private fun drag(event: MotionEvent) {
            val view = runCatching { activity.lorieView }.getOrNull()
            when (event.actionMasked) {
                MotionEvent.ACTION_MOVE -> {
                    val i = event.findPointerIndex(lead)
                    if (i < 0) { follow(event, 0); return }
                    val from = toScreen(leadX, leadY); val to = toScreen(event.getX(i), event.getY(i))
                    leadX = event.getX(i); leadY = event.getY(i)
                    if (from == null || to == null || view == null) return
                    xPos += to[0] - from[0]; yPos += to[1] - from[1]
                    runCatching { view.sendMouseEvent(xPos, yPos, InputStub.BUTTON_UNDEFINED, false, false) }
                }
                MotionEvent.ACTION_POINTER_UP -> {
                    // the finger being followed lifted: follow one still down, from where it is
                    if (event.getPointerId(event.actionIndex) == lead) follow(event, if (event.actionIndex == 0) 1 else 0)
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> drop()
            }
        }

        private fun follow(event: MotionEvent, index: Int) {
            if (index >= event.pointerCount) return
            lead = event.getPointerId(index)
            leadX = event.getX(index); leadY = event.getY(index)
        }

        private fun drop() {
            val view = runCatching { activity.lorieView }.getOrNull()
            runCatching {
                view?.sendMouseEvent(0f, 0f, InputStub.BUTTON_LEFT, false, true)
                view?.sendKeyEvent(0, KeyEvent.KEYCODE_ALT_LEFT, false)
            }
            // the X window's own idea of where the pointer is (Trackpad mode) follows the move
            runCatching { renderData()?.setCursorPosition(xPos, yPos) }
            android.util.Log.i(TAG, "put down at ${xPos.toInt()},${yPos.toInt()}")
            state = State.IDLE
            lead = -1
            lastEvent?.recycle(); lastEvent = null
        }

        /** A place in the X window (window coordinates) as a place on the X screen. */
        private fun toScreen(x: Float, y: Float): FloatArray? {
            val view = runCatching { activity.lorieView }.getOrNull() ?: return null
            val loc = IntArray(2)
            view.getLocationInWindow(loc)
            val data = renderData() ?: return null
            val out = FloatArray(2)
            data.mapScreenPoint(x - loc[0], y - loc[1], out)
            return out
        }

        private var cachedData: com.termux.x11.input.RenderData? = null

        private fun renderData(): com.termux.x11.input.RenderData? {
            cachedData?.let { return it }
            return runCatching {
                val handlerField = com.termux.x11.MainActivity::class.java.getDeclaredField("mInputHandler").apply { isAccessible = true }
                val input = handlerField.get(activity) ?: return null
                val dataField = com.termux.x11.input.TouchInputHandler::class.java.getDeclaredField("mRenderData").apply { isAccessible = true }
                dataField.get(input) as? com.termux.x11.input.RenderData
            }.onFailure { android.util.Log.w(TAG, "no input mapping", it) }.getOrNull()?.also { cachedData = it }
        }
    }
}

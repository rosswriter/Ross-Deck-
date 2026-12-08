package com.droiddeck.launcher.session

import android.os.Handler
import android.os.Looper
import android.view.HapticFeedbackConstants
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.Window
import com.termux.x11.input.InputStub

/**
 * RossDesk: touch gestures added in front of the X window's own touch handling (a wrapper round its Window.Callback),
 * so nothing in the X window itself changes.
 *
 * In every touch mode, moving a window with four fingers: rest four fingers on the window and hold them still for
 * a quarter of a second; the tablet buzzes and the window is picked up (Alt and the left button pressed where the fingers
 * are, which Xfce, MATE and Cinnamon all take as "move this window"). Drag with as many fingers as you like; lift
 * them all to put it down. Fingers that move before the quarter second is up are an ordinary gesture.
 *
 * In Direct touch, what Simulated touchscreen has: a long press right-clicks (the same switch as there), a tap with
 * two fingers right-clicks, and two fingers moving together scroll. Touches still go to the program as touches
 * otherwise; when one of these gestures is recognised, the program is told the touch was cancelled first.
 */
object X11WindowMove {
    private const val TAG = "RossDeskX11Touch"
    private const val FINGERS = 4
    private const val HOLD_MS = 250L
    private const val STILL_DP = 24f
    private const val LONG_PRESS_MS = 600L
    private const val TWO_TAP_MS = 300L
    private const val SLOP_DP = 12f
    const val TWO_FINGER_PREF = "rossdeskDirectTwoFinger"
    private const val LONG_PRESS_PREF = "rossdeskLongPressRightClick"

    /** Puts the wrapper in front of the X window's touch handling (once per window). */
    fun attach(activity: com.termux.x11.MainActivity) {
        val window = activity.window ?: return
        val current = window.callback ?: return
        if (current is Wrapper) return
        window.callback = Wrapper(activity, current)
    }

    private class Wrapper(val activity: com.termux.x11.MainActivity, val inner: Window.Callback) : Window.Callback by inner {
        private enum class Move { IDLE, HOLDING, MOVING, SPENT }
        private enum class Direct { IDLE, ONE, TWO, SCROLL, EATING, PASS }

        private val handler = Handler(Looper.getMainLooper())
        private val density = activity.resources.displayMetrics.density
        private var move = Move.IDLE
        private var direct = Direct.IDLE
        private var startX = 0f
        private var startY = 0f
        private var lastEvent: MotionEvent? = null
        // while moving a window: the finger the pointer follows, where it was, and the X pointer's place
        private var lead = -1
        private var leadX = 0f
        private var leadY = 0f
        private var xPos = 0f
        private var yPos = 0f
        // Direct touch gestures
        private var twoDownAt = 0L
        private var twoX = 0f
        private var twoY = 0f

        private val pickUp = Runnable { if (move == Move.HOLDING) start() }
        private val longPress = Runnable { if (direct == Direct.ONE) rightClickHeld() }

        override fun dispatchTouchEvent(event: MotionEvent): Boolean {
            if (event.getToolType(0) != MotionEvent.TOOL_TYPE_FINGER) return inner.dispatchTouchEvent(event)
            val action = event.actionMasked
            // four fingers come first, in every mode
            if (move == Move.IDLE && direct != Direct.SCROLL && direct != Direct.EATING &&
                action == MotionEvent.ACTION_POINTER_DOWN && event.pointerCount == FINGERS) {
                handler.removeCallbacks(longPress)
                direct = Direct.PASS
            }
            if (move != Move.IDLE || (action == MotionEvent.ACTION_POINTER_DOWN && event.pointerCount == FINGERS && direct == Direct.PASS)) {
                val handled = moveWindow(event)
                if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) direct = Direct.IDLE
                return handled
            }
            return directTouch(event)
        }

        // ------------------------------------------------------------------ four fingers: move a window
        private fun moveWindow(event: MotionEvent): Boolean {
            val action = event.actionMasked
            when (move) {
                Move.IDLE -> {
                    move = Move.HOLDING
                    startX = centreX(event); startY = centreY(event)
                    remember(event)
                    handler.postDelayed(pickUp, HOLD_MS)
                    return inner.dispatchTouchEvent(event)
                }
                Move.HOLDING -> {
                    remember(event)
                    val still = density * STILL_DP
                    val moved = action == MotionEvent.ACTION_MOVE && event.pointerCount == FINGERS &&
                        (Math.abs(centreX(event) - startX) > still || Math.abs(centreY(event) - startY) > still)
                    val changed = action != MotionEvent.ACTION_MOVE || event.pointerCount != FINGERS
                    if (moved || changed) {
                        handler.removeCallbacks(pickUp)
                        move = if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) Move.IDLE else Move.SPENT
                    }
                    return inner.dispatchTouchEvent(event)
                }
                Move.SPENT -> {
                    // an ordinary gesture with four fingers: left alone until every finger is up
                    if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) move = Move.IDLE
                    return inner.dispatchTouchEvent(event)
                }
                Move.MOVING -> {
                    drag(event)
                    return true
                }
            }
        }

        private fun remember(event: MotionEvent) {
            lastEvent?.recycle()
            lastEvent = MotionEvent.obtain(event)
        }

        private fun centreX(e: MotionEvent, n: Int = e.pointerCount): Float { var s = 0f; for (i in 0 until n) s += e.getX(i); return s / n }
        private fun centreY(e: MotionEvent, n: Int = e.pointerCount): Float { var s = 0f; for (i in 0 until n) s += e.getY(i); return s / n }

        /** The program is told the touch it had is over (no click, no drag left half done). */
        private fun cancelInner(event: MotionEvent) {
            val cancel = MotionEvent.obtain(event).apply { action = MotionEvent.ACTION_CANCEL }
            runCatching { inner.dispatchTouchEvent(cancel) }
            cancel.recycle()
        }

        /** Half a second still: the window under the fingers is picked up. */
        private fun start() {
            val event = lastEvent ?: return
            val view = runCatching { activity.lorieView }.getOrNull() ?: return
            cancelInner(event)
            move = Move.MOVING
            lead = event.getPointerId(0)
            leadX = event.getX(0); leadY = event.getY(0)
            val at = toScreen(centreX(event), centreY(event)) ?: run { move = Move.SPENT; return }
            xPos = at[0]; yPos = at[1]
            runCatching {
                view.sendMouseEvent(xPos, yPos, InputStub.BUTTON_UNDEFINED, false, false)
                view.sendKeyEvent(0, KeyEvent.KEYCODE_ALT_LEFT, true)
                view.sendMouseEvent(0f, 0f, InputStub.BUTTON_LEFT, true, true)
            }.onFailure { android.util.Log.w(TAG, "couldn't pick the window up", it) }
            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS, HapticFeedbackConstants.FLAG_IGNORE_VIEW_SETTING)
            android.util.Log.i(TAG, "window picked up at ${xPos.toInt()},${yPos.toInt()}")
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
            syncCursor()
            android.util.Log.i(TAG, "window put down at ${xPos.toInt()},${yPos.toInt()}")
            move = Move.IDLE
            lead = -1
            lastEvent?.recycle(); lastEvent = null
        }

        // ------------------------------------------------------------------ Direct touch: long press, two fingers
        private fun prefs() = android.preference.PreferenceManager.getDefaultSharedPreferences(activity)
        private fun directMode() = prefs().getString("touchMode", "1") == "3"

        private fun directTouch(event: MotionEvent): Boolean {
            val action = event.actionMasked
            if (action == MotionEvent.ACTION_DOWN) {
                handler.removeCallbacks(longPress)
                direct = if (directMode()) Direct.ONE else Direct.PASS
                if (direct == Direct.ONE) {
                    startX = event.x; startY = event.y
                    remember(event)
                    if (prefs().getBoolean(LONG_PRESS_PREF, true)) handler.postDelayed(longPress, LONG_PRESS_MS)
                }
                return inner.dispatchTouchEvent(event)
            }
            val slop = density * SLOP_DP
            when (direct) {
                Direct.IDLE, Direct.PASS -> {
                    if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) direct = Direct.IDLE
                    return inner.dispatchTouchEvent(event)
                }
                Direct.ONE -> {
                    remember(event)
                    when (action) {
                        MotionEvent.ACTION_MOVE ->
                            if (Math.abs(event.x - startX) > slop || Math.abs(event.y - startY) > slop) handler.removeCallbacks(longPress)
                        MotionEvent.ACTION_POINTER_DOWN -> {
                            handler.removeCallbacks(longPress)
                            if (event.pointerCount == 2 && prefs().getBoolean(TWO_FINGER_PREF, true)) {
                                direct = Direct.TWO
                                twoDownAt = event.eventTime
                                twoX = centreX(event, 2); twoY = centreY(event, 2)
                            } else direct = Direct.PASS
                        }
                        MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> { handler.removeCallbacks(longPress); direct = Direct.IDLE }
                    }
                    return inner.dispatchTouchEvent(event)
                }
                Direct.TWO -> {
                    when (action) {
                        MotionEvent.ACTION_MOVE -> if (event.pointerCount >= 2 &&
                            (Math.abs(centreX(event, 2) - twoX) > slop || Math.abs(centreY(event, 2) - twoY) > slop)) {
                            // two fingers moving together: a scroll, no longer touches for the program
                            cancelInner(event)
                            direct = Direct.SCROLL
                            twoX = centreX(event, 2); twoY = centreY(event, 2)
                            return true
                        }
                        MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_UP -> {
                            val handled = inner.dispatchTouchEvent(event)
                            if (event.eventTime - twoDownAt <= TWO_TAP_MS) {
                                // a quick tap with two fingers: a right-click; the finger still down is the program's no more
                                cancelInner(event)
                                rightClickAt(twoX, twoY)
                                direct = if (action == MotionEvent.ACTION_UP) Direct.IDLE else Direct.EATING
                            } else {
                                // two fingers held, then lifted: just touches, left to the program
                                direct = if (action == MotionEvent.ACTION_UP) Direct.IDLE else Direct.PASS
                            }
                            return handled
                        }
                        MotionEvent.ACTION_POINTER_DOWN -> direct = Direct.PASS
                        MotionEvent.ACTION_CANCEL -> direct = Direct.IDLE
                    }
                    return inner.dispatchTouchEvent(event)
                }
                Direct.SCROLL -> {
                    when (action) {
                        MotionEvent.ACTION_MOVE -> if (event.pointerCount >= 2) {
                            val x = centreX(event, 2); val y = centreY(event, 2)
                            val view = runCatching { activity.lorieView }.getOrNull()
                            // as Simulated touchscreen scrolls: by how far the fingers moved, content following them
                            runCatching { view?.sendMouseWheelEvent(twoX - x, twoY - y) }
                            twoX = x; twoY = y
                        }
                        MotionEvent.ACTION_POINTER_UP -> if (event.pointerCount - 1 >= 2) {
                            // one of three lifted: carry on from where the remaining two are
                            twoX = centreX(event, 2); twoY = centreY(event, 2)
                        } else direct = Direct.EATING
                        MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> direct = Direct.IDLE
                    }
                    return true
                }
                Direct.EATING -> {
                    if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) direct = Direct.IDLE
                    return true
                }
            }
        }

        /** One finger held still: the program is told the touch is over, and a right-click goes where it is. */
        private fun rightClickHeld() {
            val event = lastEvent ?: return
            cancelInner(event)
            direct = Direct.EATING
            rightClickAt(startX, startY)
        }

        private fun rightClickAt(x: Float, y: Float) {
            val view = runCatching { activity.lorieView }.getOrNull() ?: return
            val at = toScreen(x, y) ?: return
            xPos = at[0]; yPos = at[1]
            runCatching {
                view.sendMouseEvent(xPos, yPos, InputStub.BUTTON_UNDEFINED, false, false)
                view.sendMouseEvent(0f, 0f, InputStub.BUTTON_RIGHT, true, true)
                view.sendMouseEvent(0f, 0f, InputStub.BUTTON_RIGHT, false, true)
            }.onFailure { android.util.Log.w(TAG, "couldn't right-click", it) }
            syncCursor()
            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
            android.util.Log.i(TAG, "right-click at ${xPos.toInt()},${yPos.toInt()}")
        }

        // ------------------------------------------------------------------ the X screen
        /** The X window's own idea of where the pointer is (Trackpad mode) follows what was sent. */
        private fun syncCursor() { runCatching { renderData()?.setCursorPosition(xPos, yPos) } }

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

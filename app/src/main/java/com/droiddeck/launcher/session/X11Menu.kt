package com.droiddeck.launcher.session

import android.app.Activity
import android.app.Dialog
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.util.TypedValue
import android.view.Gravity
import android.view.ViewGroup
import android.view.Window
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.io.File

/**
 * RossDesk: the menu a swipe in from the screen's edge opens over an X11 desktop (MATE, Xfce), as the same swipe does
 * in RossDesk's own window for KDE Plasma and LXQt. It lies along the left edge, full height: how touch works
 * (Trackpad, Simulated touchscreen, Direct touch - changed at once), the keyboard, the X window's own settings, and
 * Log Out and Quit to Android. The swipe is Android's Back gesture, which the X window hands to RossDesk
 * (com.termux.x11.RossDeskHooks, the "RossDesk menu" action).
 */
object X11Menu {
    private const val INK = 0xFFE8EEF6.toInt()
    private const val MUTED = 0xFF9FB0C6.toInt()
    private const val ACCENT = 0xFF4C8DFF.toInt()
    private const val SHEET = 0xFF0F1B2E.toInt()
    private const val ROW_ON = 0x384C8DFF

    private val TOUCH_MODES = listOf(
        "1" to ("Trackpad" to "Your finger moves the pointer; tap to click"),
        "2" to ("Simulated touchscreen" to "Tap where you want to click (sent as a mouse)"),
        "3" to ("Direct touch" to "Touch goes straight to the program, as on a phone"),
    )

    private var open: Dialog? = null

    private const val LONG_PRESS = "rossdeskLongPressRightClick"

    fun install(context: android.content.Context) {
        com.termux.x11.RossDeskHooks.longPressRightClick =
            android.preference.PreferenceManager.getDefaultSharedPreferences(context).getBoolean(LONG_PRESS, true)
        com.termux.x11.RossDeskHooks.menu = java.util.function.Consumer { activity -> activity.runOnUiThread { show(activity) } }
    }

    private fun show(activity: Activity) {
        if (activity.isFinishing) return
        open?.let { if (it.isShowing) { it.dismiss(); return } }
        val dp = { v: Int -> TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), activity.resources.displayMetrics).toInt() }
        val prefs = android.preference.PreferenceManager.getDefaultSharedPreferences(activity)
        val dialog = Dialog(activity)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)

        val list = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(22), dp(18), dp(22))
        }
        fun heading(text: String) = list.addView(TextView(activity).apply {
            this.text = text
            setTextColor(MUTED)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            isAllCaps = true
            letterSpacing = 0.06f
            setPadding(dp(6), dp(16), dp(6), dp(6))
        })
        fun row(title: String, note: String?, selected: Boolean = false, action: () -> Unit) = list.addView(LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(12), dp(14), dp(12))
            background = GradientDrawable().apply {
                cornerRadius = dp(10).toFloat()
                setColor(if (selected) ROW_ON else Color.TRANSPARENT)
                if (selected) setStroke(dp(2), ACCENT)
            }
            addView(TextView(activity).apply {
                text = if (selected) "✓  $title" else title
                setTextColor(INK)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
                if (selected) typeface = Typeface.DEFAULT_BOLD
            })
            if (note != null) addView(TextView(activity).apply {
                text = note
                setTextColor(MUTED)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            })
            isClickable = true
            setOnClickListener { dialog.dismiss(); action() }
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { bottomMargin = dp(4) }
        })

        list.addView(TextView(activity).apply {
            text = "RossDesk  ·  build " + com.droiddeck.launcher.BuildConfig.ROSSDESK_BUILD
            setTextColor(INK)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 22f)
            typeface = Typeface.DEFAULT_BOLD
            setPadding(dp(6), 0, dp(6), dp(4))
        })
        heading("Touch")
        val mode = prefs.getString("touchMode", "1")
        for ((value, label) in TOUCH_MODES) {
            row(label.first, label.second, selected = mode == value) {
                // Termux:X11 follows its settings as they change: the new way of touching works at once
                prefs.edit().putString("touchMode", value).apply()
            }
        }
        val longPress = prefs.getBoolean(LONG_PRESS, true)
        row(
            if (longPress) "Long press opens the menu: on" else "Long press opens the menu: off",
            "In Simulated touchscreen: a long press right-clicks; touch and move to drag",
            selected = longPress,
        ) {
            prefs.edit().putBoolean(LONG_PRESS, !longPress).apply()
            com.termux.x11.RossDeskHooks.longPressRightClick = !longPress
        }
        heading("Keyboard and screen")
        row("Show or hide the keyboard", null) {
            (activity as? com.termux.x11.MainActivity)?.toggleKeyboardVisibility()
        }
        row("X window settings", "Display size, mouse, keyboard, clipboard") {
            activity.startActivity(Intent(activity, com.termux.x11.LoriePreferences::class.java).setAction(Intent.ACTION_MAIN))
        }
        row("Refresh the desktop", "If it stops answering after you come back to it; open programs are kept") {
            X11Display.refresh(activity)
        }
        heading("Leave")
        row("Log Out", "Back to RossDesk's sign-in") { leave(activity, "signin") }
        row("Quit to Android", "Back to Android's home screen") { leave(activity, "android") }

        val sheet = ScrollView(activity).apply {
            addView(list)
            setBackgroundColor(SHEET)
        }
        dialog.setContentView(sheet)
        dialog.setCanceledOnTouchOutside(true)
        dialog.window?.apply {
            setBackgroundDrawable(ColorDrawable(SHEET))
            setGravity(Gravity.START or Gravity.TOP)
            setLayout(minOf(dp(340), activity.resources.displayMetrics.widthPixels), WindowManager.LayoutParams.MATCH_PARENT)
            setDimAmount(0.35f)
            addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
            attributes = attributes.apply { windowAnimations = android.R.style.Animation_Translucent }
        }
        dialog.setOnDismissListener { if (open === dialog) open = null }
        open = dialog
        dialog.show()
    }

    /**
     * Log Out or Quit to Android: the request is left beside the Android clipboard file, where rossdesk-x11 (in Linux)
     * looks for it every second and logs out of the desktop the way the desktop's own menu would.
     */
    private fun leave(activity: Activity, where: String) {
        runCatching {
            File(activity.filesDir, "session").mkdirs()
            // the choice itself, for when the session is stopped from the app before Linux writes it
            File(activity.filesDir, "session/rossdesk-leave").writeText(where + "\n")
            File(activity.filesDir, "session/rossdesk-leave-request").writeText(where + "\n")
        }.onFailure { android.util.Log.w("RossDeskX11", "could not ask the desktop to leave", it) }
        android.widget.Toast.makeText(activity, if (where == "android") "Quitting to Android…" else "Logging out…",
            android.widget.Toast.LENGTH_SHORT).show()
        X11Display.beginLeaving(activity)
    }
}

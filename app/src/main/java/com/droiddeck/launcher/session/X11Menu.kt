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

    const val X11_GPU = "rossdeskX11Gpu"

    // ---- the menu without the swipe: `rdmenu` in Linux, or RossDesk Menu in its applications menu (Jacob, Dec 2026)
    /** The X window in view, the one the menu opens over. */
    @Volatile private var shown: Activity? = null
    private var watcher: android.os.FileObserver? = null
    private const val ASK = "menu"

    private val RDMENU = """#!/bin/sh
# RossDesk: opens RossDesk's menu over this desktop (touch input, GPU, keyboard, the X window's settings, Log Out,
# Quit to Android), as the swipe in from the screen's edge does. Put on the panel as "RossDesk Menu".
mkdir -p /tmp/.rossdesk 2>/dev/null
f=/tmp/.rossdesk/menu.${'$'}${'$'}
: > "${'$'}f" && mv -f "${'$'}f" /tmp/.rossdesk/menu
"""

    private val RDMENU_DESKTOP = """[Desktop Entry]
Type=Application
Name=RossDesk Menu
GenericName=RossDesk settings
Comment=Touch input, GPU, keyboard, Log Out and Quit to Android, without the swipe
Exec=rdmenu
Icon=preferences-desktop
Terminal=false
Categories=Settings;System;
Keywords=rossdesk;menu;touch;gpu;keyboard;settings;
"""

    /**
     * Each time the X server starts: the `rdmenu` command and its menu entry put in Linux, and its /tmp/.rossdesk
     * watched; `rdmenu` leaves a file there and the menu opens over the X window, as if swiped.
     */
    fun prepare(root: File) {
        runCatching {
            val bin = File(root, "usr/local/bin/rdmenu")
            bin.parentFile?.mkdirs()
            if (!bin.isFile || bin.readText() != RDMENU) bin.writeText(RDMENU)
            bin.setReadable(true, false)
            bin.setExecutable(true, false)
            val entry = File(root, "usr/share/applications/rossdesk-menu.desktop")
            entry.parentFile?.mkdirs()
            if (!entry.isFile || entry.readText() != RDMENU_DESKTOP) entry.writeText(RDMENU_DESKTOP)
            entry.setReadable(true, false)
        }
        val dir = File(root, "tmp/.rossdesk")
        dir.mkdirs()
        dir.setWritable(true, false)
        dir.setReadable(true, false)
        dir.setExecutable(true, false)
        File(dir, ASK).delete()
        watcher?.stopWatching()
        val main = android.os.Handler(android.os.Looper.getMainLooper())
        @Suppress("DEPRECATION")
        val w = object : android.os.FileObserver(dir.path, MOVED_TO or CLOSE_WRITE or CREATE) {
            override fun onEvent(event: Int, path: String?) {
                if (path != ASK) return
                File(dir, ASK).delete()
                main.post { shown?.let { if (!it.isFinishing) show(it) } }
            }
        }
        w.startWatching()
        watcher = w
    }

    fun install(context: android.content.Context) {
        (context.applicationContext as? android.app.Application)?.registerActivityLifecycleCallbacks(
            object : android.app.Application.ActivityLifecycleCallbacks {
                override fun onActivityResumed(a: Activity) { if (a is com.termux.x11.MainActivity) shown = a }
                override fun onActivityPaused(a: Activity) { if (a === shown) shown = null }
                override fun onActivityDestroyed(a: Activity) { if (a === shown) shown = null }
                override fun onActivityCreated(a: Activity, b: android.os.Bundle?) {}
                override fun onActivityStarted(a: Activity) {}
                override fun onActivityStopped(a: Activity) {}
                override fun onActivitySaveInstanceState(a: Activity, b: android.os.Bundle) {}
            })
        com.termux.x11.RossDeskHooks.longPressRightClick =
            android.preference.PreferenceManager.getDefaultSharedPreferences(context).getBoolean(LONG_PRESS, true)
        com.termux.x11.RossDeskHooks.menu = java.util.function.Consumer { activity -> activity.runOnUiThread { show(activity) } }
    }

    private fun show(activity: Activity) {
        if (activity.isFinishing) return
        // a menu left from an X window that has since gone (its window no longer attached): forgotten, not closed,
        // since closing it then stopped RossDesk ("not attached to window manager")
        open?.let { prev ->
            if (prev.isShowing) {
                val ok = runCatching { prev.dismiss() }.isSuccess
                open = null
                if (ok && prev.ownerActivity === activity) return
            }
        }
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
            "In Simulated touchscreen and Direct touch: a long press right-clicks; touch and move to drag",
            selected = longPress,
        ) {
            prefs.edit().putBoolean(LONG_PRESS, !longPress).apply()
            com.termux.x11.RossDeskHooks.longPressRightClick = !longPress
        }
        // RossDesk: in Direct touch, two fingers as in Simulated touchscreen (X11WindowMove)
        val twoFinger = prefs.getBoolean(X11WindowMove.TWO_FINGER_PREF, true)
        row(
            if (twoFinger) "Two fingers in Direct touch: on" else "Two fingers in Direct touch: off",
            "Tap with two fingers to right-click; move two fingers to scroll. Off: programs get both touches (pinch to zoom)",
            selected = twoFinger,
        ) {
            prefs.edit().putBoolean(X11WindowMove.TWO_FINGER_PREF, !twoFinger).apply()
        }
        row("Move a window", "Rest four fingers on it for a quarter of a second, then drag (any touch mode)") {}
        // RossDesk: OpenGL on the GPU (zink) for Xfce and MATE, read by rossdesk-x11 at the next start (DD_X11_GPU)
        heading("Drawing")
        val gpu = prefs.getBoolean(X11_GPU, false)
        row(
            if (gpu) "GPU for programs: on" else "GPU for programs: off",
            "Xfce and MATE, from the next start. On: faster OpenGL; some programs (WordCraft, other Rust and GTK 4 ones) won't show. Off: software, everything shows",
            selected = gpu,
        ) {
            prefs.edit().putBoolean(X11_GPU, !gpu).commit()
            android.widget.Toast.makeText(activity,
                if (!gpu) "GPU on from the next start of Xfce or MATE" else "Software drawing from the next start",
                android.widget.Toast.LENGTH_LONG).show()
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
     * Log Out or Quit to Android. The app now ends the desktop itself (build 55): Linux is first asked to log out the
     * way the desktop's own menu would (rossdesk-x11 looks for the request beside the Android clipboard file every
     * second), so programs can close properly; if the desktop is still there 5 s later, the session is
     * stopped from here. Leaving only to Linux's check was unreliable: it was often missed, and the desktop simply
     * stayed. Where to go afterwards (sign-in or Android's home screen) is written where the session's end reads it,
     * so either way ends in the right place. Each step goes into the session log.
     */
    private fun leave(activity: Activity, where: String) {
        val dir = File(activity.filesDir, "session")
        note("${if (where == "android") "Quit to Android" else "Log Out"} chosen in RossDesk's menu")
        runCatching {
            dir.mkdirs()
            File(dir, "rossdesk-leave").writeText(where + "\n")
            File(dir, "rossdesk-leave-request").writeText(where + "\n")
        }.onFailure { android.util.Log.w("RossDeskX11", "could not leave the request", it) }
        android.widget.Toast.makeText(activity, if (where == "android") "Quitting to Android…" else "Logging out…",
            android.widget.Toast.LENGTH_SHORT).show()
        // keeps Linux awake to act on it, stops the X window being brought back while the desktop ends, and stops
        // the session from the app if the desktop is still running 5 s later
        X11Display.beginLeaving(activity)
    }


    /** Into Android's log and the session log, so a session log shows how leaving went. */
    private fun note(message: String) {
        X11Display.log(message)
        runCatching {
            SessionState.logFile?.appendText("== RossDesk menu: $message\n")
        }
    }
}

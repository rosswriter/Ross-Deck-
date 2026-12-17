package com.droiddeck.launcher.session

import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.droiddeck.launcher.core.SessionPart
import com.droiddeck.launcher.runtime.LinuxRuntime
import java.io.File

/**
 * RossDesk: the X server the X11 desktops (MATE, Xfce) run on. It is Termux:X11's (GPL-3, built from
 * tools/x11/lorie.env into app/libs/lorie.aar): the server itself runs in its own process, started with app_process
 * from RossDesk's APK, and draws into its own window, Termux:X11's activity ("RossDesk X11"). Linux finds it as
 * display :0, its socket in the Linux /tmp (/tmp/.X11-unix/X0), and the desktop is started there by
 * /usr/local/bin/rossdesk-x11.
 */
object X11Display {
    private const val TAG = "RossDeskX11"
    const val DISPLAY = 0

    /** True from the X server's start until the session stops: the X window is the session's window. */
    @Volatile
    var active = false
        private set

    internal fun setActive(on: Boolean) {
        active = on
        leaving = false
    }

    /** True from the menu's Log Out or Quit to Android until the session stops: the X window isn't brought back. */
    @Volatile
    var leaving = false
        private set

    private val main by lazy { Handler(Looper.getMainLooper()) }

    /**
     * Log Out or Quit to Android was chosen. Linux is kept awake to act on it, the X window is no longer brought
     * forward (the session's window, coming to the front as the desktop ends, would otherwise reopen it and leave you
     * in the desktop), and a desktop still running a few seconds later is stopped from here.
     */
    fun beginLeaving(context: Context) {
        val app = context.applicationContext
        val session = SessionState.sessionId
        leaving = true
        log("leaving the desktop (menu)")
        wake(app)
        main.postDelayed({ if (leaving) wake(app) }, 1000)
        main.postDelayed({
            if (leaving && SessionState.running && SessionState.sessionId == session) {
                log("the desktop is still running ${LEAVE_GRACE_MS / 1000} s after the menu's choice; stopping the session")
                runCatching { SessionState.logFile?.appendText("== RossDesk menu: the desktop was still running ${LEAVE_GRACE_MS / 1000} s later; ending the session from the app\n") }
                SessionService.stop(app)
            }
        }, LEAVE_GRACE_MS)
    }

    private const val LEAVE_GRACE_MS = 5000L

    /** The X window while it is open. */
    @Volatile
    private var window: java.lang.ref.WeakReference<android.app.Activity>? = null

    /**
     * Closes the X window and its task. When the desktop ends (Log Out, Quit to Android) the X window is still in
     * front, in a task of its own; left open, Android kept it on top, the sign-in screen or Android's home screen
     * opened behind it, and the last picture of the desktop stayed on screen. (Termux:X11's own stop broadcast isn't
     * handled by this version of it.)
     */
    internal fun close() {
        val activity = window?.get() ?: return
        log("closing the X window")
        activity.runOnUiThread { runCatching { if (!activity.isFinishing) activity.finishAndRemoveTask() } }
    }

    /** Brings the X window forward (it is a task of its own). */
    @JvmStatic
    fun open(context: Context) {
        if (!active || leaving) return
        runCatching {
            context.startActivity(
                Intent(context, com.termux.x11.MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT),
            )
        }.onFailure { Log.w(TAG, "could not open the X window", it) }
    }

    /**
     * Termux:X11's settings, the first time only: on a large screen the X screen is half the tablet's resolution
     * (everything twice the size, and a quarter of the pixels to draw in software); no extra-keys bar under it, since
     * a keyboard is the usual way here. What you change in its settings later is kept.
     */
    fun settleDefaults(context: Context) {
        val prefs = android.preference.PreferenceManager.getDefaultSharedPreferences(context)
        if (prefs.getBoolean("rossdeskX11Defaults", false)) return
        val metrics = context.resources.displayMetrics
        val big = maxOf(metrics.widthPixels, metrics.heightPixels) >= 2200
        prefs.edit()
            .putString("displayResolutionMode", if (big) "scaled" else "native")
            .putInt("displayScale", if (big) 200 else 100)
            .putBoolean("showAdditionalKbd", false)
            .putBoolean("additionalKbdVisible", false)
            .putBoolean("fullscreen", true)
            .putBoolean("rossdeskX11Defaults", true)
            .apply()
    }

    internal fun log(message: String) = Log.i(TAG, message)

    /** Wakes Linux if it is paused (the X11 desktop must run whenever its window is there). */
    fun wake(context: Context) {
        if (!active || !SessionState.running) return
        if (SessionState.suspended) log("waking Linux for the X window")
        SessionService.resume(context)
    }

    /**
     * Refresh the desktop (RossDesk's menu): wakes Linux and opens the X window afresh, which hands the X server a new
     * surface to draw on. Open programs are kept.
     */
    fun refresh(activity: android.app.Activity) {
        log("refresh requested (Linux ${if (SessionState.suspended) "paused" else "running"})")
        wake(activity)
        activity.recreate()
    }

    /**
     * The session pauses Linux (stops its programs) when its window goes out of view. For an X11 desktop that window
     * is the X window, so its coming and going is told to the session; without this, Linux was paused the moment the
     * X window opened over the session's own, and the X screen stayed black.
     */
    fun watch(app: android.app.Application) {
        X11Menu.install(app)
        app.registerActivityLifecycleCallbacks(object : android.app.Application.ActivityLifecycleCallbacks {
            override fun onActivityStarted(activity: android.app.Activity) {
                if (activity !is com.termux.x11.MainActivity) return
                log("X window shown (Linux ${if (SessionState.suspended) "paused" else "running"})")
                SessionService.setX11WindowVisible(activity, true)
                // Coming back to the desktop wakes Linux, whatever paused it while the window was away (the screen
                // going off, a pause still finishing), and checks again shortly after
                wake(activity)
                android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({ if (SessionState.suspended) wake(activity) }, 1500)
            }
            override fun onActivityStopped(activity: android.app.Activity) {
                if (activity is com.termux.x11.MainActivity && !activity.isChangingConfigurations) {
                    log("X window hidden")
                    SessionService.setX11WindowVisible(activity, false)
                }
            }
            override fun onActivityCreated(activity: android.app.Activity, state: android.os.Bundle?) {
                if (activity !is com.termux.x11.MainActivity) return
                // a desktop already over (the window restored by Android afterwards) has nothing to show
                if (!active) { log("X window opened with no desktop running; closing it"); activity.finishAndRemoveTask(); return }
                window = java.lang.ref.WeakReference(activity)
            }
            override fun onActivityResumed(activity: android.app.Activity) {
                // four fingers held still pick a window up and move it
                if (activity is com.termux.x11.MainActivity) X11WindowMove.attach(activity)
            }
            override fun onActivityPaused(activity: android.app.Activity) {}
            override fun onActivitySaveInstanceState(activity: android.app.Activity, state: android.os.Bundle) {}
            override fun onActivityDestroyed(activity: android.app.Activity) {
                if (window?.get() === activity) window = null
            }
        })
    }
}

/** The X server for one session: started with the session's other parts, stopped with them. */
class X11DisplayComponent(private val logFile: File) : SessionPart() {
    private var process: Process? = null
    private val main = Handler(Looper.getMainLooper())

    override fun start() {
        val ctx = app()
        X11Display.settleDefaults(ctx)
        val root = LinuxRuntime.rootDir(ctx)
        val tmp = File(root, "tmp")
        val sockets = File(tmp, ".X11-unix")
        sockets.mkdirs()
        X11Menu.prepare(root)                       // `rdmenu`: the menu without the swipe
        tmp.setWritable(true, false)
        sockets.setWritable(true, false)
        // what an earlier X server left behind would stop this one
        File(sockets, "X${X11Display.DISPLAY}").delete()
        File(tmp, ".X${X11Display.DISPLAY}-lock").delete()

        val info = ctx.applicationInfo
        val lib = File(info.nativeLibraryDir, "libXlorie.so")
        val builder = ProcessBuilder(
            "/system/bin/app_process", "-Xmx256M", "/", "com.termux.x11.CmdEntryPoint",
            ":${X11Display.DISPLAY}", "-ac",
        )
        val env = builder.environment()
        env.remove("LD_PRELOAD")
        env["CLASSPATH"] = info.sourceDir
        env["TMPDIR"] = tmp.path
        env["ROSSDESK_X11_PACKAGE"] = ctx.packageName
        env["ROSSDESK_X11_LIB"] = lib.path
        env["LD_LIBRARY_PATH"] = info.nativeLibraryDir
        File(root, "usr/share/X11/xkb").takeIf { it.isDirectory }?.let { env["XKB_CONFIG_ROOT"] = it.path }
        builder.redirectErrorStream(true)
        logFile.parentFile?.mkdirs()
        builder.redirectOutput(ProcessBuilder.Redirect.appendTo(logFile))
        runCatching { logFile.appendText("== RossDesk X server: display :${X11Display.DISPLAY}, sockets in ${sockets.path}\n") }
        val started = builder.start()
        process = started
        X11Display.setActive(true)
        X11Display.log("X server started for display :${X11Display.DISPLAY} (${lib.path}, exists ${lib.isFile})")
        main.post { X11Display.open(ctx) }
        // The session's own (Wayland) screen waits for a first picture that never comes from an X desktop: the X
        // server's socket stands for it.
        Thread({
            val socket = File(sockets, "X${X11Display.DISPLAY}")
            for (i in 0 until 300) {
                if (socket.exists()) {
                    X11Display.log("X server ready")
                    SessionEvents.firstFrame()
                    return@Thread
                }
                if (!started.isAlive) {
                    X11Display.log("X server ended before it was ready (${started.exitValue()})")
                    return@Thread
                }
                Thread.sleep(100)
            }
            X11Display.log("X server not ready after 30 s")
        }, "x11-ready").start()
    }

    override fun stop() {
        X11Display.setActive(false)
        X11Display.close()
        val ctx = app()
        runCatching {
            ctx.sendBroadcast(Intent(com.termux.x11.MainActivity.ACTION_STOP).setPackage(ctx.packageName))
        }
        process?.let { p ->
            p.destroy()
            Thread({
                runCatching { if (!p.waitFor(3, java.util.concurrent.TimeUnit.SECONDS)) p.destroyForcibly() }
            }, "x11-stop").start()
        }
        process = null
        X11Display.log("X server stopped")
    }
}

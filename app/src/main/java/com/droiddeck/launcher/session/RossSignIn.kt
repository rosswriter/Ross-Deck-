package com.droiddeck.launcher.session

import android.content.Context
import java.security.MessageDigest
import java.security.SecureRandom

/**
 * RossDesk: the sign-in screen's settings. The name is the Linux user the app's own uid is called in /etc/passwd
 * (DroidDeck calls it root) and whose home, /home/NAME, the desktop runs in; the desktop is KDE Plasma or LXQt, or MATE,
 * Xfce, Cinnamon or IceWM on RossDesk's X server. The
 * password, when one is set, only guards the sign-in screen; Linux itself has none (sudo works as before).
 */
object RossSignIn {
    const val PLASMA = "plasma"
    const val LXQT = "lxqt"
    const val MATE = "mate"
    const val XFCE = "xfce"
    /** Cinnamon on the X server ("cinnamon" alone, from an early Xwayland attempt, still means Plasma). */
    const val CINNAMON = "cinnamon-x11"
    /** IceWM: a very fast, plain window manager with a taskbar, and Nitrogen to choose the wallpaper. */
    const val ICEWM = "icewm"
    private val DESKTOPS = setOf(PLASMA, LXQT, MATE, XFCE, CINNAMON, ICEWM)
    /** The desktops on RossDesk's own X server (Termux:X11's) rather than on its Wayland display. */
    private val X11_DESKTOPS = setOf(MATE, XFCE, CINNAMON, ICEWM)

    fun isX11(desktop: String): Boolean = desktop in X11_DESKTOPS

    /** Text size on the X11 desktops: as set in the desktop itself, or 120 or 144 dpi at every start. */
    const val TEXT_DESKTOP = "desktop"
    const val TEXT_LARGE = "large"
    const val TEXT_XLARGE = "xlarge"
    const val DEFAULT_USER = "jacob"

    private fun prefs(context: Context) = context.getSharedPreferences("rossdesk_signin", Context.MODE_PRIVATE)

    private val NAME = Regex("[a-z_][a-z0-9_-]{0,31}")

    fun validName(name: String): Boolean = name == "root" || NAME.matches(name)

    fun user(context: Context): String =
        prefs(context).getString("user", null)?.takeIf { validName(it) } ?: DEFAULT_USER

    /** The name in /etc/passwd and the name the desktop is given: root keeps DroidDeck's own way. */
    @JvmStatic
    fun linuxUser(context: Context): String = user(context)

    @JvmStatic
    fun linuxHome(context: Context): String = user(context).let { if (it == "root") "/root" else "/home/$it" }

    fun desktop(context: Context): String =
        // Cinnamon, tried and dropped, now means Plasma
        prefs(context).getString("desktop", PLASMA)?.takeIf { it in DESKTOPS } ?: PLASMA

    @JvmStatic
    fun x11(context: Context): Boolean = desktop(context) in X11_DESKTOPS

    /**
     * Whether a desktop is already installed in Linux, by the programs rossdesk-x11 (and droiddeck-desktop for LXQt)
     * check for. Plasma comes with Linux. Links are counted as they are, not followed: they point inside Linux.
     */
    fun installed(context: Context, desktop: String): Boolean {
        val root = com.droiddeck.launcher.runtime.LinuxRuntime.rootDir(context)
        fun has(vararg programs: String) = programs.all { name ->
            listOf("usr/bin", "bin", "usr/local/bin").any { dir ->
                runCatching { java.nio.file.Files.exists(java.io.File(root, "$dir/$name").toPath(), java.nio.file.LinkOption.NOFOLLOW_LINKS) }
                    .getOrDefault(false)
            }
        }
        return when (desktop) {
            MATE -> has("mate-session", "marco", "mate-panel")
            XFCE -> has("xfce4-session", "xfwm4", "xfce4-panel")
            CINNAMON -> has("cinnamon-session", "cinnamon")
            ICEWM -> has("icewm-session", "icewm")
            LXQT -> has("labwc", "lxqt-panel")
            else -> true
        }
    }

    fun textSize(context: Context): String =
        prefs(context).getString("textSize", TEXT_DESKTOP)?.takeIf { it in setOf(TEXT_DESKTOP, TEXT_LARGE, TEXT_XLARGE) } ?: TEXT_DESKTOP

    fun setTextSize(context: Context, size: String) {
        prefs(context).edit().putString("textSize", size).apply()
    }

    /** The dpi rossdesk-x11 sets, or null to leave the desktop's own. */
    @JvmStatic
    fun x11Dpi(context: Context): Int? = when (textSize(context)) {
        TEXT_LARGE -> 120
        TEXT_XLARGE -> 144
        else -> null
    }

    fun showAtStart(context: Context): Boolean = prefs(context).getBoolean("showAtStart", true)

    /** In a window (the tablet's desktop or split-screen mode), keep Android's caption with its window buttons. */
    fun windowButtons(context: Context): Boolean = prefs(context).getBoolean("windowButtons", true)

    fun setWindowButtons(context: Context, on: Boolean) {
        prefs(context).edit().putBoolean("windowButtons", on).apply()
    }

    fun save(context: Context, user: String, desktop: String, showAtStart: Boolean) {
        prefs(context).edit()
            .putString("user", user)
            .putString("desktop", if (desktop in DESKTOPS) desktop else PLASMA)
            .putBoolean("showAtStart", showAtStart)
            .apply()
    }

    fun hasPassword(context: Context): Boolean = !prefs(context).getString("hash", null).isNullOrEmpty()

    fun checkPassword(context: Context, password: String): Boolean {
        val p = prefs(context)
        val hash = p.getString("hash", null)
        if (hash.isNullOrEmpty()) return true
        return hash == digest(p.getString("salt", "") ?: "", password)
    }

    /**
     * "Remember the password on this tablet": once the right password has been typed with this ticked, Enter alone
     * signs in. Only the choice is kept, never the password; setting a new password forgets it.
     */
    fun passwordRemembered(context: Context): Boolean = hasPassword(context) && prefs(context).getBoolean("rememberPassword", false)

    fun setPasswordRemembered(context: Context, on: Boolean) {
        prefs(context).edit().putBoolean("rememberPassword", on).apply()
    }

    /** An empty [password] removes it (and a remembered one is forgotten). */
    fun setPassword(context: Context, password: String) {
        val edit = prefs(context).edit().putBoolean("rememberPassword", false)
        if (password.isEmpty()) {
            edit.remove("hash").remove("salt")
        } else {
            val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
            edit.putString("salt", salt).putString("hash", digest(salt, password))
        }
        edit.apply()
    }

    private fun digest(salt: String, password: String): String =
        MessageDigest.getInstance("SHA-256").digest((salt + password).toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
}

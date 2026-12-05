package com.droiddeck.launcher.session

import android.content.Context
import java.security.MessageDigest
import java.security.SecureRandom

/**
 * RossDesk: the sign-in screen's settings. The name is the Linux user the app's own uid is called in /etc/passwd
 * (DroidDeck calls it root) and whose home, /home/NAME, the desktop runs in; the desktop is KDE Plasma or LXQt, or MATE or
 * Xfce on RossDesk's X server. The
 * password, when one is set, only guards the sign-in screen; Linux itself has none (sudo works as before).
 */
object RossSignIn {
    const val PLASMA = "plasma"
    const val LXQT = "lxqt"
    const val MATE = "mate"
    const val XFCE = "xfce"
    private val DESKTOPS = setOf(PLASMA, LXQT, MATE, XFCE)
    /** The desktops on RossDesk's own X server (Termux:X11's) rather than on its Wayland display. */
    private val X11_DESKTOPS = setOf(MATE, XFCE)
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

    /** An empty [password] removes it. */
    fun setPassword(context: Context, password: String) {
        val edit = prefs(context).edit()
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

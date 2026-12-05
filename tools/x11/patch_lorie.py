#!/usr/bin/env python3
"""RossDesk: adapts Termux:X11's X server library ("lorie", GPL-3) to run inside RossDesk.

Run from the root of a termux-x11 checkout (the commit in tools/x11/lorie.env). The library is then built on its own
(.github/workflows/x11-lorie.yml) and RossDesk takes the .aar it makes (app/libs/lorie.aar).

What changes:
  - the X server, started with app_process from RossDesk's own APK, announces itself to the package named in
    ROSSDESK_X11_PACKAGE (RossDesk is renamed after it is built, so the name can't be fixed at build time), and loads
    its native code from ROSSDESK_X11_LIB (RossDesk unpacks native libraries; Termux:X11 reads them from the APK);
  - the preferences are the host app's own, whatever its name;
  - the X display isn't a second app in the launcher, isn't Android's home screen, and its settings aren't the
    host's "app settings"; it is called "RossDesk X11";
  - the Application class is left to the host (RossDesk's App extends LorieApp);
  - native code for ARM64 only, as RossDesk ships.
"""
import pathlib
import re
import sys

root = pathlib.Path(".")
java = root / "lorie/src/main/java/com/termux/x11"


def edit(path, old, new, count=1):
    p = root / path if not isinstance(path, pathlib.Path) else path
    text = p.read_text()
    n = text.count(old)
    if n != count:
        sys.exit("patch_lorie: %s: expected %d of %r, found %d" % (p, count, old[:60], n))
    p.write_text(text.replace(old, new))


def regex(path, pattern, new, flags=re.S):
    p = root / path
    text, n = re.subn(pattern, new, p.read_text(), flags=flags)
    if n != 1:
        sys.exit("patch_lorie: %s: expected one match of %r, found %d" % (p, pattern[:60], n))
    p.write_text(text)


# ---- the package the X server announces itself to, and its native library
edit(java / "CmdEntryPoint.java", "intent.setPackage(BuildConfig.APPLICATION_ID);",
     "intent.setPackage(targetPackage());")
edit(java / "CmdEntryPoint.java", "    private static void initEntryPoint() {\n        ctx = createContext();\n",
     "    /** RossDesk: the app this X server belongs to (RossDesk is renamed after it is built). */\n"
     "    static String targetPackage() {\n"
     "        String p = System.getenv(\"ROSSDESK_X11_PACKAGE\");\n"
     "        return p != null && !p.isEmpty() ? p : BuildConfig.APPLICATION_ID;\n"
     "    }\n\n"
     "    private static void initEntryPoint() {\n        ctx = createContext();\n"
     "        // RossDesk: its native libraries are unpacked on installation, so the library is named outright\n"
     "        String own = System.getenv(\"ROSSDESK_X11_LIB\");\n"
     "        if (own != null && new java.io.File(own).isFile()) {\n"
     "            try {\n"
     "                System.load(own);\n"
     "                return;\n"
     "            } catch (Throwable e) {\n"
     "                Log.e(\"CmdEntryPoint\", \"Failed to load \" + own, e);\n"
     "            }\n"
     "        }\n")
edit(java / "LoriePreferences.java", "i.setPackage(BuildConfig.APPLICATION_ID);", "i.setPackage(CmdEntryPoint.targetPackage());")
edit(java / "LorieApp.java", "if (!BuildConfig.APPLICATION_ID.equals(getPackageName())) {",
     "if (false) { // RossDesk: its own preferences, whatever the app is called")

edit(java / "LorieApp.java", '.setContentTitle("Termux:X11")', '.setContentTitle("RossDesk X11")')

# ---- the manifest
m = "lorie/src/main/AndroidManifest.xml"
edit(m, '        android:name=".LorieApp"\n        android:allowBackup="false"\n', "")
regex(m, r'\s*<intent-filter>\s*<action android:name="android.intent.action.MAIN" />\s*'
         r'<category android:name="android.intent.category.LAUNCHER" />\s*</intent-filter>', "")
regex(m, r'\s*<intent-filter>\s*<category android:name="android.intent.category.SECONDARY_HOME" />\s*</intent-filter>', "")
regex(m, r'\s*<meta-data android:name="android.app.shortcuts" android:resource="@xml/lorie_shortcuts" />', "")
regex(m, r'\s*<intent-filter>\s*<action android:name="android.intent.action.APPLICATION_PREFERENCES" />\s*'
         r'<action android:name="android.intent.action.MAIN" />\s*</intent-filter>', "")
edit(m, 'android:label="Termux:X11 KeyInterceptor"', 'android:label="RossDesk X11 keyboard"')
edit("lorie/src/main/res/values/strings.xml", '<!ENTITY TERMUX_X11_APP_NAME "Termux:X11">',
     '<!ENTITY TERMUX_X11_APP_NAME "RossDesk X11">')

# ---- the edge swipe (Android's Back gesture) opens RossDesk's menu, as the swipe does in RossDesk's own window
(java / "RossDeskHooks.java").write_text("""package com.termux.x11;

/** RossDesk: what RossDesk adds to the X window, set by RossDesk when it starts. */
public final class RossDeskHooks {
    /** Opens RossDesk's menu over the X window (touch mode, keyboard, settings, Log Out, Quit to Android). */
    public static volatile java.util.function.Consumer<android.app.Activity> menu;

    /** In Simulated touchscreen, a one-finger long press is a right-click (a touch-and-move still drags). */
    public static volatile boolean longPressRightClick = true;

    private RossDeskHooks() {}
}
""")
edit(java / "input/TouchInputHandler.java",
     '            case "toggle soft keyboard": return (key, down) -> { if (down) mActivity.toggleKeyboardVisibility(); };\n',
     '            case "RossDesk menu": return (key, down) -> { if (down && com.termux.x11.RossDeskHooks.menu != null) com.termux.x11.RossDeskHooks.menu.accept(mActivity); };\n'
     '            case "toggle soft keyboard": return (key, down) -> { if (down) mActivity.toggleKeyboardVisibility(); };\n')
edit("lorie/src/main/res/values/arrays.xml",
     '    <string-array name="userActionsValues">\n        <item>no action</item>\n',
     '    <string-array name="userActionsValues">\n        <item>no action</item>\n        <item>RossDesk menu</item>\n')
edit("lorie/src/main/res/xml/preferences.xml",
     '<ListPreference app:key="backButtonAction" app:defaultValue="toggle soft keyboard"',
     '<ListPreference app:key="backButtonAction" app:defaultValue="RossDesk menu"')

# ---- a long press right-clicks (opens the menu) in Simulated touchscreen, as on a phone
edit(java / "input/TouchInputHandler.java",
     "                moveCursorToScreenPoint(x, y);\n            }\n\n            if (mInputStrategy.onPressAndHold(button, false))\n",
     "                moveCursorToScreenPoint(x, y);\n            }\n\n"
     "            // RossDesk: in Simulated touchscreen a one-finger long press right-clicks; dragging is touch-and-move\n"
     "            if (pointerCount == 1 && com.termux.x11.RossDeskHooks.longPressRightClick\n"
     "                    && mInputStrategy instanceof InputStrategyInterface.SimulatedTouchInputStrategy) {\n"
     "                mInputStrategy.onTap(InputStub.BUTTON_RIGHT);\n"
     "                return;\n"
     "            }\n\n"
     "            if (mInputStrategy.onPressAndHold(button, false))\n")

# ---- ARM64 only
edit("lorie/build.gradle", "        consumerProguardFiles 'proguard-rules.pro'\n",
     "        consumerProguardFiles 'proguard-rules.pro'\n        ndk { abiFilters 'arm64-v8a' }\n")
print("patch_lorie: done")

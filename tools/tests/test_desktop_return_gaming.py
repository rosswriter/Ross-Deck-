"""RossDesk: leaving the desktop never starts Steam; its shortcut is "Leave the Desktop", a plain log-out."""
import os
import re
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "tools/linuxfs/desktop"
SCRIPT = (DESKTOP / "droiddeck-desktop").read_text()
ENTRY = (DESKTOP / "droiddeck-return-gaming.desktop").read_text()


class DesktopLeaveTest(unittest.TestCase):
    def session(self, rc=0, bottom=False, asked_for_steam=False):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp, "run")
            launched = Path(tmp, "launched")
            plasma = Path(tmp, "plasma")
            plasma.write_text("#!/bin/sh\nexit %d\n" % rc)
            plasma.chmod(0o755)
            steam = Path(tmp, "steam-launch")
            steam.write_text('#!/bin/sh\necho "$*" > %s\n' % launched)
            steam.chmod(0o755)
            tail = SCRIPT[SCRIPT.index("return_gaming="):]
            tail = tail.replace("dbus-run-session -- startplasma-wayland", str(plasma))
            tail = tail.replace("/usr/local/bin/droiddeck-pipewire stop", ":")
            tail = tail.replace("/usr/local/bin/droiddeck-steam-launch", str(steam))
            tail = tail.replace("/run/droiddeck", str(run))
            env = {k: v for k, v in os.environ.items() if k != "DD_BOTTOM_DESKTOP"}
            if bottom:
                env["DD_BOTTOM_DESKTOP"] = "1"
            run.mkdir()
            if asked_for_steam:
                (run / "return-gaming").write_text("")
            status = subprocess.run(["sh", "-c", tail], env=env, capture_output=True, text=True).returncode
            return status, launched.read_text().strip() if launched.exists() else None, (run / "return-gaming").exists()

    def test_leaving_never_opens_steam(self):
        self.assertEqual(self.session(), (0, None, False))
        # even a request left by DroidDeck's old "Return to Gaming Mode"
        self.assertEqual(self.session(asked_for_steam=True), (0, None, False))

    def test_a_failed_session_and_the_bottom_desktop_never_open_steam(self):
        self.assertEqual(self.session(rc=1)[:2], (1, None))
        self.assertEqual(self.session(bottom=True)[:2], (0, None))

    def test_the_script_has_no_steam_restart(self):
        tail = SCRIPT[SCRIPT.index("return_gaming="):]
        self.assertNotIn("bigpicture", tail)
        self.assertNotIn("droiddeck-steam-launch", tail)

    def test_log_out_and_quit_to_android(self):
        self.assertIn("Name=Log Out", ENTRY)
        self.assertEqual(re.search(r"^Exec=(.*)$", ENTRY, re.M).group(1), "/usr/local/bin/rossdesk-leave signin")
        self.assertNotIn("return-gaming", ENTRY)
        quit_entry = (DESKTOP / "rossdesk-quit.desktop").read_text()
        self.assertIn("Name=Quit to Android", quit_entry)
        self.assertEqual(re.search(r"^Exec=(.*)$", quit_entry, re.M).group(1), "/usr/local/bin/rossdesk-leave android")
        leave = (DESKTOP / "rossdesk-leave").read_text()
        self.assertIn("labwc --exit", leave)
        self.assertIn("xfce4-session-logout --logout --fast", leave)
        call = shlex.split(leave.strip().splitlines()[-1])
        self.assertEqual(call[:2], ["exec", "dbus-send"])
        self.assertIn("org.kde.Shutdown.logout", call)

    def test_leave_records_the_choice_for_the_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp, "bin")
            bin_dir.mkdir()
            Path(bin_dir, "dbus-send").write_text("#!/bin/sh\nexit 0\n")
            Path(bin_dir, "dbus-send").chmod(0o755)
            env = dict(os.environ, DD_ANDROID_CLIPBOARD=str(Path(tmp, "android-clipboard")),
                       PATH=str(bin_dir) + ":" + os.environ["PATH"], XDG_CURRENT_DESKTOP="KDE")
            for arg, expect in [("android", "android"), ("signin", "signin"), ("nonsense", "signin")]:
                subprocess.run(["sh", str(DESKTOP / "rossdesk-leave"), arg], env=env, check=True)
                self.assertEqual(Path(tmp, "rossdesk-leave").read_text().strip(), expect)
        app = (ROOT / "app/src/main/java/com/droiddeck/launcher/SessionActivity.kt").read_text()
        self.assertIn('"session/rossdesk-leave"', app)
        self.assertIn('if (choice == "android") leaveToAndroidHome() else backToSignIn()', app)

    def test_the_desktop_gets_leave_not_return_or_steam(self):
        self.assertIn('rm -f "$desktop_dir/Return.desktop"', SCRIPT)
        self.assertIn('"$desktop_dir/Leave.desktop"', SCRIPT)
        self.assertIn('"$desktop_dir/Quit.desktop"', SCRIPT)
        self.assertNotIn('"$desktop_dir/Return.desktop" 2>/dev/null', SCRIPT)

    def test_the_app_ships_the_shortcut_with_the_script(self):
        source = (ROOT / "app/src/main/java/com/droiddeck/launcher/session/SessionFiles.kt").read_text()
        self.assertIn('"usr/share/applications/droiddeck-return-gaming.desktop" to '
                      '"usr/share/applications/droiddeck-return-gaming.desktop"', source)
        self.assertIn("droiddeck-return-gaming.desktop", (ROOT / "tools/release/check_session_assets.py").read_text())


if __name__ == "__main__":
    unittest.main()

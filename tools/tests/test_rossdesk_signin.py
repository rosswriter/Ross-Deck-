"""RossDesk: signing in as a named user with a home of its own, and the choice of KDE Plasma or LXQt."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "tools/linuxfs/desktop"
SCRIPT = (DESKTOP / "droiddeck-desktop").read_text()
ACCOUNT = DESKTOP / "rossdesk-account"


class AccountTest(unittest.TestCase):
    def run_account(self, top, user):
        env = dict(os.environ, ROSSDESK_ROOT=str(top))
        return subprocess.run(["bash", str(ACCOUNT), user], env=env, capture_output=True, text=True)

    def test_a_new_home_starts_from_skel_and_copies_root_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp)
            (top / "etc/skel").mkdir(parents=True)
            (top / "etc/skel/.bashrc").write_text("skel\n")
            (top / "root/Documents").mkdir(parents=True)
            (top / "root/Documents/novel.docx").write_text("words")
            (top / "root/Desktop").mkdir(parents=True)
            (top / "root/Desktop/Return.desktop").write_text("old")
            r = self.run_account(top, "jacob")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "/home/jacob")
            home = top / "home/jacob"
            self.assertEqual((home / ".bashrc").read_text(), "skel\n")
            self.assertEqual((home / "Documents/novel.docx").read_text(), "words")
            self.assertTrue((top / "root/Documents/novel.docx").exists())  # copied, not moved
            self.assertFalse((home / "Desktop/Return.desktop").exists())

    def test_it_copies_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp)
            (top / "root/Documents").mkdir(parents=True)
            self.run_account(top, "jacob")
            (top / "root/Documents/later.txt").write_text("x")
            self.run_account(top, "jacob")
            self.assertFalse((top / "home/jacob/Documents/later.txt").exists())

    def test_bad_names_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ["root", "Jacob", "two words", "9lives", "../etc", ""]:
                self.assertNotEqual(self.run_account(Path(tmp), name).returncode, 0, name)
                self.assertFalse((Path(tmp) / "home").exists(), name)


class AndroidPlacesTest(unittest.TestCase):
    def test_storage_link_and_places_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp)
            for d in ["Storage/Documents", "Storage/Download", "home/.config/gtk-3.0"]:
                (top / d).mkdir(parents=True)
            (top / "home/.config/gtk-3.0/bookmarks").write_text("file:///work Work\n")
            env = dict(os.environ, HOME=str(top / "home"), XDG_DATA_HOME=str(top / "home/.local/share"),
                       XDG_CONFIG_HOME=str(top / "home/.config"), ROSSDESK_STORAGE=str(top / "Storage"),
                       ROSSDESK_BOOKMARKS=str(ROOT / "tools/linuxfs/overlay/usr/local/bin/droiddeck-desktop-bookmarks"))
            for _ in range(2):
                subprocess.run(["python3", str(DESKTOP / "rossdesk-android-places")], env=env, check=True)
            self.assertEqual(os.readlink(top / "home/Storage"), str(top / "Storage"))
            marks = (top / "home/.config/gtk-3.0/bookmarks").read_text().splitlines()
            self.assertEqual(marks[0], "file:///work Work")
            self.assertEqual(len(marks), 4)
            places = (top / "home/.local/share/user-places.xbel").read_text()
            self.assertEqual(places.count("<title>Tablet Documents</title>"), 1)


class DesktopChoiceTest(unittest.TestCase):
    def test_the_script_switches_home_for_a_named_user(self):
        self.assertIn('login_user=${DD_LOGIN_USER:-root}', SCRIPT)
        self.assertIn('export HOME=$login_home USER=$login_user LOGNAME=$login_user', SCRIPT)
        # before anything uses $HOME
        self.assertLess(SCRIPT.index("rossdesk-account"), SCRIPT.index('desktop_dir=$(xdg-user-dir DESKTOP'))

    def test_lxqt_runs_when_installed_and_chosen(self):
        tail = SCRIPT[SCRIPT.index("as_user="):]
        self.assertIn('if command -v labwc >/dev/null 2>&1 && command -v lxqt-panel', tail)
        self.assertIn("dbus-run-session -- /usr/local/bin/rossdesk-$desktop_start", tail)
        self.assertIn("/usr/local/bin/rossdesk-install-%s", tail)

    def test_the_app_stages_the_new_files(self):
        source = (ROOT / "app/src/main/java/com/droiddeck/launcher/session/SessionFiles.kt").read_text()
        for name in ["rossdesk-account", "rossdesk-android-places", "rossdesk-clipboard-out", "rossdesk-lxqt", "rossdesk-install-lxqt", "rossdesk-leave",
                     "rossdesk-x11", "rossdesk-install-x11"]:
            self.assertIn(f'"usr/local/bin/{name}" to "usr/local/bin/{name}"', source)
            self.assertTrue((DESKTOP / name).is_file())
        for name in ["autostart", "rc.xml", "panel.conf", "lxqt.conf"]:
            self.assertIn(f'"usr/local/share/rossdesk/lxqt/{name}"', source)
            self.assertTrue((DESKTOP / "lxqt" / name).is_file())

    def test_the_session_status_is_the_desktop_s(self):
        tail = SCRIPT[SCRIPT.index("as_user="):SCRIPT.index("exit $rc")]
        for kind, labwc, expect in [("plasma", False, "plasma:3"), ("lxqt", True, "lxqt:5"), ("lxqt", False, "plasma:3"),
                                    ("xfce", False, "x11:7"), ("mate", False, "x11:7"), ("cinnamon-x11", False, "x11:7"), ("icewm", False, "x11:7"),
                                    ("cinnamon", False, "plasma:3")]:
            with tempfile.TemporaryDirectory() as tmp:
                stubs = ('dbus-run-session() { case $2 in startplasma-wayland) echo plasma; return 3 ;; */rossdesk-x11) echo x11; return 7 ;; *) echo lxqt; return 5 ;; esac; }\n'
                         'command() { case $2 in labwc|lxqt-panel|xfce4-session|Xwayland) %s ;; *) builtin command "$@" ;; esac; }\n' % ("return 0" if labwc else "return 1"))
                tail = tail.replace("/usr/local/bin/droiddeck-pipewire", ":")
                out = subprocess.run(["bash", "-c", stubs + "HOME=" + tmp + "\ndesktop_kind=" + kind + "\n" + tail + 'echo "rc=$rc"'],
                                     capture_output=True, text=True).stdout.splitlines()
                ran = [line for line in out if line in ("plasma", "lxqt", "x11")]
                self.assertEqual(ran + [out[-1]], [expect.split(":")[0], "rc=" + expect.split(":")[1]], out)
                self.assertEqual((Path(tmp) / f".config/autostart/rossdesk-install-{kind}.desktop").exists(),
                                 kind == "lxqt" and not labwc)

    def test_x11_desktops(self):
        x11 = (DESKTOP / "rossdesk-x11").read_text()
        self.assertIn("socket=/tmp/.X11-unix/X0", x11)
        self.assertIn("export DISPLAY=:0", x11)
        self.assertIn("/usr/local/bin/rossdesk-install-x11", x11)
        self.assertIn("mate-session", x11)
        self.assertIn("xfce4-session", x11)
        self.assertIn("cinnamon-session --session cinnamon2d", x11)
        self.assertIn("set_keyboard", x11)
        self.assertIn("DD_X11_DPI", x11)
        self.assertIn("X-Cinnamon) exec cinnamon-session-quit --logout", (DESKTOP / "rossdesk-leave").read_text())
        self.assertIn("cinnamon-x11)", (DESKTOP / "rossdesk-install-x11").read_text())
        leave = (DESKTOP / "rossdesk-leave").read_text()
        self.assertIn("MATE) exec mate-session-save --force-logout", leave)
        self.assertIn("XFCE) exec xfce4-session-logout --logout", leave)
        kotlin = (ROOT / "app/src/main/java/com/droiddeck/launcher/session/RossSignIn.kt").read_text()
        self.assertIn('const val MATE = "mate"', kotlin)
        self.assertIn('const val XFCE = "xfce"', kotlin)
        self.assertIn('const val CINNAMON = "cinnamon-x11"', kotlin)
        self.assertIn('const val ICEWM = "icewm"', kotlin)
        self.assertIn("run_session icewm-session", x11)
        self.assertIn("nitrogen --restore", x11)
        self.assertIn("icewm)", (DESKTOP / "rossdesk-install-x11").read_text())
        installer = (DESKTOP / "rossdesk-install-x11").read_text()
        self.assertIn("packages=(icewm)\n", installer)
        self.assertIn("nitrogen", installer)
        self.assertIn("azote", installer)
        self.assertIn("jgmenu", installer)
        self.assertIn("icewm_menu", x11)
        self.assertIn("csv_cmd = apps", x11)
        self.assertIn("IceWM) icesh exit", leave)
        self.assertIn("mate|xfce|cinnamon-x11|icewm) desktop_start=x11", SCRIPT)
        self.assertIn('"DD_X11_DPI="', (ROOT / "app/src/main/java/com/droiddeck/launcher/session/SessionService.kt").read_text())
        service = (ROOT / "app/src/main/java/com/droiddeck/launcher/session/SessionService.kt").read_text()
        self.assertIn("RossSignIn.x11(this)", service)
        self.assertIn("X11DisplayComponent(", service)
        # the X server is Termux:X11's, built from a pinned commit
        env = (ROOT / "tools/x11/lorie.env").read_text()
        self.assertRegex(env, r"LORIE_COMMIT=[0-9a-f]{40}")

    def test_lxqt_shares_android_s_clipboard(self):
        autostart = (DESKTOP / "lxqt/autostart").read_text()
        self.assertIn("/usr/local/bin/droiddeck-desktop-clipboard", autostart)
        self.assertIn("lxqt-panel", autostart)

    def test_desktop_clipboard_goes_back_to_android(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, DD_ANDROID_CLIPBOARD=str(Path(tmp, "android-clipboard")))
            out = Path(tmp, "guest-clipboard")
            subprocess.run(["bash", str(DESKTOP / "rossdesk-clipboard-out"), "--write"], input="héllo\nworld",
                           env=env, text=True, check=True)
            self.assertEqual(out.read_text(), "héllo\nworld")
            subprocess.run(["bash", str(DESKTOP / "rossdesk-clipboard-out"), "--write"], input="", env=env, text=True, check=True)
            self.assertEqual(out.read_text(), "héllo\nworld")  # an empty copy changes nothing
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["guest-clipboard"])
        starter = (ROOT / "tools/linuxfs/overlay/usr/local/bin/droiddeck-desktop-clipboard").read_text()
        self.assertIn("/usr/local/bin/rossdesk-clipboard-out &", starter)
        app = (ROOT / "app/src/main/java/com/droiddeck/launcher/input/SessionClipboard.kt").read_text()
        self.assertIn('"session/guest-clipboard"', app)

    def test_su_goes_back_to_the_user_from_root(self):
        su = (DESKTOP / "rossdesk-su").read_text()
        self.assertIn('/usr/bin/setpriv --reuid="$uid" --regid="$gid" --keep-groups', su)
        self.assertIn("only root can become", su)
        source = (ROOT / "app/src/main/java/com/droiddeck/launcher/session/SessionFiles.kt").read_text()
        self.assertIn('"usr/local/bin/rossdesk-su" to "usr/local/bin/su"', source)
        subprocess.run(["bash", "-n", str(DESKTOP / "rossdesk-su")], check=True)

    def test_scripts_parse(self):
        for name in ["droiddeck-desktop", "rossdesk-account", "rossdesk-lxqt", "rossdesk-install-lxqt", "rossdesk-clipboard-out",
                     "rossdesk-x11", "rossdesk-install-x11"]:
            subprocess.run(["bash", "-n", str(DESKTOP / name)], check=True)
        subprocess.run(["sh", "-n", str(DESKTOP / "rossdesk-leave")], check=True)


if __name__ == "__main__":
    unittest.main()

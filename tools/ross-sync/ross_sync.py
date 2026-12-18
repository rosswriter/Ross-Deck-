#!/usr/bin/env python3
"""Ross Sync: simple two-way sync between Google Drive and this computer.

Folders or single files you choose on Google Drive (or, rarely, the whole Drive) are kept the same on both sides:
what changes on one side is copied to the other, newer over older. A file changed on both sides between syncs keeps
the newer version and saves the older beside it ("name.older copy1.docx"), so nothing is lost. Deletions go to the
bin: Google Drive's bin for files deleted on Drive, and Ross Sync's "Kept copies" folder for files removed or
replaced on this computer.

Everything you sync lives under one home folder (~/Google Drive), laid out as on Drive; an item can be kept
elsewhere if you choose. The syncing itself is done by rclone (bisync), which Ross Sync runs for you.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid

APP = "Ross Sync"
VERSION = "1.4.0"
HOME = os.path.expanduser("~")
CONF_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "ross-sync")
STATE_DIR = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local", "state"), "ross-sync")
DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share"), "ross-sync")
CONFIG = os.path.join(CONF_DIR, "config.json")
RCLONE_CONF = os.path.join(CONF_DIR, "rclone.conf")
KEPT = os.path.join(DATA_DIR, "Kept copies")
REMOTE_NAME = "gdrive"
# rclone takes any RCLONE_* setting from the environment as one of its options: none of those reach it from here
for _k in [k for k in os.environ if k.startswith("RCLONE_")]:
    del os.environ[_k]


# ------------------------------------------------------------------ the engine (no windows: the tests use it too)
def rclone_bin():
    for p in (os.environ.get("ROSS_SYNC_RCLONE"), "/usr/lib/ross-sync/rclone", shutil.which("rclone")):
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def remote_root():
    """Where Drive is: "gdrive:" (or, for the tests, a folder standing in for it)."""
    return os.environ.get("ROSS_SYNC_REMOTE") or REMOTE_NAME + ":"


def is_fake_remote():
    return bool(os.environ.get("ROSS_SYNC_REMOTE"))


def rpath(drive_path):
    root = remote_root()
    drive_path = (drive_path or "").strip("/")
    if is_fake_remote():
        return os.path.join(root, drive_path) if drive_path else root
    return root + drive_path


def glob_escape(name):
    return re.sub(r"([\\*?\[\]{}])", r"\\\1", name)


def load_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        c = {}
    c.setdefault("home", os.path.join(HOME, "Google Drive"))
    c.setdefault("items", [])
    c.setdefault("every", 5)               # minutes between syncs
    c.setdefault("autostart", True)
    c.setdefault("paused", False)
    return c


def save_config(c):
    os.makedirs(CONF_DIR, exist_ok=True)
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, indent=1, ensure_ascii=False)
    os.replace(tmp, CONFIG)


def signed_in():
    if is_fake_remote():
        return True
    try:
        with open(RCLONE_CONF, encoding="utf-8") as f:
            t = f.read()
    except OSError:
        return False
    return "[%s]" % REMOTE_NAME in t and "token" in t


def base_cmd():
    rc = rclone_bin()
    if not rc:
        raise RuntimeError("rclone is missing: reinstall Ross Sync.")
    return [rc, "--config", RCLONE_CONF]


def sign_in_cmd(client_id="", client_secret=""):
    """Signing in, in the browser. rclone's own Google app is shared by everyone who uses rclone, and Google limits
    how many new sign-ins it takes; your own Google app (its client ID and secret) has no such queue."""
    cmd = base_cmd() + ["config", "create", REMOTE_NAME, "drive", "scope=drive", "config_is_local=true"]
    if client_id and client_secret:
        cmd += ["client_id=" + client_id.strip(), "client_secret=" + client_secret.strip()]
    return cmd


def sign_out():
    try:
        subprocess.run(base_cmd() + ["config", "delete", REMOTE_NAME], capture_output=True, timeout=30)
    except Exception:       # noqa: BLE001
        pass


def list_drive(path):
    """[{name, dir, size, time}] in a Drive folder (Google's own Docs and Sheets left out: they can't be synced)."""
    out = subprocess.run(base_cmd() + ["lsjson", "--drive-skip-gdocs", "--no-mimetype", rpath(path)],
                         capture_output=True, text=True, timeout=120)
    if out.returncode:
        raise RuntimeError(last_error(out.stderr) or (out.stderr.strip().splitlines() or ["Couldn't read Google Drive (%d)." % out.returncode])[-1])
    got = []
    for e in json.loads(out.stdout or "[]"):
        got.append({"name": e.get("Name", ""), "dir": bool(e.get("IsDir")), "size": e.get("Size", 0),
                    "time": e.get("ModTime", "")})
    got.sort(key=lambda e: (not e["dir"], e["name"].lower()))
    return got


_ALL = {"t": 0, "list": None}


def drive_everything(fresh=False):
    """Every folder and file on Drive (for Search): [{path, name, dir}], kept five minutes."""
    if not fresh and _ALL["list"] is not None and time.time() - _ALL["t"] < 300:
        return _ALL["list"]
    out = subprocess.run(base_cmd() + ["lsjson", "-R", "--fast-list", "--drive-skip-gdocs", "--no-mimetype", "--no-modtime",
                                       rpath("")], capture_output=True, text=True, timeout=900)
    if out.returncode:
        raise RuntimeError(last_error(out.stderr) or "Couldn't read Google Drive (%d)." % out.returncode)
    got = [{"path": e.get("Path", ""), "name": e.get("Name", ""), "dir": bool(e.get("IsDir"))}
           for e in json.loads(out.stdout or "[]")]
    _ALL.update(t=time.time(), list=got)
    return got


def drive_used():
    """How much is on Drive, as text ("12.4 GiB"), or ""."""
    try:
        out = subprocess.run(base_cmd() + ["about", "--json", rpath("")], capture_output=True, text=True, timeout=60)
        used = json.loads(out.stdout).get("used")
        return human(used) if used else ""
    except Exception:       # noqa: BLE001
        return ""


def human(n):
    n = float(n or 0)
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "bytes" else ("%.1f %s" % (n, unit))
        n /= 1024


# 1.2.0: Google's reasons, in plain words
GOOGLE_REASONS = {
    "cannotDownloadAbusiveFile": "Google has flagged this file as malware or spam, so it won't let it be downloaded",
    "storageQuotaExceeded": "your Google Drive is full",
    "quotaExceeded": "your Google Drive is full",
    "userRateLimitExceeded": "Google asked to slow down (too many requests); it'll go on next time",
    "rateLimitExceeded": "Google asked to slow down (too many requests); it'll go on next time",
    "dailyLimitExceeded": "Google's daily limit for uploads or downloads was reached; it'll go on tomorrow",
    "downloadQuotaExceeded": "the file has been downloaded too many times today (Google's limit); try tomorrow",
    "fileNotDownloadable": "it's a Google Docs/Sheets file, which can't be downloaded as it is",
    "insufficientFilePermissions": "you don't have permission to change this file on Drive",
    "notFound": "it's no longer on Drive (moved or deleted)",
    "authError": "the sign-in has run out: sign in again in Settings",
    "invalid_grant": "the sign-in has run out: sign in again in Settings",
}


def last_error(text):
    """The reason a sync failed, in words a person can use: the file and why (Google's reason in plain words when
    there is one), not the last line of Google's technical reply (1.2.0)."""
    text = text or ""
    for key, plain in GOOGLE_REASONS.items():
        m = re.search(r"ERROR : (.+?): [^\n]*" + re.escape(key), text)
        if m or key in text:
            who = m.group(1).strip() if m else ""
            return ("“%s”: %s" % (who, plain) if who and who not in ("Bisync critical error", "Bisync aborted") else
                    plain[0].upper() + plain[1:])[:300]
    m = re.findall(r"googleapi: Error (\d+): ([^,\n]+)", text)
    if m:
        code, msg = m[-1]
        return ("Google said: %s (%s)" % (msg.strip(), code))[:300]
    if "lock file found" in text.lower() or ".lck" in text:
        return "An earlier sync was interrupted. Press Sync This Now: it starts afresh"
    lines = [ln for ln in text.splitlines() if ("ERROR" in ln or "Failed" in ln or "error" in ln.lower())
             and not ln.strip().startswith(('"', "{", "}", "[", "]"))]
    if not lines:
        return ""
    errs = [ln for ln in lines if "ERROR : " in ln and "Bisync" not in ln]   # a file's own error, not the summary
    ln = (errs or lines)[-1]
    ln = re.sub(r"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d\s+", "", ln)
    return ln.replace("ERROR : ", "").strip()[:300]


def new_item(kind, drive, local):
    name = os.path.basename(drive.rstrip("/")) or "Google Drive"
    return {"id": uuid.uuid4().hex[:12], "kind": kind, "drive": drive.strip("/"), "local": local, "name": name,
            "first_done": False, "last_sync": 0, "status": "new", "message": ""}


def default_local(cfg, kind, drive):
    """Where an item goes: under the home folder, laid out as on Drive."""
    home = cfg["home"]
    if kind == "whole":
        return home
    return os.path.join(home, *drive.strip("/").split("/"))


def covered_by_whole(cfg, item):
    """With the whole Drive synced into the home folder, an item inside it is synced with it."""
    if item["kind"] == "whole":
        return False
    if not any(i["kind"] == "whole" for i in cfg["items"]):
        return False
    home = os.path.abspath(cfg["home"]) + os.sep
    return os.path.abspath(item["local"]).startswith(home)


def sync_cmd(cfg, item, resync=False, force=False):
    """The rclone bisync command for an item: Drive is path 1, this computer path 2."""
    kind = item["kind"]
    work = os.path.join(STATE_DIR, "bisync", item["id"])
    kept = os.path.join(KEPT, item["id"] + " " + re.sub(r"[/\\]", "_", item["name"]))[:240]
    os.makedirs(work, exist_ok=True)
    flags = ["--workdir", work, "--resilient", "--recover", "--max-lock", "5m",
             "--conflict-resolve", "newer", "--conflict-loser", "num", "--conflict-suffix", "older copy",
             "--suffix-keep-extension", "--create-empty-src-dirs", "--drive-skip-gdocs",
             "--backup-dir2", kept, "-v", "--stats", "0"]
    if kind == "file":
        parent = os.path.dirname(item["drive"])
        name = os.path.basename(item["drive"])
        local_dir = os.path.dirname(item["local"])
        flags += ["--include", "/" + glob_escape(name)]
        p1, p2 = rpath(parent), local_dir
    else:
        p1, p2 = rpath(item["drive"] if kind == "folder" else ""), item["local"]
        if kind == "whole":
            # the other items kept elsewhere aren't in the home folder: nothing to leave out; Ross Sync's own
            # files never are either
            flags += ["--exclude", "/.ross-sync*"]
    if resync:
        flags += ["--resync", "--resync-mode", "newer"]
    if force:
        flags += ["--force"]
    return base_cmd() + ["bisync", p1, p2] + flags, p2


def needs_resync(text):
    t = (text or "").lower()
    return "--resync" in t and ("must run" in t or "cannot find prior" in t or "prior path1 or path2 listings" in t
                                 or "bisync critical error" in t or "aborted" in t)


def safety_stop(text):
    """bisync stopped to be safe: every file changed, or too many to delete."""
    t = text or ""
    return "Safety abort" in t or "too many deletes" in t.lower()


def few_changes(item, text):
    """A single file, or only a handful of changes: bisync's "all files changed" stop is no warning sign then."""
    if item["kind"] == "file":
        return True
    if "too many deletes" in (text or "").lower():
        return False
    n = sum(int(x) for x in re.findall(r"Path[12]:\s+(\d+) changes", re.sub(r"\x1b\[[0-9;]*m", "", text or "")))
    return 0 < n <= 5


def conflicts_in(text):
    return len(re.findall(r"(?i)\bconflict\b.*(renam|winner|loser|newer)", text or "")) or \
        len(re.findall(r"(?i)older copy\d", text or ""))


def drive_mkdir(drive_path):
    """Make a folder on Drive (and the folders it's in), if it isn't there yet."""
    if is_fake_remote():
        os.makedirs(rpath(drive_path), exist_ok=True)
        return
    out = subprocess.run(base_cmd() + ["mkdir", rpath(drive_path)], capture_output=True, text=True, timeout=120)
    if out.returncode:
        raise RuntimeError(last_error(out.stderr) or "Couldn't make the folder on Google Drive.")


def place_problem(cfg, local):
    """Why a folder (1.4.0: or file) on this computer can't be sent up to Drive as a new item, or "" (1.3.0)."""
    a = os.path.abspath(local)
    what = "file" if os.path.isfile(a) else "folder"
    if not os.path.exists(a):
        return "“%s” isn't there any more." % os.path.basename(a)
    if os.path.isfile(a):
        home = os.path.abspath(cfg["home"])
        if a.startswith(home + os.sep):
            return ("“%s” is inside %s, which Ross Sync keeps as on Drive: it goes up with its folder, or add it "
                    "with Add from Google Drive." % (os.path.basename(a), tilde_path(home)))
        for i in cfg["items"]:
            b = os.path.abspath(i["local"])
            if a == b or (i["kind"] != "file" and a.startswith(b + os.sep)):
                return "“%s” is already synced%s." % (os.path.basename(a), "" if a == b else ", as part of “%s”" % i["name"])
        if any(i["kind"] == "whole" for i in cfg["items"]):
            return ("Your whole Google Drive is already synced, into %s: put the file in there, and it goes up with "
                    "the rest." % tilde_path(home))
        return ""
    if not os.path.isdir(a):
        return "That %s isn't there any more." % what
    if a in (os.path.abspath(HOME), os.sep):
        return "That's your whole home folder: choose the folder you want on Drive instead."
    home = os.path.abspath(cfg["home"])
    if a == home or a.startswith(home + os.sep):
        return ("That folder is inside %s, which Ross Sync already keeps as on Drive. Add it with Add from "
                "Google Drive instead, or choose a folder outside it." % tilde_path(home))
    if any(i["kind"] == "whole" for i in cfg["items"]):
        return ("Your whole Google Drive is already synced, into %s: move the folder in there (laid out as on Drive), "
                "and it goes up with the rest." % tilde_path(home))
    for i in cfg["items"]:
        b = os.path.abspath(i["local"] if i["kind"] != "file" else os.path.dirname(i["local"]))
        if i["kind"] == "file":
            continue
        if a == b or a.startswith(b + os.sep):
            return "That folder is already synced, as part of “%s”." % i["name"]
        if b.startswith(a + os.sep):
            return "“%s”, inside that folder, is already synced on its own: remove it first, then add the folder." % i["name"]
    return ""


def upload_cmd(local, drive, only=None):
    """1.4.0: a copy of a file or folder put on Drive once, not kept in sync (nothing on Drive is deleted).
    only: just these files of the folder (paths inside it), the ones ticked when it was already on Drive."""
    if os.path.isfile(local):
        return base_cmd() + ["copyto", local, rpath(drive), "-v", "--stats", "0"]
    cmd = base_cmd() + ["copy", local, rpath(drive), "-v", "--stats", "0"]
    if only is None:
        return cmd + ["--create-empty-src-dirs"]
    os.makedirs(STATE_DIR, exist_ok=True)
    lst = os.path.join(STATE_DIR, "upload-%s.txt" % uuid.uuid4().hex[:8])
    with open(lst, "w", encoding="utf-8") as f:
        f.write("".join(p + "\n" for p in only))
    return cmd + ["--files-from-raw", lst, "--no-traverse"]


def compare(local, drive):
    """1.4.0: what's here against what's already on Drive in that place: [{path, state, here, there, size}], state
    "new" (only here), "here newer", "drive newer", "same" (same size, within 2 seconds), or "only on drive".
    here and there are times (seconds); a file dropped on its own is compared with the one file on Drive."""
    def stamp(t):
        if not t:
            return 0
        try:
            from datetime import datetime
            return datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", t.replace("Z", "+00:00"))).timestamp()
        except ValueError:
            return 0
    there = {}
    if os.path.isfile(local):
        name = os.path.basename(drive)
        try:
            for e in list_drive(os.path.dirname(drive)):
                if not e["dir"] and e["name"] == name:
                    there[name] = (stamp(e["time"]), e["size"])
        except RuntimeError:
            pass
        here = {name: (os.path.getmtime(local), os.path.getsize(local))}
    else:
        out = subprocess.run(base_cmd() + ["lsjson", "-R", "--files-only", "--drive-skip-gdocs", "--no-mimetype",
                                           rpath(drive)], capture_output=True, text=True, timeout=900)
        if out.returncode == 0:
            for e in json.loads(out.stdout or "[]"):
                there[e.get("Path", "")] = (stamp(e.get("ModTime", "")), e.get("Size", 0))
        here = {}
        for root, dirs, files in os.walk(local):
            dirs.sort()
            for fn in files:
                full = os.path.join(root, fn)
                try:
                    here[os.path.relpath(full, local)] = (os.path.getmtime(full), os.path.getsize(full))
                except OSError:
                    pass
    got = []
    for p, (t, n) in here.items():
        if p not in there:
            state = "new"
        else:
            dt, dn = there[p]
            state = "same" if dn == n and abs(dt - t) <= 2 else "here newer" if t > dt else "drive newer"
        got.append({"path": p, "state": state, "here": t, "there": there.get(p, (0, 0))[0], "size": n})
    for p, (dt, dn) in there.items():
        if p not in here:
            got.append({"path": p, "state": "only on drive", "here": 0, "there": dt, "size": dn})
    order = {"new": 0, "here newer": 1, "drive newer": 2, "same": 3, "only on drive": 4}
    got.sort(key=lambda e: (order[e["state"]], e["path"].lower()))
    return got


def tilde_path(p):
    return "~" + p[len(HOME):] if p == HOME or p.startswith(HOME + os.sep) else p


def run_item(cfg, item, log=None):
    """Sync one item now (blocking). Returns (ok, message, conflicts)."""
    if covered_by_whole(cfg, item):
        return True, "Synced with the whole Drive", 0
    if item.get("from_here") and not item.get("first_done"):
        # 1.3.0: a folder sent up from this computer: its place on Drive is made first (1.4.0: a file's folder)
        try:
            drive_mkdir(item["drive"] if item["kind"] != "file" else os.path.dirname(item["drive"]))
        except Exception as e:      # noqa: BLE001
            return False, str(e), 0
    cmd, local = sync_cmd(cfg, item, resync=not item.get("first_done"))
    os.makedirs(local, exist_ok=True)
    out = subprocess.run(cmd, capture_output=True, text=True)
    text = out.stdout + out.stderr
    if out.returncode and safety_stop(text) and (few_changes(item, text) or item.pop("force_once", False)):
        cmd, _ = sync_cmd(cfg, item, resync=not item.get("first_done"), force=True)
        out = subprocess.run(cmd, capture_output=True, text=True)
        text += "\n--- again, allowed ---\n" + out.stdout + out.stderr
    if out.returncode and item.get("first_done") and needs_resync(text):
        # bisync lost its place (a crash, a change of filters): start afresh, newer over older, nothing deleted
        cmd, _ = sync_cmd(cfg, item, resync=True)
        out = subprocess.run(cmd, capture_output=True, text=True)
        text += "\n--- started afresh ---\n" + out.stdout + out.stderr
    if log:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "w", encoding="utf-8") as f:
            f.write(" ".join(cmd) + "\n\n" + text)
    if out.returncode:
        return False, last_error(text) or "Sync failed (exit %d)" % out.returncode, 0
    item["first_done"] = True
    item["last_sync"] = time.time()
    return True, "", conflicts_in(text)


def log_path(item):
    return os.path.join(STATE_DIR, "logs", item["id"] + ".log")


# ------------------------------------------------------------------ the window
def main():
    import importlib
    import importlib.util
    try:
        Q = "PyQt6" if importlib.util.find_spec("PyQt6.QtWidgets") else "PyQt5"
    except ImportError:            # Ubuntu 22.04 has only PyQt5: the same, near enough
        Q = "PyQt5"
    QtCore = importlib.import_module(Q + ".QtCore")
    QtGui = importlib.import_module(Q + ".QtGui")
    QtNetwork = importlib.import_module(Q + ".QtNetwork")
    QtWidgets = importlib.import_module(Q + ".QtWidgets")
    QFileSystemWatcher, QObject, QProcess, QSize, Qt, QTimer, pyqtSignal = (
        QtCore.QFileSystemWatcher, QtCore.QObject, QtCore.QProcess, QtCore.QSize, QtCore.Qt, QtCore.QTimer,
        QtCore.pyqtSignal)
    QPointF, QRectF = QtCore.QPointF, QtCore.QRectF
    QBrush, QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap = (
        QtGui.QBrush, QtGui.QColor, QtGui.QFont, QtGui.QIcon, QtGui.QPainter, QtGui.QPalette, QtGui.QPen, QtGui.QPixmap)
    QLocalServer, QLocalSocket = QtNetwork.QLocalServer, QtNetwork.QLocalSocket
    W = QtWidgets
    (QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
     QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QSystemTrayIcon, QTreeWidget, QTreeWidgetItem,
     QVBoxLayout, QWidget, QStyle, QFormLayout, QSizePolicy, QInputDialog) = (
        W.QApplication, W.QCheckBox, W.QDialog, W.QDialogButtonBox, W.QFileDialog, W.QFrame, W.QHBoxLayout, W.QLabel,
        W.QLineEdit, W.QMenu, W.QMessageBox, W.QPlainTextEdit, W.QPushButton, W.QScrollArea, W.QSpinBox,
        W.QSystemTrayIcon, W.QTreeWidget, W.QTreeWidgetItem, W.QVBoxLayout, W.QWidget, W.QStyle, W.QFormLayout,
        W.QSizePolicy, W.QInputDialog)
    QScroller = W.QScroller
    TOUCH = getattr(QScroller, "ScrollerGestureType", QScroller).TouchGesture

    def finger(area):
        """1.1.0: a finger drags the list along (and flicks it), as on a phone."""
        QScroller.grabGesture(area.viewport() if hasattr(area, "viewport") else area, TOUCH)

    app = QApplication(sys.argv)
    app.setApplicationName("ross-sync")
    app.setApplicationDisplayName(APP)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")

    # one Ross Sync at a time: a second start shows the first
    sock = QLocalSocket()
    sock.connectToServer("ross-sync-" + str(os.getuid()))
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer("ross-sync-" + str(os.getuid()))
    server = QLocalServer()
    server.listen("ross-sync-" + str(os.getuid()))

    # light or dark, as the desktop is
    def desktop_dark():
        try:
            return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
        except AttributeError:
            pass
        try:
            out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                                 capture_output=True, text=True, timeout=3).stdout
            if "dark" in out:
                return True
            out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
                                 capture_output=True, text=True, timeout=3).stdout
            return "dark" in out.lower()
        except Exception:       # noqa: BLE001
            return app.palette().color(QPalette.ColorRole.Window).lightness() < 128

    DARK = os.environ.get("ROSS_SYNC_LOOK", "") == "dark" or (os.environ.get("ROSS_SYNC_LOOK", "") != "light"
                                                               and desktop_dark())
    if DARK:
        pal = QPalette()
        for role, c in ((QPalette.ColorRole.Window, "#26282b"), (QPalette.ColorRole.WindowText, "#e6e4df"),
                        (QPalette.ColorRole.Base, "#303338"), (QPalette.ColorRole.AlternateBase, "#2b2d31"),
                        (QPalette.ColorRole.Text, "#e6e4df"), (QPalette.ColorRole.Button, "#33363a"),
                        (QPalette.ColorRole.ButtonText, "#e6e4df"), (QPalette.ColorRole.Highlight, "#3d6a96"),
                        (QPalette.ColorRole.HighlightedText, "#ffffff"), (QPalette.ColorRole.ToolTipBase, "#33363a"),
                        (QPalette.ColorRole.ToolTipText, "#e6e4df"), (QPalette.ColorRole.PlaceholderText, "#8a8a86"),
                        (QPalette.ColorRole.Light, "#4a4d52"), (QPalette.ColorRole.Midlight, "#3e4146"),
                        (QPalette.ColorRole.Mid, "#6a6d72"), (QPalette.ColorRole.Dark, "#7a7d82"),
                        (QPalette.ColorRole.Shadow, "#111214")):
            pal.setColor(role, QColor(c))
        app.setPalette(pal)
    C = {"ok": "#6cc08a" if DARK else "#2f7d4a", "busy": "#7fb0e0" if DARK else "#2d5f8b",
         "warn": "#e0a060" if DARK else "#b0661c", "bad": "#e07c7c" if DARK else "#b03a3a",
         "dim": "#9a9893" if DARK else "#777777", "line": "#3a3d42" if DARK else "#e1dfda",
         "card": "#2b2d31" if DARK else "#fbfbfa", "main": "#3d6a96" if DARK else "#2d5f8b",
         "btnline": "#55585e" if DARK else "#c9c6c0"}
    app.setStyleSheet(f"""
        QPushButton {{ padding: 6px 12px; border-radius: 6px; border: 1px solid {C['btnline']};
                       background: {C['card']}; }}
        QPushButton:hover {{ border-color: {C['main']}; }}
        QPushButton:disabled {{ color: {C['dim']}; }}
        QPushButton#main {{ background: {C['main']}; color: white; border: 1px solid {C['main']}; }}
        QPushButton#main:disabled {{ background: {C['line']}; border-color: {C['line']}; color: {C['dim']}; }}
        QTreeView::indicator {{ width: 15px; height: 15px; }}
        QPushButton#link {{ border: none; background: transparent; color: {C['dim']}; padding: 2px 4px; }}
        QPushButton#link:hover {{ color: {C['bad']}; text-decoration: underline; }}
        QFrame#list {{ border: 1px solid {C['line']}; border-radius: 8px; background: {C['card']}; }}
        QFrame#row {{ border-top: 1px solid {C['line']}; }}
        /* 1.1.0: big scroll bars, easy to catch with a finger */
        QScrollBar:vertical {{ width: 22px; background: {C['card']}; margin: 0; border-left: 1px solid {C['line']}; }}
        QScrollBar:horizontal {{ height: 22px; background: {C['card']}; margin: 0; border-top: 1px solid {C['line']}; }}
        QScrollBar::handle:vertical {{ min-height: 56px; background: {C['btnline']}; border-radius: 8px; margin: 3px; }}
        QScrollBar::handle:horizontal {{ min-width: 56px; background: {C['btnline']}; border-radius: 8px; margin: 3px; }}
        QScrollBar::handle:hover, QScrollBar::handle:pressed {{ background: {C['main']}; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
        QLineEdit#search {{ padding: 6px 8px; border-radius: 6px; border: 1px solid {C['btnline']}; }}
    """)

    # ---------- icons, drawn (no picture files to go missing)
    def sync_icon(colour, size=64, mark=None):
        """Two arrows chasing each other round a circle (and a dot for the state)."""
        import math
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m = size * 0.2
        rect = QRectF(m, m, size - 2 * m, size - 2 * m)
        cx, cy, rr = rect.center().x(), rect.center().y(), rect.width() / 2
        p.setPen(QPen(QColor(colour), size * 0.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        for start in (20, 200):
            p.drawArc(rect, start * 16, 140 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(colour)))
        a = size * 0.14
        for ang in (160, 340):               # the arrow heads at the arcs' ends, pointing round
            r = math.radians(ang)
            x, y = cx + rr * math.cos(r), cy - rr * math.sin(r)
            tx, ty = -math.sin(r), -math.cos(r)        # the way round (anticlockwise on screen)
            nx, ny = math.cos(r), -math.sin(r)
            p.drawPolygon(QPointF(x + tx * a * 1.1, y + ty * a * 1.1), QPointF(x + nx * a, y + ny * a),
                          QPointF(x - nx * a, y - ny * a))
        if mark:
            p.setBrush(QBrush(QColor(mark)))
            p.setPen(QPen(QColor("white"), size * 0.04))
            p.drawEllipse(QRectF(size * 0.6, size * 0.6, size * 0.36, size * 0.36))
        p.end()
        return QIcon(pm)

    ICONS = {"ok": sync_icon("#3f8fd0", mark="#3aa860"), "busy": sync_icon("#3f8fd0"),
             "warn": sync_icon("#3f8fd0", mark="#e0902a"), "bad": sync_icon("#3f8fd0", mark="#d04040"),
             "paused": sync_icon("#8a8a86")}
    app.setWindowIcon(sync_icon("#3f8fd0"))
    style = app.style()
    DIR_ICON = style.standardIcon(QStyle.StandardPixmap.SP_DirIcon)
    FILE_ICON = style.standardIcon(QStyle.StandardPixmap.SP_FileIcon)
    DRIVE_ICON = style.standardIcon(QStyle.StandardPixmap.SP_DriveNetIcon)

    def ago(t):
        if not t:
            return "not yet"
        s = int(time.time() - t)
        if s < 60:
            return "just now"
        if s < 3600:
            return "%d minute%s ago" % (s // 60, "" if s // 60 == 1 else "s")
        if s < 86400:
            return "%d hour%s ago" % (s // 3600, "" if s // 3600 == 1 else "s")
        return time.strftime("%d %b, %H:%M", time.localtime(t))

    def tilde(p):
        return "~" + p[len(HOME):] if p == HOME or p.startswith(HOME + os.sep) else p

    def write_autostart(on):
        d = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "autostart")
        f = os.path.join(d, "ross-sync.desktop")
        if on:
            os.makedirs(d, exist_ok=True)
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("[Desktop Entry]\nType=Application\nName=Ross Sync\nExec=ross-sync --tray\n"
                         "Icon=ross-sync\nX-GNOME-Autostart-enabled=true\nNoDisplay=true\n")
        elif os.path.exists(f):
            os.remove(f)

    # ---------- the syncing, one item at a time, in the background
    class Syncer(QObject):
        changed = pyqtSignal()

        def __init__(self, cfg):
            super().__init__()
            self.cfg = cfg
            self.queue = []
            self.proc = None
            self.current = None
            self.resyncing = False
            self.text = ""

        def busy(self):
            return self.proc is not None

        def enqueue(self, items):
            for it in items:
                if it.get("paused"):                 # 1.2.0: a folder paused on its own
                    continue
                if it["id"] not in [q["id"] for q in self.queue] and (not self.current or self.current["id"] != it["id"]):
                    self.queue.append(it)
                    if it.get("status") not in ("syncing",):
                        it["status"] = "waiting"
            self.changed.emit()
            self.next()

        def next(self):
            if self.proc or not self.queue or self.cfg.get("paused"):
                return
            it = self.queue.pop(0)
            if not any(i["id"] == it["id"] for i in self.cfg["items"]) or it.get("paused"):
                return self.next()
            if not signed_in():
                it["status"], it["message"] = "bad", "Not signed in to Google Drive"
                self.changed.emit()
                return self.next()
            if covered_by_whole(self.cfg, it):
                it["status"], it["message"], it["last_sync"] = "ok", "Synced with the whole Drive", time.time()
                self.changed.emit()
                return self.next()
            self.current = it
            self.resyncing = not it.get("first_done")
            self.forced = bool(it.pop("force_once", False))
            self.text = ""
            self.start(self.resyncing, self.forced)

        def start(self, resync, force=False):
            it = self.current
            try:
                cmd, local = sync_cmd(self.cfg, it, resync=resync, force=force)
                os.makedirs(local, exist_ok=True)
            except Exception as e:      # noqa: BLE001
                it["status"], it["message"] = "bad", str(e)
                self.current = None
                self.changed.emit()
                return self.next()
            it["status"], it["message"] = "syncing", ""
            self.cmd = cmd
            self.proc = QProcess(self)
            self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self.proc.readyReadStandardOutput.connect(self.read)
            self.proc.finished.connect(self.done)
            self.proc.start(cmd[0], cmd[1:])
            self.changed.emit()

        def read(self):
            self.text += bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")

        def done(self, code, _status):
            self.read()
            it = self.current
            self.proc.deleteLater()
            self.proc = None
            if code and not self.forced and safety_stop(self.text) and few_changes(it, self.text):
                self.forced = True
                self.text += "\n--- again, allowed ---\n"
                return self.start(self.resyncing, True)
            if code and not self.resyncing and needs_resync(self.text):
                self.resyncing = True
                self.text += "\n--- started afresh ---\n"
                return self.start(True)
            try:
                os.makedirs(os.path.dirname(log_path(it)), exist_ok=True)
                with open(log_path(it), "w", encoding="utf-8") as f:
                    f.write(" ".join(self.cmd) + "\n\n" + self.text)
            except OSError:
                pass
            if code:
                it["status"], it["message"] = "bad", last_error(self.text) or "Sync failed (exit %d)" % code
                if safety_stop(self.text):
                    it["message"] = ("Stopped to be safe: a great many files changed or would be deleted at once. "
                                     "If that's what you meant, open this and press Sync Anyway.")
                    it["safety"] = True
            else:
                it["first_done"] = True
                it["last_sync"] = time.time()
                it.pop("safety", None)
                n = conflicts_in(self.text)
                it["status"] = "warn" if n else "ok"
                it["message"] = ("Changed on both sides · newer kept, older saved beside it" if n else "")
            self.current = None
            save_config(self.cfg)
            self.changed.emit()
            self.next()

        def stop(self):
            self.queue.clear()
            if self.proc:
                self.proc.terminate()
                if not self.proc.waitForFinished(5000):
                    self.proc.kill()

    # ---------- a folder on this computer: chosen, or made new
    class FolderRow(QWidget):
        """The folder's path, Choose… (an existing folder) and New Folder… (made inside the one shown)."""
        def __init__(self, parent, path, note=""):
            super().__init__(parent)
            self.path = path
            self.note = note
            h = QHBoxLayout(self)
            h.setContentsMargins(0, 0, 0, 0)
            self.edit = QLineEdit()
            self.edit.setReadOnly(True)
            h.addWidget(self.edit, 1)
            ch = QPushButton("Choose…")
            ch.setToolTip("Choose a folder that's already on this computer")
            ch.clicked.connect(self.choose)
            nw = QPushButton("New Folder…")
            nw.setToolTip("Make a new folder, inside the one shown")
            nw.clicked.connect(self.new)
            h.addWidget(ch)
            h.addWidget(nw)
            self.show_path()

        def show_path(self):
            self.edit.setText(tilde(self.path) + (("  " + self.note) if self.note else ""))
            self.edit.setToolTip(self.path)

        def existing(self):
            p = self.path
            while p and not os.path.isdir(p):
                p = os.path.dirname(p)
            return p or HOME

        def choose(self):
            d = QFileDialog.getExistingDirectory(self, "Choose the Folder", self.existing())
            if d:
                self.path = d
                self.note = ""
                self.show_path()

        def new(self):
            inside = self.path if os.path.isdir(self.path) else self.existing()
            name, ok = QInputDialog.getText(self, "New Folder", "Make a new folder in %s, called:" % tilde(inside),
                                            text="Google Drive" if not os.path.exists(os.path.join(inside, "Google Drive")) else "")
            name = (name or "").strip().strip("/")
            if not ok or not name:
                return
            if "/" in name or name in (".", ".."):
                QMessageBox.warning(self, "New Folder", "A folder's name can't have / in it.")
                return
            target = os.path.join(inside, name)
            try:
                os.makedirs(target, exist_ok=True)
            except OSError as e:
                QMessageBox.warning(self, "New Folder", "Couldn't make it: %s" % e.strerror)
                return
            self.path = target
            self.note = ""
            self.show_path()

    class WhereDialog(QDialog):
        """Where everything synced is kept (asked the first time something is added)."""
        def __init__(self, parent, path):
            super().__init__(parent)
            self.setWindowTitle("Where to Keep Your Synced Files")
            self.resize(560, 200)
            l = QVBoxLayout(self)
            t = QLabel("Ross Sync keeps everything you sync in one folder on this computer, laid out as on Google "
                       "Drive. Choose a folder, or make a new one:")
            t.setWordWrap(True)
            l.addWidget(t)
            self.row = FolderRow(self, path)
            l.addWidget(self.row)
            n = QLabel("You can change it later in Settings, and keep any single item somewhere else when you add it.")
            n.setWordWrap(True)
            n.setStyleSheet("color: %s; font-size: 12px;" % C["dim"])
            l.addWidget(n)
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(self.accept)
            bb.rejected.connect(self.reject)
            l.addWidget(bb)

    # ---------- Add from Google Drive
    class AddDialog(QDialog):
        def __init__(self, parent, cfg):
            super().__init__(parent)
            self.cfg = cfg
            self.setWindowTitle("Add from Google Drive")
            self.resize(560, 560)
            lay = QVBoxLayout(self)
            lay.addWidget(QLabel("Tick the folders and files to keep in sync, both ways:"))
            # 1.1.0: search the whole of Drive by name (Enter); empty the box to see the folders again
            self.search = QLineEdit()
            self.search.setObjectName("search")
            self.search.setPlaceholderText("Search your Drive: a name or part of one, then Enter")
            self.search.setClearButtonEnabled(True)
            self.search.returnPressed.connect(self.find)
            self.search.textChanged.connect(lambda t: self.folders() if not t.strip() and self.searching else None)
            lay.addWidget(self.search)
            self.searching = False
            self.picked = {}            # path -> (path, is_dir): ticked, kept while searching and browsing
            self.tree = QTreeWidget()
            self.tree.setHeaderHidden(True)
            self.tree.setUniformRowHeights(True)
            self.tree.itemExpanded.connect(self.expand)
            self.tree.itemChanged.connect(self.ticked)
            finger(self.tree)
            lay.addWidget(self.tree, 1)
            note = QLabel("Google Docs and Sheets made in Google's own editor aren't listed: they can't be synced "
                          "as files. (Download one as a Word file on Drive, and that file can be.)")
            note.setWordWrap(True)
            note.setStyleSheet("color: %s; font-size: 12px;" % C["dim"])
            lay.addWidget(note)
            row = QHBoxLayout()
            row.addWidget(QLabel("Keep on this computer in"))
            self.where = FolderRow(self, cfg["home"], "(as on Drive)")
            row.addWidget(self.where, 1)
            lay.addLayout(row)
            bot = QHBoxLayout()
            self.count = QLabel("Nothing chosen")
            self.count.setStyleSheet("color: %s;" % C["dim"])
            bot.addWidget(self.count, 1)
            cancel = QPushButton("Cancel")
            cancel.clicked.connect(self.reject)
            self.add = QPushButton("Add")
            self.add.setObjectName("main")
            self.add.setEnabled(False)
            self.add.clicked.connect(self.accept)
            bot.addWidget(cancel)
            bot.addWidget(self.add)
            lay.addLayout(bot)
            self.fill(self.tree.invisibleRootItem(), "")

        def fill(self, parent, path):
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                entries = list_drive(path)
            except Exception as e:      # noqa: BLE001
                QApplication.restoreOverrideCursor()
                err = QTreeWidgetItem(["Couldn't read this folder: " + str(e)])
                parent.addChild(err)
                return
            QApplication.restoreOverrideCursor()
            self.tree.blockSignals(True)
            have = {i["drive"] for i in self.cfg["items"]}
            for e in entries:
                p = (path + "/" + e["name"]).strip("/")
                it = QTreeWidgetItem([e["name"]])
                it.setIcon(0, DIR_ICON if e["dir"] else FILE_ICON)
                it.setData(0, Qt.ItemDataRole.UserRole, (p, e["dir"]))
                if p in have:
                    it.setText(0, e["name"] + "   (synced)")
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
                    it.setForeground(0, QBrush(QColor(C["dim"])))
                else:
                    it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    it.setCheckState(0, Qt.CheckState.Checked if p in self.picked else Qt.CheckState.Unchecked)
                if e["dir"]:
                    it.addChild(QTreeWidgetItem(["…"]))
                parent.addChild(it)
            if not entries and parent is not self.tree.invisibleRootItem():
                parent.addChild(QTreeWidgetItem(["(empty)"]))
            self.tree.blockSignals(False)

        def expand(self, it):
            if it.childCount() == 1 and it.child(0).text(0) == "…":
                it.takeChild(0)
                self.fill(it, it.data(0, Qt.ItemDataRole.UserRole)[0])

        def ticked(self, it, _col):
            d = it.data(0, Qt.ItemDataRole.UserRole)
            if d and it.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                if it.checkState(0) == Qt.CheckState.Checked:
                    self.picked[d[0]] = tuple(d)
                else:
                    self.picked.pop(d[0], None)
            n = len(self.chosen())
            self.count.setText("%d chosen · synced both ways" % n if n else "Nothing chosen")
            self.add.setEnabled(bool(n))

        def chosen(self):
            # a file or folder inside a ticked folder goes with the folder
            ps = sorted(self.picked)
            return [self.picked[p] for p in ps if not any(q != p and self.picked[q][1] and p.startswith(q + "/") for q in ps)]

        def folders(self):
            """Back from a search to the folders."""
            self.searching = False
            self.tree.clear()
            self.fill(self.tree.invisibleRootItem(), "")

        def find(self):
            """Every folder and file on Drive whose name holds the words typed (capitals and accents ignored)."""
            import unicodedata

            def fold(t):
                t = unicodedata.normalize("NFKD", t.casefold())
                return "".join(c for c in t if not unicodedata.combining(c))
            words = fold(self.search.text()).split()
            if not words:
                self.folders()
                return
            self.searching = True
            self.tree.clear()
            wait = QTreeWidgetItem(["Searching your Drive… (the first search reads all of it; the next ones are quick)"])
            self.tree.addTopLevelItem(wait)
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            QApplication.processEvents()
            try:
                everything = drive_everything()
            except Exception as e:      # noqa: BLE001
                QApplication.restoreOverrideCursor()
                wait.setText(0, "Couldn't search: " + str(e))
                return
            QApplication.restoreOverrideCursor()
            hits = [e for e in everything if all(w in fold(e["name"]) for w in words)]
            hits.sort(key=lambda e: (not e["dir"], e["name"].lower(), e["path"].lower()))
            self.tree.clear()
            self.tree.blockSignals(True)
            have = {i["drive"] for i in self.cfg["items"]}
            for e in hits[:2000]:
                p = e["path"]
                where = p.rsplit("/", 1)[0] if "/" in p else "My Drive"
                it = QTreeWidgetItem([e["name"] + "      in " + where])
                it.setIcon(0, DIR_ICON if e["dir"] else FILE_ICON)
                it.setToolTip(0, p)
                it.setData(0, Qt.ItemDataRole.UserRole, (p, e["dir"]))
                if p in have:
                    it.setText(0, e["name"] + "   (synced)      in " + where)
                    it.setForeground(0, QBrush(QColor(C["dim"])))
                else:
                    it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    it.setCheckState(0, Qt.CheckState.Checked if p in self.picked else Qt.CheckState.Unchecked)
                if e["dir"]:
                    it.addChild(QTreeWidgetItem(["…"]))
                self.tree.addTopLevelItem(it)
            self.tree.blockSignals(False)
            if not hits:
                self.tree.addTopLevelItem(QTreeWidgetItem(["Nothing on your Drive is called that."]))
            elif len(hits) > 2000:
                self.tree.addTopLevelItem(QTreeWidgetItem(["…and %d more: add a word to narrow it." % (len(hits) - 2000)]))

        @property
        def other(self):
            """A folder chosen for these (not the home folder, as on Drive): None for the home folder."""
            p = os.path.abspath(self.where.path)
            return None if p == os.path.abspath(self.cfg["home"]) else p

    # ---------- 1.3.0: Add from This Computer (a folder here, sent up to Drive and kept in sync both ways)
    # 1.4.0: files too, several at once (dropped on the window), and the choice of just putting a copy on Drive
    class UpDialog(QDialog):
        def __init__(self, parent, cfg, locals_):
            super().__init__(parent)
            self.cfg = cfg
            self.locals = list(locals_)
            self.setWindowTitle("Put on Google Drive")
            self.resize(560, 580)
            lay = QVBoxLayout(self)
            esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;")
            if len(self.locals) == 1:
                t = QLabel("<b>%s</b> will go up to Google Drive. It stays where it is on this computer."
                           % esc(tilde(self.locals[0])))
            else:
                t = QLabel("These %d will go up to Google Drive, each under its own name. They stay where they are "
                           "on this computer:<br><b>%s</b>" % (len(self.locals), esc(", ".join(
                               os.path.basename(x) for x in self.locals[:8]) + (" …" if len(self.locals) > 8 else ""))))
            t.setWordWrap(True)
            lay.addWidget(t)
            self.name = QLineEdit(os.path.basename(self.locals[0].rstrip("/")))
            self.name.textChanged.connect(self.show_where)
            if len(self.locals) == 1:
                nr = QHBoxLayout()
                nr.addWidget(QLabel("Call it on Drive"))
                nr.addWidget(self.name, 1)
                lay.addLayout(nr)
            lay.addWidget(QLabel("Put it on Drive in (choose a folder, or leave it in My Drive):"))
            self.taken = {}             # Drive folder -> names already in it
            self.tree = QTreeWidget()
            self.tree.setHeaderHidden(True)
            self.tree.setUniformRowHeights(True)
            self.tree.itemExpanded.connect(self.expand)
            self.tree.currentItemChanged.connect(lambda *_: self.show_where())
            finger(self.tree)
            top = QTreeWidgetItem(["My Drive"])
            top.setIcon(0, DRIVE_ICON)
            top.setData(0, Qt.ItemDataRole.UserRole, "")
            self.tree.addTopLevelItem(top)
            lay.addWidget(self.tree, 1)
            self.keep = QCheckBox("Keep in sync both ways (newer over older)")
            self.keep.setChecked(True)
            self.keep.setToolTip("Untick to just put a copy on Drive, once: later changes here don't go up")
            self.keep.toggled.connect(lambda *_: self.show_where())
            lay.addWidget(self.keep)
            self.where = QLabel()
            self.where.setWordWrap(True)
            self.where.setStyleSheet("color: %s; font-size: 12px;" % C["dim"])
            self.where.setMinimumHeight(self.where.fontMetrics().lineSpacing() * 3)
            lay.addWidget(self.where)
            bot = QHBoxLayout()
            bot.addStretch(1)
            cancel = QPushButton("Cancel")
            cancel.clicked.connect(self.reject)
            self.add = QPushButton("Put on Drive")
            self.add.setObjectName("main")
            self.add.clicked.connect(self.accept)
            bot.addWidget(cancel)
            bot.addWidget(self.add)
            lay.addLayout(bot)
            self.fill(top, "")
            top.setExpanded(True)
            self.tree.setCurrentItem(top)

        def fill(self, parent, path):
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                entries = list_drive(path)
            except Exception as e:      # noqa: BLE001
                QApplication.restoreOverrideCursor()
                parent.addChild(QTreeWidgetItem(["Couldn't read this folder: " + str(e)]))
                return
            QApplication.restoreOverrideCursor()
            self.taken[path] = {e["name"] for e in entries}
            for e in entries:
                if not e["dir"]:
                    continue
                it = QTreeWidgetItem([e["name"]])
                it.setIcon(0, DIR_ICON)
                it.setData(0, Qt.ItemDataRole.UserRole, (path + "/" + e["name"]).strip("/"))
                it.addChild(QTreeWidgetItem(["…"]))
                parent.addChild(it)

        def expand(self, it):
            if it.childCount() == 1 and it.child(0).text(0) == "…":
                it.takeChild(0)
                self.fill(it, it.data(0, Qt.ItemDataRole.UserRole))

        @property
        def parent_path(self):
            it = self.tree.currentItem()
            d = it.data(0, Qt.ItemDataRole.UserRole) if it else ""
            return d if isinstance(d, str) else ""

        def names(self):
            """(this computer's path, its name on Drive) for each."""
            if len(self.locals) == 1:
                return [(self.locals[0], self.name.text().strip())]
            return [(x, os.path.basename(x.rstrip("/"))) for x in self.locals]

        def drive_of(self, name):
            return (self.parent_path + "/" + name).strip("/")

        @property
        def drive(self):
            return self.drive_of(self.names()[0][1])

        def clashes(self):
            """The names already used in the chosen Drive folder."""
            p = self.parent_path
            if p not in self.taken:
                try:
                    self.taken[p] = {e["name"] for e in list_drive(p)}
                except Exception:       # noqa: BLE001
                    self.taken[p] = set()
            return [n for _, n in self.names() if n in self.taken[p]]

        def show_where(self):
            n = self.name.text().strip()
            bad = len(self.locals) == 1 and (not n or "/" in n or n in (".", ".."))
            self.add.setEnabled(not bad)
            if bad:
                self.where.setText("Give it a name (without /).")
                return
            arrow = "   ⇄   " if self.keep.isChecked() else "   ←   "
            if len(self.locals) == 1:
                self.where.setText("On Drive: My Drive/" + self.drive + arrow + tilde(self.locals[0]))
            else:
                self.where.setText("On Drive: in My Drive/" + (self.parent_path or "").strip("/") + arrow + "these %d"
                                   % len(self.locals))
            if not self.keep.isChecked():
                self.where.setText(self.where.text() + "\nA copy, once: later changes here don't go up.")

    # ---------- 1.4.0: already on Drive: what's different, and which to upload
    class ChooseDialog(QDialog):
        STATES = {"new": ("Only here", True), "here newer": ("Newer here", True), "drive newer": ("Newer on Drive", False),
                  "same": ("The same", False), "only on drive": ("Only on Drive (left as it is)", None)}

        def __init__(self, parent, name, drive, rows, can_sync):
            super().__init__(parent)
            self.choice = "back"
            self.setWindowTitle("Already on Google Drive")
            self.resize(720, 560)
            lay = QVBoxLayout(self)
            counts = {}
            for r in rows:
                counts[r["state"]] = counts.get(r["state"], 0) + 1
            parts = ["%d %s" % (counts[k], self.STATES[k][0].split(" (")[0].lower().replace("drive", "Drive"))
                     for k in self.STATES if counts.get(k)]
            esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;")
            where = os.path.dirname(drive).strip("/")
            t = QLabel("<b>%s</b> is already on Google Drive, in My Drive%s.<br>Files: %s.<br>Tick what to upload: a "
                       "ticked file replaces the one on Drive (Drive keeps the old one in the file's versions)."
                       % (esc(name), esc("/" + where if where else ""), esc(", ".join(parts) or "none")))
            t.setWordWrap(True)
            lay.addWidget(t)
            self.tree = QTreeWidget()
            self.tree.setHeaderLabels(["File", "Here", "On Drive", ""])
            self.tree.setRootIsDecorated(False)
            self.tree.setUniformRowHeights(True)
            self.tree.itemChanged.connect(lambda *_: self.count())
            finger(self.tree)
            stamp = lambda x: time.strftime("%d %b %Y %H:%M", time.localtime(x)) if x else "—"
            self.tree.blockSignals(True)
            for r in rows:
                label, tick = self.STATES[r["state"]]
                it = QTreeWidgetItem([r["path"], stamp(r["here"]), stamp(r["there"]), label])
                it.setData(0, Qt.ItemDataRole.UserRole, r["path"])
                it.setIcon(0, FILE_ICON)
                if tick is None:
                    for c in range(4):
                        it.setForeground(c, QBrush(QColor(C["dim"])))
                else:
                    it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    it.setCheckState(0, Qt.CheckState.Checked if tick else Qt.CheckState.Unchecked)
                if r["state"] == "drive newer":
                    it.setForeground(3, QBrush(QColor(C["warn"])))
                self.tree.addTopLevelItem(it)
            self.tree.blockSignals(False)
            self.tree.setColumnWidth(0, 300)
            self.tree.setColumnWidth(1, 130)
            self.tree.setColumnWidth(2, 130)
            lay.addWidget(self.tree, 1)
            row = QHBoxLayout()
            for txt, fn in (("Tick All", lambda: self.tick(lambda st: True)),
                            ("Tick None", lambda: self.tick(lambda st: False)),
                            ("Only New and Newer Here", lambda: self.tick(lambda st: st in ("Only here", "Newer here")))):
                b = QPushButton(txt)
                b.clicked.connect(fn)
                row.addWidget(b)
            row.addStretch(1)
            self.n = QLabel()
            self.n.setStyleSheet("color: %s;" % C["dim"])
            row.addWidget(self.n)
            lay.addLayout(row)
            bot = QHBoxLayout()
            back = QPushButton("Back")
            back.setToolTip("Choose another name or place on Drive")
            back.clicked.connect(self.reject)
            bot.addWidget(back)
            bot.addStretch(1)
            if can_sync:
                sy = QPushButton("Sync Both Ways Instead")
                sy.setToolTip("Put the two together and keep them in sync: anything in only one goes to the other; "
                              "where a file is in both, the newer wins and the older is kept as a copy")
                sy.clicked.connect(lambda: self.done_with("sync"))
                bot.addWidget(sy)
            self.up = QPushButton("Upload Ticked")
            self.up.setObjectName("main")
            self.up.setToolTip("Upload just the ticked files, once (this isn't then kept in sync)")
            self.up.clicked.connect(lambda: self.done_with("upload"))
            bot.addWidget(self.up)
            lay.addLayout(bot)
            self.count()

        def tick(self, want):
            for k in range(self.tree.topLevelItemCount()):
                it = self.tree.topLevelItem(k)
                if it.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                    it.setCheckState(0, Qt.CheckState.Checked if want(it.text(3)) else Qt.CheckState.Unchecked)

        def ticked(self):
            out = []
            for k in range(self.tree.topLevelItemCount()):
                it = self.tree.topLevelItem(k)
                if it.flags() & Qt.ItemFlag.ItemIsUserCheckable and it.checkState(0) == Qt.CheckState.Checked:
                    out.append(it.data(0, Qt.ItemDataRole.UserRole))
            return out

        def count(self):
            n = len(self.ticked())
            self.n.setText("%d ticked to upload" % n if n else "Nothing ticked")
            self.up.setEnabled(bool(n))

        def done_with(self, what):
            self.choice = what
            self.accept()

    # ---------- settings
    class SettingsDialog(QDialog):
        def __init__(self, parent, cfg):
            super().__init__(parent)
            self.cfg = cfg
            self.setWindowTitle("Ross Sync Settings")
            lay = QVBoxLayout(self)
            form = QFormLayout()
            self.home = FolderRow(self, cfg["home"])
            self.home.setMinimumWidth(460)
            form.addRow("Home folder:", self.home)
            self.every = QSpinBox()
            self.every.setRange(1, 120)
            self.every.setValue(int(cfg.get("every", 5)))
            self.every.setSuffix(" minutes")
            form.addRow("Sync every:", self.every)
            self.auto = QCheckBox("Start Ross Sync when I log in")
            self.auto.setChecked(bool(cfg.get("autostart", True)))
            form.addRow("", self.auto)
            lay.addLayout(form)
            note = QLabel("Changing the home folder applies to what you add from now on; items already "
                          "synced stay where they are.")
            note.setWordWrap(True)
            note.setStyleSheet("color: %s; font-size: 12px;" % C["dim"])
            lay.addWidget(note)
            row = QHBoxLayout()
            kept = QPushButton("Open Kept Copies")
            kept.setToolTip("Files removed or replaced on this computer by a sync are kept here.")
            kept.clicked.connect(lambda: (os.makedirs(KEPT, exist_ok=True), subprocess.Popen(["xdg-open", KEPT])))
            row.addWidget(kept)
            out = QPushButton("Sign Out of Google Drive")
            out.clicked.connect(self.sign_out)
            out.setVisible(not is_fake_remote())
            row.addWidget(out)
            row.addStretch(1)
            lay.addLayout(row)
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(self.accept)
            bb.rejected.connect(self.reject)
            lay.addWidget(bb)
            self.signed_out = False


        def sign_out(self):
            if QMessageBox.question(self, "Sign Out", "Sign out of Google Drive? Syncing stops until you sign in "
                                    "again. Your files stay where they are.") == QMessageBox.StandardButton.Yes:
                sign_out()
                self.signed_out = True
                self.accept()

    # ---------- the main window
    class Main(QWidget):
        def __init__(self):
            super().__init__()
            self.cfg = load_config()
            for it in self.cfg["items"]:
                if it.get("status") in ("syncing", "waiting"):
                    it["status"] = "ok" if it.get("first_done") else "new"
            self.setWindowTitle(APP)
            self.resize(660, 470)
            self.setAcceptDrops(True)           # 1.4.0
            self.syncer = Syncer(self.cfg)
            self.syncer.changed.connect(self.refresh)
            lay = QVBoxLayout(self)
            lay.setContentsMargins(16, 14, 16, 14)
            top = QHBoxLayout()
            self.status = QLabel()
            f = self.status.font()
            f.setPointSizeF(f.pointSizeF() * 1.05)
            self.status.setFont(f)
            top.addWidget(self.status, 1)
            gear = QPushButton("Settings…")
            gear.clicked.connect(self.settings)
            top.addWidget(gear)
            lay.addLayout(top)
            self.listbox = QFrame()
            self.listbox.setObjectName("list")
            self.rows = QVBoxLayout(self.listbox)
            self.rows.setContentsMargins(0, 0, 0, 0)
            self.rows.setSpacing(0)
            sc = QScrollArea()
            finger(sc)
            sc.setWidgetResizable(True)
            sc.setFrameShape(QFrame.Shape.NoFrame)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            holder = QWidget()
            hl = QVBoxLayout(holder)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.addWidget(self.listbox)
            hl.addStretch(1)
            sc.setWidget(holder)
            lay.addWidget(sc, 1)
            bot = QHBoxLayout()
            self.addb = QPushButton("Add from Google Drive…")
            self.addb.setObjectName("main")
            self.addb.clicked.connect(self.add)
            self.upb = QPushButton("Add from This Computer…")       # 1.3.0
            self.upb.setToolTip("Send a folder on this computer up to Google Drive, and keep the two in sync "
                                "(or drop files and folders on this window)")
            self.upb.clicked.connect(self.add_here)
            self.syncb = QPushButton("Sync Now")
            self.syncb.clicked.connect(lambda: self.sync_all(force=True))
            self.pauseb = QPushButton()
            self.pauseb.clicked.connect(self.toggle_pause)
            self.wholeb = QPushButton("Whole Drive…")
            self.wholeb.clicked.connect(self.whole)
            bot.addWidget(self.addb)
            bot.addWidget(self.upb)
            bot.addWidget(self.syncb)
            bot.addStretch(1)
            bot.addWidget(self.pauseb)
            bot.addWidget(self.wholeb)
            lay.addLayout(bot)
            self.signin_btn = None

            # changes on this computer: synced soon after; Drive's changes: every few minutes
            self.watcher = QFileSystemWatcher(self)
            self.watcher.directoryChanged.connect(self.local_change)
            self.soon = {}
            self.soon_timer = QTimer(self)
            self.soon_timer.setSingleShot(True)
            self.soon_timer.timeout.connect(self.sync_soon)
            self.timer = QTimer(self)
            self.timer.timeout.connect(lambda: self.sync_all())
            self.timer.start(max(1, int(self.cfg.get("every", 5))) * 60 * 1000)
            self.tick = QTimer(self)
            self.tick.timeout.connect(self.refresh)
            self.tick.start(30000)

            self.tray = None
            if QSystemTrayIcon.isSystemTrayAvailable():
                self.tray = QSystemTrayIcon(ICONS["ok"], self)
                m = QMenu()
                m.addAction("Open Ross Sync", self.show_me)
                m.addAction("Sync Now", lambda: self.sync_all(force=True))
                self.tray_pause = m.addAction("Pause", self.toggle_pause)
                m.addSeparator()
                m.addAction("Quit", self.quit)
                self.tray.setContextMenu(m)
                self.tray.activated.connect(lambda r: self.show_me() if r in (
                    QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
                self.tray.show()
            server.newConnection.connect(self.other_start)
            write_autostart(bool(self.cfg.get("autostart", True)))
            self.refresh()
            self.watch()
            QTimer.singleShot(1500, lambda: self.sync_all())

        # --- the list
        def refresh(self):
            while self.rows.count():
                w = self.rows.takeAt(0).widget()
                if w:
                    w.hide()            # gone at once, not when Qt gets round to deleting it
                    w.deleteLater()
            items = self.cfg["items"]
            if not signed_in():
                self.rows.addWidget(self.signin_row())
            elif not items:
                e = QLabel("Nothing synced yet.\n\nPress “Add from Google Drive…” and tick the folders or files "
                           "to keep the same here and on Drive, or “Add from This Computer…” to put a folder that's "
                           "here on Drive. Or drop files and folders here.")
                e.setWordWrap(True)
                e.setAlignment(Qt.AlignmentFlag.AlignCenter)
                e.setStyleSheet("color: %s; padding: 40px 20px;" % C["dim"])
                self.rows.addWidget(e)
            for k, it in enumerate(items):
                self.rows.addWidget(self.row(it, k))
            self.addb.setEnabled(signed_in())
            self.upb.setEnabled(signed_in())
            self.wholeb.setEnabled(signed_in() and not any(i["kind"] == "whole" for i in items))
            self.syncb.setEnabled(signed_in() and bool(items))
            paused = bool(self.cfg.get("paused"))
            self.pauseb.setText("Resume" if paused else "Pause")
            # the line at the top, and the tray
            st = [i.get("status") for i in items]
            if not signed_in():
                txt, col, ic = "Not signed in to Google Drive", C["warn"], "warn"
            elif paused:
                txt, col, ic = "⏸ Paused · nothing syncs until you resume", C["dim"], "paused"
            elif self.syncer.busy() or "waiting" in st or "syncing" in st:
                txt, col, ic = "⟳ Syncing…", C["busy"], "busy"
            elif "bad" in st:
                txt, col, ic = "⚠ Something couldn't sync · see below", C["bad"], "bad"
            elif not items:
                txt, col, ic = "", C["dim"], "ok"
            else:
                last = max([i.get("last_sync") or 0 for i in items] or [0])
                txt, col, ic = "● All up to date · last synced " + ago(last), C["ok"], "ok"
            up = getattr(self, "up_note", None)        # 1.4.0: copies being put on Drive, or just put
            if up and (getattr(self, "up_proc", None) or time.time() - up[1] < 120):
                txt = up[0] + ("  ·  " + txt if txt else "")
            self.status.setText(txt)
            self.status.setStyleSheet("color: %s;" % col)
            if self.tray:
                self.tray.setIcon(ICONS[ic])
                self.tray.setToolTip("Ross Sync · " + (txt.lstrip("●⟳⚠⏸ ") or "ready"))
                self.tray_pause.setText("Resume" if paused else "Pause")

        def signin_row(self):
            w = QWidget()
            l = QVBoxLayout(w)
            l.setContentsMargins(24, 30, 24, 30)
            t = QLabel("<b>Sign in to Google Drive</b><br><br>Ross Sync opens Google's sign-in page in your browser. "
                       "Sign in and allow access; then come back here.")
            t.setWordWrap(True)
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l.addWidget(t)
            b = QPushButton("Sign In…")
            b.setObjectName("main")
            b.clicked.connect(self.sign_in)
            l.addWidget(b, 0, Qt.AlignmentFlag.AlignCenter)
            own = QPushButton(("Using your own Google app · change…" if self.cfg.get("client_id") else
                               "Google says it's busy (“limits how quickly an app can get new users”)? Use your own Google app…"))
            own.setObjectName("link")
            own.setStyleSheet("color: %s;" % C["main"])
            own.clicked.connect(self.own_app)
            l.addWidget(own, 0, Qt.AlignmentFlag.AlignCenter)
            self.signin_note = QLabel("")
            self.signin_note.setWordWrap(True)
            self.signin_note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.signin_note.setOpenExternalLinks(True)
            self.signin_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l.addWidget(self.signin_note)
            return w

        def row(self, it, k):
            fr = QFrame()
            if k:
                fr.setObjectName("row")
            h = QHBoxLayout(fr)
            h.setContentsMargins(12, 9, 10, 9)
            ic = QLabel()
            ic.setPixmap((DRIVE_ICON if it["kind"] == "whole" else DIR_ICON if it["kind"] == "folder" else FILE_ICON)
                         .pixmap(QSize(22, 22)))
            h.addWidget(ic)
            v = QVBoxLayout()
            v.setSpacing(1)
            n = QLabel(it["name"] if it["kind"] != "whole" else "The whole of Google Drive")
            f = n.font()
            f.setBold(True)
            n.setFont(f)
            v.addWidget(n)
            drive = "Drive: " + (it["drive"] or "My Drive")
            p = QLabel(drive + "  ⇄  " + tilde(it["local"]))
            p.setStyleSheet("color: %s; font-size: 12px;" % C["dim"])
            p.setToolTip(drive + "  ⇄  " + it["local"])
            p.setMinimumWidth(40)
            p.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            n.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            v.addWidget(p)
            h.addLayout(v, 1)
            s = it.get("status") or "new"
            if it.get("paused") and s != "syncing":
                txt, col = "⏸ Paused", C["dim"]
            elif self.cfg.get("paused") and s not in ("bad",):
                txt, col = "⏸ Paused", C["dim"]
            elif s == "syncing":
                txt, col = "⟳ Syncing…", C["busy"]
            elif s == "waiting":
                txt, col = "⟳ Waiting…", C["busy"]
            elif s == "bad":
                txt, col = "⚠ Couldn't sync", C["bad"]
            elif s == "warn":
                txt, col = "⚠ Changed on both · older kept", C["warn"]
            elif s == "new":
                txt, col = "Not synced yet", C["dim"]
            else:
                txt, col = "✓ Up to date", C["ok"]
            st = QPushButton(txt)
            st.setObjectName("link")
            st.setStyleSheet("color: %s; text-align: left;" % col)
            st.setToolTip((it.get("message") or "") + ("\n" if it.get("message") else "") +
                          "Last synced " + ago(it.get("last_sync")) + ". Click for details.")
            st.clicked.connect(lambda _=False, i=it: self.details(i))
            st.setMinimumWidth(170)
            h.addWidget(st)
            pa = QPushButton("Resume" if it.get("paused") else "Pause")       # 1.2.0
            pa.setObjectName("link")
            pa.setToolTip("Start syncing this again" if it.get("paused") else
                          "Stop syncing just this one for now (the others go on); its files stay as they are")
            pa.clicked.connect(lambda _=False, i=it: self.pause_item(i))
            h.addWidget(pa)
            op = QPushButton("Open")
            op.setObjectName("link")
            op.setToolTip("Open it on this computer")
            op.clicked.connect(lambda _=False, i=it: subprocess.Popen(
                ["xdg-open", i["local"] if i["kind"] != "file" else os.path.dirname(i["local"])]))
            h.addWidget(op)
            rm = QPushButton("Remove")
            rm.setObjectName("link")
            rm.setToolTip("Stop syncing it (its files stay here and on Drive)")
            rm.clicked.connect(lambda _=False, i=it: self.remove(i))
            h.addWidget(rm)
            return fr

        def details(self, it):
            d = QDialog(self)
            d.setWindowTitle(it["name"])
            d.resize(640, 420)
            l = QVBoxLayout(d)
            msg = it.get("message") or ("Up to date." if it.get("status") == "ok" else "")
            head = QLabel("<b>%s</b><br>Drive: %s<br>This computer: %s<br>Last synced %s.%s" % (
                it["name"], it["drive"] or "My Drive", it["local"], ago(it.get("last_sync")),
                ("<br><br>" + msg) if msg else ""))
            head.setWordWrap(True)
            head.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            l.addWidget(head)
            log = QPlainTextEdit()
            finger(log)
            log.setReadOnly(True)
            try:
                with open(log_path(it), encoding="utf-8") as f:
                    log.setPlainText(f.read()[-60000:])
            except OSError:
                log.setPlainText("(No sync recorded yet.)")
            log.setFont(QFont("monospace", 9))
            l.addWidget(log, 1)
            row = QHBoxLayout()
            again = QPushButton("Sync This Now")
            again.clicked.connect(lambda: (d.accept(), it.get("paused") and self.pause_item(it, False), self.syncer.enqueue([it])))
            row.addWidget(again)
            pz = QPushButton("Resume Syncing This" if it.get("paused") else "Pause This")
            pz.clicked.connect(lambda: (d.accept(), self.pause_item(it)))
            row.addWidget(pz)
            if it.get("safety"):
                anyway = QPushButton("Sync Anyway")
                anyway.setToolTip("Sync even though a great many files changed or would be deleted")
                anyway.clicked.connect(lambda: (d.accept(), it.__setitem__("force_once", True), self.syncer.enqueue([it])))
                row.addWidget(anyway)
            row.addStretch(1)
            close = QPushButton("Close")
            close.clicked.connect(d.accept)
            row.addWidget(close)
            l.addLayout(row)
            d.exec()

        # --- actions
        def sign_in(self):
            old = getattr(self, "sproc", None)
            if old is not None and old.state() != QProcess.ProcessState.NotRunning:
                # a sign-in still waiting (its browser page closed or refused): this one replaces it
                try:
                    old.finished.disconnect()
                except (TypeError, RuntimeError):
                    pass
                old.kill()
                old.waitForFinished(3000)
            self.signin_note.setText("Waiting for you to sign in in your browser…")
            self.sproc = QProcess(self)
            self.sproc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self.stext = ""

            def read():
                self.stext += bytes(self.sproc.readAllStandardOutput()).decode("utf-8", "replace")
                m = re.search(r"(http://127\.0\.0\.1:\d+/auth\?state=\S+)", self.stext)
                if m:
                    self.signin_note.setText("Waiting for you to sign in in your browser…<br><br>If no browser "
                                             "opened, open this link in one:<br><a href='%s'>%s</a>" % (m.group(1),
                                                                                                         m.group(1)))

            def done(code, _s):
                if code == 0 and signed_in():
                    self.refresh()
                    if self.tray:
                        self.tray.showMessage(APP, "Signed in to Google Drive.", ICONS["ok"], 4000)
                else:
                    self.refresh()
                    QMessageBox.warning(self, "Sign In", "Signing in didn't finish.\n\n" + (last_error(self.stext) or
                                                                                         self.stext[-400:]))
            self.sproc.readyReadStandardOutput.connect(read)
            self.sproc.finished.connect(done)
            os.makedirs(CONF_DIR, exist_ok=True)
            cmd = sign_in_cmd(self.cfg.get("client_id", ""), self.cfg.get("client_secret", ""))
            self.sproc.start(cmd[0], cmd[1:])

        def own_app(self):
            d = QDialog(self)
            d.setWindowTitle("Your Own Google App")
            d.resize(620, 520)
            l = QVBoxLayout(d)
            t = QLabel(
                "Ross Sync signs in through rclone's Google app, which everyone using rclone shares, so Google "
                "sometimes makes new sign-ins wait. Your own Google app has no queue. Making one takes about ten "
                "minutes, once:<ol>"
                "<li>Go to <a href='https://console.cloud.google.com/'>console.cloud.google.com</a>, signed in with "
                "your Google account, and create a project (call it Ross Sync).</li>"
                "<li><b>APIs &amp; Services ▸ Library</b>: find <b>Google Drive API</b> and press Enable.</li>"
                "<li><b>Google Auth Platform</b> (the OAuth consent screen): Get started; app name Ross Sync; your "
                "email; Audience <b>External</b>; finish.</li>"
                "<li><b>Audience</b>: press <b>Publish app</b> (otherwise Google signs you out every week).</li>"
                "<li><b>Clients ▸ Create client</b>: type <b>Desktop app</b>, name Ross Sync, Create. Copy its "
                "<b>Client ID</b> and <b>Client secret</b> into the boxes below.</li></ol>"
                "When you then sign in, Google warns “Google hasn't verified this app”: it's your own, so press "
                "<b>Advanced ▸ Go to Ross Sync</b>, and allow access.")
            t.setWordWrap(True)
            t.setOpenExternalLinks(True)
            t.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            l.addWidget(t)
            form = QFormLayout()
            cid = QLineEdit(self.cfg.get("client_id", ""))
            cid.setPlaceholderText("…apps.googleusercontent.com")
            sec = QLineEdit(self.cfg.get("client_secret", ""))
            sec.setPlaceholderText("GOCSPX-…")
            form.addRow("Client ID:", cid)
            form.addRow("Client secret:", sec)
            l.addLayout(form)
            bb = QDialogButtonBox()
            go = bb.addButton("Save and Sign In", QDialogButtonBox.ButtonRole.AcceptRole)
            go.setObjectName("main")
            clear = bb.addButton("Use rclone's App Again", QDialogButtonBox.ButtonRole.ResetRole)
            bb.addButton(QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(d.accept)
            bb.rejected.connect(d.reject)
            clear.clicked.connect(lambda: (cid.clear(), sec.clear()))
            l.addWidget(bb)
            if d.exec() != QDialog.DialogCode.Accepted:
                return
            a, b = cid.text().strip(), sec.text().strip()
            if bool(a) != bool(b) or (a and not a.endswith(".apps.googleusercontent.com")):
                QMessageBox.warning(self, "Your Own Google App", "Both are needed: the Client ID (it ends in "
                                    ".apps.googleusercontent.com) and the Client secret.")
                return
            self.cfg["client_id"], self.cfg["client_secret"] = a, b
            save_config(self.cfg)
            self.refresh()
            self.sign_in()

        def add(self):
            if not self.cfg.get("home_set"):
                wd = WhereDialog(self, self.cfg["home"])
                if wd.exec() != QDialog.DialogCode.Accepted:
                    return
                self.cfg["home"] = os.path.abspath(wd.row.path)
                self.cfg["home_set"] = True
                save_config(self.cfg)
            dlg = AddDialog(self, self.cfg)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            added = []
            for path, is_dir in dlg.chosen():
                kind = "folder" if is_dir else "file"
                local = os.path.join(dlg.other, os.path.basename(path)) if dlg.other else default_local(self.cfg, kind, path)
                it = new_item(kind, path, local)
                self.cfg["items"].append(it)
                added.append(it)
            save_config(self.cfg)
            self.refresh()
            self.watch()
            self.syncer.enqueue(added)

        def add_here(self, paths=None):
            """1.3.0: a folder on this computer, sent up to Drive and kept in sync both ways. 1.4.0: files too,
            several at once (dropped on the window), or just a copy put on Drive."""
            if not signed_in():
                self.sign_in()
                return
            if not paths:
                d = QFileDialog.getExistingDirectory(self, "Choose a Folder to Put on Google Drive", HOME)
                paths = [d] if d else []
            paths = [os.path.abspath(p) for p in paths if p]
            if not paths:
                return
            bad = [(p, place_problem(self.cfg, p)) for p in paths if not os.path.exists(p)]
            dlg = UpDialog(self, self.cfg, [p for p in paths if os.path.exists(p)])
            if bad and not dlg.locals:
                QMessageBox.information(self, "Put on Google Drive", bad[0][1])
                return
            while True:
                if dlg.exec() != QDialog.DialogCode.Accepted:
                    return
                keep = dlg.keep.isChecked()
                if keep:
                    why = [(p, place_problem(self.cfg, p)) for p, _ in dlg.names()]
                    why = [w for _, w in why if w]
                    if why:
                        QMessageBox.information(self, "Put on Google Drive",
                                                "\n\n".join(why) + "\n\nOr untick “Keep in sync” to put just a "
                                                "copy on Drive.")
                        continue
                    synced = {i["drive"] for i in self.cfg["items"] if i["kind"] != "whole"}
                    dup = [n for _, n in dlg.names() if dlg.drive_of(n) in synced]
                    if dup:
                        QMessageBox.information(self, "Put on Google Drive", "“%s” in that Drive folder is already "
                                                "synced. Choose another name or place." % dup[0])
                        continue
                # 1.4.0: already on Drive: what's different, and which to upload (or, kept in sync, both ways)
                cl = set(dlg.clashes())
                plan, back = [], False
                for p, n in dlg.names():
                    if n not in cl:
                        plan.append((p, n, "sync" if keep else "upload", None))
                        continue
                    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                    try:
                        rows = compare(p, dlg.drive_of(n))
                    finally:
                        QApplication.restoreOverrideCursor()
                    cd = ChooseDialog(self, n, dlg.drive_of(n), rows, keep)
                    if cd.exec() != QDialog.DialogCode.Accepted:
                        back = True
                        break
                    plan.append((p, n, cd.choice, cd.ticked() if cd.choice == "upload" else None))
                if back:
                    continue
                break
            ups = [(p, dlg.drive_of(n), only) for p, n, what, only in plan if what == "upload"]
            if ups:
                self.upload_once(ups)
            added = []
            for p, n in [(p, n) for p, n, what, _ in plan if what == "sync"]:
                it = new_item("file" if os.path.isfile(p) else "folder", dlg.drive_of(n), p)
                it["from_here"] = True
                self.cfg["items"].append(it)
                added.append(it)
            save_config(self.cfg)
            self.refresh()
            self.watch()
            self.syncer.enqueue(added)

        def upload_once(self, pairs):
            """1.4.0: copies put on Drive, one after another, in the background; said when done."""
            self.uploads = getattr(self, "uploads", []) + list(pairs)
            if getattr(self, "up_proc", None):
                return
            self.up_done, self.up_bad = getattr(self, "up_done", []), getattr(self, "up_bad", [])
            self.next_upload()

        def next_upload(self):
            if not self.uploads:
                self.up_proc = None
                n, bad = self.up_done, self.up_bad
                self.up_done, self.up_bad = [], []
                msg = ("Put on Google Drive: " + ", ".join(n)) if not bad else (
                    "Put on Google Drive: %s. Couldn't: %s" % (", ".join(n) or "nothing", "; ".join(bad[:3])))
                import glob
                for f in glob.glob(os.path.join(STATE_DIR, "upload-*.txt")):
                    try:
                        os.remove(f)
                    except OSError:
                        pass
                self.up_note = (("✓ " if not bad else "⚠ ") + msg, time.time())
                self.refresh()
                if self.tray and not self.isVisible():
                    self.tray.showMessage(APP, msg)
                return
            local, drive, only = self.uploads.pop(0)
            if only is not None and os.path.isfile(local):
                only = None             # a file on its own: ticked, so it goes
            self.up_note = ("⟳ Putting “%s” on Google Drive…" % os.path.basename(local), time.time())
            self.refresh()
            try:
                if os.path.isfile(local):
                    drive_mkdir(os.path.dirname(drive))
                cmd = upload_cmd(local, drive, only)
            except Exception as e:      # noqa: BLE001
                self.up_bad.append("“%s”: %s" % (os.path.basename(local), e))
                QTimer.singleShot(0, self.next_upload)
                return
            pr = QProcess(self)
            pr.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self.up_proc = pr

            def done(code, _s, pr=pr, local=local, only=only):
                text = bytes(pr.readAll()).decode("utf-8", "replace")
                if code:
                    self.up_bad.append("“%s”: %s" % (os.path.basename(local), last_error(text) or "failed (%d)" % code))
                else:
                    k = len(only) if only is not None else 0
                    self.up_done.append("“%s”" % os.path.basename(local) + (" (%d file%s)" % (k, "" if k == 1 else "s") if k else ""))
                pr.deleteLater()
                self.next_upload()
            pr.finished.connect(done)
            pr.start(cmd[0], cmd[1:])

        # --- 1.4.0: drop files or folders on the window to put them on Google Drive
        def dragEnterEvent(self, e):
            if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()) and signed_in():
                e.acceptProposedAction()
                self.listbox.setStyleSheet("QFrame#list { border: 2px dashed %s; }" % C["busy"])
                self.status.setText("Drop to put it on Google Drive")

        def dragMoveEvent(self, e):
            if e.mimeData().hasUrls():
                e.acceptProposedAction()

        def dragLeaveEvent(self, e):
            self.listbox.setStyleSheet("")
            self.refresh()

        def dropEvent(self, e):
            self.listbox.setStyleSheet("")
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            e.acceptProposedAction()
            self.refresh()
            if paths:
                QTimer.singleShot(0, lambda: self.add_here(paths))

        def whole(self):
            if not self.cfg.get("home_set"):
                wd = WhereDialog(self, self.cfg["home"])
                if wd.exec() != QDialog.DialogCode.Accepted:
                    return
                self.cfg["home"] = os.path.abspath(wd.row.path)
                self.cfg["home_set"] = True
                save_config(self.cfg)
            used = drive_used()
            if QMessageBox.question(
                    self, "The Whole of Google Drive",
                    "Keep the whole of your Google Drive in sync with\n%s ?\n\nThe first sync copies everything%s, "
                    "which can take a long time and needs that much free space here." % (
                        self.cfg["home"], (" (" + used + " on Drive)") if used else "")) != QMessageBox.StandardButton.Yes:
                return
            it = new_item("whole", "", default_local(self.cfg, "whole", ""))
            self.cfg["items"].append(it)
            save_config(self.cfg)
            self.refresh()
            self.watch()
            self.syncer.enqueue([it])

        def remove(self, it):
            name = it["name"] if it["kind"] != "whole" else "the whole of Google Drive"
            if QMessageBox.question(self, "Remove", "Stop syncing “%s”?\n\nIts files stay where they are, on this "
                                    "computer and on Drive." % name) != QMessageBox.StandardButton.Yes:
                return
            if self.syncer.current and self.syncer.current["id"] == it["id"]:
                self.syncer.stop()
            self.cfg["items"] = [i for i in self.cfg["items"] if i["id"] != it["id"]]
            self.syncer.queue = [q for q in self.syncer.queue if q["id"] != it["id"]]
            shutil.rmtree(os.path.join(STATE_DIR, "bisync", it["id"]), ignore_errors=True)
            save_config(self.cfg)
            self.refresh()
            self.watch()

        def pause_item(self, it, on=None):
            """1.2.0: pause one folder (or file), or set it going again."""
            on = (not it.get("paused")) if on is None else on
            if on:
                it["paused"] = True
                self.syncer.queue[:] = [q for q in self.syncer.queue if q["id"] != it["id"]]
                if it.get("status") == "waiting":
                    it["status"] = "ok" if it.get("last_sync") else "new"
            else:
                it.pop("paused", None)
            save_config(self.cfg)
            self.refresh()
            if not on and not self.cfg.get("paused"):
                self.syncer.enqueue([it])

        def toggle_pause(self):
            self.cfg["paused"] = not self.cfg.get("paused")
            save_config(self.cfg)
            if self.cfg["paused"]:
                self.syncer.stop()
            self.refresh()
            if not self.cfg["paused"]:
                self.sync_all(force=True)

        def sync_all(self, force=False):
            if self.cfg.get("paused") or not signed_in():
                return
            self.syncer.enqueue(list(self.cfg["items"]))

        def settings(self):
            d = SettingsDialog(self, self.cfg)
            if d.exec() != QDialog.DialogCode.Accepted:
                return
            if d.signed_out:
                self.syncer.stop()
                self.refresh()
                return
            self.cfg["home"] = os.path.abspath(d.home.path or self.cfg["home"])
            self.cfg["home_set"] = True
            self.cfg["every"] = d.every.value()
            self.cfg["autostart"] = d.auto.isChecked()
            write_autostart(self.cfg["autostart"])
            self.timer.start(self.cfg["every"] * 60 * 1000)
            save_config(self.cfg)
            self.refresh()

        # --- changes made on this computer
        def watch(self):
            old = self.watcher.directories()
            if old:
                self.watcher.removePaths(old)
            self.dir_item = {}
            budget = 4000
            for it in self.cfg["items"]:
                top = it["local"] if it["kind"] != "file" else os.path.dirname(it["local"])
                if not os.path.isdir(top):
                    continue
                for root, dirs, _files in os.walk(top):
                    dirs[:] = [d for d in dirs if not d.startswith(".")]
                    self.dir_item.setdefault(root, []).append(it["id"])
                    budget -= 1
                    if budget <= 0 or it["kind"] == "file":
                        break
                if budget <= 0:
                    break
            if self.dir_item:
                self.watcher.addPaths(list(self.dir_item))

        def local_change(self, path):
            if self.syncer.busy():
                return          # the sync's own changes (and anything else: the next sync finds it)
            for iid in self.dir_item.get(path, []):
                self.soon[iid] = True
            self.soon_timer.start(15000)

        def sync_soon(self):
            ids, self.soon = self.soon, {}
            items = [i for i in self.cfg["items"] if i["id"] in ids]
            if items and not self.cfg.get("paused"):
                self.syncer.enqueue(items)
            QTimer.singleShot(3000, self.watch)

        # --- windows
        def other_start(self):
            c = server.nextPendingConnection()
            if c:
                c.readyRead.connect(lambda: self.show_me())

        def show_me(self):
            self.show()
            self.raise_()
            self.activateWindow()

        def closeEvent(self, e):
            if self.tray:
                e.ignore()
                self.hide()
                if not getattr(self, "told", False):
                    self.told = True
                    self.tray.showMessage(APP, "Ross Sync keeps syncing in the background. Its icon is here.",
                                          ICONS["ok"], 4000)
            else:
                e.accept()
                self.quit()

        def quit(self):
            self.syncer.stop()
            save_config(self.cfg)
            app.quit()

    w = Main()
    if "--tray" not in sys.argv or not w.tray:
        w.show()
    shots = os.environ.get("ROSS_SYNC_TEST_SHOTS")         # (the tests: pictures of the windows, then quit)
    if shots:
        def shoot():
            w.grab().save(os.path.join(shots, "main.png"))
            if not signed_in():             # the sign-in screen: its "own Google app" dialog too
                QTimer.singleShot(400, lambda: [x.grab().save(os.path.join(shots, "own.png")) or x.reject()
                                                for x in app.topLevelWidgets() if isinstance(x, QDialog) and x.isVisible()])
                QTimer.singleShot(900, w.quit)
                w.own_app()
                return
            d = AddDialog(w, w.cfg)
            d.show()
            first = d.tree.topLevelItem(1)
            if first:
                d.tree.expandItem(first)
                for k in range(first.childCount()):
                    c = first.child(k)
                    if c.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                        c.setCheckState(0, Qt.CheckState.Checked)
                        break
            def where():
                d.grab().save(os.path.join(shots, "add.png"))
                d.reject()
                wd = WhereDialog(w, w.cfg["home"])
                wd.show()
                QTimer.singleShot(400, lambda: (wd.grab().save(os.path.join(shots, "where.png")), wd.reject(), up()))

            def up():                       # 1.3.0: Add from This Computer
                ud = UpDialog(w, w.cfg, (os.environ.get("ROSS_SYNC_TEST_UP") or os.path.join(HOME, "Documents")).split("|"))
                ud.show()
                top = ud.tree.topLevelItem(0)
                if top and top.childCount():
                    ud.tree.setCurrentItem(top.child(0))
                QTimer.singleShot(400, lambda: (ud.grab().save(os.path.join(shots, "up.png")), ud.reject(), drop()))

            def drop():                     # 1.4.0: files dropped on the window; already on Drive: the choosing
                paths = [x for x in os.environ.get("ROSS_SYNC_TEST_DROP", "").split("|") if x]
                if not paths:
                    return w.quit()
                QtCore_ = QtCore

                def visible(kind):
                    return [x for x in app.topLevelWidgets() if isinstance(x, kind) and x.isVisible()]

                def up_dialog():
                    for d in visible(UpDialog):
                        if os.environ.get("ROSS_SYNC_TEST_ONCE"):
                            d.keep.setChecked(False)
                        d.grab().save(os.path.join(shots, "drop.png"))
                        QTimer.singleShot(300, choose)
                        d.accept()

                def choose():
                    for d in visible(ChooseDialog):
                        d.grab().save(os.path.join(shots, "choose.png"))
                        d.done_with("upload")
                    QTimer.singleShot(3000, lambda: (w.grab().save(os.path.join(shots, "dropped.png")), w.quit()))
                md = QtCore_.QMimeData()
                md.setUrls([QtCore_.QUrl.fromLocalFile(x) for x in paths])
                pos = QPointF(200, 100)
                act = Qt.DropAction.CopyAction
                QApplication.sendEvent(w, QtGui.QDragEnterEvent(pos.toPoint(), act, md, Qt.MouseButton.NoButton,
                                                                Qt.KeyboardModifier.NoModifier))
                w.grab().save(os.path.join(shots, "dragging.png"))
                QTimer.singleShot(200, up_dialog)
                QApplication.sendEvent(w, QtGui.QDropEvent(pos, act, md, Qt.MouseButton.NoButton,
                                                           Qt.KeyboardModifier.NoModifier))
            QTimer.singleShot(500, where)
        QTimer.singleShot(int(os.environ.get("ROSS_SYNC_TEST_WAIT", "6000")), shoot)
    return app.exec()


if __name__ == "__main__":
    if "--version" in sys.argv:
        print(APP, VERSION)
        sys.exit(0)
    sys.exit(main())

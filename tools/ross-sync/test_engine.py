"""Ross Sync's syncing, tested with a folder standing in for Google Drive.
    ROSS_SYNC_RCLONE=/path/to/rclone python3 test_engine.py"""
import os, sys, tempfile, time, shutil
T = tempfile.mkdtemp()
os.environ.update(HOME=T, XDG_CONFIG_HOME=T + "/cfg", XDG_STATE_HOME=T + "/state", XDG_DATA_HOME=T + "/data",
                  ROSS_SYNC_REMOTE=T + "/Drive")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ross_sync as R
fails = []
def check(c, m):
    print(("  ok   " if c else "  FAIL ") + m, flush=True)
    if not c: fails.append(m)
def put(p, t, age=0):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(t)
    if age: os.utime(p, (time.time() - age, time.time() - age))
def read(p):
    try: return open(p).read()
    except OSError: return None
D = T + "/Drive"
put(D + "/Writing/Kanvi/ch1.docx", "chapter one", 600)
put(D + "/Writing/Kanvi/notes/n.txt", "note", 600)
put(D + "/Writing/Pynter.docx", "pynter", 600)
put(D + "/Writing/Listen.docx", "listen", 600)
put(D + "/Writing/other.txt", "not chosen", 600)
put(D + "/Work/Invoices 2026.xlsx", "inv", 600)
cfg = R.load_config()
check(cfg["home"] == T + "/Google Drive", "home folder is ~/Google Drive")
check([e["name"] for e in R.list_drive("Writing")] == ["Kanvi", "Listen.docx", "other.txt", "Pynter.docx"], "Drive listed (folders first)")

# a folder
k = R.new_item("folder", "Writing/Kanvi", R.default_local(cfg, "folder", "Writing/Kanvi"))
cfg["items"].append(k)
put(k["local"] + "/local-only.txt", "made here", 300)
ok, msg, _ = R.run_item(cfg, k, R.log_path(k)); check(ok, "folder: first sync " + msg)
L = k["local"]
check(read(L + "/ch1.docx") == "chapter one" and read(L + "/notes/n.txt") == "note", "folder: Drive's files came down, sub-folders too")
check(read(D + "/Writing/Kanvi/local-only.txt") == "made here", "folder: this computer's file went up")
put(L + "/ch1.docx", "chapter one, revised on the PC")
put(D + "/Writing/Kanvi/notes/n.txt", "note, revised on the tablet")
put(D + "/Writing/Kanvi/new-from-tablet.txt", "new")
ok, msg, _ = R.run_item(cfg, k, R.log_path(k)); check(ok, "folder: second sync " + msg)
check(read(D + "/Writing/Kanvi/ch1.docx") == "chapter one, revised on the PC", "folder: newer from the PC went up")
check(read(L + "/notes/n.txt") == "note, revised on the tablet", "folder: newer from Drive came down")
check(read(L + "/new-from-tablet.txt") == "new", "folder: a new file on Drive came down")
# both sides changed
put(D + "/Writing/Kanvi/ch1.docx", "older: changed on Drive first", 0); os.utime(D + "/Writing/Kanvi/ch1.docx", (time.time() - 100, time.time() - 100))
put(L + "/ch1.docx", "newer: changed on the PC after")
ok, msg, n = R.run_item(cfg, k, R.log_path(k)); check(ok, "conflict: sync " + msg)
check(read(L + "/ch1.docx") == "newer: changed on the PC after" and read(D + "/Writing/Kanvi/ch1.docx") == "newer: changed on the PC after", "conflict: newer kept on both sides")
older = [f for f in os.listdir(L) if "older copy" in f]
check(bool(older) and read(L + "/" + older[0]) == "older: changed on Drive first", "conflict: the older saved beside it: %s" % older)
check(n > 0, "conflict: reported (%d)" % n)
# deleted on this computer -> gone from Drive; kept copy
os.remove(L + "/new-from-tablet.txt")
ok, msg, _ = R.run_item(cfg, k, R.log_path(k))
check(not os.path.exists(D + "/Writing/Kanvi/new-from-tablet.txt"), "delete here: deleted on Drive (Drive's own bin keeps it)")
os.remove(D + "/Writing/Kanvi/notes/n.txt")
ok, msg, _ = R.run_item(cfg, k, R.log_path(k))
check(not os.path.exists(L + "/notes/n.txt"), "delete on Drive: deleted here")
kept = [os.path.join(r, f) for r, _, fs in os.walk(R.KEPT) for f in fs]
check(any(f.endswith("n.txt") for f in kept), "delete on Drive: this computer's copy kept in Kept copies")

# single files from one folder, separately
p = R.new_item("file", "Writing/Pynter.docx", R.default_local(cfg, "file", "Writing/Pynter.docx"))
l2 = R.new_item("file", "Writing/Listen.docx", R.default_local(cfg, "file", "Writing/Listen.docx"))
cfg["items"] += [p, l2]
for it in (p, l2):
    ok, msg, _ = R.run_item(cfg, it, R.log_path(it)); check(ok, "file %s: first sync %s" % (it["name"], msg))
W = cfg["home"] + "/Writing"
check(read(W + "/Pynter.docx") == "pynter" and read(W + "/Listen.docx") == "listen", "files: both came down")
check(not os.path.exists(W + "/other.txt"), "files: the file not chosen didn't")
put(W + "/Listen.docx", "listen, revised"); put(W + "/scratch.txt", "local only, not chosen")
ok, msg, _ = R.run_item(cfg, l2, R.log_path(l2))
check(read(D + "/Writing/Listen.docx") == "listen, revised", "files: change went up")
check(not os.path.exists(D + "/Writing/scratch.txt"), "files: a local file not chosen stays local")
ok, msg, _ = R.run_item(cfg, p, R.log_path(p)); check(ok and read(D + "/Writing/Pynter.docx") == "pynter", "files: the other file still fine " + msg)
check(os.path.exists(W + "/Kanvi/ch1.docx"), "files: syncing them left the folder item alone")

# a file with an awkward name
put(D + "/Work/Invoices [2026] *final*.xlsx", "odd", 600)
o = R.new_item("file", "Work/Invoices [2026] *final*.xlsx", R.default_local(cfg, "file", "Work/Invoices [2026] *final*.xlsx"))
ok, msg, _ = R.run_item(cfg, o, R.log_path(o))
check(ok and read(cfg["home"] + "/Work/Invoices [2026] *final*.xlsx") == "odd" and not os.path.exists(cfg["home"] + "/Work/Invoices 2026.xlsx"), "file with [ ] * in its name: only it synced " + msg)

# the whole Drive
wh = R.new_item("whole", "", R.default_local(cfg, "whole", ""))
cfg["items"].append(wh)
ok, msg, _ = R.run_item(cfg, wh, R.log_path(wh)); check(ok, "whole Drive: first sync " + msg)
check(read(cfg["home"] + "/Work/Invoices 2026.xlsx") == "inv" and read(cfg["home"] + "/Writing/other.txt") == "not chosen", "whole Drive: everything came down")
check(R.covered_by_whole(cfg, k), "whole Drive: the items inside the home folder go with it")
# a lost place: bisync's listings gone -> started afresh, nothing lost
shutil.rmtree(os.path.join(R.STATE_DIR, "bisync", k["id"]))
put(L + "/after.txt", "after")
cfg["items"].remove(wh)
ok, msg, _ = R.run_item(cfg, k, R.log_path(k)); check(ok and read(D + "/Writing/Kanvi/after.txt") == "after", "lost listings: started afresh, newer kept " + msg)
# a small folder with its one file changed: no false alarm
put(D + "/Tiny/only.txt", "v1", 600)
ti = R.new_item("folder", "Tiny", R.default_local(cfg, "folder", "Tiny"))
cfg["items"].append(ti)
R.run_item(cfg, ti, R.log_path(ti)); put(ti["local"] + "/only.txt", "v2, longer")
ok, msg, _ = R.run_item(cfg, ti, R.log_path(ti)); check(ok and read(D + "/Tiny/only.txt") == "v2, longer", "small folder, its one file changed: synced " + msg)
# most of a folder deleted at once: stopped, nothing deleted on Drive
for i in range(10): put(D + "/Big/f%d.txt" % i, "x", 600)
bi = R.new_item("folder", "Big", R.default_local(cfg, "folder", "Big"))
cfg["items"].append(bi)
R.run_item(cfg, bi, R.log_path(bi))
for i in range(8): os.remove(bi["local"] + "/f%d.txt" % i)
ok, msg, _ = R.run_item(cfg, bi, R.log_path(bi))
check(not ok and len(os.listdir(D + "/Big")) == 10, "most of a folder deleted here: stopped to be safe, Drive untouched (%s)" % msg[:60])
bi["force_once"] = True
ok, msg, _ = R.run_item(cfg, bi, R.log_path(bi))
check(ok and len(os.listdir(D + "/Big")) == 2, "…and Sync Anyway does it " + msg)
# 1.3.0: a folder on this computer, sent up to Drive (the Drive folder isn't there yet)
mine = T + "/Documents/Village Above the Wind"
put(mine + "/draft.docx", "draft here", 300)
put(mine + "/research/kanvi.txt", "research", 300)
check(R.place_problem(cfg, mine) == "", "a folder outside the home folder can go up")
check("already keeps" in R.place_problem(cfg, k["local"] + "/notes"), "a folder inside the home folder is sent to Add from Google Drive")
check("whole home" in R.place_problem(cfg, T), "the whole home folder is refused")
up = R.new_item("folder", "Writing/Novels/Village Above the Wind", mine); up["from_here"] = True
cfg["items"].append(up)
ok, msg, _ = R.run_item(cfg, up, R.log_path(up))
check(ok and read(D + "/Writing/Novels/Village Above the Wind/draft.docx") == "draft here"
      and read(D + "/Writing/Novels/Village Above the Wind/research/kanvi.txt") == "research", "from here: went up, sub-folders too " + msg)
check(read(mine + "/draft.docx") == "draft here", "from here: stays where it is on this computer")
check("already synced" in R.place_problem(cfg, mine + "/research"), "a folder inside one already synced is refused")
put(D + "/Writing/Novels/Village Above the Wind/from-tablet.txt", "tablet")
put(mine + "/draft.docx", "draft, revised here")
ok, msg, _ = R.run_item(cfg, up, R.log_path(up))
check(ok and read(mine + "/from-tablet.txt") == "tablet" and read(D + "/Writing/Novels/Village Above the Wind/draft.docx") == "draft, revised here",
      "from here: then synced both ways " + msg)
# sent up beside a Drive folder of the same name: both kept, newer over older
put(D + "/Letters/old.txt", "on Drive", 600)
put(T + "/Letters/new.txt", "here", 300)
le = R.new_item("folder", "Letters", T + "/Letters"); le["from_here"] = True
cfg["items"].append(le)
ok, msg, _ = R.run_item(cfg, le, R.log_path(le))
check(ok and read(T + "/Letters/old.txt") == "on Drive" and read(D + "/Letters/new.txt") == "here", "same name on Drive: the two put together " + msg)
# 1.4.0: a single file sent up and kept in sync; copies put on Drive once
put(T + "/Desktop/letter.docx", "letter v1", 300)
check(R.place_problem(cfg, T + "/Desktop/letter.docx") == "", "a file outside the home folder can go up")
check("already synced" in R.place_problem(cfg, mine + "/draft.docx"), "a file inside a synced folder is refused")
fi = R.new_item("file", "Letters 2026/letter.docx", T + "/Desktop/letter.docx"); fi["from_here"] = True
cfg["items"].append(fi)
ok, msg, _ = R.run_item(cfg, fi, R.log_path(fi))
check(ok and read(D + "/Letters 2026/letter.docx") == "letter v1", "file from here: went up, its Drive folder made " + msg)
put(T + "/Desktop/other.txt", "not this one", 300)
put(T + "/Desktop/letter.docx", "letter v2")
ok, msg, _ = R.run_item(cfg, fi, R.log_path(fi))
check(ok and read(D + "/Letters 2026/letter.docx") == "letter v2" and read(D + "/Letters 2026/other.txt") is None,
      "file from here: then synced, and only that file " + msg)
import subprocess as sp
put(T + "/Pictures/a.jpg", "jpg", 300); os.makedirs(T + "/Pictures/empty", exist_ok=True)
R.drive_mkdir("Photos")
check(sp.run(R.upload_cmd(T + "/Pictures", "Photos/Pictures")).returncode == 0 and read(D + "/Photos/Pictures/a.jpg") == "jpg"
      and os.path.isdir(D + "/Photos/Pictures/empty"), "a copy of a folder put on Drive once")
check(sp.run(R.upload_cmd(T + "/Desktop/other.txt", "other.txt")).returncode == 0 and read(D + "/other.txt") == "not this one",
      "a copy of a file put on Drive once")
# 1.4.0: already on Drive: what's different, and just the ticked ones uploaded
now = time.time()
put(D + "/Essays/same.txt", "same", 600); put(T + "/Essays/same.txt", "same"); os.utime(T + "/Essays/same.txt", (now - 600, now - 600))
put(D + "/Essays/mine-newer.txt", "old on drive", 900); put(T + "/Essays/mine-newer.txt", "newer here", 100)
put(D + "/Essays/drive-newer.txt", "newer on drive", 100); put(T + "/Essays/drive-newer.txt", "old here", 900)
put(T + "/Essays/sub/only-here.txt", "only here", 300)
put(D + "/Essays/only-drive.txt", "only on drive", 300)
st = {e["path"]: e["state"] for e in R.compare(T + "/Essays", "Essays")}
check(st == {"same.txt": "same", "mine-newer.txt": "here newer", "drive-newer.txt": "drive newer",
             "sub/only-here.txt": "new", "only-drive.txt": "only on drive"}, "compared with Drive: %s" % st)
check(sp.run(R.upload_cmd(T + "/Essays", "Essays", ["mine-newer.txt", "sub/only-here.txt"])).returncode == 0,
      "just the ticked ones: uploaded")
check(read(D + "/Essays/mine-newer.txt") == "newer here" and read(D + "/Essays/sub/only-here.txt") == "only here"
      and read(D + "/Essays/drive-newer.txt") == "newer on drive" and read(D + "/Essays/only-drive.txt") == "only on drive",
      "…and nothing else changed on Drive")
check({e["path"]: e["state"] for e in R.compare(T + "/Desktop/other.txt", "other.txt")} == {"other.txt": "same"},
      "a single file compared with the one on Drive")
print("\n%d failures" % len(fails)); shutil.rmtree(T, ignore_errors=True); sys.exit(1 if fails else 0)

"""Ross Pad 1.8.0: split screen, as RW-Draft (Ctrl+\\ side by side, Ctrl+Shift+\\ top and bottom, F6, Shift+F6).
Run under a display: xvfb-run -a python3 tests/test_split.py RPAD OUTDIR"""
import importlib.machinery, importlib.util, json, os, shutil, sys, time

RPAD, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
os.environ["HOME"] = OUT
os.environ["XDG_CONFIG_HOME"] = os.path.join(OUT, "cfg")
FOLDER = os.path.join(OUT, "Ross-Pad")
os.makedirs(FOLDER)
CH = os.path.join(FOLDER, "Chapter 3.md")
NOTES = os.path.join(FOLDER, "Notes.md")
body = ["# Chapter 3", ""]
for i in range(1, 121):
    body.append("Paragraph %d. Ma Lou stood at the jetty while the **seine** came in, and *nobody* spoke." % i)
    body.append("")
with open(CH, "w") as f:
    f.write("\n".join(body))
with open(NOTES, "w") as f:
    f.write("# Notes\n\n- Pynter's uncle hauls the rope\n- Check the **date** of the storm\n")

loader = importlib.machinery.SourceFileLoader("rpad_app", RPAD)
spec = importlib.util.spec_from_loader("rpad_app", loader)
rp = importlib.util.module_from_spec(spec)
loader.exec_module(rp)
from gi.repository import GLib, Gtk

fails = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg, flush=True)
    if not cond:
        fails.append(msg)


def pump(sec=0.3):
    ctx = GLib.MainContext.default()
    end = time.time() + sec
    while time.time() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def shot(app, name):
    pump(0.5)
    w = app.window
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(w).snapshot(snap, w.get_width(), w.get_height())
    tex = w.get_native().get_renderer().render_texture(snap.to_node(), None)
    tex.save_to_png(os.path.join(OUT, name))


def cursor_line(doc):
    b = doc.buffer
    return b.get_iter_at_mark(b.get_insert()).get_line()


def run(steps):
    app = rp.RPad()

    def go():
        try:
            steps(app)
        except Exception as e:
            import traceback
            traceback.print_exc()
            fails.append("exception: %s" % e)
        app.save_session()
        app.window.destroy()
        app.quit()
        return False
    app.connect("activate", lambda *_: GLib.timeout_add(700, go))
    app.run([RPAD])


def first(app):
    w = app.window
    w.set_default_size(1300, 800)
    pump(0.4)
    notes = app.open_path(NOTES)
    ch = app.open_path(CH)
    pump(0.5)
    check(app.current is ch and not app.split and not app.pane_boxes[1].get_visible(), "one half to begin with")
    app.set_split("h")
    pump(0.6)
    check(app.split == "h" and app.pane_boxes[1].get_visible() and app.panes.get_orientation() == Gtk.Orientation.HORIZONTAL,
          "Ctrl+\\: side by side")
    check(app.shown[0] is ch and app.shown[1] is ch and ch.view2 is not None and ch.view2.get_buffer() is ch.buffer,
          "the same document in both halves, one text")
    check(app.pane_heads[0].get_visible() and app.pane_heads[1].get_visible()
          and app.pane_heads[0].get_text() == "Chapter 3", "each half headed with its document's name")
    pos, width = app.panes.get_position(), app.panes.get_width()
    check(abs(pos - width / 2) < 30, "split down the middle (%d of %d)" % (pos, width))
    # each half its own place
    ok, it = ch.buffer.get_iter_at_line(200)
    app.focus_pane(1)
    pump(0.2)
    check(app.active == 1, "Shift+F6 (or a click): the second half")
    ch.buffer.place_cursor(it)
    ch.view2.scroll_to_iter(it, 0.1, True, 0, 0.1)
    pump(0.4)
    a1 = ch.view.get_vadjustment().get_value()
    a2 = ch.view2.get_vadjustment().get_value()
    check(a2 > a1 + 500, "the second half scrolled down on its own (%d), the first stays at the top (%d)" % (a2, a1))
    ch.buffer.insert_at_cursor("NEW WORDS ")
    pump(0.3)
    a, z = ch.buffer.get_bounds()
    check("NEW WORDS Paragraph 100." in ch.buffer.get_text(a, z, True), "typing in one half: it's in the text both show")
    app.switch_pane()
    pump(0.3)
    check(app.active == 0 and cursor_line(ch) < 5, "back to the first half: its own place there (line %d)" % cursor_line(ch))
    app.switch_pane()
    pump(0.3)
    check(app.active == 1 and cursor_line(ch) == 200, "and the second half's place kept (line %d)" % cursor_line(ch))
    shot(app, "split-1-side-by-side.png")
    # a document chosen in the list opens in the half you're in
    app.show_doc(notes)
    pump(0.4)
    check(app.shown[1] is notes and app.shown[0] is ch and app.current is notes, "a document from the list: in the half you're in")
    check(app.pane_heads[1].get_text() == "Notes" and app.pane_heads[1].has_css_class("rpad-active")
          and not app.pane_heads[0].has_css_class("rpad-active"), "the half you're in, its heading marked")
    check(app.title_label.get_text().endswith("Notes"), "the title: the document you're working in")
    app.focus_pane(0)
    pump(0.3)
    check(app.current is ch and app.title_label.get_text().endswith("Chapter 3"), "a click in the other half: its document current")
    # top and bottom
    app.set_split("v")
    pump(0.6)
    check(app.split == "v" and app.panes.get_orientation() == Gtk.Orientation.VERTICAL, "Ctrl+Shift+\\: top and bottom")
    shot(app, "split-2-top-and-bottom.png")
    # the divider dragged: kept
    app.panes.set_position(int(app.panes.get_height() * 0.3))
    pump(0.3)
    check(abs(app.split_ratio - 0.3) < 0.05, "the divider dragged: its place kept (%.2f)" % app.split_ratio)
    # a narrow window: one above the other
    app.set_split("h")
    pump(0.3)
    w.set_default_size(540, 760)
    pump(0.8)
    check(app.panes.get_orientation() == Gtk.Orientation.VERTICAL and w.get_width() <= 560,
          "a narrow window (%d): one above the other" % w.get_width())
    check(abs(app.panes.get_position() / app.panes.get_height() - 0.3) < 0.06 and abs(app.split_ratio - 0.3) < 0.05,
          "the divider where you left it (%.2f)" % (app.panes.get_position() / app.panes.get_height()))
    shot(app, "split-3-narrow.png")
    w.set_default_size(1300, 800)
    pump(0.8)
    check(app.panes.get_orientation() == Gtk.Orientation.HORIZONTAL, "wide again: side by side")
    # closing a document shown in one half
    app.focus_pane(1)
    pump(0.2)
    app.close_doc(notes, 0)
    pump(0.4)
    check(app.shown[1] is ch and notes not in app.docs, "a document closed: its half shows the one left")
    # the second half shows notes again; quit split from there: notes stays
    notes = app.open_path(NOTES)
    pump(0.3)
    check(app.shown[1] is notes, "opened again, in the second half")
    app.save_session()
    s = json.load(open(rp.session_path()))
    check(s.get("split") == "h" and s.get("doc2") == NOTES and s.get("active") == 1, "split kept for next time")


def second(app):
    pump(0.6)
    check(app.split == "h" and app.pane_boxes[1].get_visible(), "next time: still split")
    check(app.shown[1] is not None and app.shown[1].path == NOTES and app.shown[0].path == CH,
          "each half its document again")
    check(app.active == 1 and app.current is app.shown[1], "the half you were in")
    app.set_split("")                               # F6: back to one; the document you were in stays
    pump(0.4)
    check(not app.split and not app.pane_boxes[1].get_visible() and app.current.path == NOTES and app.shown[0].path == NOTES,
          "F6: one half again, the document you were working in kept")
    check(not app.pane_heads[0].get_visible(), "no half headings when not split")
    app.switch_pane()
    check("One half only" in app.status.get_text(), "Shift+F6 unsplit: says how to split")


run(first)
run(second)
print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)

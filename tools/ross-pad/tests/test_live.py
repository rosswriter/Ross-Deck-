"""Ross Pad 1.7.0: live Markdown (formatted as you type, its marks hidden but on the line you're on).
Run under a display: xvfb-run -a python3 tests/test_live.py RPAD OUTDIR"""
import importlib.machinery, importlib.util, os, shutil, sys, time

RPAD, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
os.environ["HOME"] = OUT
os.environ["XDG_CONFIG_HOME"] = os.path.join(OUT, "cfg")
DOC = os.path.join(OUT, "Ross-Pad", "Kanvi notes.md")
os.makedirs(os.path.dirname(DOC))
TEXT = """# The Village Above the Wind

Notes for **Chapter 3**, where *Ma Lou* waits at the jetty.

## The boats

- The seine comes in at **dusk**
- Pynter's ~~cousin~~ uncle hauls the rope
- See [the map](https://example.org/kanvi) before writing

> The sea does not forgive, she said.

```
code stays as typed **here**
```

Plain line with `a word in code` and <u>underlined</u> words.
"""
with open(DOC, "w") as f:
    f.write(TEXT)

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


def tags_at(doc, line, col):
    ok, it = doc.buffer.get_iter_at_line_offset(line, col)
    return {t.get_property("name") for t in it.get_tags() if (t.get_property("name") or "").startswith("live-")}


def goto(doc, line, col=0):
    ok, it = doc.buffer.get_iter_at_line_offset(line, col)
    doc.buffer.place_cursor(it)
    pump(0.25)


def steps(app):
    w = app.window
    w.set_default_size(900, 700)
    app.open_path(DOC)
    pump(0.6)
    doc = app.current
    check(app.live and app.live_btn.get_active(), "live Markdown on by default, Live Formatting ticked")
    goto(doc, 2, 0)                          # on the "Notes for **Chapter 3**" line
    check("live-h1" in tags_at(doc, 0, 3) and "live-hide" in tags_at(doc, 0, 0), "a heading large, its # hidden")
    check("live-bold" in tags_at(doc, 6, 27) and "live-hide" in tags_at(doc, 6, 24), "**dusk** bold, its ** hidden")
    check("live-strike" in tags_at(doc, 7, 13), "~~cousin~~ struck through")
    check("live-hide" in tags_at(doc, 8, 6) and "live-hide" in tags_at(doc, 8, 20) and not tags_at(doc, 8, 10) & {"live-hide"},
          "a link: its words shown, [ and (address) hidden")
    check("live-quote" in tags_at(doc, 10, 5) and "live-hide" in tags_at(doc, 10, 0), "a quote, its > hidden")
    check("live-pre" in tags_at(doc, 13, 0) and "live-bold" not in tags_at(doc, 13, 23), "code left as typed")
    check("live-code" in tags_at(doc, 16, 20) and "live-underline" in tags_at(doc, 16, 41), "`code` and <u>underline</u>")
    check("live-mark" in tags_at(doc, 2, 10) and "live-hide" not in tags_at(doc, 2, 10), "the line you're on: its marks shown, faintly")
    check(not doc.buffer.get_highlight_syntax(), "Markdown's own colouring off under live formatting")
    ok_, it_ = doc.buffer.get_iter_at_line_offset(8, 10)
    check("rpad-weblink" in {t.get_property("name") for t in it_.get_tags()}, "a link's words shown as a link")
    app.set_preview(True)
    pump(0.6)
    pb = app.preview.get_buffer()
    check("Notes for Chapter 3, where Ma Lou waits" in pb.get_text(pb.get_start_iter(), pb.get_end_iter(), True),
          "the side preview still reads the hidden marks (bold and italic drawn there too)")
    app.set_preview(False)
    shot(app, "live-1-reading.png")
    goto(doc, 0, 5)
    check("live-mark" in tags_at(doc, 0, 0) and "live-hide" in tags_at(doc, 2, 10), "moving to the heading: its # shown, the line left hides its **")
    shot(app, "live-2-on-heading.png")
    # typing: a new line formats as it's finished
    end = doc.buffer.get_end_iter()
    doc.buffer.place_cursor(end)
    doc.buffer.insert_at_cursor("\n### Typed now\n\nShe said *nothing* at all.")
    pump(0.4)
    n = doc.buffer.get_line_count()
    check("live-h3" in tags_at(doc, n - 3, 5), "a heading typed: drawn large")
    check("live-italic" in tags_at(doc, n - 1, 10) and "live-mark" in tags_at(doc, n - 1, 9), "*nothing* italic, its * faint while you're on the line")
    goto(doc, 4, 0)
    check("live-hide" in tags_at(doc, n - 1, 9) and "live-hide" in tags_at(doc, n - 3, 0), "leaving it: its marks hidden")
    # a code fence typed above changes what follows; deleting it puts it back
    goto(doc, 4, 0)
    doc.buffer.insert_at_cursor("```\n")
    pump(0.4)
    check("live-pre" in tags_at(doc, 7, 2), "a ``` typed: the lines after it shown as code")
    it = doc.buffer.get_iter_at_line(4)[1]
    it2 = it.copy(); it2.forward_chars(4)
    doc.buffer.delete(it, it2)
    pump(0.4)
    check("live-bold" in tags_at(doc, 6, 27) and "live-pre" not in tags_at(doc, 6, 27), "the ``` taken away: formatted again")
    # typed one key at a time, as you would
    goto(doc, 4, 0)
    for ch in "```\n":
        doc.buffer.insert_at_cursor(ch)
        pump(0.15)
    check("live-pre" in tags_at(doc, 7, 2), "``` typed key by key: the lines after it shown as code")
    for _ in range(4):
        it = doc.buffer.get_iter_at_mark(doc.buffer.get_insert())
        it0 = it.copy(); it0.backward_char()
        doc.buffer.delete(it0, it)
        pump(0.15)
    check("live-bold" in tags_at(doc, 6, 27) and "live-pre" not in tags_at(doc, 6, 27), "backspaced away: formatted again")
    goto(doc, 2, 0)
    s_, e_ = doc.buffer.get_bounds(); before = doc.buffer.get_text(s_, e_, True)
    doc.buffer.begin_user_action(); doc.buffer.insert_at_cursor("**Undo me** "); doc.buffer.end_user_action()
    pump(0.3)
    doc.buffer.undo()
    pump(0.3)
    s_, e_ = doc.buffer.get_bounds()
    check(doc.buffer.get_text(s_, e_, True) == before and "live-bold" in tags_at(doc, 2, 12), "Ctrl+Z takes typing back, formatting and all")
    # undo still works, and the file is untouched Markdown
    s_, e_ = doc.buffer.get_bounds()
    text = doc.buffer.get_text(s_, e_, True)
    check(text.startswith(TEXT), "the text itself unchanged: plain Markdown")
    app.save_current()
    with open(DOC) as f:
        check(f.read() == text, "saved as typed, marks and all")
    # a selection shows the marks of all its lines
    a = doc.buffer.get_iter_at_line(5)[1]; z = doc.buffer.get_iter_at_line(8)[1]
    doc.buffer.select_range(a, z)
    pump(0.3)
    check("live-mark" in tags_at(doc, 6, 24) and "live-mark" in tags_at(doc, 7, 11), "a selection: the marks of its lines shown")
    goto(doc, 2, 0)
    app.head_btn.popup()
    shot(app, "live-6-menu.png")
    app.head_btn.popdown()
    # off and on
    app.set_live(False)
    pump(0.3)
    check(not any(tags_at(doc, ln, 1) for ln in range(0, 17)) and doc.buffer.get_highlight_syntax(),
          "Live off: as typed, Markdown's colouring back")
    shot(app, "live-3-off.png")
    app.set_live(True)
    pump(0.3)
    check("live-h1" in tags_at(doc, 0, 3), "Live on again")
    # dark mode
    app.toggle_theme()
    goto(doc, 3, 0)
    shot(app, "live-4-dark.png")
    app.toggle_theme()
    # a .txt is never formatted
    txt = os.path.join(OUT, "Ross-Pad", "plain.txt")
    with open(txt, "w") as f:
        f.write("# not a heading here\n**as typed**\n")
    app.open_path(txt)
    pump(0.4)
    check(not tags_at(app.current, 0, 3), "a .txt left as typed")
    # half the screen wide still
    w.set_default_size(520, 700)
    pump(0.5)
    app.show_doc(doc)
    shot(app, "live-5-narrow.png")
    check(w.get_width() <= 545, "the window still narrows to half a screen (%d)" % w.get_width())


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


app.connect("activate", lambda *_: GLib.timeout_add(600, go))
app.run([RPAD])
print("FAILS:", fails if fails else "none")
sys.exit(1 if fails else 0)

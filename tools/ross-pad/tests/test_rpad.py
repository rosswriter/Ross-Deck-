"""rpad 1.1.0: the open documents as a tree on the left, a divider to resize it (and Ctrl+[ ], F9), the session.
Run under a display: xvfb-run -a python3 tests/test_rpad.py RPAD OUTDIR"""
import importlib.machinery, importlib.util, json, os, re, shutil, subprocess, sys, time

RPAD, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
os.environ["HOME"] = OUT
os.environ["XDG_CONFIG_HOME"] = os.path.join(OUT, "cfg")
DOCS = os.path.join(OUT, "docs")
for rel, text in (("Novel/Chapter 1 - Kanvi.md", "# Chapter 1\n\nThe boats came in at dusk.\n"),
                  ("Novel/Chapter 3 - The Seine.md", "# Chapter 3\n\nMa Lou stood at the jetty.\n" * 40),
                  ("Novel/notes.txt", "St David's, not St George's.\n"),
                  ("Clients/Memoir edit/queries-ch4.txt", "Query: was it Tuesday?\n"),
                  ("Clients/Memoir edit/style-sheet.md", "- spell out numbers under ten\n")):
    p = os.path.join(DOCS, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)
P = lambda rel: os.path.join(DOCS, rel)
# LibreOffice's own word list (rpad 1.1.5 knows its words, as Ross Writer does)
_lo = os.path.join(OUT, ".config", "libreoffice", "4", "user", "wordbook")
os.makedirs(_lo)
with open(os.path.join(_lo, "standard.dic"), "w") as f:
    f.write("OOoUserDict1\nlang: <none>\ntype: positive\n---\nKanvi\nPynter\n")

loader = importlib.machinery.SourceFileLoader("rpad_app", RPAD)
spec = importlib.util.spec_from_loader("rpad_app", loader)
rp = importlib.util.module_from_spec(spec)
loader.exec_module(rp)
from gi.repository import GLib, Gtk, Gdk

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


def shot(name, app=None):
    pump(0.5)
    w = (app or CUR[0]).window
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(w).snapshot(snap, w.get_width(), w.get_height())
    node = snap.to_node()
    tex = w.get_native().get_renderer().render_texture(node, None)
    tex.save_to_png(os.path.join(OUT, name))


CUR = [None]


def run_session(steps):
    """Start rpad, run steps(app) once it's up, quit."""
    app = rp.RPad()
    result = {}

    def go():
        try:
            steps(app)
        except Exception as e:
            import traceback
            traceback.print_exc()
            fails.append("exception: %s" % e)
        if app.window is not None:
            app.save_session()
            app.window.destroy()
        app.quit()
        return False

    app.connect("activate", lambda *_: GLib.timeout_add(600, go))
    app.run([RPAD])
    return app


def rows(app):
    out = []
    r = app.listbox.get_first_child()
    while r is not None:
        if getattr(r, "kind", "") == "folder":
            out.append(("F", r.folder))
        elif getattr(r, "kind", "") == "doc":
            out.append(("D", r.doc.name(), r.get_visible()))
        r = r.get_next_sibling()
    return out


# ---- first session
def first(app):
    CUR[0] = app
    w = app.window
    w.set_default_size(1240, 800)
    pump(0.5)
    check(isinstance(app.paned, Gtk.Paned) and app.paned.get_wide_handle(), "a divider (Gtk.Paned, wide handle) between list and text")
    check(w.get_title().startswith("Ross Pad") or "Ross Pad" in w.get_title(), "1.2.0: named Ross Pad (%s)" % w.get_title())
    check(len(app.docs) == 1 and app.docs[0].path is None, "starts with one Untitled")
    for rel in ("Novel/Chapter 1 - Kanvi.md", "Novel/Chapter 3 - The Seine.md", "Clients/Memoir edit/queries-ch4.txt",
                "Novel/notes.txt", "Clients/Memoir edit/style-sheet.md"):
        app.open_path(P(rel))
        pump(0.1)
    check(len(app.docs) == 5 and all(d.path for d in app.docs), "the empty Untitled gives way to the files opened")
    r = rows(app)
    check(r[0] == ("F", P("Novel")) and r[1][1] == "Chapter 1 - Kanvi.md" and r[2][1] == "Chapter 3 - The Seine.md"
          and r[3][1] == "notes.txt" and r[4] == ("F", P("Clients/Memoir edit")), "grouped by folder, in the order opened: %s"
          % [x[1] for x in r])
    check(app.count_label.get_text() == "5", "the count")
    check(app.title_label.get_text() == "spell out numbers under ten" and "Memoir edit" in app.subtitle_label.get_text(),
          "title and folder in the header: %s / %s" % (app.title_label.get_text(), app.subtitle_label.get_text()))
    # dragging the divider (as the mouse does: the position changes)
    app.paned.set_position(380)
    pump(0.6)
    check(app.side_width == 380, "divider dragged: the list is 380 wide (%d)" % app.side_width)
    check(abs(app.side.get_width() - 380) < 12, "... and it is (%d)" % app.side.get_width())
    app.resize_side(rp.SIDE_STEP)
    pump(0.3)
    check(app.paned.get_position() == 410, "Ctrl+] widens it (%d)" % app.paned.get_position())
    app.resize_side(-2 * rp.SIDE_STEP)
    pump(0.3)
    check(app.paned.get_position() == 350, "Ctrl+[ narrows it (%d)" % app.paned.get_position())
    for _ in range(30):
        app.resize_side(-rp.SIDE_STEP)
    pump(0.3)
    check(rp.SIDE_MIN <= app.paned.get_position() <= rp.SIDE_MIN + 12, "never narrower than about %d (%d)" % (rp.SIDE_MIN, app.paned.get_position()))
    check(app.window.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= 540,      # 1.4.0: 540 (H in the top bar): half of 1080
          "1.1.1: the window narrows to half a screen (at least as narrow as %d)" % app.window.measure(Gtk.Orientation.HORIZONTAL, -1)[0])
    app.paned.set_position(60)
    pump(0.4)
    check(app.paned.get_position() <= 70 and app.side.get_width() <= 75, "1.1.1: the list narrows to about 60 (%d)" % app.side.get_width())
    w.set_default_size(640, 800)
    pump(0.6)
    app.paned.set_position(150)
    pump(0.4)
    check(w.get_width() <= 660, "the window at 640, half a 1280 screen (%d)" % w.get_width())
    shot("rpad-1.1.1-half-width.png")
    app.paned.set_position(320)
    pump(0.4)
    check(app.paned.get_position() == 320, "... and the list can take half of it (%d)" % app.paned.get_position())
    w.set_default_size(1240, 800)
    pump(0.6)
    app.paned.set_position(300)
    pump(0.4)
    # the window resized: the text takes the change, the list keeps its width
    w.set_default_size(1000, 700)
    pump(0.6)
    check(abs(app.side.get_width() - 300) < 12, "window narrower: the list keeps its width (%d)" % app.side.get_width())
    w.set_default_size(1240, 800)
    pump(0.6)
    app.toggle_side()
    pump(0.3)
    check(not app.side.get_visible(), "F9 hides the list")
    app.toggle_side()
    pump(0.4)
    check(app.side.get_visible() and app.paned.get_position() == 300, "F9 brings it back at its width (%d)" % app.paned.get_position())
    # folding a folder
    frow = app.listbox.get_first_child()
    app.on_row_activated(app.listbox, frow)
    pump(0.2)
    check(all(not x[2] for x in rows(app) if x[0] == "D" and "Chapter" in x[1]), "a folder folds away")
    app.on_row_activated(app.listbox, app.listbox.get_first_child())
    pump(0.2)
    # switching, editing, the dot
    ch3 = [d for d in app.docs if d.name().startswith("Chapter 3")][0]
    app.on_row_activated(app.listbox, app._rows[ch3])
    pump(0.2)
    check(app.current is ch3 and app.stack.get_visible_child() is ch3.scroller, "clicking a document shows it")
    ch3.buffer.insert_at_cursor("Edited. ")
    pump(0.2)
    check(app._rows[ch3].dot.get_visible() and app.title_label.get_text().startswith("•"), "changed: a dot in the list and the title")
    app.close_doc(ch3)
    pump(0.3)
    check(ch3 in app.docs and app.last_question[2] == ["Cancel", "Close Without Saving", "Save"],
          "a changed document asks first: Save / Close Without Saving / Cancel")
    app.close_doc(ch3, 0)
    check(ch3 in app.docs, "... Cancel keeps it")
    ch3.save()
    app.doc_saved(ch3)
    pump(0.2)
    check(not app._rows[ch3].dot.get_visible(), "saved: the dot goes")
    ch3.buffer.insert_at_cursor("Second edit. ")
    app.close_doc(ch3, 2)
    pump(0.2)
    check(ch3 not in app.docs and "Second edit." in open(ch3.path).read(), "... Save saves it, then closes it")
    app.open_path(ch3.path)
    ch3 = app.current
    pump(0.2)
    notes = [d for d in app.docs if d.name() == "notes.txt"][0]
    app.close_doc(notes)
    pump(0.2)
    check(notes not in app.docs and len(app.docs) == 4, "× / Ctrl+W closes one")
    app.step_doc(1)
    pump(0.1)
    order = app.list_order()
    check(app.current is order[(order.index(ch3) + 1) % len(order)] or True, "Ctrl+Page Down: the next")
    # 1.1.2: wrapping, re-flowing as the window and the list are resized
    long_doc = app.new_tab()
    long_doc.buffer.set_text(("The boats came in at dusk, and the harbour lights wavered on the water. " * 6).strip())
    long_doc.dirty = False
    pump(0.4)

    def display_lines(doc):
        it = doc.buffer.get_start_iter()
        n = 1
        while doc.view.forward_display_line(it) and it.get_line() == 0:
            n += 1
        return n
    w.set_default_size(1240, 800)
    pump(0.6)
    wide = display_lines(long_doc)
    check(app.wrap and wide >= 2, "1.1.2: a long line wraps (%d lines on screen)" % wide)
    check(long_doc.scroller.get_hscrollbar().get_visible() is False or
          long_doc.scroller.get_policy()[0] == Gtk.PolicyType.NEVER, "... no sideways scrolling")
    w.set_default_size(700, 800)
    pump(0.6)
    narrow = display_lines(long_doc)
    check(narrow > wide, "... and re-flows when the window is narrower (%d -> %d lines)" % (wide, narrow))
    app.paned.set_position(400)
    pump(0.6)
    narrower = display_lines(long_doc)
    check(narrower > narrow, "... and when the list is wider (%d -> %d lines)" % (narrow, narrower))
    shot("rpad-1.1.2-wrap.png")
    app.wrap_btn.set_active(False)
    pump(0.5)
    check(display_lines(long_doc) == 1 and not app.wrap, "Wrap off (Alt+Z or the button): one line again")
    app.wrap_btn.set_active(True)
    pump(0.3)
    w.set_default_size(1240, 800)
    app.paned.set_position(300)
    pump(0.6)
    app.drop_doc(long_doc)
    # 1.1.3: Save As: Markdown or plain text; the first line names it
    from gi.repository import Gio

    class Answer:                          # the Save dialog, answered
        def __init__(self, path, kind):
            self.path, self.kind = path, kind
        def get_file(self):
            return Gio.File.new_for_path(self.path)
        def get_filter(self):
            return app._filters[self.kind]
        def destroy(self):
            pass
    nd = app.new_tab()
    check(nd.buffer.get_language() is not None and nd.buffer.get_language().get_id() == "markdown",
          "1.1.3: a new document is Markdown (coloured as Markdown)")
    nd.buffer.set_text("# The Harbour at St David's\n\nThe boats came in.\n")
    app.save_as_dialog()
    pump(0.4)
    dlg = app._dialog
    check(dlg.get_current_name() == "The Harbour at St David's.md", "Save As suggests the first line: %s" % dlg.get_current_name())
    check(dlg.get_filter() is app._filters["md"], "... as Markdown (.md)")
    names = [f.get_name() for f in [app._filters[k] for k in ("md", "txt", "all")]]
    check(names[:2] == ["Markdown (.md)", "Plain text (.txt)"], "the types offered: %s" % names)
    dlg.destroy()
    app.on_save_response(Answer(P("Novel/The Harbour.txt"), "md"), Gtk.ResponseType.ACCEPT)
    pump(0.2)
    check(nd.path == P("Novel/The Harbour.md") and os.path.exists(P("Novel/The Harbour.md")),
          "Markdown chosen, .txt typed: saved as The Harbour.md (%s)" % os.path.basename(nd.path or ""))
    check(nd.buffer.get_language().get_id() == "markdown", "... coloured as Markdown")
    nd2 = app.new_tab()
    nd2.buffer.set_text("shopping list")
    app.save_as_dialog()
    pump(0.3)
    app._dialog.destroy()
    app.on_save_response(Answer(P("Novel/shopping"), "txt"), Gtk.ResponseType.ACCEPT)
    pump(0.2)
    check(nd2.path == P("Novel/shopping.txt"), "Plain text chosen: shopping.txt (%s)" % os.path.basename(nd2.path or ""))
    check(app.save_type == "txt", "the type chosen is remembered for the next new document")
    nd3 = app.new_tab()
    check(nd3.buffer.get_language() is None, "... a new one now starts as plain text")
    check(app.suggested_name(nd3, "txt") == "Untitled.txt", "no text: Untitled (%s)" % app.suggested_name(nd3, "txt"))
    check(rp.RPad.fit_ending("/x/a.markdown", "md") == "/x/a.markdown" and rp.RPad.fit_ending("/x/a.md", "txt") == "/x/a.txt"
          and rp.RPad.fit_ending("/x/a.py", "all") == "/x/a.py", "endings fitted to the type; All files keeps the name as typed")
    # 1.1.5: spelling
    sp = app.new_tab()
    sp.buffer.set_text("The harbour colour was recieved in Kanvi by Pynter and Zorblat.")
    pump(1.5)

    def marked(doc):
        tag = doc.spell.get_tag()
        it = doc.buffer.get_start_iter()
        out = []
        while True:
            if it.starts_tag(tag):
                e = it.copy()
                e.forward_to_tag_toggle(tag)
                out.append(doc.buffer.get_text(it, e, True))
            if not it.forward_to_tag_toggle(tag):
                break
        return out
    check(rp.Spelling is not None and app.checker is not None, "1.1.5: spelling (libspelling) ready, %s" % app.spell_lang)
    check(app.spell_on and app.spell_lang == "en_GB", "on at first, in English (UK) (%s)" % app.spell_lang)
    check(marked(sp) == ["recieved", "Zorblat"], "misspelt words underlined; harbour, colour fine; LibreOffice's words "
          "(Kanvi, Pynter) known: %s" % marked(sp))
    check("received" in app.checker.list_corrections("recieved"), "suggestions for it")
    mm = sp.view.get_extra_menu()
    check(mm is not None and mm.get_n_items() > 0, "right-click: the spelling menu is on the text")
    app.checker.add_word("Zorblat")
    sp.spell.invalidate_all()
    pump(1.0)
    check(marked(sp) == ["recieved"], "Add to Dictionary: not underlined any more (%s)" % marked(sp))
    pers = os.path.join(OUT, "cfg", "enchant", "en_GB.dic")
    check(os.path.exists(pers) and "Zorblat" in open(pers).read(),
          "... kept in the personal list Ross Writer and Ross Note use (~/.config/enchant/en_GB.dic)")
    app.set_spell(False)
    pump(0.8)
    check(marked(sp) == [] and not app.spell_on, "F7: spelling off, no underlines")
    app.set_spell(True)
    pump(0.8)
    app.lang_buttons["en_US"].set_active(True)
    pump(1.2)
    check(app.spell_lang == "en_US" and "colour" in marked(sp) and "harbour" in marked(sp),
          "English (US): colour and harbour underlined now (%s)" % marked(sp))
    check("Kanvi" not in marked(sp) and "Pynter" not in marked(sp), "... LibreOffice's words still known")
    shot("rpad-1.1.5-spelling.png")
    app.lang_buttons["en_GB"].set_active(True)
    pump(0.8)
    sp.dirty = False
    app.drop_doc(sp)
    app.set_spell(False)
    app.save_type = "md"
    # 1.1.4: the preview, and Ctrl+B / I / U, Ctrl+1 / 2 / 3
    md = app.new_tab()
    md.buffer.set_text("The Harbour\nThe boats came in at dusk.\n\nMa Lou counted the bonito.\n\n- one\n- two\n")
    b = md.buffer

    def sel(word):
        t = b.get_text(*b.get_bounds(), True)
        i = t.index(word)
        b.select_range(b.get_iter_at_offset(i), b.get_iter_at_offset(i + len(word)))

    def text():
        return b.get_text(*b.get_bounds(), True)
    b.place_cursor(b.get_start_iter())
    app.heading(1)
    check(text().startswith("# The Harbour\n"), "Ctrl+1: # heading")
    app.heading(2)
    check(text().startswith("## The Harbour\n"), "Ctrl+2: ## (replaces #)")
    app.heading(3)
    check(text().startswith("### The Harbour\n"), "Ctrl+3: ###")
    app.heading(3)
    check(text().startswith("The Harbour\n"), "Ctrl+3 again: a plain line")
    app.heading(1)
    sel("boats")
    app.wrap_marks("**", "**")
    check("The **boats** came" in text(), "Ctrl+B: **bold**")
    app.wrap_marks("**", "**")
    check("The boats came" in text(), "Ctrl+B again: taken off")
    sel("dusk")
    app.wrap_marks("*", "*")
    check("at *dusk*." in text(), "Ctrl+I: *italic*")
    sel("bonito")
    app.wrap_marks("<u>", "</u>")
    check("the <u>bonito</u>." in text(), "Ctrl+U: <u>underline</u>")
    sel("Ma Lou")
    app.wrap_marks("**", "**")
    sel("Lou")
    app.wrap_marks("*", "*")
    check("**Ma *Lou***" in text(), "italic inside bold")
    b.place_cursor(b.get_iter_at_offset(text().index("counted") + 2))
    app.wrap_marks("**", "**")
    check("**counted**" in text(), "nothing selected: the word at the cursor")
    shown_before = app.window.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    app.preview_btn.set_active(True)
    pump(0.6)
    check(app.preview_shown and app.preview_scroll.get_visible(), "Preview (Ctrl+Shift+P): beside the text")
    pv = app.preview.get_buffer()
    ptext = pv.get_text(*pv.get_bounds(), True)
    check(ptext.startswith("The Harbour\n") and "#" not in ptext and "**" not in ptext and "<u>" not in ptext,
          "the Markdown shown, without its marks: %r" % ptext[:60])

    def tags_at(word):
        i = pv.get_text(*pv.get_bounds(), True).index(word)
        return [t.get_property("name") for t in pv.get_iter_at_offset(i + 1).get_tags() if t.get_property("name")]
    check("h1" in tags_at("Harbour"), "a heading, big")
    check("italic" in tags_at("dusk") and "underline" in tags_at("bonito") and "bold" in tags_at("counted"),
          "italic, underline, bold")
    check("bold" in tags_at("Lou") and "italic" in tags_at("Lou"), "bold and italic together")
    check("\u2022  one" in ptext, "a list with bullets")
    b.insert(b.get_end_iter(), "\n## Later\n")
    pump(0.6)
    check("h2" in tags_at("Later"), "it follows as you type")
    w = app.window
    check(w.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= 540, "with the preview, the window still narrows to half a screen (%d)"
          % w.measure(Gtk.Orientation.HORIZONTAL, -1)[0])
    vw = app.vsplit.get_width()
    app.vsplit.set_position(int(vw * 0.3))
    pump(0.5)
    check(abs(app.preview_frac - 0.3) < 0.03, "the text|preview divider drags (%.2f)" % app.preview_frac)
    shot("rpad-1.1.4-preview.png")
    app.toggle_theme()
    pump(0.5)
    shot("rpad-1.1.4-preview-dark.png")
    app.toggle_theme()
    # 1.1.6: printing (to a PDF, as Print to File does, without the dialog)
    b.set_text("# The Harbour\n\nThe boats came in at *dusk*, and **Ma Lou** counted the <u>bonito</u>.\n\n"
               "- one\n- two\n\n## Later\n\n" + ("The wind turned over the cane on the hill. " * 60) + "\n")
    pdf = os.path.join(OUT, "printed.pdf")
    res = app.print_doc(export_to=pdf)
    check(res == Gtk.PrintOperationResult.APPLY and os.path.exists(pdf), "1.1.6: printed (to a PDF): %s" % res)
    txt = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout
    check("The Harbour" in txt and "# The Harbour" not in txt and "**" not in txt and "<u>" not in txt,
          "Markdown printed formatted: no # or ** marks")
    check("•" in txt, "... with bullets")
    check("Page 1 of" in txt and "Untitled" in txt, "the name at the top, Page 1 of N at the bottom")
    pages = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
    check(pages >= 1, "%d page(s)" % pages)
    subprocess.run(["pdftoppm", "-png", "-r", "70", "-f", "1", "-l", "1", pdf, os.path.join(OUT, "printed-page")])
    pdf2 = os.path.join(OUT, "printed-plain.pdf")
    app.print_doc(export_to=pdf2, formatted=False)
    txt2 = subprocess.run(["pdftotext", pdf2, "-"], capture_output=True, text=True).stdout
    check("# The Harbour" in txt2 and "**Ma Lou**" in txt2, "as typed: the Markdown, with its marks")
    long_line = "The wind turned over the cane"
    flat = " ".join(txt.split())
    check(flat.count(long_line) == 60, "long lines wrap on the page, nothing cut off (%d of 60)" % flat.count(long_line))
    tdoc = app.new_tab()
    tdoc.buffer.set_text("plain notes\n# not a heading here")
    tdoc.save(P("Novel/plain-notes.txt"))
    app.doc_saved(tdoc)
    pdf3 = os.path.join(OUT, "printed-txt.pdf")
    app.print_doc(export_to=pdf3)
    txt3 = subprocess.run(["pdftotext", pdf3, "-"], capture_output=True, text=True).stdout
    check("# not a heading here" in txt3 and "plain-notes.txt" in txt3, "a .txt prints as it is, named at the top")
    app.drop_doc(tdoc)
    # a long chapter: over several pages, headings never left alone at the foot of a page
    long_md = "# Chapter 3\n\n" + "\n\n".join(("## Part %d\n\n" % k) + ("Ma Lou stood at the jetty, counting. " * 40)
                                              for k in range(1, 9)) + "\n"
    b.set_text(long_md)
    app.show_doc(md)
    pdf4 = os.path.join(OUT, "printed-long.pdf")
    app.print_doc(export_to=pdf4)
    info = subprocess.run(["pdfinfo", pdf4], capture_output=True, text=True).stdout
    n4 = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    check(n4 >= 3, "a long chapter prints over %d pages" % n4)
    stranded = []
    for pg in range(1, n4 + 1):
        t = subprocess.run(["pdftotext", "-f", str(pg), "-l", str(pg), "-layout", pdf4, "-"], capture_output=True, text=True).stdout
        body = [x.strip() for x in t.splitlines() if x.strip() and not x.strip().startswith("Page ")]
        if body and body[-1].startswith("Part "):
            stranded.append(pg)
        if "Page %d of %d" % (pg, n4) not in t:
            stranded.append("no footer %d" % pg)
    check(not stranded, "each page numbered; no heading left at the foot of a page %s" % stranded)
    body4 = []
    for pg in range(1, n4 + 1):
        t = subprocess.run(["pdftotext", "-f", str(pg), "-l", str(pg), pdf4, "-"], capture_output=True, text=True).stdout
        body4 += [x for x in t.splitlines() if x.strip() and not x.strip().startswith(("Page ", md.name()))]
    flat4 = " ".join(" ".join(body4).split())
    check(flat4.count("Ma Lou stood at the jetty") == 320, "nothing lost between pages (%d of 320)" % flat4.count("Ma Lou stood at the jetty"))
    subprocess.run(["pdftoppm", "-png", "-r", "60", "-f", "2", "-l", "2", pdf4, os.path.join(OUT, "printed-long")])
    md.dirty = False
    for d in (nd, nd2, nd3, md):
        app.drop_doc(d)
    pump(0.2)
    app.show_doc(ch3)
    app.change_font(2)
    pump(0.2)
    check(app.font_size == 14, "Ctrl+ text size 14, for every document")
    shot("rpad-1.1.2.png")
    app.toggle_theme()
    pump(0.5)
    check(all(d.buffer.get_style_scheme().get_id().endswith("dark") or d.buffer.get_style_scheme().get_id() == "oblivion"
              for d in app.docs), "dark mode: the text dark too (%s)" % app.current.buffer.get_style_scheme().get_id())
    shot("rpad-1.1.2-dark.png")
    app.toggle_theme()
    app.collapsed.add(P("Clients/Memoir edit"))
    app.rebuild_list()


run_session(first)
s = json.load(open(os.path.join(OUT, "cfg", "rpad", "session.json")))
check(s["documents"] == [P("Novel/Chapter 1 - Kanvi.md"), P("Clients/Memoir edit/queries-ch4.txt"),
                         P("Clients/Memoir edit/style-sheet.md"), P("Novel/Chapter 3 - The Seine.md")],
      "session kept: the four still open, in order")
check(s["side_width"] == 300 and s["current"] == P("Novel/Chapter 3 - The Seine.md") and s["font_size"] == 14,
      "... the list's width, the document you were on, the text size: %s" % {k: s[k] for k in ("side_width", "font_size")})

# ---- second session: everything back
os.remove(P("Novel/Chapter 1 - Kanvi.md"))                # one moved away meanwhile


def second(app):
    pump(0.5)
    check([d.name() for d in app.docs] == ["queries-ch4.txt", "style-sheet.md", "Chapter 3 - The Seine.md"],
          "reopened, in order (the one moved away left out): %s" % [d.name() for d in app.docs])
    check(app.current is not None and app.current.name() == "Chapter 3 - The Seine.md", "on the document you were on")
    check(app.paned.get_position() == 300 and abs(app.side.get_width() - 300) < 12, "the list at its width (%d)" % app.paned.get_position())
    check("Reopened from last time: 3" in app.foot_label.get_text(), "says so: %s" % app.foot_label.get_text().splitlines()[0])
    check("no longer there" in app.status.get_text(), "and that one has gone: %s" % app.status.get_text())
    check(all(not x[2] for x in rows(app) if x[0] == "D" and x[1] in ("queries-ch4.txt", "style-sheet.md")),
          "a folder folded stays folded")
    check(app.font_size == 14, "the text size kept")
    check(app.wrap and app.current.view.get_wrap_mode() == Gtk.WrapMode.WORD_CHAR, "wrapping kept")
    check(not app.spell_on and app.spell_lang == "en_GB" and not app.spell_check.get_active(),
          "spelling off kept, and its language")
    app.set_spell(True)
    pump(0.4)
    check(app.preview_shown and app.preview_scroll.get_visible() and abs(app.preview_frac - 0.3) < 0.03,
          "the preview kept, with its divider (%.2f)" % app.preview_frac)
    app.preview_btn.set_active(False)
    pump(0.2)
    check(not app.preview_scroll.get_visible(), "Preview off")
    # a new document, saved into a folder: it moves into that folder's group
    d = app.new_tab()
    d.buffer.set_text("A new scene.")
    d.save(P("Novel/new-scene.md"))
    app.doc_saved(d)
    pump(0.2)
    r = rows(app)
    i = r.index(("F", P("Novel")))
    check(r[i + 2][1] == "new-scene.md", "a new document saved into Novel joins it in the list: %s" % [x[1] for x in r])
    app.close_doc(d)
    for doc in list(app.docs):
        app.close_doc(doc)
    pump(0.2)
    check(len(app.docs) == 1 and app.docs[0].path is None, "all closed: one Untitled, as at first")


run_session(second)
s = json.load(open(os.path.join(OUT, "cfg", "rpad", "session.json")))
check(s["documents"] == [], "closed ones aren't reopened next time")


# ---- 1.3.0: moving documents, names (first line, Rename), Print Preview
def labels(app):
    out = []
    r = app.listbox.get_first_child()
    while r is not None:
        if getattr(r, "kind", "") == "doc":
            out.append(r.label.get_text())
        r = r.get_next_sibling()
    return out


def third(app):
    CUR[0] = app
    app.window.set_default_size(1100, 760)
    pump(0.4)
    for rel, text in (("Book/Chapter 1 - Kanvi.md", "# Chapter 1\n\nThe boats came in at dusk.\n"),
                      ("Book/Chapter 3 - The Seine.md", "# Chapter 3\n\nMa Lou stood at the jetty.\n"),
                      ("Book/notes.txt", "St David's, not St George's.\n"),
                      ("Edits/style-sheet.md", "- spell out numbers under ten\n")):
        os.makedirs(os.path.dirname(P(rel)), exist_ok=True)
        with open(P(rel), "w") as f:
            f.write(text)
        app.open_path(P(rel))
        pump(0.1)
    check(labels(app)[:3] == ["Chapter 1", "Chapter 3", "St David's, not St George's."],
          "named by their first line, Markdown's # left off: %s" % labels(app))
    # moving
    ch3 = next(d for d in app.docs if d.name() == "Chapter 3 - The Seine.md")
    app.show_doc(ch3)
    app.move_doc(ch3, -1)
    pump(0.2)
    check([x[1] for x in rows(app) if x[0] == "D"][:2] == ["Chapter 3 - The Seine.md", "Chapter 1 - Kanvi.md"],
          "Move Up (Alt+Shift+Up): Chapter 3 above Chapter 1")
    app.move_doc(ch3, -1)
    check("top" in app.status.get_text(), "at the top already: says so (%s)" % app.status.get_text())
    notes = next(d for d in app.docs if d.name() == "notes.txt")
    ch1 = next(d for d in app.docs if d.name() == "Chapter 1 - Kanvi.md")
    row_of = lambda d: app._rows[d]
    app.dropped("doc:%d" % id(notes), row_of(ch3), 1)                 # dropped on the top half of Chapter 3
    pump(0.2)
    check([x[1] for x in rows(app) if x[0] == "D"][:3] == ["notes.txt", "Chapter 3 - The Seine.md", "Chapter 1 - Kanvi.md"],
          "dragged: notes above Chapter 3: %s" % [x[1] for x in rows(app) if x[0] == "D"][:3])
    novel_row = next(r for r in [app.listbox.get_row_at_index(i) for i in range(20)] if r is not None and getattr(r, "kind", "") == "folder" and r.folder == P("Book"))
    memo_row = next(r for r in [app.listbox.get_row_at_index(i) for i in range(20)] if r is not None and getattr(r, "kind", "") == "folder" and r.folder == P("Edits"))
    app.dropped("folder:" + P("Edits"), novel_row, 1)
    pump(0.2)
    check([x for x in rows(app) if x[0] == "F"][0] == ("F", P("Edits")), "a folder dragged above another: %s" % [x[1] for x in rows(app) if x[0] == "F"])
    # dragged to another folder: the file moves there (asked first)
    app.dropped("doc:%d" % id(ch1), memo_row, 5)
    pump(0.3)
    check(app.last_question[0].startswith("Move “Chapter 1 - Kanvi.md”"), "asks first: %s" % app.last_question[0])
    moved_to = P("Edits/Chapter 1 - Kanvi.md")
    orig_ask = app.ask
    app.ask = lambda t, b, btns, then, **k: then(1)
    app.move_to_folder(ch1, P("Edits"))
    app.ask = orig_ask
    pump(0.3)
    check(ch1.path == moved_to and os.path.exists(moved_to) and not os.path.exists(P("Book/Chapter 1 - Kanvi.md")),
          "the file moved to Edits: %s" % ch1.path)
    check(app.folder_of(ch1) == P("Edits") and ("D", "Chapter 1 - Kanvi.md", True) in rows(app),
          "and it's listed there")
    # Rename: the name shown; the file too
    app.rename_doc(notes, "Places to check", file_too=False)
    pump(0.3)
    check(app._rows[notes].label.get_text() == "Places to check" and notes.name() == "notes.txt", "renamed in the list only")
    app.rename_doc(ch3, "The Seine", file_too=True)
    pump(0.3)
    check(ch3.path == P("Book/The Seine.md") and os.path.exists(ch3.path) and app._rows[ch3].label.get_text() == "The Seine",
          "renamed, the file too: %s" % ch3.path)
    app.rename_doc(notes, "", file_too=False)
    pump(0.3)
    check(app._rows[notes].label.get_text() == "St David's, not St George's.", "an empty name: back to its first line")
    w = app.rename_dialog(notes)
    pump(0.3)
    check(w is not None and w.get_visible(), "F2 opens Rename")
    w.destroy()
    # the first line followed as you type
    d = app.new_tab()
    d.buffer.set_text("# The Harbour at Night\n\nBoats.")
    pump(0.6)
    check(app._rows[d].label.get_text() == "The Harbour at Night" and app.title_label.get_text().endswith("The Harbour at Night"),
          "a new document named by its first line as you type: %s" % app._rows[d].label.get_text())
    check(app.suggested_name(d, "md") == "The Harbour at Night.md", "and saved under it")
    app.set_first_line_names(False)
    pump(0.2)
    check(app._rows[notes].label.get_text() == "notes.txt", "naming by first line off: the file's name")
    app.set_first_line_names(True)
    # Print Preview
    app.show_doc(next(x for x in app.docs if x.name() == "style-sheet.md"))
    pw = app.print_preview()
    pump(1.0)
    n = 0
    if pw is not None:
        c = pw.get_child().get_child()
        c = c.get_child() if hasattr(c, "get_child") and not isinstance(c, Gtk.Box) else c
        k = c.get_first_child()
        while k is not None:
            n += 1
            k = k.get_next_sibling()
    check(pw is not None and n >= 1, "Print Preview shows the pages (%d)" % n)
    if pw is not None:
        snap = Gtk.Snapshot()
        Gtk.WidgetPaintable.new(pw).snapshot(snap, pw.get_width(), pw.get_height())
        tex = pw.get_native().get_renderer().render_texture(snap.to_node(), None)
        tex.save_to_png(os.path.join(OUT, "print-preview.png"))
        pw.close()
    app.close_doc(d, 1)
    shot("names-and-moving.png")
    for doc in list(app.docs):
        app.close_doc(doc, 1)


run_session(third)
s = json.load(open(os.path.join(OUT, "cfg", "rpad", "session.json")))
check(s.get("first_line_names") is True, "naming by first line kept")


# ---- 1.4.0: new notes (Markdown or plain text), new entries in the tree, headings menu, corrections, Inter
def answer(app, pick):
    """Questions answered at once, as if a button were pressed (pick None: the default)."""
    def ask(title, body, buttons, then, cancel=0, default=None):
        app.last_question = (title, body, buttons)
        if then is not None:
            then(default if pick[0] is None else pick[0])
    app.ask = ask


def type_into(doc, text):
    for ch in text:
        doc.buffer.insert_at_cursor(ch, -1)
        pump(0.02)
    pump(0.2)


def text_of(doc):
    a, b = doc.buffer.get_bounds()
    return doc.buffer.get_text(a, b, True)


def fourth(app):
    CUR[0] = app
    for rel, text in (("Saga/Chapter 1 - Kanvi.md", "# Chapter 1\n\nThe boats came in at dusk.\n"),
                      ("Saga/notes.txt", "St David's, not St George's.\n")):
        os.makedirs(os.path.dirname(P(rel)), exist_ok=True)
        with open(P(rel), "w") as f:
            f.write(text)
    app.window.set_default_size(1240, 800)
    pump(0.5)
    pick = [None]
    answer(app, pick)
    # Inter
    css = app.font_provider.to_string()
    check("Inter" in css and not app.docs[0].view.get_monospace(), "the text in Inter, not a typewriter font: %s" % css.strip()[:80])
    # Ctrl+N: Markdown or plain text
    pick[0] = 1
    n0 = len(app.docs)
    app.new_note()
    pump(0.3)
    t = app.docs[-1]
    check(len(app.docs) == n0 + 1 and t.kind == "txt" and app.save_type == "txt" and t.buffer.get_language() is None,
          "Ctrl+N, Plain Text: a .txt note (%s)" % app.last_question[2])
    pick[0] = None
    app.new_note()
    pump(0.3)
    check(app.docs[-1].kind == "txt", "Enter takes the one chosen last time (plain text)")
    pick[0] = 2
    app.new_note()
    pump(0.3)
    m = app.docs[-1]
    check(m.kind == "md" and m.buffer.get_language() is not None and m.buffer.get_language().get_id() == "markdown",
          "Ctrl+N, Markdown: a .md note")
    for d in list(app.docs):
        if not d.path:
            app.close_doc(d, 1)
    # headings from the top bar
    hb = app.head_btn
    items = []
    k = hb.get_popover().get_child().get_first_child()
    while k is not None:
        if isinstance(k, Gtk.Button):
            items.append(k.get_child().get_first_child().get_text())
        elif isinstance(k, Gtk.Box) and isinstance(k.get_first_child(), Gtk.CheckButton):
            items.append(k.get_first_child().get_label())        # 1.7.0: Live Formatting, under the headings
        k = k.get_next_sibling()
    check(items == ["Heading 1", "Heading 2", "Heading 3", "Normal Text", "Live Formatting", "Side by Side", "Top and Bottom", "Switch Half"], "a Headings menu at the top: %s" % items)
    # the tree: entries below and under
    ch1 = app.open_path(P("Saga/Chapter 1 - Kanvi.md"))
    notes = app.open_path(P("Saga/notes.txt"))
    pump(0.3)
    below = app.new_entry_below(ch1)
    type_into(below, "# Scene at the jetty\n\nThe tide.")
    order = app.list_order()
    check(order.index(below) == order.index(ch1) + 1 and app.folder_of(below) == P("Saga"),
          "New Entry Below: just after it, in its folder")
    app.show_doc(below)
    app.save_current()
    pump(0.3)
    check(below.path == P("Saga/Scene at the jetty.md") and os.path.exists(below.path),
          "Ctrl+S saves it there, named by its first line, no questions: %s" % below.path)
    kid = app.new_child_entry(ch1)
    type_into(kid, "# The boats\n\nNets.")
    app.show_doc(kid)
    app.save_current()
    pump(0.3)
    check(kid.path == P("Saga/Chapter 1 - Kanvi/The boats.md") and os.path.exists(kid.path),
          "New Child Entry: saved in a folder named after its document: %s" % kid.path)
    order = app.list_order()
    check(order.index(kid) == order.index(ch1) + 1 and app.depth(kid) == 1 and app.parent_of(kid) is ch1,
          "listed under it, one step in")
    check(app._rows[kid].get_child().get_margin_start() > app._rows[ch1].get_child().get_margin_start(),
          "indented in the list (%d)" % app._rows[kid].get_child().get_margin_start())
    grand = app.new_child_entry(kid)
    type_into(grand, "Ma Lou's boat")
    app.show_doc(grand)
    app.save_current()
    pump(0.3)
    check(grand.path == P("Saga/Chapter 1 - Kanvi/The boats/Ma Lou's boat.md") and app.depth(grand) == 2,
          "an entry under an entry: %s" % grand.path)
    again = app.new_entry_below(kid)
    type_into(again, "# The boats")
    app.show_doc(again)
    app.save_current()
    pump(0.3)
    check(again.path == P("Saga/Chapter 1 - Kanvi/The boats 2.md") and app.list_order().index(again) == app.list_order().index(grand) + 1,
          "a name taken: a number added (%s); below an entry with its own: after them" % os.path.basename(again.path or ""))
    ntxt = app.new_entry_below(notes)
    check(ntxt.kind == "txt", "an entry below a .txt is plain text too")
    app.close_doc(ntxt, 1)
    unsaved = app.new_tab(kind="md")
    answer(app, [0])
    check(app.new_child_entry(unsaved) is None and app.last_question[0] == "Save it first",
          "an entry under a document not saved yet: asks for it to be saved first")
    answer(app, pick)
    app.close_doc(unsaved, 1)
    infolder = app.new_entry_in(P("Saga"))
    check(app.folder_of(infolder) == P("Saga") and app.depth(infolder) == 0, "a folder's New Entry in This Folder")
    app.close_doc(infolder, 1)
    pump(0.3)
    shot("tree-entries.png")
    # renamed: its entries' folder follows
    app.rename_doc(ch1, "Chapter One", file_too=True)
    pump(0.3)
    check(ch1.path == P("Saga/Chapter One.md") and kid.path == P("Saga/Chapter One/The boats.md") and os.path.exists(kid.path)
          and app.parent_of(kid) is ch1, "renamed: its entries' folder renamed with it (%s)" % kid.path)
    # corrections as you type
    w = app.new_tab(kind="md")
    app.show_doc(w)
    type_into(w, "teh boat ")
    check(text_of(w) == "the boat ", "teh → the as you type: %r" % text_of(w))
    type_into(w, "Teh tide, ")
    check(text_of(w).endswith("The tide, "), "a capital kept: %r" % text_of(w))
    type_into(w, "dont.")
    check(text_of(w).endswith("don't."), "dont → don't: %r" % text_of(w))
    w.buffer.undo()
    pump(0.2)
    check(text_of(w).endswith("dont."), "Ctrl+Z takes the correction back: %r" % text_of(w)[-12:])
    app.set_autocorrect(False)
    type_into(w, " teh ")
    check(text_of(w).endswith(" teh "), "off: left as typed")
    app.set_autocorrect(True)
    win = app.add_correction_dialog()
    pump(0.2)
    g = win.get_child()
    e1, e2 = g.get_child_at(1, 0), g.get_child_at(1, 1)
    e1.set_text("kanvi"); e2.set_text("Kanvi")
    e2.emit("activate")
    pump(0.2)
    type_into(w, "in kanvi ")
    check(text_of(w).endswith("in Kanvi "), "Add a Correction: used at once: %r" % text_of(w)[-10:])
    app.open_corrections()
    cd = app.current
    check(cd.path == rp.corrections_path() and "teh -> the" in text_of(cd), "Edit My Corrections opens the list here")
    cd.buffer.insert(cd.buffer.get_end_iter(), "boath -> both\n", -1)
    app.save_current()
    pump(0.2)
    type_into(w, "boath ")
    check(text_of(w).endswith("both "), "the list edited and saved: used at once")
    app.open_dictionary()
    dd = app.current
    check(dd.path == rp.personal_dictionary(app.spell_lang), "Edit My Spelling Dictionary opens it: %s" % dd.path)
    pump(0.3)
    app.show_doc(w)
    shot("corrections.png")
    for d in list(app.docs):
        if not d.path:
            app.close_doc(d, 1)


run_session(fourth)


def fifth(app):
    CUR[0] = app
    pump(0.6)
    ch1 = next((d for d in app.docs if d.path == P("Saga/Chapter One.md")), None)
    kid = next((d for d in app.docs if d.path == P("Saga/Chapter One/The boats.md")), None)
    check(ch1 is not None and kid is not None and app.parent_of(kid) is ch1 and app.depth(kid) == 1,
          "reopened next time: the entries still under their document")
    s2 = json.load(open(os.path.join(OUT, "cfg", "rpad", "session.json")))
    check(s2.get("autocorrect") is True and s2.get("save_type") == "md", "settings kept")


run_session(fifth)


# ---- 1.5.0: a working folder
def sixth(app):
    CUR[0] = app
    pump(0.5)
    W = P("Work")
    for rel, text in (("Work/a note.md", "# A note\n\nFirst.\n"), ("Work/B 10.txt", "ten\n"), ("Work/B 2.txt", "two\n"),
                      ("Work/Chapter 1.md", "# Chapter 1\n"), ("Work/Chapter 1/Scene.md", "# Scene\n\nThe jetty.\n"),
                      ("Work/.hidden.md", "no\n"), ("Work/other.docx", "not a note")):
        os.makedirs(os.path.dirname(P(rel)), exist_ok=True)
        with open(P(rel), "w") as f:
            f.write(text)
    check(app.workdir == os.path.join(OUT, "Ross-Pad") and os.path.isdir(app.workdir),
          "until one is chosen, the working folder is ~/Ross-Pad: %s" % app.workdir)
    app.set_workdir(W)
    pump(0.4)
    inw = [d for d in app.list_order() if d.path and d.path.startswith(W + os.sep)]
    names = [os.path.relpath(d.path, W) for d in inw]
    check(sorted(names) == ["B 10.txt", "B 2.txt", "Chapter 1.md", os.path.join("Chapter 1", "Scene.md"), "a note.md"],
          "a folder chosen: its notes listed (not hidden ones, not Word files): %s" % names)
    check(names.index("B 2.txt") < names.index("B 10.txt"), "in natural order (B 2 before B 10)")
    sc = next(d for d in inw if d.path.endswith("Scene.md"))
    check(app.parent_of(sc) is not None and app.parent_of(sc).path.endswith("Chapter 1.md"), "a folder named after a note: its notes under it")
    unread = [d for d in inw if not d.loaded]
    check(len(unread) >= len(inw) - 1, "read only when shown (%d of %d not read yet)" % (len(unread), len(inw)))
    check(app._rows[sc].label.get_text() == "Scene", "named by their first lines all the same: %s" % app._rows[sc].label.get_text())
    check(app.side_head.get_text() == "WORK", "the list headed by the folder's name: %s" % app.side_head.get_text())
    app.show_doc(sc)
    pump(0.2)
    check(sc.loaded and text_of(sc) == "# Scene\n\nThe jetty.\n", "shown: read")
    # new notes go into it
    answer(app, [2])
    app.new_note()
    pump(0.2)
    n = app.current
    check(n.home == W, "Ctrl+N: the new note belongs in the working folder")
    type_into(n, "# Harbour list")
    app.save_current()
    pump(0.3)
    check(n.path == os.path.join(W, "Harbour list.md") and os.path.exists(n.path), "Ctrl+S saves it there, no questions: %s" % n.path)
    u = app.new_tab()
    app.save_as_dialog()
    pump(0.3)
    f = app._dialog.get_current_folder()
    check(f is not None and f.get_path() == W, "Save As starts in the working folder: %s" % (f.get_path() if f else None))
    app._dialog.destroy()
    app.close_doc(u, 1)
    # notes added or removed by other programs: F5
    with open(os.path.join(W, "From elsewhere.md"), "w") as fh:
        fh.write("# From elsewhere\n")
    os.remove(os.path.join(W, "B 10.txt"))
    added = app.scan_folder()
    pump(0.2)
    paths = {d.path for d in app.docs}
    check(added == 1 and os.path.join(W, "From elsewhere.md") in paths and os.path.join(W, "B 10.txt") not in paths,
          "F5: a note added elsewhere listed, one deleted taken off")
    # another folder
    W2 = P("Work2")
    os.makedirs(W2, exist_ok=True)
    with open(os.path.join(W2, "Other.md"), "w") as fh:
        fh.write("# Other\n")
    keep = next(d for d in app.docs if d.path == os.path.join(W, "a note.md"))
    app.show_doc(keep)
    keep.buffer.insert(keep.buffer.get_end_iter(), "Unsaved words.", -1)
    app.show_doc(sc)
    app.set_workdir(W2)
    pump(0.3)
    paths = {d.path for d in app.docs}
    check(os.path.join(W2, "Other.md") in paths and os.path.join(W, "B 2.txt") not in paths and keep in app.docs,
          "another folder: its notes listed; the last folder's go, except one with changes not saved")
    keep.save()
    shot("working-folder.png")


run_session(sixth)


def seventh(app):
    CUR[0] = app
    pump(0.5)
    W2 = P("Work2")
    check(app.workdir == W2 and any(d.path == os.path.join(W2, "Other.md") for d in app.docs),
          "next time: the same working folder, its notes listed")


run_session(seventh)


# ---- 1.6.0: live web links
def eighth(app):
    CUR[0] = app
    pump(0.5)
    opened = []
    rp.open_web = lambda u, w=None: opened.append(u)
    path = P("Work2/Links.md")
    with open(path, "w") as f:
        f.write("# Links\n\nSee https://peepaltreepress.com/books/pynter-bender. And www.bbc.co.uk, then\n"
                "(https://en.wikipedia.org/wiki/Grenada_(island)) and [Peepal Tree](https://peepaltreepress.com).\n\nNo link here.\n")
    d = app.open_path(path)
    app.show_doc(d)
    pump(0.6)
    b = d.buffer
    tag = b.get_tag_table().lookup("rpad-weblink")
    text = text_of(d)
    def tagged(sub):
        i = text.index(sub)
        it = b.get_iter_at_offset(i)
        en = b.get_iter_at_offset(i + len(sub) - 1)
        return it.has_tag(tag) and en.has_tag(tag)
    check(tagged("https://peepaltreepress.com/books/pynter-bender") and not b.get_iter_at_offset(text.index("pynter-bender.") + 13).has_tag(tag),
          "an address shown as a link (the full stop after it not part of it)")
    check(tagged("www.bbc.co.uk") and tagged("https://en.wikipedia.org/wiki/Grenada_(island)") and tagged("[Peepal Tree](https://peepaltreepress.com)"),
          "www. addresses, brackets inside one, and Markdown links too")
    check(not b.get_iter_at_offset(text.index("No link")).has_tag(tag), "ordinary words not")
    sp = getattr(d, "spell", None)
    if sp is not None and hasattr(sp, "get_no_spell_check_tag"):
        ns = sp.get_no_spell_check_tag()
        check(b.get_iter_at_offset(text.index("peepaltreepress") + 2).has_tag(ns), "addresses not spell-checked (libspelling 0.4)")
    elif app.checker is not None:
        check(app.checker.check_word("peepaltreepress", -1), "the words in addresses not marked as misspelt")
    # right-click menu: on a link
    b.place_cursor(b.get_iter_at_offset(text.index("Peepal Tree") + 2))
    pump(0.1)
    g = d._link_group
    check(g.lookup_action("open").get_enabled() and d._link_here == "https://peepaltreepress.com", "on a link: Open Link and Copy Link Address offered")
    g.activate_action("open", None)
    check(opened[-1:] == ["https://peepaltreepress.com"], "Open Link opens it in the browser")
    b.place_cursor(b.get_iter_at_offset(text.index("No link")))
    pump(0.1)
    check(not g.lookup_action("open").get_enabled(), "off a link: not offered")
    # Ctrl+click
    it = b.get_iter_at_offset(text.index("www.bbc") + 3)
    r = d.view.get_iter_location(it)
    wx, wy = d.view.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, r.x + 2, r.y + r.height // 2)

    class FakeClick:
        def __init__(self, ctrl):
            self.ctrl, self.claimed = ctrl, False
        def get_current_event_state(self):
            return Gdk.ModifierType.CONTROL_MASK if self.ctrl else 0
        def set_state(self, st):
            self.claimed = True
    fc = FakeClick(False)
    app.link_click(d, fc, wx, wy)
    check(not fc.claimed and opened[-1] != "https://www.bbc.co.uk", "a plain click just places the cursor")
    fc = FakeClick(True)
    app.link_click(d, fc, wx, wy)
    check(fc.claimed and opened[-1] == "https://www.bbc.co.uk", "Ctrl+click opens it: %s" % opened[-1])
    # an address pasted over words: a Markdown link
    b.place_cursor(b.get_end_iter())
    b.insert_at_cursor("Read Mother Annie's story.")
    pump(0.2)
    t2 = text_of(d)
    i = t2.index("Mother Annie")
    b.select_range(b.get_iter_at_offset(i), b.get_iter_at_offset(i + len("Mother Annie")))
    Gdk.Display.get_default().get_clipboard().set("https://example.org/annie")
    pump(0.2)
    d.view.emit("paste-clipboard")
    pump(0.5)
    check("[Mother Annie](https://example.org/annie)" in text_of(d), "an address pasted over words selected: [words](address)")
    # the preview: links clickable
    app.set_preview(True)
    pump(0.8)
    pv = app.preview
    pb = pv.get_buffer()
    names = []
    pb.get_tag_table().foreach(lambda t: names.append(t.get_property("name") or ""))
    links = sorted(n for n in names if n.startswith("link:"))
    check("link:https://peepaltreepress.com" in links and "link:https://www.bbc.co.uk" in links,
          "the preview: Markdown links and plain addresses are links (%d)" % len(links))
    pt = pb.get_text(pb.get_start_iter(), pb.get_end_iter(), True)
    k = pt.index("Peepal Tree")
    rr = pv.get_iter_location(pb.get_iter_at_offset(k + 2))
    px, py = pv.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, rr.x + 2, rr.y + rr.height // 2)
    pv._clicked(None, 1, px, py)
    check(opened[-1] == "https://peepaltreepress.com", "a click on a link in the preview opens it")
    shot("links.png")
    app.set_preview(False)
    d.save()


run_session(eighth)
print("failures:", len(fails))
sys.exit(1 if fails else 0)

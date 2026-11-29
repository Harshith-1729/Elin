"""Elin Studio: a desktop editor for Elin programs.

The left side browses a folder of programs. The main area edits the
programs open in tabs with syntax highlighting, runs it, and shows the output in a
console that also takes answers to `in(...)` prompts. Errors are shown
with the line they came from highlighted.
"""

from __future__ import annotations

import ctypes
import platform
import queue
import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
from tkinter import font as tkfont
from typing import Optional

from elin.builtins import make_globals
from elin.errors import ElinError, format_error
from elin.interpreter import Interpreter
from elin.parser import parse
from elin.runtime import ScriptedIO
from elin.tokens import KEYWORDS, PHRASE_WORDS

# --------------------------------------------------------------- palette
# Colours from the Elin website's style.css.
INK = "#213f38"
CREAM = "#f9f5ec"
LIME = "#d6ed64"
PEACH = "#ffb49c"
SKY = "#b9e5e8"
MUTED = "#91ada4"
SAGE = "#789a90"
CODE_BG = "#173830"
CODE_TEXT = "#dff0e6"
GUTTER_BG = "#143129"
GUTTER_FG = "#5f8178"
BAR_BG = "#102c27"
SIDEBAR_BG = "#0b211d"
PANEL_BG = "#1b4037"
COMMENT = "#668079"
STRING = "#c6e04c"
NUMBER = PEACH
KEYWORD = "#e0b6f1"
BUILTIN = SKY
CARET = "#f5f1df"
SELECTION = "#35574e"
ERROR_BG = "#472a31"
ERROR_TEXT = "#ffd6cd"
ERROR_LINE = "#5a3640"
STOP_BG = "#e5604f"
STOP_HOVER = "#cc4a3a"
CONSOLE_TEXT = "#f5f1df"

MONO_FONTS = ["DM Mono", "Menlo", "Consolas", "Courier New", "Courier"]
UI_FONTS = ["Manrope", "Helvetica Neue", "Arial"]
TITLE_FONTS = ["Playfair Display", "Georgia", "Times New Roman"]
FONT_FILES = ("DMMono-Regular.ttf", "Manrope.ttf")

STATEMENT_LIMIT = 2_000_000
STATEMENTS_PER_POLL = 200

SAMPLE = """# Hello from Elin Studio
name = in("What is your name? ")
out("Hello, " + name + "!")
numbers = [3, 4, 7, 12]
for each number in numbers:
    if number is divisible by 2:
        out(number)
"""

KEYWORD_WORDS = set(KEYWORDS) | PHRASE_WORDS
BUILTIN_WORDS = set(make_globals(ScriptedIO()))

_TOKEN = re.compile(
    r"(#[^\n]*)"                     # 1: comment
    r'|("(?:\\.|[^"\\\n])*")'         # 2: string
    r"|(\b\d+(?:\.\d+)?\b)"           # 3: number
    r"|([A-Za-z_][A-Za-z_0-9]*)"      # 4: word
)


class StopRun(BaseException):
    """Unwinds a program when the user presses Stop. It derives from
    BaseException so that an Elin try/catch cannot swallow it."""


# ------------------------------------------------------------ text helpers


def highlight_spans(line: str) -> list[tuple[str, int, int]]:
    """Return (tag, start, end) character spans for syntax colouring."""
    spans = []
    for match in _TOKEN.finditer(line):
        if match.group(1):
            kind = "comment"
        elif match.group(2):
            kind = "string"
        elif match.group(3):
            kind = "number"
        else:
            word = match.group(4)
            if word in KEYWORD_WORDS:
                kind = "keyword"
            elif word in BUILTIN_WORDS:
                kind = "builtin"
            else:
                continue
        spans.append((kind, match.start(), match.end()))
    return spans


def _split_comment(line: str) -> tuple[str, str]:
    """Split a line into code and a trailing comment, ignoring # inside text."""
    quoted = False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == "#" and not quoted:
            return line[:index].rstrip(), line[index:]
    return line.rstrip(), ""


def format_source(text: str) -> str:
    """Re-indent a program: four spaces per block, following its block structure.

    A line ending in a colon opens a block; the block ends at the first line
    that is no deeper than the line that opened it (so `else` lines line up
    with their `if`).
    """
    open_blocks: list[int] = []  # the original indentation of each open header
    lines = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped:
            lines.append("")
            continue
        indent = len(raw) - len(raw.lstrip(" \t"))
        while open_blocks and indent <= open_blocks[-1]:
            open_blocks.pop()
        code, comment = _split_comment(stripped)
        body = code + ("  " + comment if code and comment else comment)
        lines.append("    " * len(open_blocks) + body)
        if code.endswith(":"):
            open_blocks.append(indent)
    result = "\n".join(lines)
    result = re.sub(r"\n{3,}", "\n\n", result).rstrip() + "\n"
    return result


# --------------------------------------------------------------- running


class GuiIO:
    """The interpreter's view of the console. Output goes to the window;
    `in(...)` waits until the user types an answer there."""

    def __init__(self, events: queue.Queue, answers: queue.Queue) -> None:
        self.events = events
        self.answers = answers

    def write(self, text: str) -> None:
        self.events.put(("out", text))

    def read_line(self) -> str:
        self.events.put(("need_input", None))
        value = self.answers.get()
        if value is None:
            raise StopRun()
        return value


def execute(
    source: str,
    filename: str,
    io: GuiIO,
    stop: threading.Event,
) -> tuple[str, str, Optional[int]]:
    """Run a program. Returns (kind, message, error_line)."""

    def check_stop(node, env) -> None:
        if stop.is_set():
            raise StopRun()

    try:
        program = parse(source, filename)
        interpreter = Interpreter(io, statement_limit=STATEMENT_LIMIT)
        interpreter.hooks.append(check_stop)
        interpreter.run(program)
        return ("done", "", None)
    except StopRun:
        return ("stopped", "Stopped", None)
    except ElinError as error:
        return ("error", format_error(error, source, filename), error.line)
    except RecursionError:
        return ("crash", "The program calls itself too deeply. "
                "Check that every function eventually stops.", None)
    except Exception as error:  # pragma: no cover - safety net for the window
        return ("crash", "Elin Studio could not finish this program:\n"
                f"{error}", None)


# ---------------------------------------------------------------- fonts


def register_bundled_fonts() -> None:
    """On macOS, make the bundled DM Mono and Manrope fonts available to Tk."""
    if platform.system() != "Darwin":
        return
    try:
        core_text = ctypes.CDLL("/System/Library/Frameworks/CoreText.framework/CoreText")
        core_foundation = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    except OSError:
        return
    create_url = core_foundation.CFURLCreateFromFileSystemRepresentation
    create_url.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
    create_url.restype = ctypes.c_void_p
    release = core_foundation.CFRelease
    release.argtypes = [ctypes.c_void_p]
    register = core_text.CTFontManagerRegisterFontsForURL
    register.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
    register.restype = ctypes.c_bool
    for name in FONT_FILES:
        path = bundled_assets() / name
        if not path.exists():
            continue
        raw = str(path).encode("utf-8")
        url = create_url(None, raw, len(raw), False)
        if url:
            register(url, 1, None)  # 1 = process scope
            release(url)


def pick_family(candidates: list[str], fallback: str) -> str:
    available = set(tkfont.families())
    for name in candidates:
        if name in available:
            return name
    return fallback


def bundled_assets() -> Path:
    """The assets folder, both in the source tree and inside the built app."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / "assets"


# ------------------------------------------------------------ widgets


def _set_colors(widget: tk.Widget, bg: str, fg: str, hover: str) -> None:
    widget._bg = bg
    widget._hover = hover
    widget.config(bg=bg, fg=fg)


class Document:
    """One open program: its own text, line numbers and scrollbar, shown as a tab."""

    def __init__(self, studio: "Studio", parent: tk.Widget, path: Path | None) -> None:
        self.studio = studio
        self.path = path
        self.dirty = False
        self.error_line: Optional[int] = None
        self.highlight_job: Optional[str] = None

        self.frame = tk.Frame(parent, bg=CODE_BG)
        self.gutter = tk.Text(
            self.frame, width=4, font=studio.code_font, bg=GUTTER_BG, fg=GUTTER_FG,
            bd=0, highlightthickness=0, padx=8, pady=10, state="disabled",
            takefocus=0, cursor="arrow", wrap="none",
        )
        self.gutter.tag_configure("number", justify="right")
        self.gutter.pack(side="left", fill="y")
        self.scrollbar = tk.Scrollbar(self.frame, command=self._on_scroll)
        self.scrollbar.pack(side="right", fill="y")
        self.editor = tk.Text(
            self.frame, font=studio.code_font, bg=CODE_BG, fg=CODE_TEXT,
            insertbackground=CARET, selectbackground=SELECTION, undo=True,
            wrap="none", padx=12, pady=10, bd=0, highlightthickness=0,
            yscrollcommand=self._on_yscroll,
        )
        self.editor.pack(side="left", fill="both", expand=True)

        self.editor.tag_configure("comment", foreground=COMMENT)
        self.editor.tag_configure("string", foreground=STRING)
        self.editor.tag_configure("number", foreground=NUMBER)
        self.editor.tag_configure("keyword", foreground=KEYWORD)
        self.editor.tag_configure("builtin", foreground=BUILTIN)
        self.editor.tag_configure("error_line", background=ERROR_LINE)

        self.editor.bind("<<Modified>>", self._on_modified)
        self.editor.bind("<Tab>", self._on_tab)
        self.editor.bind("<Return>", self._on_return)

        if path is not None:
            self.load()
        else:
            self.refresh_gutter()

    @property
    def name(self) -> str:
        return self.path.name if self.path else "untitled.elin"

    def text(self) -> str:
        return self.editor.get("1.0", "end-1c")

    def load(self) -> None:
        content = self.path.read_text(encoding="utf-8")
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", content)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.dirty = False
        self.highlight()
        self.refresh_gutter()

    def refresh_gutter(self) -> None:
        count = int(self.editor.index("end-1c").split(".")[0])
        self.gutter.config(state="normal")
        self.gutter.delete("1.0", "end")
        self.gutter.insert("1.0", "\n".join(str(n) for n in range(1, count + 1)))
        self.gutter.tag_add("number", "1.0", "end")
        self.gutter.config(state="disabled")
        self.gutter.yview_moveto(self.editor.yview()[0])

    def highlight(self) -> None:
        for kind in ("comment", "string", "number", "keyword", "builtin"):
            self.editor.tag_remove(kind, "1.0", "end")
        count = int(self.editor.index("end-1c").split(".")[0])
        for number in range(1, count + 1):
            line = self.editor.get(f"{number}.0", f"{number}.end")
            for kind, start, end in highlight_spans(line):
                self.editor.tag_add(kind, f"{number}.{start}", f"{number}.{end}")

    def mark_error_line(self, line: int) -> None:
        self.clear_error_line()
        self.error_line = line
        self.editor.tag_add("error_line", f"{line}.0", f"{line}.0 lineend")
        self.editor.see(f"{line}.0")

    def clear_error_line(self) -> None:
        self.editor.tag_remove("error_line", "1.0", "end")
        self.error_line = None

    def _on_scroll(self, *args) -> None:
        self.editor.yview(*args)
        self.gutter.yview(*args)

    def _on_yscroll(self, first, last) -> None:
        self.scrollbar.set(first, last)
        self.gutter.yview_moveto(first)

    def _on_modified(self, event=None) -> None:
        if not self.editor.edit_modified():
            return
        self.editor.edit_modified(False)
        self.dirty = True
        if self.highlight_job is not None:
            self.editor.after_cancel(self.highlight_job)
        self.highlight_job = self.editor.after(120, self._refresh_after_edit)
        self.studio.document_changed(self)

    def _refresh_after_edit(self) -> None:
        self.highlight_job = None
        self.highlight()
        self.refresh_gutter()

    def _on_tab(self, event=None) -> str:
        self.editor.insert("insert", "    ")
        return "break"

    def _on_return(self, event=None) -> str:
        line_start = self.editor.index("insert linestart")
        before = self.editor.get(line_start, "insert")
        indent = re.match(r"[ \t]*", before).group(0)
        if before.rstrip().endswith(":"):
            indent += "    "
        self.editor.insert("insert", "\n" + indent)
        return "break"


class Studio:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.docs: list[Document] = []
        self.active: Optional[Document] = None
        self.path = Path.home() / "Elin"
        self.running = False
        self.waiting_input = False
        self.printed = False
        self.stop_event: Optional[threading.Event] = None
        self.events: queue.Queue = queue.Queue()
        self.answers: queue.Queue = queue.Queue()
        self.run_doc: Optional[Document] = None
        self.tree_paths: list[Path] = []

        mono = pick_family(MONO_FONTS, "Courier")
        ui = pick_family(UI_FONTS, "Helvetica")
        title = pick_family(TITLE_FONTS, "Times")
        self.code_font = tkfont.Font(family=mono, size=14)
        self.console_font = tkfont.Font(family=mono, size=13)
        self.ui_font = tkfont.Font(family=ui, size=13)
        self.ui_bold = tkfont.Font(family=ui, size=13, weight="bold")
        self.small_font = tkfont.Font(family=ui, size=11)
        self.title_font = tkfont.Font(family=title, size=22, weight="bold", slant="italic")

        root.title("Elin Studio")
        root.geometry("1180x760")
        root.minsize(900, 560)
        root.configure(bg=CREAM)
        self._build()
        self._start_workspace()
        self._bind_keys()
        self._open_start_document()
        root.protocol("WM_DELETE_WINDOW", self.quit_app)

    # ------------------------------------------------------ layout
    def _build(self) -> None:
        root = self.root

        top = tk.Frame(root, bg=INK)
        top.pack(side="top", fill="x")
        self._logo(top).pack(side="left", padx=(16, 10), pady=8)
        tk.Label(top, text="Elin Studio", bg=INK, fg=CREAM,
                 font=self.title_font).pack(side="left", pady=8)
        buttons = tk.Frame(top, bg=INK)
        buttons.pack(side="right", padx=16)
        self.run_btn = self._pill(buttons, "Run", self.run_or_stop, LIME, INK, "#c6e04c")
        self.run_btn.pack(side="left", padx=4, pady=12)
        self._pill(buttons, "Save", self.save, PANEL_BG, CREAM, SELECTION).pack(side="left", padx=4, pady=12)
        self._pill(buttons, "Format", self.format_code, PANEL_BG, CREAM, SELECTION).pack(side="left", padx=4, pady=12)

        body = tk.Frame(root, bg=CREAM)
        body.pack(side="top", fill="both", expand=True)

        sidebar = tk.Frame(body, bg=SIDEBAR_BG, width=280)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        links = tk.Frame(sidebar, bg=SIDEBAR_BG)
        links.pack(fill="x", padx=12, pady=12)
        for text, command in (("+ New file", self.new_file),
                              ("Open file…", self.open_file_dialog),
                              ("Open folder…", self.open_folder)):
            self._pill(links, text, command, PANEL_BG, CREAM, SELECTION).pack(
                fill="x", pady=3)
        self.folder_label = tk.Label(sidebar, text="", bg=SIDEBAR_BG, fg=MUTED,
                                     font=self.small_font, anchor="w", justify="left",
                                     wraplength=250)
        self.folder_label.pack(fill="x", padx=14, pady=(0, 6))
        self.tree = tk.Listbox(sidebar, bg=SIDEBAR_BG, fg=CREAM, bd=0,
                               highlightthickness=0, selectbackground=SELECTION,
                               selectforeground=CREAM, font=self.ui_font,
                               activestyle="none")
        self.tree.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.tree.bind("<Double-Button-1>", self._on_tree_activate)
        self.tree.bind("<Return>", self._on_tree_activate)

        main = tk.Frame(body, bg=CREAM)
        main.pack(side="left", fill="both", expand=True)

        self.tab_strip = tk.Frame(main, bg=BAR_BG)
        self.tab_strip.pack(side="top", fill="x")
        self.editor_area = tk.Frame(main, bg=CODE_BG)
        self.editor_area.pack(side="top", fill="both", expand=True)
        self.empty_label = tk.Label(self.editor_area, text="No file is open", bg=CODE_BG,
                                    fg=MUTED, font=self.ui_font)

        console = tk.Frame(main, bg=BAR_BG)
        console.pack(side="bottom", fill="x")
        header = tk.Frame(console, bg=BAR_BG)
        header.pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(header, text="Console", bg=BAR_BG, fg=MUTED,
                 font=self.small_font).pack(side="left")
        self._pill(header, "Clear", self.clear_console, PANEL_BG, CREAM, SELECTION).pack(side="right")
        self.output = tk.Text(console, height=9, font=self.console_font, bg=BAR_BG,
                              fg=CONSOLE_TEXT, bd=0, highlightthickness=0, padx=12,
                              pady=6, wrap="word", state="disabled")
        self.output.pack(fill="both", expand=True, padx=0, pady=(4, 0))
        self.output.tag_configure("error", foreground=ERROR_TEXT, background=ERROR_BG)
        self.output.tag_configure("input", foreground=LIME)
        self.output.tag_configure("muted", foreground=MUTED)

        input_frame = tk.Frame(console, bg=PANEL_BG)
        input_frame.pack(fill="x", padx=12, pady=(4, 0))
        wrapper = tk.Frame(input_frame, bg=PANEL_BG)
        wrapper.pack(fill="x", padx=10, pady=8)
        self.input_box = tk.Entry(wrapper, font=self.console_font, bg=BAR_BG, fg=CREAM,
                                  insertbackground=CARET, bd=0, highlightthickness=1,
                                  highlightbackground=PANEL_BG, highlightcolor=LIME,
                                  state="disabled")
        self.input_box.pack(fill="x", ipady=6)
        self.input_box.bind("<Return>", self._submit_input)

        status = tk.Frame(root, bg=INK)
        status.pack(side="bottom", fill="x")
        self.status = tk.Label(status, text="Ready", bg=INK, fg=CREAM,
                               font=self.small_font, anchor="w")
        self.status.pack(side="left", padx=12, pady=4)
        self.position = tk.Label(status, text="", bg=INK, fg=MUTED, font=self.small_font)
        self.position.pack(side="right", padx=12, pady=4)

    def _logo(self, parent: tk.Widget) -> tk.Widget:
        path = bundled_assets() / "ElinLogo.png"
        try:
            image = tk.PhotoImage(file=str(path)).subsample(2)
        except tk.TclError:
            canvas = tk.Canvas(parent, width=40, height=40, bg=INK, highlightthickness=0)
            canvas.create_oval(2, 2, 38, 38, fill=LIME, outline="")
            canvas.create_text(20, 21, text="e", fill=INK, font=("Times", 20, "bold italic"))
            return canvas
        label = tk.Label(parent, image=image, bg=INK, bd=0)
        label.image = image  # keep the image alive
        return label

    def _pill(self, parent, text, command, bg, fg, hover) -> tk.Label:
        label = tk.Label(parent, text=text, font=self.ui_bold, padx=16, pady=8,
                         cursor="hand2")
        _set_colors(label, bg, fg, hover)
        label.bind("<Button-1>", lambda event: command())
        label.bind("<Enter>", lambda event: label.config(bg=label._hover))
        label.bind("<Leave>", lambda event: label.config(bg=label._bg))
        return label

    def _set_status(self, text: str) -> None:
        self.status.config(text=text)

    def _bind_keys(self) -> None:
        for modifier in ("Command", "Control"):
            self.root.bind(f"<{modifier}-r>", lambda event: self.run_or_stop())
            self.root.bind(f"<{modifier}-s>", lambda event: self.save())
            self.root.bind(f"<{modifier}-n>", lambda event: self.new_file())
            self.root.bind(f"<{modifier}-w>", lambda event: self.close_current())
        self.root.bind("<Control-Tab>", self.cycle_tab)

    # ------------------------------------------------------ workspace
    def _start_workspace(self) -> None:
        try:
            self.path.mkdir(parents=True, exist_ok=True)
            hello = self.path / "hello.elin"
            if not hello.exists():
                hello.write_text(SAMPLE, encoding="utf-8")
        except OSError:
            pass
        self._refresh_tree()

    def _refresh_tree(self) -> None:
        self.tree.delete(0, "end")
        self.tree_paths = []
        self.folder_label.config(text=str(self.path))
        if not self.path.exists():
            self.tree.insert("end", "No folder")
            return
        if self.path.parent != self.path:
            self._add_entry(self.path.parent, label="↑ ..")
        self._list_dir(self.path)

    def _list_dir(self, folder: Path) -> None:
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return
        for entry in entries:
            if entry.name.startswith("."):
                continue
            if entry.is_dir() or entry.suffix == ".elin":
                self._add_entry(entry)

    def _add_entry(self, path: Path, label: Optional[str] = None) -> None:
        if label is None:
            mark = "▸ " if path.is_dir() else "  "
            label = mark + path.name
        self.tree.insert("end", label)
        self.tree_paths.append(path)

    def _sync_workspace(self, path: Path) -> None:
        self.path = path
        self._refresh_tree()

    def _on_tree_activate(self, event=None) -> None:
        selection = self.tree.curselection()
        if not selection or selection[0] >= len(self.tree_paths):
            return
        path = self.tree_paths[selection[0]]
        if path.is_dir():
            self._sync_workspace(path)
        else:
            self.open_file(path)

    def open_folder(self) -> None:
        folder = filedialog.askdirectory(parent=self.root, initialdir=str(self.path))
        if folder:
            self._sync_workspace(Path(folder))

    # ------------------------------------------------------ files and tabs
    def _open_start_document(self) -> None:
        hello = self.path / "hello.elin"
        if hello.exists():
            self.open_file(hello)
        else:
            self._show_empty()

    def _show_empty(self) -> None:
        self.empty_label.pack(fill="both", expand=True)

    def _hide_empty(self) -> None:
        self.empty_label.pack_forget()

    def new_file(self) -> None:
        name = simpledialog.askstring("New program", "Name for the new program:",
                                      parent=self.root)
        if name is None:
            return
        name = name.strip()
        if not name or "/" in name or name in (".", ".."):
            messagebox.showerror("New program", "Please use a plain file name.", parent=self.root)
            return
        if not name.endswith(".elin"):
            name += ".elin"
        path = self.path / name
        if path.exists():
            messagebox.showerror("New program", f"{name} already exists.", parent=self.root)
            return
        try:
            path.write_text("", encoding="utf-8")
        except OSError:
            messagebox.showerror("New program", f"Could not create {name}.", parent=self.root)
            return
        self._refresh_tree()
        self.open_file(path)

    def open_file_dialog(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root, initialdir=str(self.path),
            filetypes=[("Elin programs", "*.elin"), ("All files", "*")])
        if path:
            self.open_file(Path(path))

    def open_file(self, path: Path) -> None:
        for doc in self.docs:
            if doc.path == path:
                self.activate(doc)
                return
        try:
            doc = Document(self, self.editor_area, path)
        except UnicodeDecodeError:
            messagebox.showerror("Open file", f"{path.name} is not a text file.", parent=self.root)
            return
        except OSError:
            messagebox.showerror("Open file", f"Could not open {path.name}.", parent=self.root)
            return
        self.docs.append(doc)
        self._sync_workspace(path.parent)
        self.activate(doc)
        self._set_status(f"Opened {path.name}")

    def activate(self, doc: Document) -> None:
        if self.active is not None and self.active is not doc:
            self.active.frame.pack_forget()
        self.active = doc
        self._hide_empty()
        doc.frame.pack(fill="both", expand=True)
        self._render_tabs()
        self.update_title()
        self.update_status()
        doc.editor.focus_set()

    def cycle_tab(self, event=None) -> str:
        if len(self.docs) < 2 or self.active is None:
            return "break"
        index = self.docs.index(self.active)
        self.activate(self.docs[(index + 1) % len(self.docs)])
        return "break"

    def document_changed(self, doc: Document) -> None:
        self._render_tabs()
        if doc is self.active:
            self.update_title()
            self.update_status()

    def _render_tabs(self) -> None:
        for child in self.tab_strip.winfo_children():
            child.destroy()
        for doc in self.docs:
            selected = doc is self.active
            bg = CODE_BG if selected else BAR_BG
            fg = CREAM if selected else MUTED
            tab = tk.Frame(self.tab_strip, bg=bg)
            tab.pack(side="left", padx=(6, 0), pady=(6, 0))
            label_text = doc.name + (" •" if doc.dirty else "")
            label = tk.Label(tab, text=label_text, bg=bg, fg=fg, font=self.ui_font,
                             padx=12, pady=6, cursor="hand2")
            label.pack(side="left")
            label.bind("<Button-1>", lambda event, d=doc: self.activate(d))
            close = tk.Label(tab, text="×", bg=bg, fg=fg, font=self.ui_font,
                             padx=8, cursor="hand2")
            close.pack(side="left")
            close.bind("<Button-1>", lambda event, d=doc: self.close_doc(d))

    def close_current(self) -> None:
        if self.active is not None:
            self.close_doc(self.active)

    def close_doc(self, doc: Document) -> bool:
        """Close one tab. Returns False if the user cancelled."""
        if doc.dirty:
            answer = messagebox.askyesnocancel(
                "Save changes", f"Save changes to {doc.name}?", parent=self.root)
            if answer is None:
                return False
            if answer and not self.save_doc(doc):
                return False
        index = self.docs.index(doc)
        self.docs.pop(index)
        doc.frame.destroy()
        if self.active is doc:
            self.active = None
            if self.docs:
                self.activate(self.docs[min(index, len(self.docs) - 1)])
            else:
                self._show_empty()
                self._render_tabs()
                self.update_title()
                self.update_status()
        else:
            self._render_tabs()
        return True

    def save(self) -> None:
        if self.active is not None:
            self.save_doc(self.active)

    def save_doc(self, doc: Document) -> bool:
        if doc.path is None:
            path = filedialog.asksaveasfilename(
                parent=self.root, initialdir=str(self.path), initialfile="untitled.elin",
                defaultextension=".elin", filetypes=[("Elin programs", "*.elin")])
            if not path:
                return False
            doc.path = Path(path)
        try:
            doc.path.write_text(doc.text(), encoding="utf-8")
        except OSError as error:
            self._set_status(f"Could not save: {error.strerror or error}")
            return False
        doc.dirty = False
        self._set_status(f"Saved {doc.path.name}")
        self._refresh_tree()
        self._render_tabs()
        self.update_title()
        return True

    def format_code(self) -> None:
        doc = self.active
        if doc is None:
            return
        text = doc.text()
        formatted = format_source(text)
        if formatted == text:
            self._set_status("Already formatted")
            return
        doc.editor.delete("1.0", "end")
        doc.editor.insert("1.0", formatted)
        doc.highlight()
        doc.refresh_gutter()
        self._set_status("Formatted")

    def quit_app(self) -> None:
        if self.running:
            self.stop()
        for doc in list(self.docs):
            if not self.close_doc(doc):
                return
        self.root.destroy()

    def update_title(self) -> None:
        if self.active is None:
            self.root.title("Elin Studio")
            return
        name = self.active.path.name if self.active.path else "Unsaved program"
        dirty = " •" if self.active.dirty else ""
        self.root.title(f"{name}{dirty} — Elin Studio")

    def update_status(self) -> None:
        if self.active is None:
            self.position.config(text="")
            return
        line, col = self.active.editor.index("insert").split(".")
        self.position.config(text=f"Ln {line}, Col {int(col) + 1}")

    # ------------------------------------------------------ running
    def run_or_stop(self) -> None:
        if self.running:
            self.stop()
        else:
            self.run()

    def _show_run_button(self, running: bool) -> None:
        if running:
            self.run_btn.config(text="Stop")
            _set_colors(self.run_btn, STOP_BG, CREAM, STOP_HOVER)
        else:
            self.run_btn.config(text="Run")
            _set_colors(self.run_btn, LIME, INK, "#c6e04c")

    def run(self) -> None:
        doc = self.active
        if doc is None:
            return
        source = doc.text()
        if not source.strip():
            self._set_status("Empty program")
            return
        self.clear_error()
        self.clear_console()
        self.run_doc = doc
        self.events = queue.Queue()
        self.answers = queue.Queue()
        self.stop_event = threading.Event()
        io = GuiIO(self.events, self.answers)
        self.running = True
        self._show_run_button(True)
        self._set_status("Running")
        threading.stack_size(64 * 1024 * 1024)
        worker = threading.Thread(
            target=self._worker, args=(source, doc.name, io, self.stop_event), daemon=True)
        worker.start()
        self.root.after(50, self._poll)

    def _worker(self, source: str, filename: str, io: GuiIO, stop: threading.Event) -> None:
        try:
            result = execute(source, filename, io, stop)
        except BaseException as error:  # pragma: no cover - keep the window alive
            result = ("crash", str(error), None)
        self.events.put(("done", result))

    def stop(self) -> None:
        if not self.running or self.stop_event is None:
            return
        self.stop_event.set()
        self.answers.put(None)  # wake a program waiting on in(...)
        self._set_status("Stopping")

    def _poll(self) -> None:
        for _ in range(STATEMENTS_PER_POLL):
            try:
                kind, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "out":
                self._console_write(payload, "output")
            elif kind == "need_input":
                self.waiting_input = True
                self.input_box.config(state="normal")
                self.input_box.focus_set()
                self._set_status("Waiting for input")
            elif kind == "done":
                self._finish(*payload)
                return
        if self.running:
            self.root.after(50, self._poll)

    def _submit_input(self, event=None) -> None:
        if not self.waiting_input:
            return
        value = self.input_box.get()
        self.input_box.delete(0, "end")
        self._console_write(value + "\n", "input")
        self.waiting_input = False
        self.input_box.config(state="disabled")
        self._set_status("Running")
        self.answers.put(value)

    def _finish(self, kind: str, message: str, line: Optional[int]) -> None:
        self.running = False
        self.waiting_input = False
        self.stop_event = None
        self.input_box.config(state="disabled")
        self._show_run_button(False)
        if kind == "done":
            if not self.printed:
                self._console_write("(This program did not print anything.)\n", "muted")
            self._set_status("Finished")
        elif kind == "stopped":
            self._set_status("Stopped")
        else:
            self.show_error(message, line)
            self._set_status("Stopped with an error")

    def _console_write(self, text: str, tag: str = "output") -> None:
        self.output.config(state="normal")
        self.output.insert("end", text, tag)
        self.output.see("end")
        self.output.config(state="disabled")
        if tag == "output":
            self.printed = True

    def clear_console(self) -> None:
        self.output.config(state="normal")
        self.output.delete("1.0", "end")
        self.output.config(state="disabled")
        self.printed = False

    def show_error(self, message: str, line: Optional[int]) -> None:
        self._console_write(message + "\n", "error")
        if line is not None and self.run_doc is not None:
            self.run_doc.mark_error_line(line)

    def clear_error(self) -> None:
        for doc in self.docs:
            if doc.error_line is not None:
                doc.clear_error_line()


def main() -> None:
    register_bundled_fonts()
    root = tk.Tk()
    Studio(root)
    root.mainloop()


if __name__ == "__main__":
    main()

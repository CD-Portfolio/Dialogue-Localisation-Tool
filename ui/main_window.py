"""
ui/main_window.py

GUI for Dialogue-Localisation-Tool — built with tkinter + ttk.

Layout:
    ┌─────────────────────────────────────────────────┐
    │  Toolbar  (Open · Save · Export CSV/XLSX)       │
    ├────────────┬────────────────────────────────────┤
    │            │  Table: id / speaker / original /  │
    │  Sidebar   │         translated / status        │
    │  ─────     ├────────────────────────────────────┤
    │  FILES     │  Edit panel (selected line)        │
    │  FILTER    │                                    │
    │  PROGRESS  │                                    │
    └────────────┴────────────────────────────────────┘

Hotkeys:
    Ctrl+O        — Open file
    Ctrl+S        — Save active file
    Ctrl+Return   — Save selected line edit
    Ctrl+D        — Toggle dark / light mode
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from typing import Dict, List, Optional

from core.models   import DialogueLine, TranslationStatus
from core.parser   import parse_file, get_metadata
from core.exporter import export_file
from core.importer import import_translations


# ── Palettes ──────────────────────────────────────────────────────────────────
# Dark  → coal backgrounds, gold accent  (WarHorse studio aesthetic)
# Light → warm off-whites, muted gold accent

_DARK = dict(
    BG="#0E0F11",   BG2="#16181C",  BG3="#1E2128",  BG4="#252830",
    ACCENT="#C8973A", ACCENT_DK="#E8B455",
    FG="#E8E6E0",  FG2="#9A9890",  FG3="#5A5855",
    BORDER="#2A2D38", BORDER2="#383C4A",
    C_DONE=("#4A9E5C", "#0D2016", "#2A5030"),   # fg, bg, border
    C_PROG=("#C8973A", "#201600", "#6A4A10"),
    C_UNDO=("#5A6E9A", "#0A1020", "#2A3855"),
    ROW_DONE="#0D2016", ROW_PROG="#201600", ROW_UNDO="#0A1020", ROW_SEL="#1A2535",
)

_LIGHT = dict(
    BG="#F5F4F0",   BG2="#FFFFFF",  BG3="#F0EFF0",  BG4="#E4E3E0",
    ACCENT="#9A6820", ACCENT_DK="#B87D2A",
    FG="#1A1A1A",  FG2="#4A4845",  FG3="#8A8880",
    BORDER="#E2E1E2", BORDER2="#D0CFD0",
    C_DONE=("#3B6D11", "#EAF3DE", "#96C45A"),
    C_PROG=("#7A4A08", "#FAEEDA", "#C8973A"),
    C_UNDO=("#3C3489", "#EEEDFE", "#7F77DD"),
    ROW_DONE="#EAF3DE", ROW_PROG="#FAEEDA", ROW_UNDO="#EEEDFE", ROW_SEL="#E6F1FB",
)

THEMES = {"dark": _DARK, "light": _LIGHT}

FONT_UI    = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 9)
FONT_BOLD  = ("Segoe UI", 10, "bold")
FONT_MONO  = ("Consolas",  9)

AUTOSAVE_INTERVAL = 30_000
STATUS_ORDER = {"untranslated": 0, "in_progress": 1, "done": 2}
STATUS_LABEL = {
    "done":         "● Done",
    "in_progress":  "◑ In progress",
    "untranslated": "○ Untranslated",
}

TABLE_COLUMNS = [
    ("id",              "ID",          80),
    ("speaker",         "Speaker",    100),
    ("original_text",   "Original",   260),
    ("translated_text", "Translation",260),
    ("status",          "Status",     118),
]
FILTER_OPTIONS = [
    ("all",          "All lines"),
    ("done",         "Done"),
    ("in_progress",  "In progress"),
    ("untranslated", "Untranslated"),
]
STATUS_DOT_COLOR = {
    "all":          None,
    "done":         "C_DONE",
    "in_progress":  "C_PROG",
    "untranslated": "C_UNDO",
}


# ── File session ──────────────────────────────────────────────────────────────

class FileSession:
    def __init__(self, path: Path) -> None:
        self.path    = path
        self.lines   = parse_file(path)
        self.meta    = get_metadata(path)
        self.unsaved = False

    @property
    def display_name(self) -> str: return self.path.name

    @property
    def scene_label(self) -> str:
        return (f"{self.meta.get('game', '')}  —  {self.meta.get('scene', '')}"
                if self.meta else self.path.name)

    def save(self) -> None:
        export_file(self.lines, self.path)
        self.unsaved = False


# ── Main window ───────────────────────────────────────────────────────────────

class MainWindow:

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self._sessions:    Dict[str, FileSession] = {}
        self._active_path: Optional[str]          = None
        self._filter_var   = tk.StringVar(value="all")
        self._search_var   = tk.StringVar()
        self._status_var   = tk.StringVar(value="untranslated")
        self._theme_name   = "dark"
        self._p            = _DARK
        self._autosave_job = None
        self._reg_list: List[tuple] = []     # (widget, role) for re-theming
        self._search_var.trace_add("write", lambda *_: self._refresh_table())

        self._setup_window()
        self._build_ui()
        self._apply_ttk_styles()
        self._bind_hotkeys()
        self._schedule_autosave()

    # ── Palette helpers ───────────────────────────────────────────────────────

    def _status_colors(self, status: str) -> tuple[str, str, str]:
        """Return (fg, bg, border) for a status key."""
        key = {"done": "C_DONE", "in_progress": "C_PROG", "untranslated": "C_UNDO"}.get(status)
        return self._p[key] if key else (self._p["FG3"], self._p["BG3"], self._p["BORDER"])

    def _reg(self, widget, role: str):
        """Register widget for re-theming; return widget."""
        self._reg_list.append((widget, role))
        return widget

    # ── Theme switching ───────────────────────────────────────────────────────

    def _toggle_theme(self) -> None:
        self._theme_name = "light" if self._theme_name == "dark" else "dark"
        self._p = THEMES[self._theme_name]
        self._retheme()

    def _retheme(self) -> None:
        self.root.configure(bg=self._p["BG"])
        for widget, role in self._reg_list:
            cfg = self._role_cfg(role)
            try: widget.configure(**cfg)
            except Exception: pass
        self._apply_ttk_styles()
        self._refresh_table()
        self._rebuild_file_list()
        lbl = "☀  Light mode" if self._theme_name == "dark" else "☽  Dark mode"
        if hasattr(self, "_theme_btn"):
            self._theme_btn.config(text=lbl)

    def _role_cfg(self, role: str) -> dict:
        p = self._p
        return {
            "toolbar":       {"bg": p["BG2"]},
            "sidebar":       {"bg": p["BG3"]},
            "main":          {"bg": p["BG2"]},
            "divider":       {"bg": p["BORDER"]},
            "lbl":           {"bg": p["BG2"], "fg": p["FG2"]},
            "lbl_dim":       {"bg": p["BG2"], "fg": p["FG3"]},
            "lbl_sb":        {"bg": p["BG3"], "fg": p["FG2"]},
            "lbl_sb_dim":    {"bg": p["BG3"], "fg": p["FG3"]},
            "lbl_scene":     {"bg": p["BG3"], "fg": p["FG3"]},
            "lbl_ctx":       {"bg": p["BG2"], "fg": p["FG3"]},
            "lbl_pct":       {"bg": p["BG3"], "fg": p["FG3"]},
            "lbl_autosave":  {"bg": p["BG3"], "fg": p["FG3"]},
            "hdr_strip":     {"bg": p["BG3"]},
            "edit_body":     {"bg": p["BG2"]},
            "entry_wrap":    {"bg": p["BG3"], "highlightbackground": p["BORDER2"]},
            "entry":         {"bg": p["BG3"], "fg": p["FG"], "insertbackground": p["ACCENT"]},
            "text_orig":     {"bg": p["BG3"], "fg": p["FG3"],
                              "highlightbackground": p["BORDER"], "highlightcolor": p["ACCENT"]},
            "text_trans":    {"bg": p["BG3"], "fg": p["FG"],
                              "highlightbackground": p["BORDER"], "highlightcolor": p["ACCENT"],
                              "insertbackground": p["ACCENT"]},
            "progress_bg":   {"bg": p["BG4"]},
            "progress_fill": {"bg": p["ACCENT"]},
            "listbox":       {"bg": p["BG3"], "fg": p["FG"],
                              "selectbackground": p["ROW_SEL"], "selectforeground": p["FG"]},
        }.get(role, {})

    # ── Widget factories ──────────────────────────────────────────────────────

    def _divider(self, parent) -> tk.Frame:
        f = tk.Frame(parent, bg=self._p["BORDER"], height=1)
        return self._reg(f, "divider")

    def _tbtn(self, parent, text, command, primary=False) -> tk.Button:
        p = self._p
        fg = p["ACCENT"] if primary else p["FG2"]
        def _on(e): btn.config(bg=p["BG3"])
        def _off(e): btn.config(bg=p["BG2"])
        btn = tk.Button(parent, text=text, command=command,
                        font=FONT_SMALL, bg=p["BG2"], fg=fg, relief="flat",
                        bd=0, padx=10, pady=5, cursor="hand2",
                        activebackground=p["BG3"], activeforeground=fg)
        btn.bind("<Enter>", _on); btn.bind("<Leave>", _off)
        return btn

    def _accent_btn(self, parent, text, command) -> tk.Button:
        p = self._p
        def _on(e): btn.config(bg=p["ACCENT_DK"])
        def _off(e): btn.config(bg=p["ACCENT"])
        btn = tk.Button(parent, text=text, command=command,
                        font=FONT_BOLD, bg=p["ACCENT"], fg=p["BG"],
                        relief="flat", bd=0, padx=14, pady=5, cursor="hand2",
                        activebackground=p["ACCENT_DK"], activeforeground=p["BG"])
        btn.bind("<Enter>", _on); btn.bind("<Leave>", _off)
        return btn

    def _sb_section(self, parent, text: str) -> None:
        lbl = tk.Label(parent, text=text.upper(),
                       font=("Segoe UI", 8, "bold"),
                       bg=self._p["BG3"], fg=self._p["FG3"], anchor="w")
        lbl.pack(fill="x", padx=12, pady=(10, 4))
        self._reg(lbl, "lbl_sb_dim")

    # ── Window setup ──────────────────────────────────────────────────────────

    def _setup_window(self) -> None:
        self.root.title("Dialogue Localisation Tool")
        self.root.geometry("1360x820")
        self.root.minsize(980, 640)
        self.root.configure(bg=self._p["BG"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        try: self.root.iconbitmap(default="")
        except Exception: pass

    def _bind_hotkeys(self) -> None:
        for seq in ("<Control-o>", "<Control-O>"):
            self.root.bind(seq, lambda _: self._open_file())
        for seq in ("<Control-s>", "<Control-S>"):
            self.root.bind(seq, lambda _: self._save_active())
        for seq in ("<Control-d>", "<Control-D>"):
            self.root.bind(seq, lambda _: self._toggle_theme())
        self.root.bind("<Control-Return>", lambda _: self._save_edit())

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self._build_toolbar()
        body = tk.Frame(self.root, bg=self._p["BG"])
        body.pack(fill="both", expand=True)
        self._build_sidebar(body)
        self._divider(body).pack(side="left", fill="y")
        self._build_main_area(body)

    # Toolbar ─────────────────────────────────────────────────────────────────

    def _build_toolbar(self) -> None:
        p = self._p
        bar = tk.Frame(self.root, bg=p["BG2"], height=44)
        self._reg(bar, "toolbar")
        bar.pack(fill="x"); bar.pack_propagate(False)
        self._divider(bar).pack(side="bottom", fill="x")

        # Logo
        tk.Label(bar, text="DLT", font=("Segoe UI", 11, "bold"),
                 bg=p["BG2"], fg=p["ACCENT"], padx=14).pack(side="left")
        tk.Frame(bar, bg=p["BORDER2"], width=1, height=22).pack(side="left", pady=11, padx=4)

        # Toolbar buttons
        actions = [
            ("📂  Open",         self._open_file,    False),
            ("💾  Save",         self._save_active,  True),
            ("⬇  Export CSV",   self._export_csv,   False),
            ("⬇  Export XLSX",  self._export_xlsx,  False),
            ("⬆  Import",       self._import_file,  False),
            ("✕  Close file",   self._close_active, False),
        ]
        self._save_btn = None
        for text, cmd, primary in actions:
            btn = self._tbtn(bar, text, cmd, primary)
            btn.pack(side="left", padx=1, pady=4)
            if "Save" in text:
                self._save_btn = btn

        # Theme toggle
        self._theme_btn = self._tbtn(bar, "☀  Light mode", self._toggle_theme)
        self._theme_btn.pack(side="left", padx=1, pady=4)

        # Status flash
        self._status_bar = tk.Label(bar, text="", font=FONT_SMALL, bg=p["BG2"], fg=p["FG3"])
        self._reg(self._status_bar, "lbl")
        self._status_bar.pack(side="right", padx=14)

        # Search
        sw = tk.Frame(bar, bg=p["BG3"], highlightbackground=p["BORDER2"], highlightthickness=1)
        self._reg(sw, "entry_wrap")
        sw.pack(side="right", padx=8, pady=7)
        tk.Label(sw, text="⌕", font=("Segoe UI", 11), bg=p["BG3"], fg=p["FG3"]
                 ).pack(side="left", padx=(8, 2))
        entry = tk.Entry(sw, textvariable=self._search_var, font=FONT_SMALL,
                         bg=p["BG3"], fg=p["FG"], relief="flat",
                         insertbackground=p["ACCENT"], bd=0, width=18)
        self._reg(entry, "entry")
        entry.pack(side="left", padx=(0, 8), pady=4)

    # Sidebar ─────────────────────────────────────────────────────────────────

    def _build_sidebar(self, parent: tk.Frame) -> None:
        p = self._p
        side = tk.Frame(parent, bg=p["BG3"], width=196)
        self._reg(side, "sidebar")
        side.pack(side="left", fill="y"); side.pack_propagate(False)

        # Files
        self._sb_section(side, "Files")
        wrap = tk.Frame(side, bg=p["BG3"])
        self._reg(wrap, "sidebar")
        wrap.pack(fill="x", padx=8, pady=(0, 4))
        self._file_listbox = tk.Listbox(
            wrap, font=FONT_SMALL, bg=p["BG3"], fg=p["FG"],
            selectbackground=p["ROW_SEL"], selectforeground=p["FG"],
            relief="flat", bd=0, highlightthickness=0, activestyle="none", height=5)
        self._reg(self._file_listbox, "listbox")
        self._file_listbox.pack(fill="x")
        self._file_listbox.bind("<<ListboxSelect>>", self._on_file_select)

        self._divider(side).pack(fill="x", padx=10, pady=8)

        # Filter
        self._sb_section(side, "Filter")
        for value, label in FILTER_OPTIONS:
            row = tk.Frame(side, bg=p["BG3"]); self._reg(row, "sidebar")
            row.pack(fill="x", padx=10, pady=1)
            dot_key = STATUS_DOT_COLOR.get(value)
            dot_fg = self._p[dot_key][0] if dot_key else p["FG3"]
            dot = tk.Label(row, text="●", font=("Segoe UI", 7),
                           bg=p["BG3"], fg=dot_fg)
            dot.pack(side="left", padx=(0, 4))
            self._reg(dot, "lbl_sb_dim" if not dot_key else "lbl_sb_dim")
            rb = tk.Radiobutton(row, text=label, value=value, variable=self._filter_var,
                                command=self._refresh_table,
                                font=FONT_SMALL, bg=p["BG3"], fg=p["FG2"],
                                selectcolor=p["BG3"], activebackground=p["BG3"],
                                activeforeground=p["FG2"], relief="flat")
            rb.pack(side="left"); self._reg(rb, "lbl_sb")

        self._divider(side).pack(fill="x", padx=10, pady=8)

        # Progress
        self._sb_section(side, "Progress")
        self._stat_labels: dict[str, tk.Label] = {}
        for key, label in [("total", "Total"), ("done", "Done"),
                            ("in_progress", "In progress"), ("untranslated", "Untranslated")]:
            row = tk.Frame(side, bg=p["BG3"]); self._reg(row, "sidebar")
            row.pack(fill="x", padx=12, pady=1)
            tk.Label(row, text=label, font=FONT_SMALL,
                     bg=p["BG3"], fg=p["FG3"]).pack(side="left")
            lbl = tk.Label(row, text="—", font=FONT_BOLD, bg=p["BG3"], fg=p["FG"])
            lbl.pack(side="right"); self._stat_labels[key] = lbl

        tk.Frame(side, bg=p["BG3"], height=6).pack()

        bar_bg = tk.Frame(side, bg=p["BG4"], height=4)
        self._reg(bar_bg, "progress_bg")
        bar_bg.pack(fill="x", padx=12, pady=(4, 2)); bar_bg.pack_propagate(False)
        self._bar_fill = tk.Frame(bar_bg, bg=p["ACCENT"], height=4)
        self._reg(self._bar_fill, "progress_fill")
        self._bar_fill.place(x=0, y=0, relheight=1, relwidth=0)

        self._pct_label = tk.Label(side, text="0%", font=FONT_MONO,
                                   bg=p["BG3"], fg=p["FG3"])
        self._reg(self._pct_label, "lbl_pct"); self._pct_label.pack(anchor="w", padx=12)

        self._divider(side).pack(fill="x", padx=10, pady=8)

        # Autosave
        self._sb_section(side, "Autosave")
        self._autosave_label = tk.Label(side, text="Off (no file open)",
                                        font=FONT_SMALL, bg=p["BG3"], fg=p["FG3"],
                                        wraplength=172, justify="left")
        self._reg(self._autosave_label, "lbl_autosave")
        self._autosave_label.pack(anchor="w", padx=12)

    # Main area ───────────────────────────────────────────────────────────────

    def _build_main_area(self, parent: tk.Frame) -> None:
        p = self._p
        main = tk.Frame(parent, bg=p["BG2"]); self._reg(main, "main")
        main.pack(side="left", fill="both", expand=True)

        self._scene_label = tk.Label(
            main, text="No file open  —  use Open or Ctrl+O",
            font=FONT_SMALL, bg=p["BG3"], fg=p["FG3"], anchor="w", padx=14, pady=6)
        self._reg(self._scene_label, "lbl_scene"); self._scene_label.pack(fill="x")
        self._divider(main).pack(fill="x")

        tf = tk.Frame(main, bg=p["BG2"]); self._reg(tf, "main")
        tf.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(tf, columns=[c for c, *_ in TABLE_COLUMNS],
                                 show="headings", selectmode="browse")
        for col_id, heading, width in TABLE_COLUMNS:
            self.tree.heading(col_id, text=heading,
                              command=lambda c=col_id: self._sort_by(c))
            self.tree.column(col_id, width=width, minwidth=50, anchor="w")

        vsb = ttk.Scrollbar(tf, orient="vertical",   command=self.tree.yview)
        hsb = ttk.Scrollbar(tf, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y"); hsb.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_row_select)
        self.tree.bind("<Double-1>",         self._on_double_click)

        self._divider(main).pack(fill="x")
        self._build_edit_panel(main)

    # Edit panel ──────────────────────────────────────────────────────────────

    def _build_edit_panel(self, parent: tk.Frame) -> None:
        p = self._p
        panel = tk.Frame(parent, bg=p["BG2"]); self._reg(panel, "main")
        panel.pack(fill="x", side="bottom")

        hdr = tk.Frame(panel, bg=p["BG3"]); self._reg(hdr, "hdr_strip"); hdr.pack(fill="x")
        tk.Label(hdr, text="EDIT SELECTED LINE", font=("Segoe UI", 8, "bold"),
                 bg=p["BG3"], fg=p["FG3"], padx=14, pady=6).pack(side="left")
        tk.Label(hdr, text="Ctrl+↵ to save", font=("Segoe UI", 8),
                 bg=p["BG3"], fg=p["FG3"], pady=6).pack(side="right", padx=14)
        self._divider(panel).pack(fill="x")

        body = tk.Frame(panel, bg=p["BG2"]); self._reg(body, "edit_body")
        body.pack(fill="x", padx=14, pady=10)
        body.columnconfigure(1, weight=1); body.columnconfigure(3, weight=1)

        txt_kw = dict(height=3, font=FONT_UI, bg=p["BG3"], relief="flat", bd=6,
                      wrap="word", highlightthickness=1,
                      highlightbackground=p["BORDER"], highlightcolor=p["ACCENT"])

        for col, label in ((0, "Original (read-only)"), (2, "Translation")):
            lbl = tk.Label(body, text=label, font=("Segoe UI", 8), bg=p["BG2"], fg=p["FG3"],
                           anchor="w")
            lbl.grid(row=0, column=col, columnspan=2, sticky="w",
                     padx=(0, 16) if col == 0 else 0, pady=(0, 2))
            self._reg(lbl, "lbl_dim")

        self._orig_text = tk.Text(body, fg=p["FG3"], state="disabled",
                                  insertbackground=p["ACCENT"], **txt_kw)
        self._reg(self._orig_text, "text_orig")
        self._orig_text.grid(row=1, column=0, columnspan=2, sticky="ew",
                             padx=(0, 16), pady=(0, 8))

        self._trans_text = tk.Text(body, fg=p["FG"], insertbackground=p["ACCENT"], **txt_kw)
        self._reg(self._trans_text, "text_trans")
        self._trans_text.grid(row=1, column=2, columnspan=2, sticky="ew", pady=(0, 8))

        ctx_lbl = tk.Label(body, text="Context", font=("Segoe UI", 8),
                           bg=p["BG2"], fg=p["FG3"], anchor="w")
        ctx_lbl.grid(row=2, column=0, sticky="w"); self._reg(ctx_lbl, "lbl_dim")

        self._ctx_label = tk.Label(body, text="—", font=FONT_SMALL, bg=p["BG2"], fg=p["FG3"],
                                   wraplength=340, justify="left")
        self._reg(self._ctx_label, "lbl_ctx")
        self._ctx_label.grid(row=2, column=1, sticky="w", padx=(0, 16))

        ctrl = tk.Frame(body, bg=p["BG2"]); self._reg(ctrl, "edit_body")
        ctrl.grid(row=2, column=2, columnspan=2, sticky="e")

        tk.Label(ctrl, text="Status", font=("Segoe UI", 8),
                 bg=p["BG2"], fg=p["FG3"]).pack(side="left", padx=(0, 6))

        for val, label in STATUS_LABEL.items():
            fg, _, _ = self._status_colors(val)
            rb = tk.Radiobutton(ctrl, text=label, value=val, variable=self._status_var,
                                font=FONT_SMALL, bg=p["BG2"], fg=fg,
                                selectcolor=p["BG2"], activebackground=p["BG2"],
                                activeforeground=fg, relief="flat")
            rb.pack(side="left", padx=3)

        self._accent_btn(ctrl, "💾  Save  Ctrl+↵", self._save_edit
                         ).pack(side="left", padx=(14, 0))

    # ── ttk styles ────────────────────────────────────────────────────────────

    def _apply_ttk_styles(self) -> None:
        p = self._p
        style = ttk.Style(); style.theme_use("clam")
        style.configure("Treeview", background=p["BG2"], foreground=p["FG"],
                        fieldbackground=p["BG2"], borderwidth=0, rowheight=30, font=FONT_UI)
        style.configure("Treeview.Heading", background=p["BG3"], foreground=p["FG3"],
                        font=("Segoe UI", 9, "bold"), relief="flat", borderwidth=0)
        style.map("Treeview",
                  background=[("selected", p["ROW_SEL"])],
                  foreground=[("selected", p["FG"])])
        style.map("Treeview.Heading", background=[("active", p["BG4"])])
        for orient in ("Vertical", "Horizontal"):
            style.configure(f"{orient}.TScrollbar", background=p["BG3"],
                            troughcolor=p["BG3"], arrowcolor=p["FG3"],
                            borderwidth=0, relief="flat")
        self.tree.tag_configure("done",         background=p["ROW_DONE"])
        self.tree.tag_configure("in_progress",  background=p["ROW_PROG"])
        self.tree.tag_configure("untranslated", background=p["ROW_UNDO"])

    # ── File list ─────────────────────────────────────────────────────────────

    def _rebuild_file_list(self) -> None:
        self._file_listbox.delete(0, "end")
        for i, (key, session) in enumerate(self._sessions.items()):
            marker = "  ●" if session.unsaved else ""
            self._file_listbox.insert("end", f"  {session.display_name}{marker}")
            if key == self._active_path:
                self._file_listbox.selection_clear(0, "end")
                self._file_listbox.selection_set(i)
                self._file_listbox.itemconfig(i, fg=self._p["ACCENT"])

    def _on_file_select(self, _=None) -> None:
        sel = self._file_listbox.curselection()
        if not sel: return
        key = list(self._sessions.keys())[sel[0]]
        if key != self._active_path:
            self._switch_to(key)

    def _switch_to(self, key: str) -> None:
        self._active_path = key
        session = self._sessions[key]
        dirty = "  ●" if session.unsaved else ""
        self._scene_label.config(text=f"▸  {session.scene_label}")
        self.root.title(f"Dialogue Localisation Tool  ·  {session.scene_label}{dirty}")
        self._filter_var.set("all"); self._search_var.set("")
        self._refresh_table(); self._refresh_stats()
        self._rebuild_file_list(); self._update_autosave_label()
        if self._save_btn:
            self._save_btn.config(fg=self._p["ACCENT"] if session.unsaved else self._p["FG2"])

    @property
    def _active_session(self) -> Optional[FileSession]:
        return self._sessions.get(self._active_path) if self._active_path else None

    # ── Open / Close ──────────────────────────────────────────────────────────

    def _open_file(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Open Dialogue File(s)",
            filetypes=[("Dialogue files", "*.json *.csv"),
                       ("JSON", "*.json"), ("CSV", "*.csv"), ("All", "*.*")])
        for path_str in paths:
            key = str(Path(path_str).resolve())
            if key in self._sessions:
                self._switch_to(key); continue
            try:
                self._sessions[key] = FileSession(Path(path_str))
                self._switch_to(key)
                self._set_status(f"Opened: {self._sessions[key].display_name}")
            except Exception as e:
                messagebox.showerror("Error loading file", f"{path_str}\n\n{e}")
        self._rebuild_file_list()

    def _close_active(self) -> None:
        session = self._active_session
        if not session: return
        if session.unsaved:
            answer = messagebox.askyesnocancel(
                "Unsaved changes",
                f"'{session.display_name}' has unsaved changes.\n\nSave before closing?")
            if answer is None: return
            if answer: session.save()
        del self._sessions[self._active_path]
        self._active_path = None
        if self._sessions: self._switch_to(list(self._sessions.keys())[-1])
        else: self._clear_view()
        self._rebuild_file_list()

    def _clear_view(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self._scene_label.config(text="No file open  —  use Open or Ctrl+O")
        self.root.title("Dialogue Localisation Tool")
        for lbl in self._stat_labels.values(): lbl.config(text="—", fg=self._p["FG"])
        self._pct_label.config(text="0%")
        self._bar_fill.place(relwidth=0)
        self._update_autosave_label()

    # ── Table ─────────────────────────────────────────────────────────────────

    def _refresh_table(self, *_) -> None:
        self.tree.delete(*self.tree.get_children())
        session = self._active_session
        if not session: return
        fval   = self._filter_var.get()
        search = self._search_var.get().lower().strip()
        for line in session.lines:
            if fval != "all" and line.status.value != fval: continue
            if search and search not in (
                line.id + line.speaker + line.original_text + line.translated_text
            ).lower(): continue
            label = STATUS_LABEL.get(line.status.value, "—")
            self.tree.insert("", "end", iid=line.id,
                             values=(line.id, line.speaker, line.original_text,
                                     line.translated_text or "—", label),
                             tags=(line.status.value,))

    def _refresh_stats(self) -> None:
        lines  = self._active_session.lines if self._active_session else []
        total  = len(lines)
        counts = {s: sum(1 for l in lines if l.status.value == s)
                  for s in ("done", "in_progress", "untranslated")}
        pct    = (counts["done"] / total * 100) if total else 0
        self._stat_labels["total"].config(text=str(total) if total else "—", fg=self._p["FG"])
        for key in ("done", "in_progress", "untranslated"):
            fg, _, _ = self._status_colors(key)
            self._stat_labels[key].config(text=str(counts[key]), fg=fg)
        self._pct_label.config(text=f"{pct:.1f}%")
        self._bar_fill.place(relwidth=pct / 100)

    # ── Row editing ───────────────────────────────────────────────────────────

    def _on_row_select(self, _=None) -> None:
        sel = self.tree.selection()
        session = self._active_session
        if not sel or not session: return
        line = next((l for l in session.lines if l.id == sel[0]), None)
        if not line: return
        self._orig_text.config(state="normal")
        self._orig_text.delete("1.0", "end")
        self._orig_text.insert("1.0", line.original_text)
        self._orig_text.config(state="disabled")
        self._trans_text.delete("1.0", "end")
        self._trans_text.insert("1.0", line.translated_text or "")
        self._ctx_label.config(text=line.context or "—")
        self._status_var.set(line.status.value)

    def _on_double_click(self, _=None) -> None:
        self._trans_text.focus_set()
        self._trans_text.mark_set("insert", "end")

    def _save_edit(self) -> None:
        sel = self.tree.selection()
        session = self._active_session
        if not sel or not session: return
        line = next((l for l in session.lines if l.id == sel[0]), None)
        if not line: return
        line.translated_text = self._trans_text.get("1.0", "end").strip()
        line.status          = TranslationStatus(self._status_var.get())
        label = STATUS_LABEL.get(line.status.value, "—")
        self.tree.item(sel[0], values=(line.id, line.speaker, line.original_text,
                                       line.translated_text or "—", label),
                       tags=(line.status.value,))
        session.unsaved = True
        self._refresh_stats(); self._mark_unsaved()

    # ── Save ──────────────────────────────────────────────────────────────────

    def _save_active(self) -> None:
        session = self._active_session
        if not session:
            messagebox.showwarning("No file open", "Open a dialogue file first.")
            return
        try:
            session.save()
            if self._save_btn: self._save_btn.config(fg=self._p["FG2"])
            self._rebuild_file_list()
            self._set_title_clean()
            self._set_status(f"Saved — {session.display_name}")
        except Exception as e:
            messagebox.showerror("Save error", str(e))

    def _mark_unsaved(self) -> None:
        if self._save_btn: self._save_btn.config(fg=self._p["ACCENT"])
        self._set_title_dirty(); self._rebuild_file_list()

    def _set_title_dirty(self) -> None:
        t = self.root.title()
        if not t.endswith("  ●"): self.root.title(t + "  ●")

    def _set_title_clean(self) -> None:
        self.root.title(self.root.title().removesuffix("  ●"))

    def _set_status(self, msg: str) -> None:
        self._status_bar.config(text=msg)
        self.root.after(4000, lambda: self._status_bar.config(text=""))

    # ── Autosave ──────────────────────────────────────────────────────────────

    def _schedule_autosave(self) -> None:
        self._autosave_job = self.root.after(AUTOSAVE_INTERVAL, self._autosave_tick)

    def _autosave_tick(self) -> None:
        saved_any = False
        for session in self._sessions.values():
            if session.unsaved:
                try: session.save(); saved_any = True
                except Exception: pass
        if saved_any:
            self._rebuild_file_list(); self._set_title_clean()
            if self._save_btn: self._save_btn.config(fg=self._p["FG2"])
            self._update_autosave_label(saved=True)
            self._set_status("Autosaved ✓")
        self._schedule_autosave()

    def _update_autosave_label(self, saved: bool = False) -> None:
        if not self._sessions:
            self._autosave_label.config(text="Off (no file open)", fg=self._p["FG3"])
        elif saved:
            fg, _, _ = self._status_colors("done")
            self._autosave_label.config(text="✓ Autosaved", fg=fg)
        else:
            names = ", ".join(s.display_name for s in self._sessions.values())
            self._autosave_label.config(text=f"Every 30 s\n{names}", fg=self._p["FG3"])

    # ── Close ─────────────────────────────────────────────────────────────────

    def _on_close(self) -> None:
        unsaved = [s for s in self._sessions.values() if s.unsaved]
        if unsaved:
            names  = "\n".join(f"  • {s.display_name}" for s in unsaved)
            answer = messagebox.askyesnocancel(
                "Unsaved changes",
                f"The following files have unsaved changes:\n\n{names}\n\nSave all before closing?")
            if answer is None: return
            if answer:
                for s in unsaved:
                    try: s.save()
                    except Exception: pass
        if self._autosave_job: self.root.after_cancel(self._autosave_job)
        self.root.destroy()

    # ── Sorting ───────────────────────────────────────────────────────────────

    def _sort_by(self, col: str) -> None:
        session = self._active_session
        if not session: return
        key_fn = {"status":  lambda l: STATUS_ORDER.get(l.status.value, 99),
                  "id":      lambda l: l.id,
                  "speaker": lambda l: l.speaker.lower()}.get(col)
        if key_fn:
            session.lines.sort(key=key_fn); self._refresh_table()

    # ── Export / Import ───────────────────────────────────────────────────────

    def _export_csv(self):  self._export("csv")
    def _export_xlsx(self): self._export("xlsx")

    def _export(self, fmt: str) -> None:
        session = self._active_session
        if not session:
            messagebox.showwarning("Nothing to export", "Open a dialogue file first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=f".{fmt}",
            filetypes=[(fmt.upper(), f"*.{fmt}"), ("All", "*.*")])
        if not path: return
        try:
            export_file(session.lines, path)
            messagebox.showinfo("Export complete",
                                f"Exported {len(session.lines)} lines to:\n{path}")
        except Exception as e:
            messagebox.showerror("Export error", str(e))

    def _import_file(self) -> None:
        session = self._active_session
        if not session:
            messagebox.showwarning("No source file", "Open a source dialogue file first.")
            return
        path = filedialog.askopenfilename(title="Import Translations",
            filetypes=[("Translation files", "*.csv *.xlsx"),
                       ("CSV", "*.csv"), ("Excel", "*.xlsx"), ("All", "*.*")])
        if not path: return
        try:
            session.lines, report = import_translations(session.path, path)
            session.unsaved = True
            self._refresh_table(); self._refresh_stats(); self._mark_unsaved()
            messagebox.showinfo("Import complete", report.summary())
        except Exception as e:
            messagebox.showerror("Import error", str(e))


# ── Entry point ───────────────────────────────────────────────────────────────

def launch() -> None:
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()


if __name__ == "__main__":
    launch()
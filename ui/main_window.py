"""
ui/main_window.py

GUI for Dialogue-Localisation-Tool — built with tkinter + ttk.

Layout:
    ┌─────────────────────────────────────────────┐
    │  Toolbar  (Open · Export CSV · Export XLSX) │
    ├──────┬──────────────────────────────────────┤
    │      │  Table: id / speaker / original /    │
    │ Side │         translated / context /status │
    │ bar  ├──────────────────────────────────────┤
    │stats │  Edit panel (selected line)          │
    └──────┴──────────────────────────────────────┘
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from typing import List, Optional

from core.models   import DialogueLine, TranslationStatus
from core.parser   import parse_file, get_metadata
from core.exporter import export_file
from core.importer import import_translations


# Colour palette

BG          = "#1E2130"   # main background — dark navy
BG2         = "#252840"   # panel background
BG3         = "#2E3350"   # table row even
ACCENT      = "#C9A84C"   # gold — KCD feels
ACCENT2     = "#7B9EC9"   # steel blue
FG          = "#E8E0D0"   # warm white text
FG2         = "#9A9080"   # muted text

ROW_DONE    = "#1E3A2A"   # dark green
ROW_PROG    = "#3A3420"   # dark amber
ROW_UNTRANS = "#2E2030"   # dark purple

STATUS_COLOURS = {
    "done":         ("#A8D8A8", ROW_DONE),
    "in_progress":  ("#F0D080", ROW_PROG),
    "untranslated": ("#C090C0", ROW_UNTRANS),
}

FONT_BODY   = ("Segoe UI",    10)
FONT_BOLD   = ("Segoe UI",    10, "bold")
FONT_TITLE  = ("Segoe UI",    13, "bold")
FONT_MONO   = ("Consolas",    9)


# Main window

class MainWindow:

    def __init__(self, root: tk.Tk) -> None:
        self.root  = root
        self.lines: List[DialogueLine] = []
        self.source_path: Optional[Path] = None
        self._filter_var   = tk.StringVar(value="all")
        self._search_var   = tk.StringVar()

        # FIXME: consider extracting table update into a separate method
        self._search_var.trace_add("write", lambda *_: self._refresh_table())

        self._setup_window()
        self._build_ui()
        self._apply_styles()

    # Window setup

    def _setup_window(self) -> None:
        """Configure main window geometry and title."""
        self.root.title("Dialogue Localisation Tool")
        self.root.geometry("1280x780")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG)
        try:
            self.root.iconbitmap(default="")
        except Exception:
            pass  # icon is optional, continue

    # UI construction

    def _build_ui(self) -> None:
        """Assemble all UI components."""
        self._build_toolbar()

        content = tk.Frame(self.root, bg=BG)
        content.pack(fill="both", expand=True, padx=0, pady=0)

        self._build_sidebar(content)
        self._build_main_area(content)

    def _build_toolbar(self) -> None:
        """Create top toolbar with buttons and search field."""
        bar = tk.Frame(self.root, bg=BG2, height=48)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        # Title
        tk.Label(
            bar, text="◈  DIALOGUE LOCALISATION TOOL",
            font=("Segoe UI", 11, "bold"), bg=BG2, fg=ACCENT,
        ).pack(side="left", padx=16, pady=12)

        # Separator
        tk.Frame(bar, bg=ACCENT, width=2, height=24).pack(side="left", pady=12, padx=8)

        btn_cfg = dict(font=FONT_BOLD, bg=BG2, fg=FG, relief="flat",
                       activebackground=ACCENT, activeforeground=BG,
                       cursor="hand2", padx=12, pady=4, bd=0)

        tk.Button(bar, text="📂  Open",        command=self._open_file,        **btn_cfg).pack(side="left", padx=2)
        tk.Button(bar, text="⬇  Export CSV",  command=self._export_csv,       **btn_cfg).pack(side="left", padx=2)
        tk.Button(bar, text="⬇  Export XLSX", command=self._export_xlsx,      **btn_cfg).pack(side="left", padx=2)
        tk.Button(bar, text="⬆  Import",      command=self._import_file,      **btn_cfg).pack(side="left", padx=2)

        # Search box aligned to the right
        tk.Label(bar, text="🔍", bg=BG2, fg=FG2, font=FONT_BODY).pack(side="right", padx=(0, 4))
        search_entry = tk.Entry(
            bar, textvariable=self._search_var,
            font=FONT_BODY, bg=BG3, fg=FG, insertbackground=ACCENT,
            relief="flat", width=22, bd=4,
        )
        search_entry.pack(side="right", padx=(0, 12), pady=10)
        tk.Label(bar, text="Search:", bg=BG2, fg=FG2, font=FONT_BODY).pack(side="right")

    def _build_sidebar(self, parent: tk.Frame) -> None:
        """Build left panel with filters, statistics and progress bar."""
        side = tk.Frame(parent, bg=BG2, width=190)
        side.pack(side="left", fill="y", padx=(0, 0))
        side.pack_propagate(False)

        tk.Label(side, text="FILTER", font=("Segoe UI", 8, "bold"),
                 bg=BG2, fg=FG2).pack(anchor="w", padx=16, pady=(16, 4))

        filters = [
            ("all",          "All lines",      FG),
            ("untranslated", "○  Untranslated", "#C090C0"),
            ("in_progress",  "◑  In Progress",  "#F0D080"),
            ("done",         "●  Done",         "#A8D8A8"),
        ]
        for value, label, colour in filters:
            rb = tk.Radiobutton(
                side, text=label, value=value, variable=self._filter_var,
                command=self._refresh_table,
                font=FONT_BODY, bg=BG2, fg=colour,
                selectcolor=BG, activebackground=BG2,
                activeforeground=ACCENT, relief="flat",
                indicatoron=True,
            )
            rb.pack(anchor="w", padx=16, pady=2)

        # Divider
        tk.Frame(side, bg=BG3, height=1).pack(fill="x", padx=12, pady=12)

        # Statistics block
        tk.Label(side, text="PROGRESS", font=("Segoe UI", 8, "bold"),
                 bg=BG2, fg=FG2).pack(anchor="w", padx=16, pady=(0, 8))

        self._stat_labels: dict[str, tk.Label] = {}
        for key, label in [("total", "Total"), ("done", "Done"),
                            ("in_progress", "In Progress"), ("untranslated", "Untranslated")]:
            row = tk.Frame(side, bg=BG2)
            row.pack(fill="x", padx=16, pady=1)
            tk.Label(row, text=label, font=FONT_BODY, bg=BG2, fg=FG2).pack(side="left")
            lbl = tk.Label(row, text="—", font=FONT_BOLD, bg=BG2, fg=FG)
            lbl.pack(side="right")
            self._stat_labels[key] = lbl

        # Progress bar (custom Canvas because ttk.Progressbar had colour issues)
        tk.Frame(side, bg=BG3, height=1).pack(fill="x", padx=12, pady=12)
        tk.Label(side, text="COMPLETION", font=("Segoe UI", 8, "bold"),
                 bg=BG2, fg=FG2).pack(anchor="w", padx=16, pady=(0, 6))
        self._progress_canvas = tk.Canvas(side, bg=BG2, height=16,
                                          highlightthickness=0, bd=0)
        self._progress_canvas.pack(fill="x", padx=16, pady=(0, 4))
        self._pct_label = tk.Label(side, text="0%", font=FONT_BOLD,
                                   bg=BG2, fg=ACCENT)
        self._pct_label.pack(anchor="w", padx=16)

    def _build_main_area(self, parent: tk.Frame) -> None:
        """Build central table and bottom edit panel."""
        main = tk.Frame(parent, bg=BG)
        main.pack(side="left", fill="both", expand=True)

        # Table frame
        table_frame = tk.Frame(main, bg=BG)
        table_frame.pack(fill="both", expand=True, padx=0, pady=0)

        columns = ("id", "speaker", "original_text", "translated_text", "status")
        self.tree = ttk.Treeview(
            table_frame, columns=columns, show="headings",
            selectmode="browse",
        )

        col_cfg = [
            ("id",              "ID",              100),
            ("speaker",         "Speaker",         110),
            ("original_text",   "Original",        320),
            ("translated_text", "Translation",     320),
            ("status",          "Status",          100),
        ]
        for col_id, heading, width in col_cfg:
            self.tree.heading(col_id, text=heading,
                              command=lambda c=col_id: self._sort_by(c))
            self.tree.column(col_id, width=width, minwidth=60, anchor="w")

        # Scrollbars
        vsb = ttk.Scrollbar(table_frame, orient="vertical",   command=self.tree.yview)
        hsb = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        vsb.pack(side="right",  fill="y")
        hsb.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)

        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>",         self._on_double_click)

        # Edit panel
        self._build_edit_panel(main)

    def _build_edit_panel(self, parent: tk.Frame) -> None:
        """Create bottom panel for editing selected line."""
        panel = tk.Frame(parent, bg=BG2, height=200)
        panel.pack(fill="x", side="bottom")
        panel.pack_propagate(False)

        tk.Label(panel, text="EDIT SELECTED LINE", font=("Segoe UI", 8, "bold"),
                 bg=BG2, fg=FG2).pack(anchor="w", padx=16, pady=(10, 4))

        fields = tk.Frame(panel, bg=BG2)
        fields.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        fields.columnconfigure(1, weight=1)
        fields.columnconfigure(3, weight=1)

        # Original (read‑only)
        tk.Label(fields, text="Original:", font=FONT_BOLD, bg=BG2,
                 fg=FG2).grid(row=0, column=0, sticky="nw", padx=(0, 8), pady=2)
        self._orig_text = tk.Text(fields, height=3, font=FONT_BODY, bg=BG3,
                                  fg=FG2, relief="flat", bd=4, wrap="word",
                                  state="disabled", insertbackground=ACCENT)
        self._orig_text.grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=2)

        # Translation (editable)
        tk.Label(fields, text="Translation:", font=FONT_BOLD, bg=BG2,
                 fg=FG).grid(row=0, column=2, sticky="nw", padx=(0, 8), pady=2)
        self._trans_text = tk.Text(fields, height=3, font=FONT_BODY, bg=BG3,
                                   fg=FG, relief="flat", bd=4, wrap="word",
                                   insertbackground=ACCENT)
        self._trans_text.grid(row=0, column=3, sticky="ew", pady=2)

        # Context + Status row
        tk.Label(fields, text="Context:", font=FONT_BOLD, bg=BG2,
                 fg=FG2).grid(row=1, column=0, sticky="nw", padx=(0, 8), pady=4)
        self._ctx_label = tk.Label(fields, text="", font=FONT_BODY, bg=BG2,
                                   fg=FG2, wraplength=380, justify="left")
        self._ctx_label.grid(row=1, column=1, sticky="w", pady=4)

        # Status selector + Save button
        ctrl = tk.Frame(fields, bg=BG2)
        ctrl.grid(row=1, column=2, columnspan=2, sticky="e", pady=4)

        tk.Label(ctrl, text="Status:", font=FONT_BOLD, bg=BG2, fg=FG).pack(side="left", padx=(0, 6))
        self._status_var = tk.StringVar(value="untranslated")
        for val, label in [("untranslated", "○ Untranslated"),
                            ("in_progress",  "◑ In Progress"),
                            ("done",         "● Done")]:
            tk.Radiobutton(
                ctrl, text=label, value=val, variable=self._status_var,
                font=FONT_BODY, bg=BG2, fg=FG, selectcolor=BG,
                activebackground=BG2, activeforeground=ACCENT,
                relief="flat",
            ).pack(side="left", padx=4)

        tk.Button(
            ctrl, text="💾  Save", command=self._save_edit,
            font=FONT_BOLD, bg=ACCENT, fg=BG, relief="flat",
            activebackground=FG, activeforeground=BG,
            cursor="hand2", padx=14, pady=4,
        ).pack(side="left", padx=(16, 0))

    # Styles

    def _apply_styles(self) -> None:
        """Apply custom ttk styles and row colour tags."""
        style = ttk.Style()
        style.theme_use("clam")  # 'clam' required for dark theme

        style.configure("Treeview",
                        background=BG, foreground=FG,
                        fieldbackground=BG, borderwidth=0,
                        rowheight=28, font=FONT_BODY)
        style.configure("Treeview.Heading",
                        background=BG2, foreground=ACCENT,
                        font=FONT_BOLD, relief="flat", borderwidth=0)
        style.map("Treeview",
                  background=[("selected", ACCENT2)],
                  foreground=[("selected", BG)])
        style.map("Treeview.Heading",
                  background=[("active", BG3)])

        style.configure("Vertical.TScrollbar",
                        background=BG3, troughcolor=BG,
                        arrowcolor=FG2, borderwidth=0)
        style.configure("Horizontal.TScrollbar",
                        background=BG3, troughcolor=BG,
                        arrowcolor=FG2, borderwidth=0)

        # Row colour tags
        self.tree.tag_configure("done",         background=ROW_DONE)
        self.tree.tag_configure("in_progress",  background=ROW_PROG)
        self.tree.tag_configure("untranslated", background=ROW_UNTRANS)

    # Data loading

    def _open_file(self) -> None:
        """Load dialogue file from disk and refresh UI."""
        path = filedialog.askopenfilename(
            title="Open Dialogue File",
            filetypes=[("Dialogue files", "*.json *.csv"),
                       ("JSON", "*.json"), ("CSV", "*.csv"), ("All", "*.*")],
        )
        if not path:
            return
        try:
            self.source_path = Path(path)
            self.lines       = parse_file(self.source_path)
            meta             = get_metadata(self.source_path)
            scene            = f"{meta.get('game', '')} — {meta.get('scene', '')}" if meta else self.source_path.name
            self.root.title(f"Dialogue Localisation Tool  ·  {scene}")
            self._refresh_table()
            self._refresh_stats()
        except Exception as e:
            messagebox.showerror("Error loading file", str(e))

    def _refresh_table(self, *_) -> None:
        """Re‑populate the treeview according to current filter and search."""
        self.tree.delete(*self.tree.get_children())

        filter_val  = self._filter_var.get()
        search_term = self._search_var.get().lower().strip()

        for line in self.lines:
            if filter_val != "all" and line.status.value != filter_val:
                continue
            if search_term and search_term not in (
                line.id + line.speaker + line.original_text + line.translated_text
            ).lower():
                continue

            self.tree.insert(
                "", "end",
                iid=line.id,
                values=(line.id, line.speaker, line.original_text,
                        line.translated_text or "—", line.status.value),
                tags=(line.status.value,),
            )

    def _refresh_stats(self) -> None:
        """Update statistics panel and progress bar."""
        total        = len(self.lines)
        done         = sum(1 for l in self.lines if l.status.value == "done")
        in_progress  = sum(1 for l in self.lines if l.status.value == "in_progress")
        untranslated = sum(1 for l in self.lines if l.status.value == "untranslated")
        pct          = (done / total * 100) if total else 0

        self._stat_labels["total"].config(text=str(total))
        self._stat_labels["done"].config(text=str(done), fg="#A8D8A8")
        self._stat_labels["in_progress"].config(text=str(in_progress), fg="#F0D080")
        self._stat_labels["untranslated"].config(text=str(untranslated), fg="#C090C0")
        self._pct_label.config(text=f"{pct:.1f}%")

        # Draw progress bar (force update to get canvas width)
        self._progress_canvas.update_idletasks()
        w = self._progress_canvas.winfo_width() or 158
        self._progress_canvas.delete("all")
        self._progress_canvas.create_rectangle(0, 0, w, 16, fill=BG3, outline="")
        if pct > 0:
            self._progress_canvas.create_rectangle(
                0, 0, int(w * pct / 100), 16, fill=ACCENT, outline=""
            )

    # Selection & editing

    def _on_select(self, _event=None) -> None:
        """Populate edit panel with data from selected row."""
        sel = self.tree.selection()
        if not sel:
            return
        line = self._get_line(sel[0])
        if not line:
            return

        # Original (read‑only)
        self._orig_text.config(state="normal")
        self._orig_text.delete("1.0", "end")
        self._orig_text.insert("1.0", line.original_text)
        self._orig_text.config(state="disabled")

        # Translation
        self._trans_text.delete("1.0", "end")
        self._trans_text.insert("1.0", line.translated_text or "")

        # Context
        self._ctx_label.config(text=line.context or "—")

        # Status
        self._status_var.set(line.status.value)

    def _on_double_click(self, _event=None) -> None:
        """Focus translation text widget on double‑click."""
        self._trans_text.focus_set()
        self._trans_text.mark_set("insert", "end")

    def _save_edit(self) -> None:
        """Save current changes from edit panel to the selected line."""
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("No selection", "Please select a line to save.")
            return

        line = self._get_line(sel[0])
        if not line:
            return

        new_text   = self._trans_text.get("1.0", "end").strip()
        new_status = TranslationStatus(self._status_var.get())

        line.translated_text = new_text
        line.status          = new_status

        # Update treeview row
        self.tree.item(
            sel[0],
            values=(line.id, line.speaker, line.original_text,
                    line.translated_text or "—", line.status.value),
            tags=(line.status.value,),
        )
        self._refresh_stats()

    def _get_line(self, line_id: str) -> Optional[DialogueLine]:
        """Retrieve DialogueLine by its ID."""
        return next((l for l in self.lines if l.id == line_id), None)

    # Sorting

    def _sort_by(self, col: str) -> None:
        """Sort in‑memory list by column and refresh table."""
        STATUS_ORDER = {"untranslated": 0, "in_progress": 1, "done": 2}
        if col == "status":
            self.lines.sort(key=lambda l: STATUS_ORDER.get(l.status.value, 99))
        elif col == "id":
            self.lines.sort(key=lambda l: l.id)
        elif col == "speaker":
            self.lines.sort(key=lambda l: l.speaker.lower())
        self._refresh_table()

    # Export / Import

    def _export_csv(self) -> None:
        """Export current data to CSV."""
        self._export("csv")

    def _export_xlsx(self) -> None:
        """Export current data to Excel."""
        self._export("xlsx")

    def _export(self, fmt: str) -> None:
        """Generic export method for CSV and XLSX."""
        if not self.lines:
            messagebox.showwarning("Nothing to export", "Open a dialogue file first.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=f".{fmt}",
            filetypes=[(fmt.upper(), f"*.{fmt}"), ("All", "*.*")],
        )
        if not path:
            return
        try:
            export_file(self.lines, path)
            messagebox.showinfo("Export complete", f"Exported {len(self.lines)} lines to:\n{path}")
        except Exception as e:
            messagebox.showerror("Export error", str(e))

    def _import_file(self) -> None:
        """Import translations from external CSV/Excel file."""
        if not self.source_path:
            messagebox.showwarning("No source file", "Open a source dialogue file first.")
            return
        path = filedialog.askopenfilename(
            title="Import Translations",
            filetypes=[("Translation files", "*.csv *.xlsx"),
                       ("CSV", "*.csv"), ("Excel", "*.xlsx"), ("All", "*.*")],
        )
        if not path:
            return
        try:
            self.lines, report = import_translations(self.source_path, path)
            self._refresh_table()
            self._refresh_stats()
            messagebox.showinfo("Import complete", report.summary())
        except Exception as e:
            messagebox.showerror("Import error", str(e))

# Entry point

def launch() -> None:
    """Launch the main application window."""
    root = tk.Tk()
    app  = MainWindow(root)
    root.mainloop()


if __name__ == "__main__":
    launch()
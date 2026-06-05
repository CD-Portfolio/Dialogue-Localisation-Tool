"""
ui/main_window.py

GUI for Dialogue-Localisation-Tool — built with tkinter + ttk.

Layout:
    ┌─────────────────────────────────────────────┐
    │  Toolbar  (Open · Save · Export CSV/XLSX)   │
    ├──────┬──────────────────────────────────────┤
    │      │  Table: id / speaker / original /    │
    │ Side │         translated / context /status │
    │ bar  ├──────────────────────────────────────┤
    │stats │  Edit panel (selected line)          │
    └──────┴──────────────────────────────────────┘

Hotkeys:
    Ctrl+O        — Open file
    Ctrl+S        — Save to source file
    Ctrl+Return   — Save selected line edit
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

BG          = "#1E2130"
BG2         = "#252840"
BG3         = "#2E3350"
ACCENT      = "#C9A84C"
ACCENT2     = "#7B9EC9"
ACCENT_RED  = "#C94C4C"
FG          = "#E8E0D0"
FG2         = "#9A9080"

ROW_DONE    = "#1E3A2A"
ROW_PROG    = "#3A3420"
ROW_UNTRANS = "#2E2030"

FONT_BODY  = ("Segoe UI", 10)
FONT_BOLD  = ("Segoe UI", 10, "bold")
FONT_MONO  = ("Consolas", 9)

# Autosave interval in milliseconds (30 seconds)
AUTOSAVE_INTERVAL = 30_000


# Main window

class MainWindow:

    def __init__(self, root: tk.Tk) -> None:
        self.root  = root
        self.lines: List[DialogueLine] = []
        self.source_path: Optional[Path] = None
        self._unsaved: bool = False
        self._autosave_job  = None

        self._filter_var = tk.StringVar(value="all")
        self._search_var = tk.StringVar()
        # Trigger table refresh on every search key press
        self._search_var.trace_add("write", lambda *_: self._refresh_table())

        self._setup_window()
        self._build_ui()
        self._apply_styles()
        self._bind_hotkeys()
        self._schedule_autosave()

    # Window / hotkeys setup

    def _setup_window(self) -> None:
        """Configure main window geometry and close protocol."""
        self.root.title("Dialogue Localisation Tool")
        self.root.geometry("1280x780")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        try:
            self.root.iconbitmap(default="")
        except Exception:
            pass  # icon is optional, continue

    def _bind_hotkeys(self) -> None:
        """Bind keyboard shortcuts for common actions."""
        self.root.bind("<Control-o>",      lambda _: self._open_file())
        self.root.bind("<Control-O>",      lambda _: self._open_file())
        self.root.bind("<Control-s>",      lambda _: self._save_to_source())
        self.root.bind("<Control-S>",      lambda _: self._save_to_source())
        self.root.bind("<Control-Return>", lambda _: self._save_edit())

    # UI construction

    def _build_ui(self) -> None:
        """Assemble all UI components."""
        self._build_toolbar()
        content = tk.Frame(self.root, bg=BG)
        content.pack(fill="both", expand=True)
        self._build_sidebar(content)
        self._build_main_area(content)

    def _build_toolbar(self) -> None:
        """Create top toolbar with buttons, search field and status label."""
        bar = tk.Frame(self.root, bg=BG2, height=48)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        tk.Label(
            bar, text="◈  DIALOGUE LOCALISATION TOOL",
            font=("Segoe UI", 11, "bold"), bg=BG2, fg=ACCENT,
        ).pack(side="left", padx=16, pady=12)

        tk.Frame(bar, bg=ACCENT, width=2, height=24).pack(side="left", pady=12, padx=8)

        btn_cfg = dict(font=FONT_BOLD, bg=BG2, fg=FG, relief="flat",
                       activebackground=ACCENT, activeforeground=BG,
                       cursor="hand2", padx=12, pady=4, bd=0)

        tk.Button(bar, text="📂  Open  Ctrl+O",   command=self._open_file,    **btn_cfg).pack(side="left", padx=2)

        self._save_btn = tk.Button(
            bar, text="💾  Save  Ctrl+S",
            command=self._save_to_source,
            font=FONT_BOLD, bg=BG2, fg=FG2, relief="flat",
            activebackground=ACCENT, activeforeground=BG,
            cursor="hand2", padx=12, pady=4, bd=0,
        )
        self._save_btn.pack(side="left", padx=2)

        tk.Button(bar, text="⬇  Export CSV",  command=self._export_csv,  **btn_cfg).pack(side="left", padx=2)
        tk.Button(bar, text="⬇  Export XLSX", command=self._export_xlsx, **btn_cfg).pack(side="left", padx=2)
        tk.Button(bar, text="⬆  Import",      command=self._import_file, **btn_cfg).pack(side="left", padx=2)

        # Status label (autosave feedback) — right side
        self._status_bar = tk.Label(
            bar, text="", font=("Segoe UI", 9), bg=BG2, fg=FG2,
        )
        self._status_bar.pack(side="right", padx=16)

        # Search
        tk.Label(bar, text="🔍", bg=BG2, fg=FG2, font=FONT_BODY).pack(side="right", padx=(0, 4))
        tk.Entry(
            bar, textvariable=self._search_var,
            font=FONT_BODY, bg=BG3, fg=FG, insertbackground=ACCENT,
            relief="flat", width=22, bd=4,
        ).pack(side="right", padx=(0, 12), pady=10)
        tk.Label(bar, text="Search:", bg=BG2, fg=FG2, font=FONT_BODY).pack(side="right")

    def _build_sidebar(self, parent: tk.Frame) -> None:
        """Build left panel with filters, statistics and progress bar."""
        side = tk.Frame(parent, bg=BG2, width=190)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        tk.Label(side, text="FILTER", font=("Segoe UI", 8, "bold"),
                 bg=BG2, fg=FG2).pack(anchor="w", padx=16, pady=(16, 4))

        for value, label, colour in [
            ("all",          "All lines",       FG),
            ("untranslated", "○  Untranslated",  "#C090C0"),
            ("in_progress",  "◑  In Progress",   "#F0D080"),
            ("done",         "●  Done",          "#A8D8A8"),
        ]:
            tk.Radiobutton(
                side, text=label, value=value, variable=self._filter_var,
                command=self._refresh_table,
                font=FONT_BODY, bg=BG2, fg=colour,
                selectcolor=BG, activebackground=BG2,
                activeforeground=ACCENT, relief="flat",
            ).pack(anchor="w", padx=16, pady=2)

        tk.Frame(side, bg=BG3, height=1).pack(fill="x", padx=12, pady=12)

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

        tk.Frame(side, bg=BG3, height=1).pack(fill="x", padx=12, pady=12)
        tk.Label(side, text="COMPLETION", font=("Segoe UI", 8, "bold"),
                 bg=BG2, fg=FG2).pack(anchor="w", padx=16, pady=(0, 6))
        self._progress_canvas = tk.Canvas(side, bg=BG2, height=16,
                                          highlightthickness=0, bd=0)
        self._progress_canvas.pack(fill="x", padx=16, pady=(0, 4))
        self._pct_label = tk.Label(side, text="0%", font=FONT_BOLD, bg=BG2, fg=ACCENT)
        self._pct_label.pack(anchor="w", padx=16)

        # Autosave indicator
        tk.Frame(side, bg=BG3, height=1).pack(fill="x", padx=12, pady=12)
        tk.Label(side, text="AUTOSAVE", font=("Segoe UI", 8, "bold"),
                 bg=BG2, fg=FG2).pack(anchor="w", padx=16, pady=(0, 4))
        self._autosave_label = tk.Label(
            side, text="Off (no file)", font=("Segoe UI", 9),
            bg=BG2, fg=FG2, wraplength=160, justify="left",
        )
        self._autosave_label.pack(anchor="w", padx=16)

    def _build_main_area(self, parent: tk.Frame) -> None:
        """Build central table and bottom edit panel."""
        main = tk.Frame(parent, bg=BG)
        main.pack(side="left", fill="both", expand=True)

        table_frame = tk.Frame(main, bg=BG)
        table_frame.pack(fill="both", expand=True)

        columns = ("id", "speaker", "original_text", "translated_text", "status")
        self.tree = ttk.Treeview(table_frame, columns=columns,
                                  show="headings", selectmode="browse")

        for col_id, heading, width in [
            ("id",              "ID",          100),
            ("speaker",         "Speaker",     110),
            ("original_text",   "Original",    320),
            ("translated_text", "Translation", 320),
            ("status",          "Status",      100),
        ]:
            self.tree.heading(col_id, text=heading,
                              command=lambda c=col_id: self._sort_by(c))
            self.tree.column(col_id, width=width, minwidth=60, anchor="w")

        vsb = ttk.Scrollbar(table_frame, orient="vertical",   command=self.tree.yview)
        hsb = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        vsb.pack(side="right",  fill="y")
        hsb.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)

        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>",         self._on_double_click)

        self._build_edit_panel(main)

    def _build_edit_panel(self, parent: tk.Frame) -> None:
        """Create bottom panel for editing selected line."""
        panel = tk.Frame(parent, bg=BG2, height=200)
        panel.pack(fill="x", side="bottom")
        panel.pack_propagate(False)

        tk.Label(panel, text="EDIT SELECTED LINE  (Ctrl+Enter to save)",
                 font=("Segoe UI", 8, "bold"), bg=BG2, fg=FG2
                 ).pack(anchor="w", padx=16, pady=(10, 4))

        fields = tk.Frame(panel, bg=BG2)
        fields.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        fields.columnconfigure(1, weight=1)
        fields.columnconfigure(3, weight=1)

        tk.Label(fields, text="Original:", font=FONT_BOLD, bg=BG2,
                 fg=FG2).grid(row=0, column=0, sticky="nw", padx=(0, 8), pady=2)
        self._orig_text = tk.Text(fields, height=3, font=FONT_BODY, bg=BG3,
                                  fg=FG2, relief="flat", bd=4, wrap="word",
                                  state="disabled", insertbackground=ACCENT)
        self._orig_text.grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=2)

        tk.Label(fields, text="Translation:", font=FONT_BOLD, bg=BG2,
                 fg=FG).grid(row=0, column=2, sticky="nw", padx=(0, 8), pady=2)
        self._trans_text = tk.Text(fields, height=3, font=FONT_BODY, bg=BG3,
                                   fg=FG, relief="flat", bd=4, wrap="word",
                                   insertbackground=ACCENT)
        self._trans_text.grid(row=0, column=3, sticky="ew", pady=2)

        tk.Label(fields, text="Context:", font=FONT_BOLD, bg=BG2,
                 fg=FG2).grid(row=1, column=0, sticky="nw", padx=(0, 8), pady=4)
        self._ctx_label = tk.Label(fields, text="", font=FONT_BODY, bg=BG2,
                                   fg=FG2, wraplength=380, justify="left")
        self._ctx_label.grid(row=1, column=1, sticky="w", pady=4)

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
                activebackground=BG2, activeforeground=ACCENT, relief="flat",
            ).pack(side="left", padx=4)

        tk.Button(
            ctrl, text="💾  Save  Ctrl+↵", command=self._save_edit,
            font=FONT_BOLD, bg=ACCENT, fg=BG, relief="flat",
            activebackground=FG, activeforeground=BG,
            cursor="hand2", padx=14, pady=4,
        ).pack(side="left", padx=(16, 0))

    # Styles

    def _apply_styles(self) -> None:
        """Apply custom ttk styles and row colour tags."""
        style = ttk.Style()
        style.theme_use("clam")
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
                        background=BG3, troughcolor=BG, arrowcolor=FG2, borderwidth=0)
        style.configure("Horizontal.TScrollbar",
                        background=BG3, troughcolor=BG, arrowcolor=FG2, borderwidth=0)
        self.tree.tag_configure("done",         background=ROW_DONE)
        self.tree.tag_configure("in_progress",  background=ROW_PROG)
        self.tree.tag_configure("untranslated", background=ROW_UNTRANS)

    # Data loading

    def _open_file(self) -> None:
        """Load dialogue file from disk and refresh UI."""
        if self._unsaved and self.source_path:
            if not messagebox.askyesno(
                "Unsaved changes",
                "You have unsaved changes. Open a new file anyway?"
            ):
                return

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
            scene = (f"{meta.get('game', '')} — {meta.get('scene', '')}"
                     if meta else self.source_path.name)
            self._set_title(scene, dirty=False)
            self._refresh_table()
            self._refresh_stats()
            self._update_autosave_label()
            self._set_status(f"Opened: {self.source_path.name}")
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
                "", "end", iid=line.id,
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
        self._orig_text.config(state="normal")
        self._orig_text.delete("1.0", "end")
        self._orig_text.insert("1.0", line.original_text)
        self._orig_text.config(state="disabled")
        self._trans_text.delete("1.0", "end")
        self._trans_text.insert("1.0", line.translated_text or "")
        self._ctx_label.config(text=line.context or "—")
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

        line.translated_text = self._trans_text.get("1.0", "end").strip()
        line.status          = TranslationStatus(self._status_var.get())

        self.tree.item(
            sel[0],
            values=(line.id, line.speaker, line.original_text,
                    line.translated_text or "—", line.status.value),
            tags=(line.status.value,),
        )
        self._refresh_stats()
        self._mark_unsaved()

    def _get_line(self, line_id: str) -> Optional[DialogueLine]:
        """Retrieve DialogueLine by its ID."""
        return next((l for l in self.lines if l.id == line_id), None)

    # Save to source

    def _save_to_source(self) -> None:
        """Save current data directly to the source file (overwrite)."""
        if not self.source_path:
            messagebox.showwarning("No file open", "Open a dialogue file first.")
            return
        if not self.lines:
            return
        try:
            export_file(self.lines, self.source_path)
            self._unsaved = False
            self._set_title_clean()
            self._save_btn.config(fg=FG2)
            self._set_status(f"Saved — {self.source_path.name}")
        except Exception as e:
            messagebox.showerror("Save error", str(e))

    def _mark_unsaved(self) -> None:
        """Mark that there are unsaved changes and update UI accordingly."""
        self._unsaved = True
        self._save_btn.config(fg=ACCENT)
        self._set_title_dirty()

    def _set_title(self, scene: str, dirty: bool = False) -> None:
        """Set window title with scene name and dirty marker."""
        self._scene_name = scene
        marker = " ●" if dirty else ""
        self.root.title(f"Dialogue Localisation Tool  ·  {scene}{marker}")

    def _set_title_dirty(self) -> None:
        """Add a dot to title to indicate unsaved changes."""
        title = self.root.title()
        if not title.endswith(" ●"):
            self.root.title(title + " ●")

    def _set_title_clean(self) -> None:
        """Remove the dirty marker from title."""
        self.root.title(self.root.title().removesuffix(" ●"))

    def _set_status(self, msg: str) -> None:
        """Show a temporary status message in the toolbar."""
        self._status_bar.config(text=msg)
        self.root.after(4000, lambda: self._status_bar.config(text=""))

    # Autosave

    def _schedule_autosave(self) -> None:
        """Start the periodic autosave timer."""
        self._autosave_job = self.root.after(AUTOSAVE_INTERVAL, self._autosave_tick)

    def _autosave_tick(self) -> None:
        """Perform autosave if there are unsaved changes and a file is open."""
        if self._unsaved and self.source_path:
            try:
                export_file(self.lines, self.source_path)
                self._unsaved = False
                self._set_title_clean()
                self._save_btn.config(fg=FG2)
                self._update_autosave_label(saved=True)
                self._set_status("Autosaved ✓")
            except Exception:
                # Silent fail — user can still Ctrl+S manually
                pass
        self._schedule_autosave()

    def _update_autosave_label(self, saved: bool = False) -> None:
        """Update autosave status text in sidebar."""
        if not self.source_path:
            self._autosave_label.config(text="Off (no file)", fg=FG2)
        elif saved:
            self._autosave_label.config(text="✓ Autosaved", fg="#A8D8A8")
        else:
            self._autosave_label.config(
                text=f"Every 30s\n→ {self.source_path.name}", fg=FG2
            )

    # Close handler

    def _on_close(self) -> None:
        """Handle window close: check for unsaved changes and cancel autosave."""
        if self._unsaved and self.source_path:
            answer = messagebox.askyesnocancel(
                "Unsaved changes",
                "You have unsaved changes.\n\nSave before closing?",
            )
            if answer is None:    # Cancel
                return
            if answer:            # Yes — save then close
                self._save_to_source()
        if self._autosave_job:
            self.root.after_cancel(self._autosave_job)
        self.root.destroy()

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
            messagebox.showinfo("Export complete",
                                f"Exported {len(self.lines)} lines to:\n{path}")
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
            self._mark_unsaved()
            messagebox.showinfo("Import complete", report.summary())
        except Exception as e:
            messagebox.showerror("Import error", str(e))


# Entry point

def launch() -> None:
    """Launch the main application window."""
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()


if __name__ == "__main__":
    launch()
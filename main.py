"""FotokopiPrintHelper — Main Window, Global Top Bar, Notebook Tabs, and Session Purge."""

import gc
import os
import queue
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, List, Optional, Tuple

try:
    from tkinterdnd2 import TkinterDnD

    HAS_TKDND = True
except Exception:  # pragma: no cover
    TkinterDnD = None
    HAS_TKDND = False

from core.config_manager import ConfigManager
from core.paths import clear_session_temp, get_session_temp_dir, get_sumatra_path
from core.printer import list_printers
from ui.tab_clean import CleanTab
from ui.tab_idcard import IdCardTab
from ui.tab_photo import PhotoTab
from ui.tab_ppt import PptTab
from ui.tab_split import SplitTab

PAPER_DISPLAY_MAP = {
    "A4": "A4 (210x297 mm)",
    "F4": "F4 (215x330 mm)",
}
PAPER_REVERSE_MAP = {v: k for k, v in PAPER_DISPLAY_MAP.items()}


class FotokopiApp:
    """Root application controller hosting Global Top Bar, 5 Notebook tabs, and Status Bar."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("FotokopiPrintHelper — Kasir & Operator Suite")
        self.root.geometry("1120x740")
        self.root.minsize(960, 640)

        self._apply_native_theme()
        self.config_manager = ConfigManager()
        get_session_temp_dir()
        self._ui_queue: "queue.Queue[Callable[[], None]]" = queue.Queue()

        self.printers: List[str] = list_printers()
        self._build_top_bar()
        self._build_notebook()
        self._build_status_bar()
        self._refresh_paper_status()
        self.root.after(40, self._poll_ui_queue)

    def post_ui(self, fn: Callable[[], None]) -> None:
        """Schedule a callable from any background thread safely onto the Tk main thread."""
        self._ui_queue.put(fn)

    def drain_ui_queue(self) -> None:
        """Execute all pending UI callbacks queued by background workers."""
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except tk.TclError:
                pass

    def _poll_ui_queue(self) -> None:
        self.drain_ui_queue()
        try:
            self.root.after(40, self._poll_ui_queue)
        except tk.TclError:
            pass

    def _apply_native_theme(self) -> None:
        style = ttk.Style(self.root)
        available = style.theme_names()
        if "vista" in available:
            style.theme_use("vista")
        elif "winnative" in available:
            style.theme_use("winnative")

    def _build_top_bar(self) -> None:
        top = ttk.Frame(self.root, padding=(8, 6))
        top.pack(fill="x")

        # Color Printer dropdown
        ttk.Label(top, text="Printer Warna:").pack(side="left")
        self.color_printer_var = tk.StringVar(value=self.config_manager.get("color_printer", ""))
        self.cb_color = ttk.Combobox(top, textvariable=self.color_printer_var, values=self.printers, width=22)
        self.cb_color.pack(side="left", padx=(4, 10))
        self.cb_color.bind("<<ComboboxSelected>>", lambda _e: self._save_printers())

        # B&W Printer dropdown
        ttk.Label(top, text="Printer Mesin FC (B&W):").pack(side="left")
        self.bw_printer_var = tk.StringVar(value=self.config_manager.get("bw_printer", ""))
        self.cb_bw = ttk.Combobox(top, textvariable=self.bw_printer_var, values=self.printers, width=22)
        self.cb_bw.pack(side="left", padx=(4, 10))
        self.cb_bw.bind("<<ComboboxSelected>>", lambda _e: self._save_printers())

        # Default Paper dropdown
        ttk.Label(top, text="Kertas:").pack(side="left")
        default_paper = self.config_manager.get("default_paper", "A4")
        if default_paper not in PAPER_DISPLAY_MAP:
            default_paper = "A4"
        self.paper_var = tk.StringVar(value=default_paper)
        self.paper_display_var = tk.StringVar(value=PAPER_DISPLAY_MAP[default_paper])
        self.cb_paper = ttk.Combobox(
            top,
            textvariable=self.paper_display_var,
            values=list(PAPER_DISPLAY_MAP.values()),
            state="readonly",
            width=16,
        )
        self.cb_paper.pack(side="left", padx=(4, 10))
        self.cb_paper.bind("<<ComboboxSelected>>", self._on_paper_changed)

        ttk.Button(top, text="Refresh Printer", command=self._refresh_printers).pack(side="left", padx=(0, 8))
        ttk.Button(top, text="Muat Contoh Demo", command=self._load_demo_samples).pack(side="left", padx=(0, 8))

        # Red "Sapu Bersih Sesi" + optional delete source checkbox
        purge_box = ttk.Frame(top)
        purge_box.pack(side="right")
        self.var_delete_sources = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            purge_box,
            text="Hapus juga file sumber pelanggan",
            variable=self.var_delete_sources,
        ).pack(side="left", padx=(0, 6))

        btn_purge = tk.Button(
            purge_box,
            text="Sapu Bersih Sesi",
            bg="#c62828",
            fg="#ffffff",
            activebackground="#b71c1c",
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=3,
            relief="raised",
            command=self.sapu_bersih_sesi,
        )
        btn_purge.pack(side="right")

        ttk.Separator(self.root, orient="horizontal").pack(fill="x")

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=4)

        self.tab_photo = PhotoTab(self.notebook, self)
        self.tab_split = SplitTab(self.notebook, self)
        self.tab_clean = CleanTab(self.notebook, self)
        self.tab_idcard = IdCardTab(self.notebook, self)
        self.tab_ppt = PptTab(self.notebook, self)

        self.tabs = [self.tab_photo, self.tab_split, self.tab_clean, self.tab_idcard, self.tab_ppt]
        self.notebook.add(self.tab_photo, text="1. Pas Foto & Auto-Fit Grid")
        self.notebook.add(self.tab_split, text="2. Split Skripsi (Warna vs FC)")
        self.notebook.add(self.tab_clean, text="3. Magic Clean WA")
        self.notebook.add(self.tab_idcard, text="4. Cetak KTP / SIM")
        self.notebook.add(self.tab_ppt, text="5. Mode PPT Mahasiswa")

    def _build_status_bar(self) -> None:
        ttk.Separator(self.root, orient="horizontal").pack(fill="x")
        bar = ttk.Frame(self.root, padding=(8, 4))
        bar.pack(fill="x")

        self.var_status = tk.StringVar(value="Siap.")
        ttk.Label(bar, textvariable=self.var_status).pack(side="left", fill="x", expand=True)

        self.var_paper_info = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.var_paper_info, foreground="#444444").pack(side="right", padx=(8, 8))

        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=140)
        self.progress.pack(side="right")

    def _save_printers(self) -> None:
        self.config_manager.set("color_printer", self.color_printer_var.get().strip(), autosave=False)
        self.config_manager.set("bw_printer", self.bw_printer_var.get().strip(), autosave=True)
        self.set_status("Pengaturan printer tersimpan ke config.json.")

    def _refresh_printers(self) -> None:
        self.printers = list_printers()
        self.cb_color.configure(values=self.printers)
        self.cb_bw.configure(values=self.printers)
        self.set_status(f"Ditemukan {len(self.printers)} printer Windows.")

    def _on_paper_changed(self, _event=None) -> None:
        code = PAPER_REVERSE_MAP.get(self.paper_display_var.get(), "A4")
        self.paper_var.set(code)
        self.config_manager.set("default_paper", code, autosave=True)
        self._refresh_paper_status()
        self.tab_photo._update_summary()

    def _refresh_paper_status(self) -> None:
        w, h = self.get_paper_mm()
        sumatra_ok = "SumatraPDF: OK" if get_sumatra_path() else "SumatraPDF: Belum ada (Mode Simpan PDF)"
        dnd_ok = "DnD: Aktif" if HAS_TKDND else "DnD: Browse"
        self.var_paper_info.set(f"Kertas: {self.paper_var.get()} ({w:.0f}x{h:.0f} mm) | {sumatra_ok} | {dnd_ok}")

    def get_paper_mm(self) -> Tuple[float, float]:
        return self.config_manager.get_paper_mm(self.paper_var.get())

    def get_color_printer(self) -> str:
        return self.color_printer_var.get().strip()

    def get_bw_printer(self) -> str:
        return self.bw_printer_var.get().strip()

    def set_status(self, message: str) -> None:
        self.var_status.set(message)

    def set_busy(self, busy: bool, message: Optional[str] = None) -> None:
        if message is not None:
            self.var_status.set(message)
        if busy:
            self.progress.start(12)
            self.root.configure(cursor="watch")
        else:
            self.progress.stop()
            self.root.configure(cursor="")

    def _load_demo_samples(self) -> None:
        """Generate & load demo files into all 5 tabs for instant evaluation."""
        try:
            from demo.generate_demo_samples import create_all_samples

            samples = create_all_samples()
            self.tab_photo.add_files([samples["pas_foto"], samples["grid_foto"]])
            self.tab_split.load_files([samples["skripsi_pdf"]])
            self.tab_clean.load_files([samples["wa_doc"]])
            self.tab_idcard._load_side("front", samples["ktp_front"])
            self.tab_idcard._load_side("back", samples["ktp_back"])
            self.tab_ppt.load_files([samples["ppt_pdf"]])
            self.set_status("Contoh demo berhasil dimuat ke seluruh 5 tab! Silakan uji tiap tab.")
        except Exception as exc:
            messagebox.showerror("Demo Error", f"Gagal membuat sampel demo: {exc}")

    def sapu_bersih_sesi(self) -> None:
        """Clear all tabs, release handles, run gc.collect, and wipe session_temp/."""
        extra_files: Optional[List[str]] = None
        if self.var_delete_sources.get():
            collected: List[str] = []
            for tab in self.tabs:
                collected.extend(tab.get_source_files())
            unique_sources = sorted(set(p for p in collected if p and os.path.isfile(p)))
            if unique_sources:
                ok = messagebox.askyesno(
                    "Konfirmasi Hapus File Sumber",
                    f"Hapus permanen {len(unique_sources)} file sumber pelanggan di luar folder aplikasi?",
                )
                if not ok:
                    return
                extra_files = unique_sources

        for tab in self.tabs:
            tab.clear_session()
        gc.collect()

        removed, errors = clear_session_temp(extra_files=extra_files)
        self.var_delete_sources.set(False)
        if errors:
            messagebox.showwarning("Sapu Bersih Sesi", f"Dihapus {removed} file, namun ada gagal:\n" + "\n".join(errors))
        self.set_status(f"Sapu Bersih selesai: {removed} file sementara dibersihkan permanen.")


def main() -> None:
    if HAS_TKDND and TkinterDnD is not None:
        root = TkinterDnD.Tk()
    else:
        root = tk.Tk()
    FotokopiApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

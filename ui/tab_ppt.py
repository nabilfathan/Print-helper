"""Tab 5: Mode PPT Mahasiswa (Dark Slide Inversion + Fast N-Up Composition)."""

import gc
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, List, Optional

from core.paths import get_session_temp_dir
from core.ppt_optimizer import analyze_and_optimize_slides, convert_pptx_to_pdf
from core.printer import print_pdf
from ui.widgets import bind_file_drop


class PptTab(ttk.Frame):
    """Tab 5: Invert dark lecture slides and pack N-Up onto A4/F4."""

    def __init__(self, parent: tk.Widget, app: Any) -> None:
        super().__init__(parent, padding=8)
        self.app = app
        self.source_file: Optional[str] = None
        self.working_pdf: Optional[str] = None

        self._build_ui()

    def _build_ui(self) -> None:
        top = ttk.LabelFrame(self, text="1. File Slide Kuliah (.pdf / .pptx)", padding=8)
        top.pack(fill="x", pady=(0, 8))
        self.var_path = tk.StringVar(value="Belum ada file slide dipilih (drag & drop atau klik Browse)")
        lbl = ttk.Label(top, textvariable=self.var_path)
        lbl.pack(side="left", fill="x", expand=True)
        ttk.Button(top, text="Browse PDF / PPTX", command=self._browse_file).pack(side="right", padx=(6, 0))
        bind_file_drop(top, self.load_files)
        bind_file_drop(lbl, self.load_files)

        opt = ttk.LabelFrame(self, text="2. Pengaturan Hemat Toner & N-Up", padding=8)
        opt.pack(fill="x", pady=(0, 8))

        self.var_invert = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            opt,
            text="Balik Warna Slide Gelap (Hemat Toner: Background Hitam/Biru Tua -> Putih)",
            variable=self.var_invert,
        ).pack(anchor="w", pady=(0, 4))

        thr_row = ttk.Frame(opt)
        thr_row.pack(fill="x", pady=(0, 6))
        ttk.Label(thr_row, text="Ambang Kecerahan Slide Gelap (0-255):").pack(side="left")
        self.var_luma = tk.DoubleVar(
            value=float(self.app.config_manager.get("ppt_dark_luma_threshold", 110))
        )
        ttk.Scale(thr_row, from_=40, to=180, variable=self.var_luma, orient="horizontal", length=180).pack(side="left", padx=8)
        self.lbl_luma = ttk.Label(thr_row, text=f"{int(self.var_luma.get())}", width=4)
        self.lbl_luma.pack(side="left")
        self.var_luma.trace_add("write", lambda *_a: self.lbl_luma.configure(text=f"{int(self.var_luma.get())}"))

        nup_row = ttk.Frame(opt)
        nup_row.pack(fill="x", pady=(0, 6))
        ttk.Label(nup_row, text="Jumlah Slide per Lembar:").pack(side="left", padx=(0, 8))
        self.var_nup = tk.IntVar(value=4)
        for val, text in [(1, "1 Slide"), (2, "2 (1x2)"), (4, "4 (2x2)"), (6, "6 (2x3)")]:
            ttk.Radiobutton(nup_row, text=text, variable=self.var_nup, value=val).pack(side="left", padx=6)

        chk_row = ttk.Frame(opt)
        chk_row.pack(fill="x")
        self.var_border = tk.BooleanVar(value=True)
        ttk.Checkbutton(chk_row, text="Garis Bingkai Tipis Sekeliling Slide", variable=self.var_border).pack(side="left", padx=(0, 12))
        self.var_fit = tk.BooleanVar(value=True)
        ttk.Checkbutton(chk_row, text="Fit to Paper saat Print", variable=self.var_fit).pack(side="left")

        info_box = ttk.LabelFrame(self, text="3. Ringkasan Hasil Proses", padding=8)
        info_box.pack(fill="both", expand=True, pady=(0, 8))
        self.txt_summary = tk.Text(info_box, height=7, wrap="word", state="disabled", font=("Segoe UI", 10))
        self.txt_summary.pack(fill="both", expand=True)

        act = ttk.Frame(self)
        act.pack(fill="x")
        ttk.Button(act, text="Proses & Simpan PDF N-Up", command=self._save_pdf).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(act, text="Print ke Mesin FC (B&W)", command=lambda: self._print_ppt(use_color=False)).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(act, text="Print ke Printer Warna", command=lambda: self._print_ppt(use_color=True)).pack(side="left", fill="x", expand=True, padx=(4, 0))

    def _browse_file(self) -> None:
        p = filedialog.askopenfilename(
            title="Pilih File Slide (PDF atau PPTX)",
            filetypes=[("PDF & PowerPoint", "*.pdf;*.pptx;*.ppt"), ("PDF", "*.pdf"), ("PowerPoint", "*.pptx;*.ppt")],
        )
        if p:
            self.load_files([p])

    def load_files(self, paths: List[str]) -> None:
        for p in paths:
            ext = os.path.splitext(p)[1].lower()
            if ext in {".pdf", ".pptx", ".ppt"} and os.path.isfile(p):
                self.source_file = os.path.abspath(p)
                self.working_pdf = self.source_file if ext == ".pdf" else None
                self.var_path.set(self.source_file)
                self._set_summary(f"File siap diproses: {os.path.basename(self.source_file)}")
                self.app.set_status(f"File PPT dimuat: {os.path.basename(self.source_file)}")
                return

    def _set_summary(self, text: str) -> None:
        self.txt_summary.configure(state="normal")
        self.txt_summary.delete("1.0", "end")
        self.txt_summary.insert("1.0", text)
        self.txt_summary.configure(state="disabled")

    def _run_job(self, out_pdf: str, use_color: bool, do_print: bool) -> None:
        if not self.source_file or not os.path.isfile(self.source_file):
            messagebox.showinfo("Info", "Pilih file PDF/PPTX slide terlebih dahulu.")
            return

        src_file = self.source_file
        ext = os.path.splitext(src_file)[1].lower()
        paper_mm = self.app.get_paper_mm()
        n_up = int(self.var_nup.get())
        invert_dark = bool(self.var_invert.get())
        luma_thr = float(self.var_luma.get())
        draw_border = bool(self.var_border.get())
        print_settings = "fit" if self.var_fit.get() else "noscale"
        printer_name = self.app.get_color_printer() if use_color else self.app.get_bw_printer()

        self.app.set_busy(True, "Mengoptimalkan slide PPT & menyusun N-Up...")

        def worker():
            try:
                pdf_input = self.working_pdf
                if ext in {".pptx", ".ppt"} and not pdf_input:
                    temp_pdf = os.path.join(get_session_temp_dir(), "ppt_converted.pdf")
                    pdf_input = convert_pptx_to_pdf(src_file, temp_pdf)
                    self.working_pdf = pdf_input

                assert pdf_input is not None
                summary = analyze_and_optimize_slides(
                    src_pdf=pdf_input,
                    out_pdf_path=out_pdf,
                    paper_mm=paper_mm,
                    n_up=n_up,
                    invert_dark=invert_dark,
                    dark_luma_threshold=luma_thr,
                    draw_border=draw_border,
                    margin_mm=10.0,
                    dpi=200,
                )
                inv_list = ", ".join(str(x) for x in summary["inverted_slides"]) or "Tidak ada"
                report = (
                    f"Total Slide: {summary['total_slides']}\n"
                    f"Slide Gelap Di-invert: {inv_list}\n"
                    f"Orientasi Otomatis: {summary['orientation']} ({n_up}-Up)\n"
                    f"Total Halaman Cetak: {summary['output_pages']} lembar\n"
                    f"File Output: {out_pdf}"
                )
                if do_print:
                    ok, pmsg = print_pdf(out_pdf, printer_name, settings=print_settings)
                    report += f"\nStatus Print: {pmsg}"
                else:
                    ok, pmsg = True, f"PDF PPT N-Up tersimpan: {out_pdf}"
            except Exception as exc:
                ok, pmsg = False, str(exc)
                report = f"Gagal memproses PPT: {exc}"

            def finish():
                self._set_summary(report)
                self.app.set_busy(False, pmsg)
                if not ok:
                    messagebox.showwarning("Mode PPT", pmsg)

            self.app.post_ui(finish)

        threading.Thread(target=worker, daemon=True).start()

    def _save_pdf(self) -> None:
        out = filedialog.asksaveasfilename(
            title="Simpan PDF Slide N-Up",
            defaultextension=".pdf",
            initialfile="ppt_nup_output.pdf",
            filetypes=[("PDF File", "*.pdf")],
        )
        if out:
            self._run_job(out, use_color=False, do_print=False)

    def _print_ppt(self, use_color: bool) -> None:
        out = os.path.join(get_session_temp_dir(), "ppt_nup_output.pdf")
        self._run_job(out, use_color=use_color, do_print=True)

    def get_source_files(self) -> List[str]:
        return [self.source_file] if self.source_file else []

    def clear_session(self) -> None:
        self.source_file = None
        self.working_pdf = None
        self.var_path.set("Belum ada file slide dipilih (drag & drop atau klik Browse)")
        self._set_summary("")
        gc.collect()

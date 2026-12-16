"""Tab 2: Auto Split-Print Skripsi (Color vs B&W, 72 DPI scan, Duplex & Collation Helper)."""

import gc
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional

from PIL import ImageTk

from core.paths import get_session_temp_dir
from core.pdf_splitter import (
    PageScanResult,
    apply_duplex_pairing,
    convert_word_to_pdf,
    format_page_ranges,
    parse_page_spec,
    scan_pdf_colors,
    split_pdf_lossless,
)
from core.printer import print_pdf
from ui.widgets import ScrollableFrame, bind_file_drop


class SplitTab(ttk.Frame):
    """Tab 2: Split thesis PDF/DOCX into Color and B&W print packets."""

    def __init__(self, parent: tk.Widget, app: Any) -> None:
        super().__init__(parent, padding=8)
        self.app = app
        self.source_file: Optional[str] = None
        self.working_pdf: Optional[str] = None
        self.scan_results: List[PageScanResult] = []
        self.page_vars: Dict[int, tk.BooleanVar] = {}
        self._thumb_refs: List[ImageTk.PhotoImage] = []

        self._build_ui()

    def _build_ui(self) -> None:
        top = ttk.LabelFrame(self, text="1. File Skripsi (.pdf / .docx / .doc)", padding=6)
        top.pack(fill="x", pady=(0, 6))

        self.var_filepath = tk.StringVar(value="Belum ada file dipilih (drag & drop atau klik Browse)")
        lbl_path = ttk.Label(top, textvariable=self.var_filepath)
        lbl_path.pack(side="left", fill="x", expand=True)
        ttk.Button(top, text="Browse PDF / Word", command=self._browse_file).pack(side="right", padx=(6, 0))
        bind_file_drop(top, self.load_files)
        bind_file_drop(lbl_path, self.load_files)

        ctrl = ttk.LabelFrame(self, text="2. Deteksi Warna 72 DPI & Opsi Cetak", padding=6)
        ctrl.pack(fill="x", pady=(0, 6))

        row1 = ttk.Frame(ctrl)
        row1.pack(fill="x", pady=(0, 4))
        ttk.Label(row1, text="Toleransi Area Warna (%):").pack(side="left")
        self.var_area_pct = tk.DoubleVar(
            value=float(self.app.config_manager.get("split_color_area_threshold_pct", 0.5))
        )
        ttk.Scale(row1, from_=0.1, to=5.0, variable=self.var_area_pct, orient="horizontal", length=140).pack(side="left", padx=6)
        self.lbl_pct = ttk.Label(row1, text=f"{self.var_area_pct.get():.2f}%", width=6)
        self.lbl_pct.pack(side="left")
        self.var_area_pct.trace_add("write", lambda *_a: self.lbl_pct.configure(text=f"{self.var_area_pct.get():.2f}%"))

        ttk.Button(row1, text="Scan Ulang", command=self.rescan).pack(side="left", padx=8)

        self.var_duplex = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row1,
            text="Mode Bolak-Balik (Duplex)",
            variable=self.var_duplex,
            command=self._refresh_summary_and_collation,
        ).pack(side="left", padx=8)

        self.var_fit = tk.BooleanVar(value=True)
        ttk.Checkbutton(row1, text="Fit to Paper", variable=self.var_fit).pack(side="left", padx=6)

        row2 = ttk.Frame(ctrl)
        row2.pack(fill="x")
        ttk.Label(row2, text="Tambah/Koreksi Hal. Warna Manual (cth: 1, 5, 10-12):").pack(side="left")
        self.var_manual = tk.StringVar()
        ent_manual = ttk.Entry(row2, textvariable=self.var_manual, width=28)
        ent_manual.pack(side="left", padx=6)
        ent_manual.bind("<KeyRelease>", lambda _e: self._refresh_summary_and_collation())

        self.lbl_counts = ttk.Label(row2, text="Total: 0 hal | Warna: 0 hal | Hitam Putih: 0 hal", font=("Segoe UI", 9, "bold"))
        self.lbl_counts.pack(side="right")

        # Thumbnail checklist
        grid_box = ttk.LabelFrame(self, text="3. Verifikasi 3 Detik — Halaman Terdeteksi Berwarna", padding=6)
        grid_box.pack(fill="both", expand=True, pady=(0, 6))
        self.scroll_grid = ScrollableFrame(grid_box, height=220)
        self.scroll_grid.pack(fill="both", expand=True)

        # Collation Helper & Dual Print buttons
        bottom = ttk.LabelFrame(self, text="4. Eksekusi Dual-Spooling & Panduan Susun Kertas", padding=6)
        bottom.pack(fill="x")

        self.txt_collation = tk.Text(bottom, height=2, wrap="word", font=("Segoe UI", 12, "bold"), bg="#fff8e1", fg="#b71c1c")
        self.txt_collation.insert("1.0", "SELIPKAN HASIL PRINTER WARNA DI HALAMAN: -")
        self.txt_collation.configure(state="disabled")
        self.txt_collation.pack(fill="x", pady=(0, 6))

        btn_row = ttk.Frame(bottom)
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Buat File Split (Simpan ke session_temp)", command=lambda: self._execute_split(do_print=False)).pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ttk.Button(btn_row, text="PRINT SPLIT OTOMATIS (Warna + Mesin FC)", command=lambda: self._execute_split(do_print=True)).pack(
            side="left", fill="x", expand=True
        )

    def _browse_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Pilih File Skripsi (PDF atau Word)",
            filetypes=[("PDF & Word", "*.pdf;*.docx;*.doc"), ("PDF", "*.pdf"), ("Word", "*.docx;*.doc")],
        )
        if path:
            self.load_files([path])

    def load_files(self, paths: List[str]) -> None:
        for p in paths:
            ext = os.path.splitext(p)[1].lower()
            if ext in {".pdf", ".docx", ".doc"} and os.path.isfile(p):
                self.source_file = os.path.abspath(p)
                self.var_filepath.set(self.source_file)
                self._start_scan_pipeline()
                return

    def rescan(self) -> None:
        if not self.working_pdf or not os.path.isfile(self.working_pdf):
            if self.source_file:
                self._start_scan_pipeline()
            return
        self._scan_pdf_async(self.working_pdf)

    def _start_scan_pipeline(self) -> None:
        if not self.source_file:
            return
        src = self.source_file
        ext = os.path.splitext(src)[1].lower()
        if ext in {".docx", ".doc"}:
            out_pdf = os.path.join(get_session_temp_dir(), "skripsi_converted.pdf")
            self.app.set_busy(True, "Mengonversi Word ke PDF lewat MS Word...")

            def worker():
                try:
                    pdf_path = convert_word_to_pdf(src, out_pdf)
                    err = None
                except Exception as exc:
                    pdf_path = None
                    err = str(exc)

                def next_step():
                    if err or not pdf_path:
                        self.app.set_busy(False, f"Konversi Word gagal: {err}")
                        messagebox.showerror("Konversi Word Gagal", err or "Error tidak diketahui")
                        return
                    self.working_pdf = pdf_path
                    self._scan_pdf_async(pdf_path)

                self.app.post_ui(next_step)

            threading.Thread(target=worker, daemon=True).start()
        else:
            self.working_pdf = src
            self._scan_pdf_async(src)

    def _scan_pdf_async(self, pdf_path: str) -> None:
        chroma = int(self.app.config_manager.get("split_chroma_threshold", 25))
        area_pct = float(self.var_area_pct.get())
        self.app.set_busy(True, "Memindai warna halaman 72 DPI...")

        def worker():
            try:
                results = scan_pdf_colors(
                    pdf_path,
                    chroma_threshold=chroma,
                    area_threshold_pct=area_pct,
                    thumb_width=110,
                )
                err = None
            except Exception as exc:
                results = []
                err = str(exc)

            def finish():
                if err:
                    self.app.set_busy(False, f"Scan gagal: {err}")
                    messagebox.showerror("Scan PDF Gagal", err)
                    return
                self.scan_results = results
                self._populate_thumbnails()
                self._refresh_summary_and_collation()
                self.app.set_busy(False, f"Scan selesai: {len(results)} halaman.")

            self.app.post_ui(finish)

        threading.Thread(target=worker, daemon=True).start()

    def _clear_thumbnails(self) -> None:
        for child in self.scroll_grid.inner.winfo_children():
            child.destroy()
        self._thumb_refs.clear()
        self.page_vars.clear()
        for res in self.scan_results:
            if res.thumbnail is not None:
                try:
                    res.thumbnail.close()
                except Exception:
                    pass
                res.thumbnail = None

    def _populate_thumbnails(self) -> None:
        for child in self.scroll_grid.inner.winfo_children():
            child.destroy()
        self._thumb_refs.clear()
        self.page_vars.clear()

        colored = [r for r in self.scan_results if r.is_color]
        if not colored:
            ttk.Label(self.scroll_grid.inner, text="Tidak ada halaman berwarna terdeteksi (semua Hitam Putih).").pack(pady=16)
            return

        cols = 5
        for idx, res in enumerate(colored):
            card = ttk.Frame(self.scroll_grid.inner, padding=4, relief="groove")
            card.grid(row=idx // cols, column=idx % cols, padx=4, pady=4, sticky="n")

            if res.thumbnail is not None:
                tk_img = ImageTk.PhotoImage(res.thumbnail)
                self._thumb_refs.append(tk_img)
                ttk.Label(card, image=tk_img).pack()

            var = tk.BooleanVar(value=True)
            self.page_vars[res.page_num] = var
            ttk.Checkbutton(
                card,
                text=f"Hal {res.page_num} ({res.color_pct:.1f}%)",
                variable=var,
                command=self._refresh_summary_and_collation,
            ).pack(pady=(2, 0))

    def _effective_color_pages(self) -> List[int]:
        total = len(self.scan_results)
        selected = {p for p, var in self.page_vars.items() if var.get()}
        manual = parse_page_spec(self.var_manual.get(), max_pages=total)
        combined = sorted(selected.union(manual))
        if self.var_duplex.get():
            combined = apply_duplex_pairing(combined, total_pages=total)
        return combined

    def _refresh_summary_and_collation(self) -> None:
        total = len(self.scan_results)
        color_pages = self._effective_color_pages()
        c_cnt = len(color_pages)
        bw_cnt = max(0, total - c_cnt)
        self.lbl_counts.configure(text=f"Total: {total} hal | Warna: {c_cnt} hal | Hitam Putih: {bw_cnt} hal")

        text = f"SELIPKAN HASIL PRINTER WARNA DI HALAMAN: {format_page_ranges(color_pages)}"
        self.txt_collation.configure(state="normal")
        self.txt_collation.delete("1.0", "end")
        self.txt_collation.insert("1.0", text)
        self.txt_collation.configure(state="disabled")

    def _execute_split(self, do_print: bool) -> None:
        if not self.working_pdf or not os.path.isfile(self.working_pdf):
            messagebox.showinfo("Info", "Pilih file PDF/Word terlebih dahulu.")
            return

        color_pages = self._effective_color_pages()
        temp_dir = get_session_temp_dir()
        out_color = os.path.join(temp_dir, "temp_warna.pdf")
        out_bw = os.path.join(temp_dir, "temp_bw.pdf")
        color_printer = self.app.get_color_printer()
        bw_printer = self.app.get_bw_printer()

        fit_str = "fit" if self.var_fit.get() else "noscale"
        duplex_str = "duplex" if self.var_duplex.get() else "simplex"
        settings = f"{fit_str},{duplex_str}"

        self.app.set_busy(True, "Memisahkan PDF Warna & Hitam Putih...")

        def worker():
            messages: List[str] = []
            ok_all = True
            try:
                c_cnt, bw_cnt = split_pdf_lossless(self.working_pdf, color_pages, out_color, out_bw)
                messages.append(f"Split selesai: {c_cnt} hal Warna, {bw_cnt} hal B&W.")
                if do_print:
                    if c_cnt > 0:
                        ok_c, msg_c = print_pdf(out_color, color_printer, settings=settings)
                        ok_all = ok_all and ok_c
                        messages.append(f"[Warna] {msg_c}")
                    if bw_cnt > 0:
                        ok_bw, msg_bw = print_pdf(out_bw, bw_printer, settings=settings)
                        ok_all = ok_all and ok_bw
                        messages.append(f"[FC/B&W] {msg_bw}")
            except Exception as exc:
                ok_all = False
                messages.append(f"Error split/print: {exc}")

            summary_msg = " | ".join(messages)

            def finish():
                self.app.set_busy(False, summary_msg)
                if do_print and not ok_all:
                    messagebox.showwarning("Status Print Split", "\n".join(messages))

            self.app.post_ui(finish)

        threading.Thread(target=worker, daemon=True).start()

    def get_source_files(self) -> List[str]:
        return [self.source_file] if self.source_file else []

    def clear_session(self) -> None:
        self._clear_thumbnails()
        self.scan_results.clear()
        self.source_file = None
        self.working_pdf = None
        self.var_filepath.set("Belum ada file dipilih (drag & drop atau klik Browse)")
        self.var_manual.set("")
        self._refresh_summary_and_collation()
        gc.collect()

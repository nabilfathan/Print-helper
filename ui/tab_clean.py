"""Tab 3: Magic Clean Dokumen WA (4-Point Perspective Crop + Illumination Normalization)."""

import gc
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, List, Optional

import cv2
import numpy as np
from PIL import Image, ImageTk

from core.doc_cleaner import (
    bgr_to_pil,
    clean_document_image,
    four_point_warp,
    load_bgr_image,
    save_cleaned_to_pdf,
)
from core.paths import get_session_temp_dir
from core.printer import print_pdf
from ui.widgets import FourPointCanvas, bind_file_drop

VALID_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


class CleanTab(ttk.Frame):
    """Tab 3: Perspective straighten and background whitening for WhatsApp document photos."""

    def __init__(self, parent: tk.Widget, app: Any) -> None:
        super().__init__(parent, padding=8)
        self.app = app
        self.source_file: Optional[str] = None
        self._src_bgr: Optional[np.ndarray] = None
        self._cleaned_bgr: Optional[np.ndarray] = None
        self._result_tk: Optional[ImageTk.PhotoImage] = None

        self._build_ui()

    def _build_ui(self) -> None:
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))
        ttk.Button(top, text="Browse Foto Dokumen / KK", command=self._browse_file).pack(side="left", padx=(0, 6))
        self.btn_reset_pts = ttk.Button(top, text="Reset 4 Sudut", command=lambda: self.canvas_src.reset_points())
        self.btn_reset_pts.pack(side="left", padx=(0, 4))
        ttk.Button(top, text="Putar 90°", command=self._rotate_90).pack(side="left", padx=(0, 8))

        self.var_keep_color = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Pertahankan Warna Stempel/TTD", variable=self.var_keep_color).pack(side="left", padx=6)
        self.var_denoise = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Denoise Ringan", variable=self.var_denoise).pack(side="left", padx=6)

        row2 = ttk.Frame(self)
        row2.pack(fill="x", pady=(0, 6))
        ttk.Label(row2, text="Ketebalan Teks / Kontras:").pack(side="left")
        self.var_strength = tk.DoubleVar(value=1.2)
        ttk.Scale(row2, from_=0.7, to=2.2, variable=self.var_strength, orient="horizontal", length=180).pack(side="left", padx=6)
        self.lbl_strength = ttk.Label(row2, text="1.20", width=5)
        self.lbl_strength.pack(side="left")
        self.var_strength.trace_add("write", lambda *_a: self.lbl_strength.configure(text=f"{self.var_strength.get():.2f}"))
        ttk.Button(row2, text="Proses & Putihkan (Magic Clean)", command=self._process_async).pack(side="right")

        # Dual Canvases: Source 4-Point vs Cleaned Output
        mid = ttk.Panedwindow(self, orient="horizontal")
        mid.pack(fill="both", expand=True, pady=(0, 6))

        left_box = ttk.LabelFrame(mid, text="Foto Asli (Tarik 4 Sudut)", padding=4)
        right_box = ttk.LabelFrame(mid, text="Hasil Bersih (Siap Cetak)", padding=4)
        mid.add(left_box, weight=1)
        mid.add(right_box, weight=1)

        self.canvas_src = FourPointCanvas(left_box, max_w=460, max_h=380)
        self.canvas_src.pack(fill="both", expand=True)
        bind_file_drop(self.canvas_src, self.load_files)

        self.canvas_res = tk.Canvas(right_box, width=460, height=380, bg="#f5f5f5", highlightthickness=1)
        self.canvas_res.pack(fill="both", expand=True)

        # Quick Actions
        act = ttk.Frame(self)
        act.pack(fill="x")
        ttk.Button(act, text="Simpan PNG", command=self._save_png).pack(side="left", padx=(0, 4))
        ttk.Button(act, text="Simpan PDF (Fit Kertas)", command=self._save_pdf).pack(side="left", padx=(0, 8))
        ttk.Button(act, text="Print ke Printer Warna", command=lambda: self._print_cleaned(use_color=True)).pack(side="right", padx=(4, 0))
        ttk.Button(act, text="Print ke Mesin FC (B&W)", command=lambda: self._print_cleaned(use_color=False)).pack(side="right")

    def _browse_file(self) -> None:
        p = filedialog.askopenfilename(
            title="Pilih Foto Dokumen WhatsApp",
            filetypes=[("Gambar", "*.jpg;*.jpeg;*.png;*.webp;*.bmp"), ("Semua File", "*.*")],
        )
        if p:
            self.load_files([p])

    def load_files(self, paths: List[str]) -> None:
        for p in paths:
            ext = os.path.splitext(p)[1].lower()
            if ext in VALID_EXTS and os.path.isfile(p):
                try:
                    bgr = load_bgr_image(p)
                except Exception as exc:
                    messagebox.showerror("Error", f"Gagal membaca gambar: {exc}")
                    return
                self.source_file = os.path.abspath(p)
                self._src_bgr = bgr
                self._cleaned_bgr = None
                self.canvas_res.delete("all")
                self._result_tk = None
                pil_src = bgr_to_pil(bgr)
                try:
                    self.canvas_src.set_image(pil_src, reset_pts=True)
                finally:
                    pil_src.close()
                self.app.set_status(f"Foto dimuat ke Magic Clean: {os.path.basename(p)}")
                return

    def _rotate_90(self) -> None:
        if self._src_bgr is None:
            return
        self._src_bgr = cv2.rotate(self._src_bgr, cv2.ROTATE_90_CLOCKWISE)
        pil_src = bgr_to_pil(self._src_bgr)
        try:
            self.canvas_src.set_image(pil_src, reset_pts=True)
        finally:
            pil_src.close()

    def _process_async(self) -> None:
        if self._src_bgr is None:
            messagebox.showinfo("Info", "Masukkan foto dokumen terlebih dahulu.")
            return
        pts = self.canvas_src.get_image_points()
        src_copy = self._src_bgr.copy()
        keep_color = bool(self.var_keep_color.get())
        denoise = bool(self.var_denoise.get())
        strength = float(self.var_strength.get())

        self.app.set_busy(True, "Meluruskan & memutihkan dokumen...")

        def worker():
            try:
                warped = four_point_warp(src_copy, pts)
                cleaned = clean_document_image(
                    warped,
                    keep_color=keep_color,
                    contrast_strength=strength,
                    denoise=denoise,
                )
                err = None
            except Exception as exc:
                cleaned = None
                err = str(exc)

            def finish():
                if err or cleaned is None:
                    self.app.set_busy(False, f"Gagal membersihkan dokumen: {err}")
                    messagebox.showerror("Magic Clean Error", err or "Error tidak diketahui")
                    return
                self._cleaned_bgr = cleaned
                self._show_result_preview(cleaned)
                self.app.set_busy(False, "Dokumen selesai dibersihkan dan siap cetak.")

            self.app.post_ui(finish)

        threading.Thread(target=worker, daemon=True).start()

    def _show_result_preview(self, bgr: np.ndarray) -> None:
        pil = bgr_to_pil(bgr)
        try:
            cw = max(200, self.canvas_res.winfo_width() if self.canvas_res.winfo_width() > 50 else 440)
            ch = max(200, self.canvas_res.winfo_height() if self.canvas_res.winfo_height() > 50 else 360)
            scale = min(cw / float(pil.width), ch / float(pil.height))
            dw = max(1, int(round(pil.width * scale)))
            dh = max(1, int(round(pil.height * scale)))
            resampling = getattr(Image, "Resampling", Image).BILINEAR
            disp = pil.resize((dw, dh), resampling)
            self._result_tk = ImageTk.PhotoImage(disp)
            disp.close()
            self.canvas_res.delete("all")
            self.canvas_res.create_image(cw // 2, ch // 2, anchor="center", image=self._result_tk)
        finally:
            pil.close()

    def _ensure_cleaned(self) -> Optional[np.ndarray]:
        if self._cleaned_bgr is not None:
            return self._cleaned_bgr
        if self._src_bgr is None:
            messagebox.showinfo("Info", "Masukkan foto dokumen terlebih dahulu.")
            return None
        warped = four_point_warp(self._src_bgr, self.canvas_src.get_image_points())
        self._cleaned_bgr = clean_document_image(
            warped,
            keep_color=bool(self.var_keep_color.get()),
            contrast_strength=float(self.var_strength.get()),
            denoise=bool(self.var_denoise.get()),
        )
        self._show_result_preview(self._cleaned_bgr)
        return self._cleaned_bgr

    def _save_png(self) -> None:
        cleaned = self._ensure_cleaned()
        if cleaned is None:
            return
        out = filedialog.asksaveasfilename(
            title="Simpan Dokumen Bersih (PNG)",
            defaultextension=".png",
            initialfile="dokumen_bersih.png",
            filetypes=[("PNG Image", "*.png")],
        )
        if out:
            pil = bgr_to_pil(cleaned)
            try:
                pil.save(out, format="PNG")
                self.app.set_status(f"PNG tersimpan: {out}")
            finally:
                pil.close()

    def _save_pdf(self) -> None:
        cleaned = self._ensure_cleaned()
        if cleaned is None:
            return
        out = filedialog.asksaveasfilename(
            title="Simpan Dokumen Bersih (PDF)",
            defaultextension=".pdf",
            initialfile="dokumen_bersih.pdf",
            filetypes=[("PDF File", "*.pdf")],
        )
        if out:
            save_cleaned_to_pdf(cleaned, self.app.get_paper_mm(), out)
            self.app.set_status(f"PDF tersimpan: {out}")

    def _print_cleaned(self, use_color: bool) -> None:
        cleaned = self._ensure_cleaned()
        if cleaned is None:
            return
        printer_name = self.app.get_color_printer() if use_color else self.app.get_bw_printer()
        out_pdf = os.path.join(get_session_temp_dir(), "clean_doc_output.pdf")
        paper_mm = self.app.get_paper_mm()
        self.app.set_busy(True, "Menyiapkan PDF bersih untuk cetak...")

        def worker():
            try:
                save_cleaned_to_pdf(cleaned, paper_mm, out_pdf)
                ok, msg = print_pdf(out_pdf, printer_name, settings="noscale")
            except Exception as exc:
                ok, msg = False, str(exc)

            def finish():
                self.app.set_busy(False, msg)
                if not ok:
                    messagebox.showwarning("Status Print", msg)

            self.app.post_ui(finish)

        threading.Thread(target=worker, daemon=True).start()

    def get_source_files(self) -> List[str]:
        return [self.source_file] if self.source_file else []

    def clear_session(self) -> None:
        self.source_file = None
        self._src_bgr = None
        self._cleaned_bgr = None
        self._result_tk = None
        self.canvas_src.clear()
        self.canvas_res.delete("all")
        gc.collect()

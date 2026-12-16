"""Tab 4: Cetak Kartu Instan — KTP / SIM / NPWP (85.6 x 54.0 mm)."""

import gc
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, List, Optional

import numpy as np
from PIL import Image

from core.doc_cleaner import (
    bgr_to_pil,
    clean_document_image,
    four_point_warp,
    load_bgr_image,
)
from core.idcard_engine import ID_CARD_H_MM, ID_CARD_W_MM, render_idcard_pdf
from core.paths import get_session_temp_dir
from core.printer import print_pdf
from ui.widgets import FourPointCanvas, bind_file_drop

VALID_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


class IdCardTab(ttk.Frame):
    """Tab 4: Instant ISO ID-1 (85.6 x 54.0 mm) card straightening, cleaning, and layout."""

    def __init__(self, parent: tk.Widget, app: Any) -> None:
        super().__init__(parent, padding=8)
        self.app = app
        self.source_files: List[str] = []
        self._front_bgr: Optional[np.ndarray] = None
        self._back_bgr: Optional[np.ndarray] = None
        self._active_side = "front"

        self._build_ui()

    def _build_ui(self) -> None:
        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True)

        # Left: 4-Point editor for active side
        left = ttk.Frame(paned, padding=4)
        paned.add(left, weight=3)

        slot_bar = ttk.Frame(left)
        slot_bar.pack(fill="x", pady=(0, 4))
        self.var_side = tk.StringVar(value="front")
        ttk.Radiobutton(
            slot_bar,
            text="Edit Sisi Depan",
            variable=self.var_side,
            value="front",
            command=self._switch_side,
        ).pack(side="left", padx=(0, 6))
        ttk.Radiobutton(
            slot_bar,
            text="Edit Sisi Belakang",
            variable=self.var_side,
            value="back",
            command=self._switch_side,
        ).pack(side="left", padx=(0, 10))
        ttk.Button(slot_bar, text="Muat Depan...", command=lambda: self._browse_side("front")).pack(side="left", padx=2)
        ttk.Button(slot_bar, text="Muat Belakang...", command=lambda: self._browse_side("back")).pack(side="left", padx=2)

        self.canvas = FourPointCanvas(left, max_w=520, max_h=340)
        self.canvas.pack(fill="both", expand=True, pady=(0, 6))
        bind_file_drop(self.canvas, self._on_drop_active_side)

        clean_bar = ttk.Frame(left)
        clean_bar.pack(fill="x")
        ttk.Button(clean_bar, text="Reset 4 Sudut", command=self.canvas.reset_points).pack(side="left", padx=(0, 4))
        self.var_whiten = tk.BooleanVar(value=True)
        ttk.Checkbutton(clean_bar, text="Cerahkan/Putihkan Latar", variable=self.var_whiten).pack(side="left", padx=6)
        ttk.Button(clean_bar, text="Luruskan & Terapkan ke Sisi Aktif", command=self._apply_warp_active).pack(side="right")

        # Right: Physical size, layout mode, print
        right = ttk.Frame(paned, padding=6)
        paned.add(right, weight=2)

        size_box = ttk.LabelFrame(right, text="Ukuran Fisik Kartu (mm)", padding=6)
        size_box.pack(fill="x", pady=(0, 6))
        self.var_lock_iso = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            size_box,
            text="Kunci Standar ISO KTP/SIM (85.6 x 54.0 mm)",
            variable=self.var_lock_iso,
            command=self._toggle_iso_lock,
        ).pack(anchor="w")

        dim_row = ttk.Frame(size_box)
        dim_row.pack(fill="x", pady=(4, 0))
        ttk.Label(dim_row, text="Lebar (mm):").pack(side="left")
        self.var_w_mm = tk.DoubleVar(value=ID_CARD_W_MM)
        self.ent_w = ttk.Entry(dim_row, textvariable=self.var_w_mm, width=7, state="disabled")
        self.ent_w.pack(side="left", padx=4)
        ttk.Label(dim_row, text="Tinggi (mm):").pack(side="left")
        self.var_h_mm = tk.DoubleVar(value=ID_CARD_H_MM)
        self.ent_h = ttk.Entry(dim_row, textvariable=self.var_h_mm, width=7, state="disabled")
        self.ent_h.pack(side="left", padx=4)

        mode_box = ttk.LabelFrame(right, text="Mode Tata Letak Cetak", padding=6)
        mode_box.pack(fill="x", pady=(0, 6))
        self.var_mode = tk.StringVar(value="pair")
        ttk.Radiobutton(mode_box, text="1 Pasang (Depan & Belakang)", variable=self.var_mode, value="pair").pack(anchor="w")
        ttk.Radiobutton(mode_box, text="Duplikat Massal (Per Lembar)", variable=self.var_mode, value="bulk").pack(anchor="w")

        dup_row = ttk.Frame(mode_box)
        dup_row.pack(fill="x", pady=(4, 0))
        ttk.Label(dup_row, text="Jumlah Salinan:").pack(side="left")
        self.var_copies = tk.IntVar(value=4)
        for val in (2, 4, 6, 8):
            ttk.Radiobutton(dup_row, text=str(val), variable=self.var_copies, value=val).pack(side="left", padx=4)

        self.var_crop_marks = tk.BooleanVar(value=True)
        ttk.Checkbutton(mode_box, text="Garis Potong Tipis", variable=self.var_crop_marks).pack(anchor="w", pady=(4, 0))

        status_box = ttk.LabelFrame(right, text="Status Slot", padding=6)
        status_box.pack(fill="x", pady=(0, 6))
        self.lbl_front = ttk.Label(status_box, text="Sisi Depan: Belum ada")
        self.lbl_front.pack(anchor="w")
        self.lbl_back = ttk.Label(status_box, text="Sisi Belakang: Belum ada (opsional)")
        self.lbl_back.pack(anchor="w")

        act = ttk.Frame(right)
        act.pack(fill="x", pady=(6, 0))
        ttk.Button(act, text="Simpan PDF", command=self._save_pdf).pack(fill="x", pady=(0, 4))
        ttk.Button(act, text="Print Hitam Putih (Mesin FC)", command=lambda: self._print_card(grayscale=True)).pack(fill="x", pady=(0, 4))
        ttk.Button(act, text="Print Warna (Printer Warna)", command=lambda: self._print_card(grayscale=False)).pack(fill="x")

    def _toggle_iso_lock(self) -> None:
        if self.var_lock_iso.get():
            self.var_w_mm.set(ID_CARD_W_MM)
            self.var_h_mm.set(ID_CARD_H_MM)
            self.ent_w.configure(state="disabled")
            self.ent_h.configure(state="disabled")
        else:
            self.ent_w.configure(state="normal")
            self.ent_h.configure(state="normal")

    def _browse_side(self, side: str) -> None:
        p = filedialog.askopenfilename(
            title=f"Pilih Gambar KTP/SIM ({side.upper()})",
            filetypes=[("Gambar", "*.jpg;*.jpeg;*.png;*.webp;*.bmp"), ("Semua File", "*.*")],
        )
        if p:
            self._load_side(side, p)

    def _on_drop_active_side(self, paths: List[str]) -> None:
        for p in paths:
            if os.path.splitext(p)[1].lower() in VALID_EXTS and os.path.isfile(p):
                self._load_side(self.var_side.get(), p)
                return

    def _load_side(self, side: str, path: str) -> None:
        try:
            bgr = load_bgr_image(path)
        except Exception as exc:
            messagebox.showerror("Error", f"Gagal membuka gambar: {exc}")
            return
        abs_p = os.path.abspath(path)
        if abs_p not in self.source_files:
            self.source_files.append(abs_p)

        if side == "front":
            self._front_bgr = bgr
            self.lbl_front.configure(text=f"Sisi Depan: {os.path.basename(abs_p)}")
        else:
            self._back_bgr = bgr
            self.lbl_back.configure(text=f"Sisi Belakang: {os.path.basename(abs_p)}")

        self.var_side.set(side)
        self._active_side = side
        self._display_active_side()

    def _switch_side(self) -> None:
        self._active_side = self.var_side.get()
        self._display_active_side()

    def _display_active_side(self) -> None:
        bgr = self._front_bgr if self._active_side == "front" else self._back_bgr
        if bgr is None:
            self.canvas.clear()
            return
        pil = bgr_to_pil(bgr)
        try:
            self.canvas.set_image(pil, reset_pts=True)
        finally:
            pil.close()

    def _apply_warp_active(self) -> None:
        side = self.var_side.get()
        bgr = self._front_bgr if side == "front" else self._back_bgr
        if bgr is None:
            messagebox.showinfo("Info", f"Muat gambar sisi {side} terlebih dahulu.")
            return
        warped = four_point_warp(bgr, self.canvas.get_image_points())
        if self.var_whiten.get():
            warped = clean_document_image(warped, keep_color=True, contrast_strength=1.08, denoise=False)
        if side == "front":
            self._front_bgr = warped
        else:
            self._back_bgr = warped
        self._display_active_side()
        self.app.set_status(f"Sisi {side} diluruskan dan dirapikan.")

    def _render_job(self, out_pdf: str, grayscale: bool, do_print: bool) -> None:
        if self._front_bgr is None and self._back_bgr is None:
            messagebox.showinfo("Info", "Muat minimal satu sisi KTP/SIM (Depan atau Belakang).")
            return
        front_pil: Optional[Image.Image] = bgr_to_pil(self._front_bgr) if self._front_bgr is not None else None
        back_pil: Optional[Image.Image] = bgr_to_pil(self._back_bgr) if self._back_bgr is not None else None
        paper_mm = self.app.get_paper_mm()
        mode = self.var_mode.get()
        copies = int(self.var_copies.get())
        card_w = float(self.var_w_mm.get())
        card_h = float(self.var_h_mm.get())
        crop_marks = bool(self.var_crop_marks.get())
        printer_name = self.app.get_bw_printer() if grayscale else self.app.get_color_printer()

        self.app.set_busy(True, "Merender kartu 300 DPI...")

        def worker():
            try:
                render_idcard_pdf(
                    front_img=front_pil,
                    back_img=back_pil,
                    paper_mm=paper_mm,
                    output_pdf_path=out_pdf,
                    mode=mode,
                    copies=copies,
                    card_w_mm=card_w,
                    card_h_mm=card_h,
                    grayscale=grayscale,
                    draw_crop_marks=crop_marks,
                    dpi=300,
                )
                if do_print:
                    ok, msg = print_pdf(out_pdf, printer_name, settings="noscale")
                else:
                    ok, msg = True, f"PDF KTP tersimpan: {out_pdf}"
            except Exception as exc:
                ok, msg = False, str(exc)
            finally:
                if front_pil is not None:
                    front_pil.close()
                if back_pil is not None:
                    back_pil.close()

            def finish():
                self.app.set_busy(False, msg)
                if not ok:
                    messagebox.showwarning("Status KTP", msg)

            self.app.post_ui(finish)

        threading.Thread(target=worker, daemon=True).start()

    def _save_pdf(self) -> None:
        out = filedialog.asksaveasfilename(
            title="Simpan PDF Kartu (85.6 x 54.0 mm)",
            defaultextension=".pdf",
            initialfile="ktp_output.pdf",
            filetypes=[("PDF File", "*.pdf")],
        )
        if out:
            self._render_job(out, grayscale=False, do_print=False)

    def _print_card(self, grayscale: bool) -> None:
        out = os.path.join(get_session_temp_dir(), "ktp_output.pdf")
        self._render_job(out, grayscale=grayscale, do_print=True)

    def get_source_files(self) -> List[str]:
        return list(self.source_files)

    def clear_session(self) -> None:
        self.source_files.clear()
        self._front_bgr = None
        self._back_bgr = None
        self.canvas.clear()
        self.lbl_front.configure(text="Sisi Depan: Belum ada")
        self.lbl_back.configure(text="Sisi Belakang: Belum ada (opsional)")
        gc.collect()

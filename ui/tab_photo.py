"""Tab 1: Auto-Layout Foto + Auto-Fit Grid + Quick Edit."""

import gc
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, List, Optional

from PIL import Image

from core.image_ops import (
    CROP_RATIOS,
    PhotoItem,
    apply_quick_edit,
    auto_enhance_item,
    compute_aspect_crop,
)
from core.layout_engine import (
    GRID_PRESETS,
    PHOTO_PRESETS_MM,
    apply_ink_saver_mode,
    layout_autofit_grid,
    pack_precision_photos,
    render_photo_pages_to_pdf,
)
from core.paths import get_session_temp_dir
from core.printer import print_pdf
from ui.widgets import CropCanvas, bind_file_drop

VALID_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


class PhotoTab(ttk.Frame):
    """Tab 1: Photo quick editing, precision pas-foto bin-packing, and Auto-Fit Grid."""

    def __init__(self, parent: tk.Widget, app: Any) -> None:
        super().__init__(parent, padding=8)
        self.app = app
        self.items: List[PhotoItem] = []
        self.selected_idx: Optional[int] = None
        self._preview_src: Optional[Image.Image] = None

        self._build_ui()

    def _build_ui(self) -> None:
        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True)

        # Left Panel: File list + Preview Canvas + Quick Edit
        left = ttk.Frame(paned, padding=4)
        paned.add(left, weight=3)

        top_btns = ttk.Frame(left)
        top_btns.pack(fill="x", pady=(0, 4))
        ttk.Button(top_btns, text="+ Tambah Foto (Browse)", command=self._browse_files).pack(side="left", padx=(0, 4))
        ttk.Button(top_btns, text="Hapus Item", command=self._remove_selected).pack(side="left", padx=(0, 4))
        self.lbl_drop = ttk.Label(top_btns, text="Atau drag & drop foto ke daftar", foreground="#555555")
        self.lbl_drop.pack(side="left", padx=6)

        list_frame = ttk.Frame(left)
        list_frame.pack(fill="x", pady=(0, 6))
        self.listbox = tk.Listbox(list_frame, height=5, exportselection=False)
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.pack(side="left", fill="x", expand=True)
        scroll.pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        bind_file_drop(self.listbox, self.add_files)

        # Crop ratio & Preview Canvas
        crop_bar = ttk.Frame(left)
        crop_bar.pack(fill="x", pady=(0, 4))
        ttk.Label(crop_bar, text="Kunci Rasio Crop:").pack(side="left", padx=(0, 4))
        self.ratio_var = tk.StringVar(value="Bebas")
        ratio_cb = ttk.Combobox(
            crop_bar,
            textvariable=self.ratio_var,
            values=list(CROP_RATIOS.keys()),
            state="readonly",
            width=8,
        )
        ratio_cb.pack(side="left", padx=(0, 6))
        ratio_cb.bind("<<ComboboxSelected>>", self._on_ratio_change)
        ttk.Button(crop_bar, text="Terapkan Rasio", command=self._apply_ratio_crop).pack(side="left", padx=(0, 6))
        ttk.Button(crop_bar, text="Reset Crop", command=self._reset_crop).pack(side="left", padx=(0, 6))
        ttk.Button(crop_bar, text="Auto-Enhance (1-Klik)", command=self._on_auto_enhance).pack(side="right")

        self.canvas = CropCanvas(left, max_w=540, max_h=300, on_crop_change=self._on_crop_dragged)
        self.canvas.pack(fill="both", expand=True, pady=(0, 6))

        # Quick Edit Sliders
        sliders = ttk.LabelFrame(left, text="Quick Edit (Real-time Preview)", padding=6)
        sliders.pack(fill="x")

        self.var_bright = tk.DoubleVar(value=1.0)
        self.var_contrast = tk.DoubleVar(value=1.0)
        self.var_sharp = tk.DoubleVar(value=1.0)

        self._add_slider(sliders, "Brightness", self.var_bright, 0.5, 2.0, 0)
        self._add_slider(sliders, "Contrast", self.var_contrast, 0.5, 2.0, 1)
        self._add_slider(sliders, "Sharpness", self.var_sharp, 0.0, 3.0, 2)
        ttk.Button(sliders, text="Reset Edit", command=self._reset_sliders).grid(row=0, column=3, rowspan=3, padx=8)

        # Right Panel: Layout Mode + Print Controls
        right = ttk.Frame(paned, padding=6)
        paned.add(right, weight=2)

        mode_box = ttk.LabelFrame(right, text="Mode Tata Letak", padding=6)
        mode_box.pack(fill="x", pady=(0, 6))
        self.layout_mode_var = tk.StringVar(value="precision")
        ttk.Radiobutton(
            mode_box,
            text="Mode 1: Ukuran Presisi (Pas Foto & Custom mm)",
            variable=self.layout_mode_var,
            value="precision",
            command=self._toggle_mode_panels,
        ).pack(anchor="w")
        ttk.Radiobutton(
            mode_box,
            text="Mode 2: Auto-Fit Grid (Sekedar Cetak / Hemat Tinta)",
            variable=self.layout_mode_var,
            value="grid",
            command=self._toggle_mode_panels,
        ).pack(anchor="w")

        # Qty per selected photo
        qty_frame = ttk.LabelFrame(right, text="Pengaturan Item Terpilih", padding=6)
        qty_frame.pack(fill="x", pady=(0, 6))
        row_q = ttk.Frame(qty_frame)
        row_q.pack(fill="x")
        ttk.Label(row_q, text="Jumlah Cetak (Qty):").pack(side="left")
        self.var_qty = tk.IntVar(value=1)
        spin_qty = ttk.Spinbox(row_q, from_=1, to=200, textvariable=self.var_qty, width=6, command=self._sync_item_qty)
        spin_qty.pack(side="left", padx=6)
        spin_qty.bind("<KeyRelease>", lambda _e: self._sync_item_qty())
        ttk.Button(row_q, text="Samakan Qty ke Semua", command=self._apply_qty_all).pack(side="right")

        # Panel Mode 1: Precision
        self.frm_precision = ttk.LabelFrame(right, text="Ukuran Presisi (mm)", padding=6)
        self.frm_precision.pack(fill="x", pady=(0, 6))

        preset_row = ttk.Frame(self.frm_precision)
        preset_row.pack(fill="x", pady=(0, 4))
        for idx, name in enumerate(PHOTO_PRESETS_MM.keys()):
            ttk.Button(
                preset_row,
                text=name,
                width=5,
                command=lambda n=name: self._set_precision_preset(n),
            ).grid(row=idx // 3, column=idx % 3, padx=2, pady=2, sticky="ew")

        custom_row = ttk.Frame(self.frm_precision)
        custom_row.pack(fill="x", pady=4)
        ttk.Label(custom_row, text="Custom (mm) L x T:").pack(side="left")
        self.var_w_mm = tk.DoubleVar(value=30.0)
        self.var_h_mm = tk.DoubleVar(value=40.0)
        ttk.Entry(custom_row, textvariable=self.var_w_mm, width=6).pack(side="left", padx=4)
        ttk.Label(custom_row, text="x").pack(side="left")
        ttk.Entry(custom_row, textvariable=self.var_h_mm, width=6).pack(side="left", padx=4)
        ttk.Button(custom_row, text="Pakai", command=self._apply_custom_mm).pack(side="left", padx=4)

        self.var_crop_marks = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            self.frm_precision,
            text="Gambar Garis Potong (Crop Marks)",
            variable=self.var_crop_marks,
        ).pack(anchor="w")

        # Panel Mode 2: Auto-Fit Grid
        self.frm_grid = ttk.LabelFrame(right, text="Auto-Fit Grid", padding=6)
        g_row = ttk.Frame(self.frm_grid)
        g_row.pack(fill="x", pady=(0, 4))
        for idx, (label, (r, c)) in enumerate(GRID_PRESETS.items()):
            ttk.Button(
                g_row,
                text=label,
                width=9,
                command=lambda rr=r, cc=c: self._set_grid_preset(rr, cc),
            ).grid(row=idx // 3, column=idx % 3, padx=2, pady=2, sticky="ew")

        rc_row = ttk.Frame(self.frm_grid)
        rc_row.pack(fill="x", pady=4)
        ttk.Label(rc_row, text="Baris:").pack(side="left")
        self.var_grid_rows = tk.IntVar(value=2)
        ttk.Spinbox(rc_row, from_=1, to=10, textvariable=self.var_grid_rows, width=4).pack(side="left", padx=4)
        ttk.Label(rc_row, text="Kolom:").pack(side="left")
        self.var_grid_cols = tk.IntVar(value=2)
        ttk.Spinbox(rc_row, from_=1, to=10, textvariable=self.var_grid_cols, width=4).pack(side="left", padx=4)

        mg_row = ttk.Frame(self.frm_grid)
        mg_row.pack(fill="x", pady=2)
        ttk.Label(mg_row, text="Margin Kertas (mm):").pack(side="left")
        self.var_grid_margin = tk.DoubleVar(value=float(self.app.config_manager.get("grid_default_margin_mm", 20.0)))
        ttk.Spinbox(mg_row, from_=5.0, to=40.0, increment=1.0, textvariable=self.var_grid_margin, width=5).pack(side="right")

        gp_row = ttk.Frame(self.frm_grid)
        gp_row.pack(fill="x", pady=2)
        ttk.Label(gp_row, text="Jarak Antar Gambar (mm):").pack(side="left")
        self.var_grid_gap = tk.DoubleVar(value=float(self.app.config_manager.get("grid_default_gap_mm", 8.0)))
        ttk.Spinbox(gp_row, from_=0.0, to=20.0, increment=1.0, textvariable=self.var_grid_gap, width=5).pack(side="right")

        ttk.Button(
            self.frm_grid,
            text="Mode Hemat Tinta (1-Klik: Margin 25mm, Gap 10mm, +10% Terang)",
            command=self._apply_ink_saver,
        ).pack(fill="x", pady=(6, 0))

        # Summary & Print Actions
        self.lbl_summary = ttk.Label(right, text="Belum ada foto dimuat.", foreground="#333333")
        self.lbl_summary.pack(fill="x", pady=6)

        act_row = ttk.Frame(right)
        act_row.pack(fill="x", pady=(4, 0))
        ttk.Button(act_row, text="Simpan PDF (300 DPI)", command=self._save_pdf).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(act_row, text="Print ke Printer Warna", command=self._print_color).pack(side="left", fill="x", expand=True)

        self._toggle_mode_panels()

    def _add_slider(self, parent: ttk.Frame, label: str, var: tk.DoubleVar, lo: float, hi: float, row: int) -> None:
        ttk.Label(parent, text=label, width=11).grid(row=row, column=0, sticky="w")
        scale = ttk.Scale(parent, from_=lo, to=hi, variable=var, orient="horizontal", command=lambda _v: self._on_slider_move())
        scale.grid(row=row, column=1, sticky="ew", padx=4)
        parent.columnconfigure(1, weight=1)
        lbl = ttk.Label(parent, text="1.00", width=5)
        lbl.grid(row=row, column=2)
        var.trace_add("write", lambda *_a, v=var, l=lbl: l.configure(text=f"{v.get():.2f}"))

    def _toggle_mode_panels(self) -> None:
        if self.layout_mode_var.get() == "precision":
            self.frm_grid.pack_forget()
            self.frm_precision.pack(fill="x", pady=(0, 6), before=self.lbl_summary)
        else:
            self.frm_precision.pack_forget()
            self.frm_grid.pack(fill="x", pady=(0, 6), before=self.lbl_summary)
        self._update_summary()

    def _browse_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Pilih Foto Pelanggan",
            filetypes=[("Gambar", "*.jpg;*.jpeg;*.png;*.webp;*.bmp"), ("Semua File", "*.*")],
        )
        if paths:
            self.add_files(list(paths))

    def add_files(self, paths: List[str]) -> None:
        added = 0
        for p in paths:
            ext = os.path.splitext(p)[1].lower()
            if ext in VALID_EXTS and os.path.isfile(p):
                self.items.append(PhotoItem(filepath=os.path.abspath(p)))
                added += 1
        if added:
            self._refresh_listbox()
            if self.selected_idx is None:
                self.listbox.selection_set(0)
                self._load_selected(0)
            self._update_summary()
            self.app.set_status(f"Menambahkan {added} foto ke Tab Pas Foto / Grid.")

    def _refresh_listbox(self) -> None:
        self.listbox.delete(0, "end")
        for idx, it in enumerate(self.items):
            name = os.path.basename(it.filepath)
            tag = f"{it.preset_name} ({it.width_mm:.0f}x{it.height_mm:.0f}mm)"
            self.listbox.insert("end", f"{idx + 1}. {name}  |  Qty: {it.qty}  |  {tag}")
        if self.selected_idx is not None and 0 <= self.selected_idx < len(self.items):
            self.listbox.selection_set(self.selected_idx)

    def _remove_selected(self) -> None:
        if self.selected_idx is None or not (0 <= self.selected_idx < len(self.items)):
            return
        self.items.pop(self.selected_idx)
        self._close_preview_src()
        self.selected_idx = None
        self.canvas.clear()
        self._refresh_listbox()
        if self.items:
            self.listbox.selection_set(0)
            self._load_selected(0)
        self._update_summary()

    def _close_preview_src(self) -> None:
        if self._preview_src is not None:
            try:
                self._preview_src.close()
            except Exception:
                pass
            self._preview_src = None

    def _on_select(self, _event) -> None:
        sel = self.listbox.curselection()
        if sel:
            self._load_selected(int(sel[0]))

    def _load_selected(self, idx: int) -> None:
        if not (0 <= idx < len(self.items)):
            return
        self.selected_idx = idx
        item = self.items[idx]
        self.var_qty.set(item.qty)
        self.var_w_mm.set(item.width_mm)
        self.var_h_mm.set(item.height_mm)
        self.var_bright.set(item.brightness)
        self.var_contrast.set(item.contrast)
        self.var_sharp.set(item.sharpness)

        self._close_preview_src()
        try:
            with Image.open(item.filepath) as raw:
                self._preview_src = raw.copy()
        except Exception as exc:
            self.app.set_status(f"Gagal membuka gambar: {exc}")
            return
        self._render_preview()

    def _render_preview(self) -> None:
        if self.selected_idx is None or self._preview_src is None:
            return
        item = self.items[self.selected_idx]
        edited = apply_quick_edit(self._preview_src, item, for_preview=True, max_preview_width=800, apply_crop=False)
        try:
            self.canvas.set_image(edited, crop_norm=item.crop_box)
        finally:
            edited.close()

    def _on_slider_move(self) -> None:
        if self.selected_idx is None:
            return
        item = self.items[self.selected_idx]
        item.brightness = round(float(self.var_bright.get()), 2)
        item.contrast = round(float(self.var_contrast.get()), 2)
        item.sharpness = round(float(self.var_sharp.get()), 2)
        self._render_preview()

    def _reset_sliders(self) -> None:
        if self.selected_idx is None:
            return
        item = self.items[self.selected_idx]
        item.brightness = 1.0
        item.contrast = 1.0
        item.sharpness = 1.0
        item.auto_enhanced = False
        self.var_bright.set(1.0)
        self.var_contrast.set(1.0)
        self.var_sharp.set(1.0)
        self._render_preview()

    def _on_auto_enhance(self) -> None:
        if self.selected_idx is None:
            return
        item = self.items[self.selected_idx]
        auto_enhance_item(item)
        self.var_sharp.set(item.sharpness)
        self._render_preview()
        self.app.set_status("Auto-Enhance diterapkan (autocontrast + sharpness 1.25).")

    def _on_ratio_change(self, _event=None) -> None:
        ratio = CROP_RATIOS.get(self.ratio_var.get())
        self.canvas.set_aspect_ratio(ratio)

    def _apply_ratio_crop(self) -> None:
        if self.selected_idx is None or self._preview_src is None:
            return
        ratio = CROP_RATIOS.get(self.ratio_var.get())
        self.canvas.set_aspect_ratio(ratio)
        item = self.items[self.selected_idx]
        item.crop_box = compute_aspect_crop(self._preview_src.width, self._preview_src.height, ratio)
        self._render_preview()

    def _reset_crop(self) -> None:
        if self.selected_idx is None:
            return
        self.ratio_var.set("Bebas")
        self.canvas.set_aspect_ratio(None)
        self.items[self.selected_idx].crop_box = (0.0, 0.0, 1.0, 1.0)
        self._render_preview()

    def _on_crop_dragged(self, crop_box) -> None:
        if self.selected_idx is None:
            return
        self.items[self.selected_idx].crop_box = crop_box

    def _sync_item_qty(self) -> None:
        if self.selected_idx is None:
            return
        try:
            qty = max(1, int(self.var_qty.get()))
        except Exception:
            return
        self.items[self.selected_idx].qty = qty
        self._refresh_listbox()
        self._update_summary()

    def _apply_qty_all(self) -> None:
        try:
            qty = max(1, int(self.var_qty.get()))
        except Exception:
            return
        for it in self.items:
            it.qty = qty
        self._refresh_listbox()
        self._update_summary()

    def _set_precision_preset(self, name: str) -> None:
        w, h = PHOTO_PRESETS_MM[name]
        self.var_w_mm.set(w)
        self.var_h_mm.set(h)
        targets = [self.items[self.selected_idx]] if self.selected_idx is not None else self.items
        for it in targets:
            it.width_mm = w
            it.height_mm = h
            it.preset_name = name
        self._refresh_listbox()
        self._update_summary()

    def _apply_custom_mm(self) -> None:
        try:
            w = max(5.0, float(self.var_w_mm.get()))
            h = max(5.0, float(self.var_h_mm.get()))
        except ValueError:
            messagebox.showwarning("Input Salah", "Masukkan angka lebar dan tinggi dalam mm.")
            return
        targets = [self.items[self.selected_idx]] if self.selected_idx is not None else self.items
        for it in targets:
            it.width_mm = w
            it.height_mm = h
            it.preset_name = "Custom"
        self._refresh_listbox()
        self._update_summary()

    def _set_grid_preset(self, rows: int, cols: int) -> None:
        self.var_grid_rows.set(rows)
        self.var_grid_cols.set(cols)
        self._update_summary()

    def _apply_ink_saver(self) -> None:
        m, g = apply_ink_saver_mode(self.items)
        self.var_grid_margin.set(m)
        self.var_grid_gap.set(g)
        if self.selected_idx is not None:
            self.var_bright.set(self.items[self.selected_idx].brightness)
            self._render_preview()
        self.app.set_status("Mode Hemat Tinta aktif: Margin 25mm, Gap 10mm, Brightness +10%.")

    def _build_layout_pages(self):
        paper_mm = self.app.get_paper_mm()
        if self.layout_mode_var.get() == "precision":
            return pack_precision_photos(self.items, paper_mm=paper_mm), bool(self.var_crop_marks.get())
        pages = layout_autofit_grid(
            self.items,
            paper_mm=paper_mm,
            rows=int(self.var_grid_rows.get()),
            cols=int(self.var_grid_cols.get()),
            margin_mm=float(self.var_grid_margin.get()),
            gap_mm=float(self.var_grid_gap.get()),
        )
        return pages, False

    def _update_summary(self) -> None:
        if not self.items:
            self.lbl_summary.configure(text="Belum ada foto dimuat.")
            return
        try:
            pages, _ = self._build_layout_pages()
            total_photos = sum(it.qty for it in self.items)
            self.lbl_summary.configure(
                text=f"Total cetak: {total_photos} foto -> Estimasi {len(pages)} lembar ({self.app.paper_var.get()})"
            )
        except Exception as exc:
            self.lbl_summary.configure(text=f"Info layout: {exc}")

    def _run_render_job(self, target_pdf: str, do_print: bool) -> None:
        if not self.items:
            messagebox.showinfo("Info", "Tambahkan minimal 1 foto terlebih dahulu.")
            return
        paper_mm = self.app.get_paper_mm()
        try:
            pages, crop_marks = self._build_layout_pages()
        except Exception as exc:
            messagebox.showerror("Layout Error", str(exc))
            return

        printer_name = self.app.get_color_printer()
        self.app.set_busy(True, "Merender foto 300 DPI...")

        def worker():
            try:
                render_photo_pages_to_pdf(
                    pages,
                    paper_mm=paper_mm,
                    output_pdf_path=target_pdf,
                    dpi=300,
                    draw_crop_marks=crop_marks,
                )
                if do_print:
                    ok, msg = print_pdf(target_pdf, printer_name, settings="noscale")
                else:
                    ok, msg = True, f"PDF 300 DPI tersimpan: {target_pdf}"
            except Exception as exc:
                ok, msg = False, f"Gagal merender foto: {exc}"

            def finish():
                self.app.set_busy(False, msg)
                if not ok:
                    messagebox.showwarning("Hasil Proses", msg)

            self.app.post_ui(finish)

        threading.Thread(target=worker, daemon=True).start()

    def _save_pdf(self) -> None:
        if not self.items:
            messagebox.showinfo("Info", "Tambahkan minimal 1 foto terlebih dahulu.")
            return
        out = filedialog.asksaveasfilename(
            title="Simpan PDF Foto 300 DPI",
            defaultextension=".pdf",
            initialfile="photo_output.pdf",
            filetypes=[("PDF File", "*.pdf")],
        )
        if out:
            self._run_render_job(out, do_print=False)

    def _print_color(self) -> None:
        out = os.path.join(get_session_temp_dir(), "photo_output.pdf")
        self._run_render_job(out, do_print=True)

    def get_source_files(self) -> List[str]:
        return [it.filepath for it in self.items]

    def clear_session(self) -> None:
        self._close_preview_src()
        self.items.clear()
        self.selected_idx = None
        self.listbox.delete(0, "end")
        self.canvas.clear()
        self._update_summary()
        gc.collect()

"""Generate realistic demo inputs and optionally run an end-to-end headless demo."""

import os
from typing import Dict

import cv2
import numpy as np
import pymupdf as fitz
from PIL import Image, ImageDraw

from core.doc_cleaner import clean_document_image, four_point_warp, load_bgr_image, save_cleaned_to_pdf
from core.idcard_engine import render_idcard_pdf
from core.image_ops import PhotoItem, auto_enhance_item
from core.layout_engine import layout_autofit_grid, pack_precision_photos, render_photo_pages_to_pdf
from core.paths import get_base_dir
from core.pdf_splitter import apply_duplex_pairing, format_page_ranges, scan_pdf_colors, split_pdf_lossless
from core.ppt_optimizer import analyze_and_optimize_slides


def create_all_samples(target_dir: str = "") -> Dict[str, str]:
    """Create realistic sample input files for all 5 tabs."""
    base = target_dir or os.path.join(get_base_dir(), "demo_samples")
    os.makedirs(base, exist_ok=True)

    # 1. Pas foto (red-background portrait)
    pas_foto = os.path.join(base, "pas_foto_merah.jpg")
    im = Image.new("RGB", (600, 800), (195, 35, 35))
    draw = ImageDraw.Draw(im)
    draw.ellipse((200, 140, 400, 380), fill=(228, 185, 150))  # head
    draw.rectangle((140, 400, 460, 799), fill=(30, 40, 70))    # suit
    im.save(pas_foto, quality=92)
    im.close()

    # 2. Landscape photo for Auto-Fit Grid
    grid_foto = os.path.join(base, "foto_landscape_tugas.jpg")
    im2 = Image.new("RGB", (1280, 720), (45, 110, 175))
    d2 = ImageDraw.Draw(im2)
    d2.rectangle((80, 80, 1200, 640), outline=(255, 255, 255), width=8)
    d2.ellipse((490, 190, 790, 490), fill=(245, 195, 65))
    im2.save(grid_foto, quality=92)
    im2.close()

    # 3. 10-page thesis PDF (pages 2, 5, 6, 9 have color charts/diagrams)
    skripsi_pdf = os.path.join(base, "skripsi_contoh_10hal.pdf")
    doc = fitz.open()
    try:
        for p in range(1, 11):
            pg = doc.new_page(width=595, height=842)
            pg.insert_text((65, 70), f"BAB {((p - 1) // 3) + 1} - Halaman {p}", fontsize=18, color=(0, 0, 0))
            for line in range(12):
                pg.insert_text(
                    (65, 115 + line * 22),
                    f"Paragraf analisis sistem fotokopi baris {line + 1} pada halaman {p}.",
                    fontsize=11,
                    color=(0.1, 0.1, 0.1),
                )
            if p in (2, 5, 6, 9):
                pg.draw_rect(fitz.Rect(90, 420, 480, 700), color=(0.1, 0.3, 0.8), fill=(0.2, 0.65, 0.9))
                pg.draw_circle((285, 560), 65, color=(0.9, 0.15, 0.15), fill=(0.95, 0.45, 0.15))
        doc.save(skripsi_pdf)
    finally:
        doc.close()

    # 4. Skewed & shadowed WhatsApp document photo with red stamp
    wa_doc = os.path.join(base, "dokumen_wa_miring.jpg")
    canvas = np.zeros((640, 820, 3), dtype=np.uint8)
    # Uneven lighting gradient
    grad = np.linspace(100, 215, 820, dtype=np.uint8)
    paper = np.tile(grad, (640, 1))
    canvas[:, :, 0] = paper
    canvas[:, :, 1] = paper
    canvas[:, :, 2] = paper
    cv2.putText(canvas, "SURAT KETERANGAN RESMI", (120, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (25, 25, 25), 3)
    cv2.putText(canvas, "Nama  : Budi Santoso", (120, 230), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (30, 30, 30), 2)
    cv2.putText(canvas, "Status: Disetujui Operator", (120, 280), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (30, 30, 30), 2)
    cv2.circle(canvas, (600, 420), 55, (25, 25, 210), 4)
    cv2.putText(canvas, "LUNAS", (555, 428), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (25, 25, 210), 2)
    cv2.imwrite(wa_doc, canvas)

    # 5. KTP front & back mockups
    ktp_front = os.path.join(base, "ktp_depan.jpg")
    kf = Image.new("RGB", (856, 540), (155, 210, 240))
    dkf = ImageDraw.Draw(kf)
    dkf.rectangle((16, 16, 840, 524), outline=(30, 70, 120), width=4)
    dkf.text((40, 35), "PROVINSI JAWA TENGAH - KTP CONTOH", fill=(10, 20, 50))
    dkf.text((40, 100), "NIK: 3301012345670001", fill=(10, 10, 10))
    dkf.text((40, 140), "Nama: CONTOH PELANGGAN", fill=(10, 10, 10))
    dkf.rectangle((630, 100, 805, 330), fill=(195, 35, 35))
    kf.save(ktp_front, quality=95)
    kf.close()

    ktp_back = os.path.join(base, "ktp_belakang.jpg")
    kb = Image.new("RGB", (856, 540), (230, 238, 245))
    dkb = ImageDraw.Draw(kb)
    dkb.rectangle((16, 16, 840, 524), outline=(80, 90, 110), width=4)
    dkb.text((40, 60), "SISI BELAKANG KARTU CONTOH", fill=(20, 20, 20))
    dkb.text((40, 120), "Berlaku Seumur Hidup", fill=(20, 20, 20))
    kb.save(ktp_back, quality=95)
    kb.close()

    # 6. 6-slide PPT PDF (slides 1, 3, 5 dark navy; 2, 4, 6 white)
    ppt_pdf = os.path.join(base, "slide_kuliah_6hal.pdf")
    pdoc = fitz.open()
    try:
        for idx in range(1, 7):
            spg = pdoc.new_page(width=720, height=405)
            if idx in (1, 3, 5):
                spg.draw_rect(spg.rect, fill=(0.08, 0.11, 0.20))
                spg.insert_text((50, 90), f"Slide Gelap #{idx} (Hemat Toner)", fontsize=24, color=(1, 1, 1))
                spg.insert_text((50, 150), "Teks putih di atas background gelap akan dibalik.", fontsize=14, color=(0.85, 0.92, 1))
            else:
                spg.draw_rect(spg.rect, fill=(0.98, 0.98, 0.98))
                spg.insert_text((50, 90), f"Slide Terang #{idx}", fontsize=24, color=(0.1, 0.1, 0.1))
                spg.insert_text((50, 150), "Slide terang tetap dipertahankan apa adanya.", fontsize=14, color=(0.2, 0.2, 0.2))
        pdoc.save(ppt_pdf)
    finally:
        pdoc.close()

    return {
        "pas_foto": pas_foto,
        "grid_foto": grid_foto,
        "skripsi_pdf": skripsi_pdf,
        "wa_doc": wa_doc,
        "ktp_front": ktp_front,
        "ktp_back": ktp_back,
        "ppt_pdf": ppt_pdf,
    }


def run_headless_demo() -> Dict[str, str]:
    """Run all 5 pipelines end-to-end and write verified output PDFs into demo_output/."""
    samples = create_all_samples()
    out_dir = os.path.join(get_base_dir(), "demo_output")
    os.makedirs(out_dir, exist_ok=True)
    paper_a4 = (210.0, 297.0)

    # Tab 1a: Pas foto 3x4 (x6) + 4x6 (x4)
    it_3x4 = auto_enhance_item(PhotoItem(filepath=samples["pas_foto"], qty=6, width_mm=30.0, height_mm=40.0, preset_name="3x4"))
    it_4x6 = PhotoItem(filepath=samples["pas_foto"], qty=4, width_mm=40.0, height_mm=60.0, preset_name="4x6")
    pages_prec = pack_precision_photos([it_3x4, it_4x6], paper_mm=paper_a4)
    out_pasfoto = os.path.join(out_dir, "demo_tab1_pasfoto_300dpi.pdf")
    render_photo_pages_to_pdf(pages_prec, paper_a4, out_pasfoto, dpi=300, draw_crop_marks=True)

    # Tab 1b: Auto-Fit Grid 4 (2x2) with auto-rotate
    it_grid = PhotoItem(filepath=samples["grid_foto"], qty=4)
    pages_grid = layout_autofit_grid([it_grid], paper_mm=paper_a4, rows=2, cols=2, margin_mm=20.0, gap_mm=8.0)
    out_grid = os.path.join(out_dir, "demo_tab1_autofit_grid.pdf")
    render_photo_pages_to_pdf(pages_grid, paper_a4, out_grid, dpi=300, draw_crop_marks=False)

    # Tab 2: Split Skripsi + Duplex pairing
    scan = scan_pdf_colors(samples["skripsi_pdf"], chroma_threshold=25, area_threshold_pct=0.5)
    color_pages = [r.page_num for r in scan if r.is_color]
    paired = apply_duplex_pairing(color_pages, total_pages=len(scan))
    out_warna = os.path.join(out_dir, "demo_tab2_skripsi_warna.pdf")
    out_bw = os.path.join(out_dir, "demo_tab2_skripsi_bw.pdf")
    c_cnt, bw_cnt = split_pdf_lossless(samples["skripsi_pdf"], paired, out_warna, out_bw)

    # Tab 3: Magic Clean WA
    bgr = load_bgr_image(samples["wa_doc"])
    h, w = bgr.shape[:2]
    pts = np.array([[40, 40], [w - 40, 40], [w - 40, h - 40], [40, h - 40]], dtype=np.float32)
    warped = four_point_warp(bgr, pts)
    cleaned = clean_document_image(warped, keep_color=True, contrast_strength=1.2, denoise=True)
    out_clean = os.path.join(out_dir, "demo_tab3_magic_clean.pdf")
    save_cleaned_to_pdf(cleaned, paper_a4, out_clean)

    # Tab 4: KTP 85.6 x 54.0 mm
    out_ktp = os.path.join(out_dir, "demo_tab4_ktp_pair.pdf")
    with Image.open(samples["ktp_front"]) as f_im, Image.open(samples["ktp_back"]) as b_im:
        render_idcard_pdf(f_im, b_im, paper_a4, out_ktp, mode="pair", draw_crop_marks=True)

    # Tab 5: PPT 4-Up + Dark Slide Inversion
    out_ppt = os.path.join(out_dir, "demo_tab5_ppt_4up.pdf")
    ppt_summary = analyze_and_optimize_slides(samples["ppt_pdf"], out_ppt, paper_a4, n_up=4, invert_dark=True)

    return {
        "pasfoto_pdf": out_pasfoto,
        "grid_pdf": out_grid,
        "skripsi_warna_pdf": out_warna,
        "skripsi_bw_pdf": out_bw,
        "skripsi_collation": format_page_ranges(paired),
        "skripsi_counts": f"{c_cnt} warna / {bw_cnt} bw (duplex paired)",
        "clean_pdf": out_clean,
        "ktp_pdf": out_ktp,
        "ppt_pdf": out_ppt,
        "ppt_inverted": str(ppt_summary["inverted_slides"]),
    }


if __name__ == "__main__":
    res = run_headless_demo()
    for k, v in res.items():
        print(f"{k}: {v}")

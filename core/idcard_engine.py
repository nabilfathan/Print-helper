"""Precision ISO/IEC 7810 ID-1 (85.6 x 54.0 mm) KTP/SIM/NPWP layout engine."""

import gc
import io
import os
from typing import List, Optional, Tuple

from PIL import Image, ImageOps

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore

from core.layout_engine import _draw_crop_marks, mm_to_pt, mm_to_px

ID_CARD_W_MM = 85.6
ID_CARD_H_MM = 54.0


def _prepare_card_bytes(
    img: Image.Image,
    target_w_px: int,
    target_h_px: int,
    grayscale: bool,
) -> bytes:
    """Resize and encode one ID card side at high DPI without mutating caller image."""
    resampling = getattr(Image, "Resampling", Image).LANCZOS
    work = ImageOps.exif_transpose(img)
    if grayscale:
        work = work.convert("L").convert("RGB")
    elif work.mode != "RGB":
        work = work.convert("RGB")
    else:
        work = work.copy()

    try:
        # Auto-rotate portrait card photo if clearly vertical vs horizontal card dimensions
        if (work.height > work.width) != (target_h_px > target_w_px):
            rotated = work.rotate(90, expand=True)
            work.close()
            work = rotated
        resized = work.resize((target_w_px, target_h_px), resampling)
        buf = io.BytesIO()
        try:
            resized.save(buf, format="PNG")
            return buf.getvalue()
        finally:
            resized.close()
    finally:
        work.close()


def render_idcard_pdf(
    front_img: Optional[Image.Image],
    back_img: Optional[Image.Image],
    paper_mm: Tuple[float, float],
    output_pdf_path: str,
    mode: str = "pair",
    copies: int = 2,
    card_w_mm: float = ID_CARD_W_MM,
    card_h_mm: float = ID_CARD_H_MM,
    grayscale: bool = False,
    draw_crop_marks: bool = True,
    dpi: int = 300,
) -> str:
    """Render KTP/SIM front/back in exact physical mm onto A4/F4 PDF."""
    if front_img is None and back_img is None:
        raise ValueError("Masukkan minimal satu sisi kartu (Depan atau Belakang).")

    os.makedirs(os.path.dirname(os.path.abspath(output_pdf_path)), exist_ok=True)
    paper_w_mm, paper_h_mm = paper_mm
    card_w_mm = max(20.0, float(card_w_mm))
    card_h_mm = max(15.0, float(card_h_mm))
    target_w_px = max(1, mm_to_px(card_w_mm, dpi=dpi))
    target_h_px = max(1, mm_to_px(card_h_mm, dpi=dpi))

    front_bytes = _prepare_card_bytes(front_img, target_w_px, target_h_px, grayscale) if front_img else None
    back_bytes = _prepare_card_bytes(back_img, target_w_px, target_h_px, grayscale) if back_img else None

    slots: List[Tuple[bytes, float, float]] = []
    if mode == "pair":
        margin_top_mm = 15.0
        gap_mm = 8.0
        x_mm = (paper_w_mm - card_w_mm) * 0.5
        y_mm = margin_top_mm
        if front_bytes is not None:
            slots.append((front_bytes, x_mm, y_mm))
            y_mm += card_h_mm + gap_mm
        if back_bytes is not None:
            slots.append((back_bytes, x_mm, y_mm))
    else:
        # Bulk duplication: build sequence of card bytes up to requested copies (or pairs)
        copies = max(1, int(copies))
        card_sequence: List[bytes] = []
        if front_bytes is not None and back_bytes is not None:
            # Put front/back side-by-side per copy when both exist
            for _ in range(copies):
                card_sequence.append(front_bytes)
                card_sequence.append(back_bytes)
        else:
            only_bytes = front_bytes if front_bytes is not None else back_bytes
            assert only_bytes is not None
            card_sequence = [only_bytes] * copies

        margin_mm = 12.0
        gap_x_mm = 8.0
        gap_y_mm = 8.0
        cols = 2 if (2 * card_w_mm + gap_x_mm + 2 * margin_mm) <= paper_w_mm + 1e-6 else 1
        rows_per_page = max(1, int((paper_h_mm - 2 * margin_mm + gap_y_mm) // (card_h_mm + gap_y_mm)))
        total_w = cols * card_w_mm + (cols - 1) * gap_x_mm
        start_x = (paper_w_mm - total_w) * 0.5

        # Group into pages
        per_page = cols * rows_per_page
        doc = fitz.open()
        try:
            for start in range(0, len(card_sequence), per_page):
                chunk = card_sequence[start : start + per_page]
                page = doc.new_page(width=mm_to_pt(paper_w_mm), height=mm_to_pt(paper_h_mm))
                for idx, img_bytes in enumerate(chunk):
                    r = idx // cols
                    c = idx % cols
                    x_mm = start_x + c * (card_w_mm + gap_x_mm)
                    y_mm = margin_mm + r * (card_h_mm + gap_y_mm)
                    x_pt = mm_to_pt(x_mm)
                    y_pt = mm_to_pt(y_mm)
                    w_pt = mm_to_pt(card_w_mm)
                    h_pt = mm_to_pt(card_h_mm)
                    page.insert_image(fitz.Rect(x_pt, y_pt, x_pt + w_pt, y_pt + h_pt), stream=img_bytes)
                    if draw_crop_marks:
                        _draw_crop_marks(page, x_pt, y_pt, w_pt, h_pt)
            doc.save(output_pdf_path, deflate=True)
            return output_pdf_path
        finally:
            doc.close()
            gc.collect()

    doc = fitz.open()
    try:
        page = doc.new_page(width=mm_to_pt(paper_w_mm), height=mm_to_pt(paper_h_mm))
        for img_bytes, x_mm, y_mm in slots:
            x_pt = mm_to_pt(x_mm)
            y_pt = mm_to_pt(y_mm)
            w_pt = mm_to_pt(card_w_mm)
            h_pt = mm_to_pt(card_h_mm)
            page.insert_image(fitz.Rect(x_pt, y_pt, x_pt + w_pt, y_pt + h_pt), stream=img_bytes)
            if draw_crop_marks:
                _draw_crop_marks(page, x_pt, y_pt, w_pt, h_pt)
        doc.save(output_pdf_path, deflate=True)
        return output_pdf_path
    finally:
        doc.close()
        gc.collect()

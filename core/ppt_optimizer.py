"""Dark slide detection/inversion and N-Up composition for student PPT printing."""

import gc
import io
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore

from core.layout_engine import mm_to_pt

NUP_LAYOUTS: Dict[int, Tuple[int, int]] = {
    1: (1, 1),
    2: (2, 1),  # 2 rows x 1 col in portrait, or auto-swapped in landscape
    4: (2, 2),
    6: (3, 2),
}


def convert_pptx_to_pdf(pptx_path: str, out_pdf_path: str) -> str:
    """Convert .pptx/.ppt to PDF via PowerPoint COM Automation if available."""
    if not os.path.isfile(pptx_path):
        raise FileNotFoundError(f"File PowerPoint tidak ditemukan: {pptx_path}")

    try:
        import pythoncom
        import win32com.client
    except ImportError as exc:
        raise RuntimeError(
            "pywin32 tidak tersedia. Harap Save As PDF dari PowerPoint terlebih dulu."
        ) from exc

    abs_in = os.path.abspath(pptx_path)
    abs_out = os.path.abspath(out_pdf_path)
    os.makedirs(os.path.dirname(abs_out), exist_ok=True)

    pythoncom.CoInitialize()
    ppt_app = None
    pres = None
    try:
        try:
            ppt_app = win32com.client.DispatchEx("PowerPoint.Application")
        except Exception as exc:
            raise RuntimeError(
                "Microsoft PowerPoint tidak terpasang. Harap ekspor slide ke PDF (Save As PDF) terlebih dulu."
            ) from exc

        pres = ppt_app.Presentations.Open(abs_in, ReadOnly=True, WithWindow=False)
        # 32 -> ppSaveAsPDF
        pres.SaveAs(abs_out, 32)
        return abs_out
    finally:
        if pres is not None:
            try:
                pres.Close()
            except Exception:
                pass
        if ppt_app is not None:
            try:
                ppt_app.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()


def _choose_orientation_and_grid(
    paper_mm: Tuple[float, float],
    n_up: int,
    slide_aspect: float,
    margin_mm: float,
    gap_mm: float,
) -> Tuple[float, float, int, int, str]:
    """Choose Portrait vs Landscape orientation and (rows, cols) that maximizes slide area."""
    pw, ph = paper_mm
    base_rows, base_cols = NUP_LAYOUTS.get(n_up, (2, 2))
    candidates = [
        ("Portrait", pw, ph, base_rows, base_cols),
        ("Landscape", ph, pw, base_cols, base_rows),
    ]
    if base_rows != base_cols:
        candidates.append(("Portrait", pw, ph, base_cols, base_rows))
        candidates.append(("Landscape", ph, pw, base_rows, base_cols))

    best = None
    best_area = -1.0
    for orient, w_mm, h_mm, r, c in candidates:
        slot_w = max(5.0, (w_mm - 2.0 * margin_mm - (c - 1) * gap_mm) / c)
        slot_h = max(5.0, (h_mm - 2.0 * margin_mm - (r - 1) * gap_mm) / r)
        # Slide drawn area when proportionally fitted
        if slot_w / slot_h > slide_aspect:
            draw_h = slot_h
            draw_w = draw_h * slide_aspect
        else:
            draw_w = slot_w
            draw_h = draw_w / max(0.05, slide_aspect)
        area = draw_w * draw_h
        if area > best_area:
            best_area = area
            best = (w_mm, h_mm, r, c, orient)

    assert best is not None
    return best


def analyze_and_optimize_slides(
    src_pdf: str,
    out_pdf_path: str,
    paper_mm: Tuple[float, float],
    n_up: int = 4,
    invert_dark: bool = True,
    dark_luma_threshold: float = 110.0,
    draw_border: bool = True,
    margin_mm: float = 10.0,
    gap_mm: float = 6.0,
    dpi: int = 200,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> Dict[str, Any]:
    """Invert dark slides (if enabled) and compose N-Up PDF with exact paper dimensions."""
    if not os.path.isfile(src_pdf):
        raise FileNotFoundError(f"File PDF slide tidak ditemukan: {src_pdf}")

    os.makedirs(os.path.dirname(os.path.abspath(out_pdf_path)), exist_ok=True)
    src_doc = fitz.open(src_pdf)
    out_doc = fitz.open()
    inverted_slides: List[int] = []

    try:
        total = len(src_doc)
        if total == 0:
            raise ValueError("PDF slide kosong (0 halaman).")

        first_rect = src_doc[0].rect
        slide_aspect = first_rect.width / max(1.0, first_rect.height)
        page_w_mm, page_h_mm, rows, cols, orientation = _choose_orientation_and_grid(
            paper_mm, n_up, slide_aspect, margin_mm, gap_mm
        )
        slot_w_mm = max(5.0, (page_w_mm - 2.0 * margin_mm - (cols - 1) * gap_mm) / cols)
        slot_h_mm = max(5.0, (page_h_mm - 2.0 * margin_mm - (rows - 1) * gap_mm) / rows)
        per_page = rows * cols

        current_out_page = None
        for idx in range(total):
            slot_idx = idx % per_page
            if slot_idx == 0:
                current_out_page = out_doc.new_page(
                    width=mm_to_pt(page_w_mm),
                    height=mm_to_pt(page_h_mm),
                )

            assert current_out_page is not None
            page = src_doc[idx]
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)

            gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
            mean_luma = float(np.mean(gray))
            if invert_dark and mean_luma < dark_luma_threshold:
                arr = 255 - arr
                inverted_slides.append(idx + 1)

            pil_img = Image.fromarray(arr)
            buf = io.BytesIO()
            try:
                pil_img.save(buf, format="JPEG", quality=92, subsampling=0)
            finally:
                pil_img.close()

            r = slot_idx // cols
            c = slot_idx % cols
            sx_mm = margin_mm + c * (slot_w_mm + gap_mm)
            sy_mm = margin_mm + r * (slot_h_mm + gap_mm)

            img_aspect = pix.width / max(1.0, float(pix.height))
            if slot_w_mm / slot_h_mm > img_aspect:
                draw_h_mm = slot_h_mm
                draw_w_mm = draw_h_mm * img_aspect
            else:
                draw_w_mm = slot_w_mm
                draw_h_mm = draw_w_mm / max(0.05, img_aspect)

            dx_mm = sx_mm + (slot_w_mm - draw_w_mm) * 0.5
            dy_mm = sy_mm + (slot_h_mm - draw_h_mm) * 0.5

            rect = fitz.Rect(
                mm_to_pt(dx_mm),
                mm_to_pt(dy_mm),
                mm_to_pt(dx_mm + draw_w_mm),
                mm_to_pt(dy_mm + draw_h_mm),
            )
            current_out_page.insert_image(rect, stream=buf.getvalue())
            if draw_border:
                current_out_page.draw_rect(rect, color=(0.55, 0.55, 0.55), width=0.6)

            if progress_cb is not None:
                progress_cb(idx + 1, total)

        out_doc.save(out_pdf_path, deflate=True)
        return {
            "total_slides": total,
            "inverted_slides": inverted_slides,
            "output_pages": len(out_doc),
            "orientation": orientation,
            "output_pdf": out_pdf_path,
        }
    finally:
        src_doc.close()
        out_doc.close()
        gc.collect()

"""Precision shelf bin-packing, Auto-Fit Grid layout, and 300 DPI PDF renderer."""

import gc
import io
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageOps

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore

from core.image_ops import PhotoItem, apply_quick_edit

PHOTO_PRESETS_MM: Dict[str, Tuple[float, float]] = {
    "2x3": (20.0, 30.0),
    "3x4": (30.0, 40.0),
    "4x6": (40.0, 60.0),
    "2R": (60.0, 90.0),
    "3R": (89.0, 127.0),
    "4R": (102.0, 152.0),
}

GRID_PRESETS: Dict[str, Tuple[int, int]] = {
    "2 (1x2)": (2, 1),
    "4 (2x2)": (2, 2),
    "6 (2x3)": (3, 2),
    "8 (2x4)": (4, 2),
    "9 (3x3)": (3, 3),
}


@dataclass
class PlacedPhoto:
    """A single photo placement on a paper page in millimeters."""

    item: PhotoItem
    x_mm: float
    y_mm: float
    w_mm: float
    h_mm: float
    rotate_90: bool = False


def mm_to_px(mm: float, dpi: int = 300) -> int:
    """Convert millimeters to integer pixels at the given DPI."""
    return int(round((mm / 25.4) * dpi))


def mm_to_pt(mm: float) -> float:
    """Convert millimeters to PDF points (72 points per inch)."""
    return (mm / 25.4) * 72.0


def pack_precision_photos(
    items: List[PhotoItem],
    paper_mm: Tuple[float, float],
    safe_margin_mm: float = 5.0,
    gap_mm: float = 3.0,
) -> List[List[PlacedPhoto]]:
    """Pack precision-sized photos onto paper pages using shelf/row bin-packing."""
    paper_w, paper_h = paper_mm
    usable_w = max(10.0, paper_w - 2.0 * safe_margin_mm)
    usable_h = max(10.0, paper_h - 2.0 * safe_margin_mm)

    expanded: List[Tuple[PhotoItem, float, float]] = []
    for item in items:
        qty = max(0, int(item.qty))
        if qty == 0:
            continue
        w_mm = max(5.0, float(item.width_mm))
        h_mm = max(5.0, float(item.height_mm))
        # Clamp oversized single item proportionally to fit printable paper area
        if w_mm > usable_w or h_mm > usable_h:
            scale = min(usable_w / w_mm, usable_h / h_mm)
            w_mm *= scale
            h_mm *= scale
        for _ in range(qty):
            expanded.append((item, w_mm, h_mm))

    if not expanded:
        return []

    # Tallest first for shelf packing efficiency
    expanded.sort(key=lambda entry: (entry[2], entry[1]), reverse=True)

    pages: List[List[PlacedPhoto]] = []
    current_page: List[PlacedPhoto] = []
    cursor_x = safe_margin_mm
    cursor_y = safe_margin_mm
    row_height = 0.0
    max_x = paper_w - safe_margin_mm
    max_y = paper_h - safe_margin_mm

    for item, w_mm, h_mm in expanded:
        # Check horizontal fit on current row
        if current_page and (cursor_x + w_mm > max_x + 1e-6):
            cursor_x = safe_margin_mm
            cursor_y += row_height + gap_mm
            row_height = 0.0

        # Check vertical fit on current page
        if cursor_y + h_mm > max_y + 1e-6:
            if current_page:
                pages.append(current_page)
            current_page = []
            cursor_x = safe_margin_mm
            cursor_y = safe_margin_mm
            row_height = 0.0

        current_page.append(
            PlacedPhoto(
                item=item,
                x_mm=cursor_x,
                y_mm=cursor_y,
                w_mm=w_mm,
                h_mm=h_mm,
                rotate_90=False,
            )
        )
        cursor_x += w_mm + gap_mm
        if h_mm > row_height:
            row_height = h_mm

    if current_page:
        pages.append(current_page)
    return pages


def _cropped_dimensions(item: PhotoItem) -> Tuple[int, int]:
    """Read image dimensions after EXIF transpose and crop_box without keeping full image in RAM."""
    with Image.open(item.filepath) as raw:
        transposed = ImageOps.exif_transpose(raw)
        w, h = transposed.size
        if transposed is not raw:
            transposed.close()
    x1, y1, x2, y2 = item.crop_box
    cw = max(1, int(round((x2 - x1) * w)))
    ch = max(1, int(round((y2 - y1) * h)))
    return cw, ch


def layout_autofit_grid(
    items: List[PhotoItem],
    paper_mm: Tuple[float, float],
    rows: int,
    cols: int,
    margin_mm: float = 20.0,
    gap_mm: float = 8.0,
) -> List[List[PlacedPhoto]]:
    """Arrange photos into an Auto-Fit Grid with smart 90-deg rotation and pagination."""
    rows = max(1, int(rows))
    cols = max(1, int(cols))
    paper_w, paper_h = paper_mm
    margin_mm = max(0.0, float(margin_mm))
    gap_mm = max(0.0, float(gap_mm))

    slot_w = max(5.0, (paper_w - 2.0 * margin_mm - (cols - 1) * gap_mm) / cols)
    slot_h = max(5.0, (paper_h - 2.0 * margin_mm - (rows - 1) * gap_mm) / rows)

    expanded: List[PhotoItem] = []
    for item in items:
        for _ in range(max(0, int(item.qty))):
            expanded.append(item)

    if not expanded:
        return []

    dim_cache: Dict[str, Tuple[int, int]] = {}
    per_page = rows * cols
    pages: List[List[PlacedPhoto]] = []

    for start in range(0, len(expanded), per_page):
        chunk = expanded[start : start + per_page]
        page_placements: List[PlacedPhoto] = []
        for idx, item in enumerate(chunk):
            r = idx // cols
            c = idx % cols
            slot_x = margin_mm + c * (slot_w + gap_mm)
            slot_y = margin_mm + r * (slot_h + gap_mm)

            cache_key = f"{item.filepath}|{item.crop_box}"
            if cache_key not in dim_cache:
                dim_cache[cache_key] = _cropped_dimensions(item)
            img_w, img_h = dim_cache[cache_key]

            rotate_90 = (img_w > img_h) != (slot_w > slot_h)
            eff_w = img_h if rotate_90 else img_w
            eff_h = img_w if rotate_90 else img_h

            scale = min(slot_w / float(eff_w), slot_h / float(eff_h))
            draw_w = eff_w * scale
            draw_h = eff_h * scale
            draw_x = slot_x + (slot_w - draw_w) * 0.5
            draw_y = slot_y + (slot_h - draw_h) * 0.5

            page_placements.append(
                PlacedPhoto(
                    item=item,
                    x_mm=draw_x,
                    y_mm=draw_y,
                    w_mm=draw_w,
                    h_mm=draw_h,
                    rotate_90=rotate_90,
                )
            )
        pages.append(page_placements)

    return pages


def apply_ink_saver_mode(items: List[PhotoItem]) -> Tuple[float, float]:
    """Apply ink-saver defaults: margin=25mm, gap=10mm, brightness +10% on all items."""
    for item in items:
        item.brightness = round(min(2.0, item.brightness + 0.10), 2)
    return 25.0, 10.0


def _draw_crop_marks(page: "fitz.Page", x_pt: float, y_pt: float, w_pt: float, h_pt: float) -> None:
    """Draw thin #888888 corner crop marks around a placed photo."""
    tick = 8.0
    color = (0.533, 0.533, 0.533)
    shape = page.new_shape()
    # Top-left
    shape.draw_line((x_pt - tick, y_pt), (x_pt + 2.0, y_pt))
    shape.draw_line((x_pt, y_pt - tick), (x_pt, y_pt + 2.0))
    # Top-right
    shape.draw_line((x_pt + w_pt - 2.0, y_pt), (x_pt + w_pt + tick, y_pt))
    shape.draw_line((x_pt + w_pt, y_pt - tick), (x_pt + w_pt, y_pt + 2.0))
    # Bottom-left
    shape.draw_line((x_pt - tick, y_pt + h_pt), (x_pt + 2.0, y_pt + h_pt))
    shape.draw_line((x_pt, y_pt + h_pt - 2.0), (x_pt, y_pt + h_pt + tick))
    # Bottom-right
    shape.draw_line((x_pt + w_pt - 2.0, y_pt + h_pt), (x_pt + w_pt + tick, y_pt + h_pt))
    shape.draw_line((x_pt + w_pt, y_pt + h_pt - 2.0), (x_pt + w_pt, y_pt + h_pt + tick))
    shape.finish(color=color, width=0.6)
    shape.commit()


def render_photo_pages_to_pdf(
    pages: List[List[PlacedPhoto]],
    paper_mm: Tuple[float, float],
    output_pdf_path: str,
    dpi: int = 300,
    draw_crop_marks: bool = False,
) -> str:
    """Render all placed photo pages at 300 DPI into a PDF with exact paper dimensions."""
    if not pages:
        raise ValueError("Tidak ada foto yang dapat disusun untuk dicetak.")

    os.makedirs(os.path.dirname(os.path.abspath(output_pdf_path)), exist_ok=True)
    paper_w_pt = mm_to_pt(paper_mm[0])
    paper_h_pt = mm_to_pt(paper_mm[1])
    resampling = getattr(Image, "Resampling", Image).LANCZOS

    # Cache rendered PNG bytes per (item_id, target_px, rotate_90) so repeated pas foto qty renders once
    encoded_cache: Dict[Tuple[int, int, int, bool], bytes] = {}
    doc = fitz.open()
    try:
        for page_items in pages:
            pdf_page = doc.new_page(width=paper_w_pt, height=paper_h_pt)
            for placed in page_items:
                target_w_px = max(1, mm_to_px(placed.w_mm, dpi=dpi))
                target_h_px = max(1, mm_to_px(placed.h_mm, dpi=dpi))
                cache_key = (id(placed.item), target_w_px, target_h_px, placed.rotate_90)

                if cache_key not in encoded_cache:
                    with Image.open(placed.item.filepath) as raw:
                        edited = apply_quick_edit(raw, placed.item, for_preview=False)
                    try:
                        if placed.rotate_90:
                            rotated = edited.rotate(90, expand=True)
                            edited.close()
                            edited = rotated
                        resized = edited.resize((target_w_px, target_h_px), resampling)
                        buf = io.BytesIO()
                        resized.save(buf, format="JPEG", quality=95, subsampling=0)
                        encoded_cache[cache_key] = buf.getvalue()
                        resized.close()
                    finally:
                        edited.close()

                x_pt = mm_to_pt(placed.x_mm)
                y_pt = mm_to_pt(placed.y_mm)
                w_pt = mm_to_pt(placed.w_mm)
                h_pt = mm_to_pt(placed.h_mm)
                rect = fitz.Rect(x_pt, y_pt, x_pt + w_pt, y_pt + h_pt)
                pdf_page.insert_image(rect, stream=encoded_cache[cache_key])

                if draw_crop_marks:
                    _draw_crop_marks(pdf_page, x_pt, y_pt, w_pt, h_pt)

        doc.save(output_pdf_path, deflate=True)
        return output_pdf_path
    finally:
        encoded_cache.clear()
        doc.close()
        gc.collect()

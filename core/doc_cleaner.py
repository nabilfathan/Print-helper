"""4-point perspective crop and illumination-division document whitening."""

import gc
import io
import os
from typing import Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore

from core.layout_engine import mm_to_pt


def load_bgr_image(filepath: str) -> np.ndarray:
    """Load an image file honoring EXIF orientation as an OpenCV BGR ndarray."""
    with Image.open(filepath) as raw:
        fixed = ImageOps.exif_transpose(raw).convert("RGB")
        arr = np.array(fixed)
        fixed.close()
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def order_points(pts: np.ndarray) -> np.ndarray:
    """Order 4 corner points deterministically into [TL, TR, BR, BL]."""
    arr = np.array(pts, dtype=np.float32).reshape(4, 2)
    rect = np.zeros((4, 2), dtype=np.float32)

    s = arr.sum(axis=1)
    rect[0] = arr[np.argmin(s)]  # Top-Left: smallest x+y
    rect[2] = arr[np.argmax(s)]  # Bottom-Right: largest x+y

    diff = np.diff(arr, axis=1).reshape(-1)
    rect[1] = arr[np.argmin(diff)]  # Top-Right: smallest y-x
    rect[3] = arr[np.argmax(diff)]  # Bottom-Left: largest y-x
    return rect


def four_point_warp(bgr_img: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Apply perspective transform using 4 arbitrary corner points."""
    rect = order_points(pts)
    tl, tr, br, bl = rect

    width_a = np.linalg.norm(br - bl)
    width_b = np.linalg.norm(tr - tl)
    max_width = max(1, int(round(max(width_a, width_b))))

    height_a = np.linalg.norm(tr - br)
    height_b = np.linalg.norm(tl - bl)
    max_height = max(1, int(round(max(height_a, height_b))))

    dst = np.array(
        [
            [0, 0],
            [max_width - 1, 0],
            [max_width - 1, max_height - 1],
            [0, max_height - 1],
        ],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(bgr_img, matrix, (max_width, max_height))


def _estimate_bg_kernel(shape: Tuple[int, int]) -> int:
    """Compute an odd Gaussian blur kernel scaled sensibly to image size (around 51)."""
    min_dim = min(shape[0], shape[1])
    k = max(21, min(101, int(min_dim * 0.12)))
    if k < 51 and min_dim >= 200:
        k = 51
    if k % 2 == 0:
        k += 1
    return k


def _apply_text_contrast(channel: np.ndarray, strength: float) -> np.ndarray:
    """Darken faint ink and keep clean paper near 255 using gamma/black-point curve."""
    strength = max(0.5, min(2.5, float(strength)))
    if abs(strength - 1.0) <= 0.02:
        return channel
    # Stretch black point slightly and apply gamma (>1 darkens mid/dark text)
    norm = channel.astype(np.float32) / 255.0
    # Push values >= 0.94 cleanly toward pure white while deepening text
    adjusted = np.power(np.clip(norm, 0.0, 1.0), strength)
    if strength > 1.0:
        boost = (strength - 1.0) * 0.06
        adjusted = np.clip((adjusted - boost) / max(0.2, 1.0 - boost), 0.0, 1.0)
    return (adjusted * 255.0).astype(np.uint8)


def clean_document_image(
    bgr_img: np.ndarray,
    keep_color: bool = False,
    contrast_strength: float = 1.15,
    denoise: bool = False,
) -> np.ndarray:
    """Whiten uneven document backgrounds using illumination division."""
    if bgr_img is None or bgr_img.size == 0:
        raise ValueError("Gambar dokumen kosong.")

    k = _estimate_bg_kernel((bgr_img.shape[0], bgr_img.shape[1]))

    if keep_color:
        channels = cv2.split(bgr_img)
        cleaned_channels = []
        for ch in channels:
            dilated = cv2.dilate(ch, np.ones((7, 7), np.uint8))
            bg = cv2.GaussianBlur(dilated, (k, k), 0)
            bg = np.maximum(bg, 1)
            div = cv2.divide(ch, bg, scale=255)
            div = _apply_text_contrast(div, contrast_strength)
            cleaned_channels.append(div)
        result = cv2.merge(cleaned_channels)
    else:
        gray = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2GRAY)
        dilated = cv2.dilate(gray, np.ones((7, 7), np.uint8))
        bg = cv2.GaussianBlur(dilated, (k, k), 0)
        bg = np.maximum(bg, 1)
        cleaned = cv2.divide(gray, bg, scale=255)
        cleaned = _apply_text_contrast(cleaned, contrast_strength)
        result = cv2.cvtColor(cleaned, cv2.COLOR_GRAY2BGR)

    if denoise:
        result = cv2.medianBlur(result, 3)

    return result


def bgr_to_pil(bgr_img: np.ndarray) -> Image.Image:
    """Convert OpenCV BGR ndarray to RGB PIL Image."""
    rgb = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def save_cleaned_to_pdf(
    bgr_img: np.ndarray,
    paper_mm: Tuple[float, float],
    output_pdf_path: str,
    margin_mm: float = 8.0,
) -> str:
    """Fit a cleaned document image proportionally onto target paper and save PDF."""
    os.makedirs(os.path.dirname(os.path.abspath(output_pdf_path)), exist_ok=True)
    paper_w_mm, paper_h_mm = paper_mm
    usable_w_mm = max(10.0, paper_w_mm - 2.0 * margin_mm)
    usable_h_mm = max(10.0, paper_h_mm - 2.0 * margin_mm)

    h, w = bgr_img.shape[:2]
    scale = min(usable_w_mm / float(w), usable_h_mm / float(h))
    draw_w_mm = w * scale
    draw_h_mm = h * scale
    x_mm = (paper_w_mm - draw_w_mm) * 0.5
    y_mm = (paper_h_mm - draw_h_mm) * 0.5

    pil_img = bgr_to_pil(bgr_img)
    buf = io.BytesIO()
    try:
        pil_img.save(buf, format="PNG")
    finally:
        pil_img.close()

    doc = fitz.open()
    try:
        page = doc.new_page(width=mm_to_pt(paper_w_mm), height=mm_to_pt(paper_h_mm))
        rect = fitz.Rect(
            mm_to_pt(x_mm),
            mm_to_pt(y_mm),
            mm_to_pt(x_mm + draw_w_mm),
            mm_to_pt(y_mm + draw_h_mm),
        )
        page.insert_image(rect, stream=buf.getvalue())
        doc.save(output_pdf_path, deflate=True)
        return output_pdf_path
    finally:
        doc.close()
        gc.collect()

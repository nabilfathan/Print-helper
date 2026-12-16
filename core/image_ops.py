"""Quick Edit photo operations: aspect crop, brightness/contrast/sharpness, auto-enhance."""

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from PIL import Image, ImageEnhance, ImageOps

CROP_RATIOS: Dict[str, Optional[Tuple[float, float]]] = {
    "Bebas": None,
    "2x3": (2.0, 3.0),
    "3x4": (3.0, 4.0),
    "4x6": (4.0, 6.0),
    "3R": (89.0, 127.0),
    "4R": (102.0, 152.0),
}


@dataclass
class PhotoItem:
    """State and Quick Edit parameters for a single photo in Tab 1."""

    filepath: str
    qty: int = 1
    crop_box: Tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    brightness: float = 1.0
    contrast: float = 1.0
    sharpness: float = 1.0
    auto_enhanced: bool = False
    width_mm: float = 30.0
    height_mm: float = 40.0
    preset_name: str = "3x4"


def _resampling_lanczos() -> int:
    resampling = getattr(Image, "Resampling", Image)
    return resampling.LANCZOS


def compute_aspect_crop(
    img_w: int,
    img_h: int,
    ratio: Optional[Tuple[float, float]],
) -> Tuple[float, float, float, float]:
    """Compute a centered normalized crop box matching the given (w, h) ratio."""
    if ratio is None or img_w <= 0 or img_h <= 0:
        return (0.0, 0.0, 1.0, 1.0)

    target_ratio = ratio[0] / float(ratio[1])
    img_ratio = img_w / float(img_h)
    if abs(img_ratio - target_ratio) < 1e-4:
        return (0.0, 0.0, 1.0, 1.0)

    if img_ratio > target_ratio:
        # Image is wider than target: crop left/right
        norm_w = target_ratio / img_ratio
        margin = (1.0 - norm_w) * 0.5
        return (margin, 0.0, 1.0 - margin, 1.0)

    # Image is taller than target: crop top/bottom
    norm_h = img_ratio / target_ratio
    margin = (1.0 - norm_h) * 0.5
    return (0.0, margin, 1.0, 1.0 - margin)


def auto_enhance_item(item: PhotoItem) -> PhotoItem:
    """Enable 1-click Auto-Enhance (autocontrast + mild sharpness 1.25)."""
    item.auto_enhanced = True
    item.sharpness = 1.25
    return item


def apply_quick_edit(
    img: Image.Image,
    item: PhotoItem,
    for_preview: bool = False,
    max_preview_width: int = 800,
    apply_crop: bool = True,
) -> Image.Image:
    """Return a newly processed RGB PIL Image with EXIF fix, crop, and Quick Edit filters."""
    work = ImageOps.exif_transpose(img)
    if work.mode != "RGB":
        work = work.convert("RGB")
    else:
        work = work.copy()

    if apply_crop:
        w, h = work.size
        x1, y1, x2, y2 = item.crop_box
        px1 = max(0, min(w - 1, int(round(x1 * w))))
        py1 = max(0, min(h - 1, int(round(y1 * h))))
        px2 = max(px1 + 1, min(w, int(round(x2 * w))))
        py2 = max(py1 + 1, min(h, int(round(y2 * h))))
        if (px1, py1, px2, py2) != (0, 0, w, h):
            cropped = work.crop((px1, py1, px2, py2))
            work.close()
            work = cropped

    if for_preview and work.width > max_preview_width:
        scale = max_preview_width / float(work.width)
        new_h = max(1, int(round(work.height * scale)))
        resized = work.resize((max_preview_width, new_h), _resampling_lanczos())
        work.close()
        work = resized

    if item.auto_enhanced:
        enhanced = ImageOps.autocontrast(work, cutoff=1)
        work.close()
        work = enhanced

    if abs(item.brightness - 1.0) > 1e-3:
        b_val = max(0.5, min(2.0, float(item.brightness)))
        next_img = ImageEnhance.Brightness(work).enhance(b_val)
        work.close()
        work = next_img

    if abs(item.contrast - 1.0) > 1e-3:
        c_val = max(0.5, min(2.0, float(item.contrast)))
        next_img = ImageEnhance.Contrast(work).enhance(c_val)
        work.close()
        work = next_img

    if abs(item.sharpness - 1.0) > 1e-3:
        s_val = max(0.0, min(3.0, float(item.sharpness)))
        next_img = ImageEnhance.Sharpness(work).enhance(s_val)
        work.close()
        work = next_img

    return work

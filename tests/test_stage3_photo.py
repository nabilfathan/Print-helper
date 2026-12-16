import os
import pymupdf as fitz
from PIL import Image
import pytest


def _make_test_photo(path: str, size=(600, 800), color=(40, 120, 200)) -> str:
    img = Image.new("RGB", size, color)
    img.save(path, format="JPEG")
    img.close()
    return path


def test_mm_to_px_and_mm_to_pt():
    from core.layout_engine import mm_to_px, mm_to_pt

    assert mm_to_px(25.4, dpi=300) == 300
    assert mm_to_px(30.0, dpi=300) == 354
    assert abs(mm_to_pt(25.4) - 72.0) < 1e-6


def test_quick_edit_crop_and_auto_enhance(tmp_path):
    from core.image_ops import PhotoItem, apply_quick_edit, auto_enhance_item, compute_aspect_crop

    p = _make_test_photo(str(tmp_path / "portrait.jpg"), size=(600, 800))
    item = PhotoItem(filepath=p, crop_box=(0.25, 0.25, 0.75, 0.75))
    with Image.open(p) as src:
        edited = apply_quick_edit(src, item)
        assert edited.size == (300, 400)
        edited.close()

    crop_3x4 = compute_aspect_crop(800, 600, (3.0, 4.0))
    x1, y1, x2, y2 = crop_3x4
    cropped_w = (x2 - x1) * 800
    cropped_h = (y2 - y1) * 600
    assert abs((cropped_w / cropped_h) - 0.75) < 0.02

    auto_enhance_item(item)
    assert item.auto_enhanced is True
    assert item.sharpness == pytest.approx(1.25)


def test_precision_bin_packing_mixed_sizes_and_pagination(tmp_path):
    from core.image_ops import PhotoItem
    from core.layout_engine import pack_precision_photos

    p1 = _make_test_photo(str(tmp_path / "p1.jpg"))
    p2 = _make_test_photo(str(tmp_path / "p2.jpg"))
    items = [
        PhotoItem(filepath=p1, qty=10, width_mm=30.0, height_mm=40.0, preset_name="3x4"),
        PhotoItem(filepath=p2, qty=16, width_mm=40.0, height_mm=60.0, preset_name="4x6"),
    ]
    pages = pack_precision_photos(items, paper_mm=(210.0, 297.0), safe_margin_mm=5.0, gap_mm=3.0)
    total_placed = sum(len(pg) for pg in pages)
    assert total_placed == 26
    assert len(pages) >= 1
    # Verify no overlaps and all inside paper bounds
    for pg in pages:
        for i, a in enumerate(pg):
            assert a.x_mm >= 5.0 - 1e-6
            assert a.y_mm >= 5.0 - 1e-6
            assert a.x_mm + a.w_mm <= 210.0 - 5.0 + 1e-6
            assert a.y_mm + a.h_mm <= 297.0 - 5.0 + 1e-6
            for b in pg[i + 1 :]:
                overlap_x = (a.x_mm < b.x_mm + b.w_mm - 1e-6) and (b.x_mm < a.x_mm + a.w_mm - 1e-6)
                overlap_y = (a.y_mm < b.y_mm + b.h_mm - 1e-6) and (b.y_mm < a.y_mm + a.h_mm - 1e-6)
                assert not (overlap_x and overlap_y)


def test_autofit_grid_smart_rotate_and_multipage(tmp_path):
    from core.image_ops import PhotoItem
    from core.layout_engine import layout_autofit_grid

    # Landscape image 1200x600 on A4 2x2 grid (portrait slots) -> should auto-rotate!
    land = _make_test_photo(str(tmp_path / "land.jpg"), size=(1200, 600))
    items = [PhotoItem(filepath=land, qty=5)]

    pages = layout_autofit_grid(
        items,
        paper_mm=(210.0, 297.0),
        rows=2,
        cols=2,
        margin_mm=20.0,
        gap_mm=8.0,
    )
    assert len(pages) == 2
    assert len(pages[0]) == 4
    assert len(pages[1]) == 1
    first = pages[0][0]
    assert first.rotate_90 is True
    # Slot width = (210 - 40 - 8) / 2 = 81 mm; slot height = (297 - 40 - 8) / 2 = 124.5 mm
    # Rotated 1200x600 becomes 600x1200 (1:2 aspect), fitted into 81x124.5 -> height 124.5, width 62.25
    assert first.h_mm == pytest.approx(124.5, abs=0.2)
    assert first.w_mm == pytest.approx(62.25, abs=0.2)


def test_render_photo_pages_to_pdf_exact_a4_dimensions(tmp_path):
    from core.image_ops import PhotoItem
    from core.layout_engine import pack_precision_photos, render_photo_pages_to_pdf, mm_to_pt

    p1 = _make_test_photo(str(tmp_path / "p1.jpg"))
    items = [PhotoItem(filepath=p1, qty=4, width_mm=30.0, height_mm=40.0, preset_name="3x4")]
    pages = pack_precision_photos(items, paper_mm=(210.0, 297.0))
    out_pdf = str(tmp_path / "photo_output.pdf")

    result = render_photo_pages_to_pdf(
        pages,
        paper_mm=(210.0, 297.0),
        output_pdf_path=out_pdf,
        dpi=300,
        draw_crop_marks=True,
    )
    assert result == out_pdf
    assert os.path.isfile(out_pdf)
    with fitz.open(out_pdf) as doc:
        assert len(doc) == 1
        rect = doc[0].rect
        assert rect.width == pytest.approx(mm_to_pt(210.0), abs=0.5)
        assert rect.height == pytest.approx(mm_to_pt(297.0), abs=0.5)

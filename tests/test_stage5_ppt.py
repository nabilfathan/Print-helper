import os
import numpy as np
import pymupdf as fitz
import pytest


def _make_sample_ppt_pdf(path: str) -> None:
    """Create 5 landscape slides: slides 1 and 3 have dark backgrounds; 2, 4, 5 are light."""
    doc = fitz.open()
    try:
        for i in range(1, 6):
            # 16:9 widescreen slide in points
            page = doc.new_page(width=720, height=405)
            if i in (1, 3):
                page.draw_rect(page.rect, fill=(0.08, 0.10, 0.18))
                page.insert_text((60, 120), f"Dark Slide {i}", fontsize=28, color=(1, 1, 1))
            else:
                page.draw_rect(page.rect, fill=(0.98, 0.98, 0.98))
                page.insert_text((60, 120), f"Light Slide {i}", fontsize=28, color=(0.1, 0.1, 0.1))
        doc.save(path)
    finally:
        doc.close()


def test_ppt_optimizer_inverts_dark_slides_and_packs_nup(tmp_path):
    from core.ppt_optimizer import analyze_and_optimize_slides
    from core.layout_engine import mm_to_pt

    src = str(tmp_path / "slides.pdf")
    _make_sample_ppt_pdf(src)
    out = str(tmp_path / "slides_4up.pdf")

    summary = analyze_and_optimize_slides(
        src_pdf=src,
        out_pdf_path=out,
        paper_mm=(210.0, 297.0),
        n_up=4,
        invert_dark=True,
        dark_luma_threshold=110.0,
        draw_border=True,
        dpi=150,
    )
    assert summary["total_slides"] == 5
    assert summary["inverted_slides"] == [1, 3]
    assert summary["output_pages"] == 2
    assert os.path.isfile(out)

    with fitz.open(out) as doc:
        assert len(doc) == 2
        # Auto orientation for 4-up (2x2) 16:9 slides chooses Landscape A4 (297 x 210 mm)
        assert summary["orientation"] == "Landscape"
        assert doc[0].rect.width == pytest.approx(mm_to_pt(297.0), abs=0.5)
        assert doc[0].rect.height == pytest.approx(mm_to_pt(210.0), abs=0.5)

        # Verify inverted slide 1 background is now bright white, not dark!
        pix = doc[0].get_pixmap(dpi=72, alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        # Top-left quadrant holds slide 1
        q1 = arr[20 : pix.height // 2 - 20, 20 : pix.width // 2 - 20]
        assert float(np.mean(q1)) > 200.0

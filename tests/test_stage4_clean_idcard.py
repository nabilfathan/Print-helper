import os
import cv2
import numpy as np
import pymupdf as fitz
from PIL import Image
import pytest


def test_order_points_and_four_point_warp():
    from core.doc_cleaner import order_points, four_point_warp

    # Shuffled corner points (BR, TL, BL, TR)
    pts = np.array([[280, 190], [20, 10], [15, 195], [275, 15]], dtype=np.float32)
    ordered = order_points(pts)
    assert ordered[0].tolist() == [20.0, 10.0]   # TL
    assert ordered[1].tolist() == [275.0, 15.0]  # TR
    assert ordered[2].tolist() == [280.0, 190.0] # BR
    assert ordered[3].tolist() == [15.0, 195.0]  # BL

    img = np.full((220, 320, 3), 200, dtype=np.uint8)
    cv2.rectangle(img, (40, 30), (250, 170), (20, 20, 20), 3)
    warped = four_point_warp(img, pts)
    assert warped.shape[0] > 150
    assert warped.shape[1] > 230


def test_clean_document_illumination_division_removes_shadow():
    from core.doc_cleaner import clean_document_image

    # Create synthetic uneven gray paper (left dark=90, right bright=220) with dark text
    h, w = 240, 320
    gradient = np.linspace(90, 220, w, dtype=np.uint8)
    bg = np.tile(gradient, (h, 1))
    bgr = cv2.cvtColor(bg, cv2.COLOR_GRAY2BGR)
    cv2.putText(bgr, "KARTU KELUARGA", (30, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
    # Red stamp
    cv2.circle(bgr, (250, 180), 22, (20, 20, 210), 3)

    cleaned_bw = clean_document_image(bgr, keep_color=False, contrast_strength=1.2, denoise=True)
    # Background on previously dark left side should now be near white (> 225)
    assert float(np.mean(cleaned_bw[20:50, 10:60])) > 225.0

    cleaned_color = clean_document_image(bgr, keep_color=True, contrast_strength=1.1, denoise=False)
    # Red stamp pixels should retain red dominance (R > B + 50 in BGR means ch2 > ch0 + 50)
    stamp_patch = cleaned_color[156:204, 226:274]
    red_diff = stamp_patch[:, :, 2].astype(int) - stamp_patch[:, :, 0].astype(int)
    assert np.max(red_diff) > 50


def test_idcard_engine_exact_85_6_x_54_0_mm_and_bulk(tmp_path):
    from core.idcard_engine import ID_CARD_W_MM, ID_CARD_H_MM, render_idcard_pdf
    from core.layout_engine import mm_to_pt

    assert ID_CARD_W_MM == 85.6
    assert ID_CARD_H_MM == 54.0

    front = Image.new("RGB", (856, 540), (180, 210, 240))
    back = Image.new("RGB", (856, 540), (220, 220, 220))
    out_pair = str(tmp_path / "ktp_pair.pdf")
    render_idcard_pdf(front, back, paper_mm=(210.0, 297.0), output_pdf_path=out_pair, mode="pair")

    with fitz.open(out_pair) as doc:
        assert len(doc) == 1
        assert doc[0].rect.width == pytest.approx(mm_to_pt(210.0), abs=0.5)
        assert doc[0].rect.height == pytest.approx(mm_to_pt(297.0), abs=0.5)
        imgs = doc[0].get_image_info(xrefs=True)
        assert len(imgs) == 2
        bbox0 = imgs[0]["bbox"]
        w_pt = bbox0[2] - bbox0[0]
        h_pt = bbox0[3] - bbox0[1]
        assert w_pt == pytest.approx(mm_to_pt(85.6), abs=0.6)
        assert h_pt == pytest.approx(mm_to_pt(54.0), abs=0.6)

    out_bulk = str(tmp_path / "ktp_bulk.pdf")
    render_idcard_pdf(
        front,
        None,
        paper_mm=(210.0, 297.0),
        output_pdf_path=out_bulk,
        mode="bulk",
        copies=6,
        grayscale=True,
    )
    with fitz.open(out_bulk) as doc_bulk:
        assert len(doc_bulk) == 1
        assert len(doc_bulk[0].get_image_info(xrefs=True)) == 6
    front.close()
    back.close()

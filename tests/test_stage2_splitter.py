import os
import pymupdf as fitz
import pytest


def _make_sample_skripsi_pdf(path: str) -> None:
    """Create a 6-page PDF: pages 2 and 5 have vivid color graphics; others are B&W text."""
    doc = fitz.open()
    try:
        for page_num in range(1, 7):
            page = doc.new_page(width=595, height=842)
            page.insert_text((72, 72), f"Halaman Skripsi {page_num}", fontsize=16, color=(0, 0, 0))
            if page_num in (2, 5):
                # Draw large colored rectangle (> 5% of page area)
                rect = fitz.Rect(100, 150, 450, 450)
                page.draw_rect(rect, color=(0.9, 0.1, 0.1), fill=(0.1, 0.4, 0.9))
        doc.save(path)
    finally:
        doc.close()


def test_scan_pdf_colors_detects_color_pages(tmp_path):
    from core.pdf_splitter import scan_pdf_colors

    pdf_path = str(tmp_path / "skripsi.pdf")
    _make_sample_skripsi_pdf(pdf_path)

    results = scan_pdf_colors(pdf_path, chroma_threshold=25, area_threshold_pct=0.5)
    assert len(results) == 6
    colored = [r.page_num for r in results if r.is_color]
    assert colored == [2, 5]
    for r in results:
        if r.is_color:
            assert r.thumbnail is not None
            assert r.thumbnail.width <= 110


def test_parse_page_spec_and_format_ranges():
    from core.pdf_splitter import parse_page_spec, format_page_ranges

    assert parse_page_spec("1, 5, 10-12, 5, 99", max_pages=20) == [1, 5, 10, 11, 12]
    assert parse_page_spec("", max_pages=10) == []
    assert parse_page_spec("abc, 3-1", max_pages=10) == [1, 2, 3]

    assert format_page_ranges([1, 2, 3, 14, 22, 45, 46, 47]) == "1-3, 14, 22, 45-47"
    assert format_page_ranges([]) == "-"


def test_duplex_pairing_includes_sheet_partner():
    from core.pdf_splitter import apply_duplex_pairing

    # Sheet pairs: (1,2), (3,4), (5,6), (7,)
    # Page 3 is color -> partner 4 must be included.
    # Page 7 is color on odd total=7 -> no page 8 created.
    paired = apply_duplex_pairing([3, 7], total_pages=7)
    assert paired == [3, 4, 7]

    # Page 2 is color -> partner 1 must be included.
    assert apply_duplex_pairing([2], total_pages=6) == [1, 2]


def test_split_pdf_lossless_outputs_exact_pages(tmp_path):
    from core.pdf_splitter import split_pdf_lossless

    src = str(tmp_path / "skripsi.pdf")
    _make_sample_skripsi_pdf(src)
    out_color = str(tmp_path / "temp_warna.pdf")
    out_bw = str(tmp_path / "temp_bw.pdf")

    c_cnt, bw_cnt = split_pdf_lossless(src, [2, 5], out_color, out_bw)
    assert (c_cnt, bw_cnt) == (2, 4)
    assert os.path.isfile(out_color)
    assert os.path.isfile(out_bw)

    with fitz.open(out_color) as d_c:
        assert len(d_c) == 2
        assert "2" in d_c[0].get_text()
        assert "5" in d_c[1].get_text()

    with fitz.open(out_bw) as d_bw:
        assert len(d_bw) == 4
        assert "1" in d_bw[0].get_text()
        assert "6" in d_bw[3].get_text()


def test_split_pdf_lossless_handles_all_bw_without_empty_pdf(tmp_path):
    from core.pdf_splitter import split_pdf_lossless

    src = str(tmp_path / "skripsi.pdf")
    _make_sample_skripsi_pdf(src)
    out_color = str(tmp_path / "temp_warna.pdf")
    out_bw = str(tmp_path / "temp_bw.pdf")

    c_cnt, bw_cnt = split_pdf_lossless(src, [], out_color, out_bw)
    assert (c_cnt, bw_cnt) == (0, 6)
    assert not os.path.exists(out_color)
    assert os.path.isfile(out_bw)

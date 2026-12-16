"""Word-to-PDF conversion, fast 72 DPI color page detection, duplex pairing, and lossless split."""

import gc
import os
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

import numpy as np
from PIL import Image

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore


@dataclass
class PageScanResult:
    """Scan metadata for a single PDF page (1-indexed)."""

    page_num: int
    color_pct: float
    is_color: bool
    thumbnail: Optional[Image.Image] = None


def convert_word_to_pdf(doc_path: str, out_pdf_path: str) -> str:
    """Convert .doc/.docx to PDF via MS Word COM Automation with strict cleanup."""
    if not os.path.isfile(doc_path):
        raise FileNotFoundError(f"File Word tidak ditemukan: {doc_path}")

    try:
        import pythoncom
        import win32com.client
    except ImportError as exc:
        raise RuntimeError("pywin32 tidak tersedia untuk konversi file Word.") from exc

    abs_in = os.path.abspath(doc_path)
    abs_out = os.path.abspath(out_pdf_path)
    os.makedirs(os.path.dirname(abs_out), exist_ok=True)

    pythoncom.CoInitialize()
    word = None
    doc = None
    try:
        try:
            word = win32com.client.DispatchEx("Word.Application")
        except Exception as exc:
            raise RuntimeError(
                "Microsoft Word tidak terpasang atau gagal dibuka. "
                "Simpan dokumen sebagai PDF terlebih dulu dari Word/LibreOffice."
            ) from exc

        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(abs_in, ReadOnly=True)
        # ExportFormat=17 -> wdExportFormatPDF
        doc.ExportAsFixedFormat(OutputFileName=abs_out, ExportFormat=17)
        return abs_out
    finally:
        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()


def _pixmap_to_thumbnail(pix: "fitz.Pixmap", max_width: int) -> Image.Image:
    """Convert a fitz RGB Pixmap to a small PIL Image thumbnail."""
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if pix.width > max_width:
        ratio = max_width / float(pix.width)
        new_h = max(1, int(round(pix.height * ratio)))
        resampling = getattr(Image, "Resampling", Image)
        img = img.resize((max_width, new_h), resampling.BILINEAR)
    return img


def scan_pdf_colors(
    pdf_path: str,
    chroma_threshold: int = 25,
    area_threshold_pct: float = 0.5,
    thumb_width: int = 110,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> List[PageScanResult]:
    """Scan every PDF page at 72 DPI and classify color vs B&W pages."""
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(f"File PDF tidak ditemukan: {pdf_path}")

    results: List[PageScanResult] = []
    doc = fitz.open(pdf_path)
    try:
        total = len(doc)
        for idx in range(total):
            page = doc[idx]
            pix = page.get_pixmap(dpi=72, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)

            max_c = np.max(arr, axis=2)
            min_c = np.min(arr, axis=2)
            diff = max_c - min_c
            colored_pixels = int(np.count_nonzero((diff > chroma_threshold) & (max_c > 30)))
            total_pixels = max(1, arr.shape[0] * arr.shape[1])
            color_pct = (colored_pixels / float(total_pixels)) * 100.0
            is_color = color_pct >= area_threshold_pct

            thumb = _pixmap_to_thumbnail(pix, thumb_width) if is_color else None
            results.append(
                PageScanResult(
                    page_num=idx + 1,
                    color_pct=round(color_pct, 2),
                    is_color=is_color,
                    thumbnail=thumb,
                )
            )
            if progress_cb is not None:
                progress_cb(idx + 1, total)
    finally:
        doc.close()
        gc.collect()

    return results


def parse_page_spec(spec: str, max_pages: int) -> List[int]:
    """Parse manual page ranges like '1, 5, 10-12' into sorted 1-indexed ints."""
    if not spec or max_pages <= 0:
        return []
    selected = set()
    for part in spec.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            pieces = token.split("-", 1)
            try:
                start = int(pieces[0].strip())
                end = int(pieces[1].strip())
            except ValueError:
                continue
            if start > end:
                start, end = end, start
            for p in range(max(1, start), min(max_pages, end) + 1):
                selected.add(p)
        else:
            try:
                p = int(token)
            except ValueError:
                continue
            if 1 <= p <= max_pages:
                selected.add(p)
    return sorted(selected)


def apply_duplex_pairing(color_pages: List[int], total_pages: int) -> List[int]:
    """Expand color_pages so physical duplex pairs (1,2), (3,4)... stay together."""
    if total_pages <= 0:
        return []
    paired = set()
    for p in color_pages:
        if not (1 <= p <= total_pages):
            continue
        paired.add(p)
        partner = p + 1 if (p % 2 == 1) else p - 1
        if 1 <= partner <= total_pages:
            paired.add(partner)
    return sorted(paired)


def format_page_ranges(pages: List[int]) -> str:
    """Format sorted page list [1,2,3,14,22,45,46,47] -> '1-3, 14, 22, 45-47'."""
    clean = sorted(set(p for p in pages if p >= 1))
    if not clean:
        return "-"
    ranges: List[str] = []
    start = clean[0]
    end = clean[0]
    for p in clean[1:]:
        if p == end + 1:
            end = p
        else:
            ranges.append(str(start) if start == end else f"{start}-{end}")
            start = p
            end = p
    ranges.append(str(start) if start == end else f"{start}-{end}")
    return ", ".join(ranges)


def _insert_page_list(src_doc: "fitz.Document", pages_1idx: List[int], out_path: str) -> int:
    """Write selected 1-indexed pages from src_doc into out_path losslessly."""
    if not pages_1idx:
        if os.path.exists(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass
        return 0

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    out_doc = fitz.open()
    try:
        # Group consecutive runs to keep insert_pdf fast on large thesis PDFs
        runs: List[Tuple[int, int]] = []
        s = pages_1idx[0] - 1
        e = s
        for p in pages_1idx[1:]:
            idx = p - 1
            if idx == e + 1:
                e = idx
            else:
                runs.append((s, e))
                s = idx
                e = idx
        runs.append((s, e))

        for start_idx, end_idx in runs:
            out_doc.insert_pdf(src_doc, from_page=start_idx, to_page=end_idx)
        out_doc.save(out_path, deflate=True, garbage=3)
        return len(pages_1idx)
    finally:
        out_doc.close()


def split_pdf_lossless(
    src_pdf: str,
    color_pages: List[int],
    out_color_pdf: str,
    out_bw_pdf: str,
) -> Tuple[int, int]:
    """Split src_pdf losslessly into color PDF and B&W PDF. Returns (color_count, bw_count)."""
    if not os.path.isfile(src_pdf):
        raise FileNotFoundError(f"File PDF sumber tidak ditemukan: {src_pdf}")

    src_doc = fitz.open(src_pdf)
    try:
        total = len(src_doc)
        color_set = set(p for p in color_pages if 1 <= p <= total)
        sorted_color = sorted(color_set)
        sorted_bw = [p for p in range(1, total + 1) if p not in color_set]

        c_count = _insert_page_list(src_doc, sorted_color, out_color_pdf)
        bw_count = _insert_page_list(src_doc, sorted_bw, out_bw_pdf)
        return c_count, bw_count
    finally:
        src_doc.close()
        gc.collect()

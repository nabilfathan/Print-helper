# FotokopiPrintHelper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build `FotokopiPrintHelper` (Tkinter/ttk native desktop utility + core engines + Win8 32-bit `--onedir` build readiness + interactive demo) across all 5 PRD stages.

**Architecture:** Modular `core/` (pure Python/Pillow/PyMuPDF/OpenCV/NumPy/pywin32 engines, Python 3.8-compatible syntax) + `ui/` (`ttk` native widgets & 5 tabs, background `threading` + `root.after()`), orchestrated by `main.py` with `config.json` and `bin/SumatraPDF.exe`.

**Tech Stack:** Python 3.8+ (dev/demo on 3.13, Win8 build target 3.8.10 32-bit), Tkinter/ttk (`vista`/`winnative`), Pillow, PyMuPDF (`fitz`), OpenCV headless, NumPy, pywin32, optional `tkinterdnd2`, PyInstaller `--onedir`.

## Global Constraints
- Python 3.8-compatible syntax everywhere (`from typing import ...`, no `X | Y` unions, no `match/case`).
- Tkinter + `ttk` native Windows (`vista` with fallback `winnative`), `tkinterdnd2` wrapped in `try...except`.
- Heavy work in `threading.Thread(..., daemon=True)` + `root.after(...)` callbacks; no UI freezes.
- Exact PDF dimensions in points (`mm * 72.0 / 25.4`), `300 DPI` photo render (`mm_to_px`), silent print via `SumatraPDF.exe` with `CREATE_NO_WINDOW`.
- Explicit handle cleanup (`PIL.Image.close()`, `fitz.Document.close()`, `gc.collect()`) + full `session_temp/` purge in Sapu Bersih Sesi.

## Review Focus
1. **Missing `bin/SumatraPDF.exe` or missing/disconnected printer:** Must show clear operator-friendly message and offer saving PDF / preview instead of crashing.
2. **Corrupt/unicode paths, empty files, or Word/PowerPoint not installed (COM error):** Must `CoInitialize`/`CoUninitialize` in `finally`, close COM apps cleanly, and return friendly error messages.
3. **Photo qty=0, image larger than paper, or custom grid/crop edge cases:** Must clamp values, auto-rotate in Auto-Fit Grid, and paginate cleanly without infinite loops.
4. **4-point perspective crop with unordered corners (clockwise/counter-clockwise/random):** Must deterministically order `TL, TR, BR, BL` before `getPerspectiveTransform`.
5. **Duplex pairing odd page count & empty color/BW split:** Must handle odd last page cleanly and skip printing empty `temp_warna.pdf` or `temp_bw.pdf`.

---

### Task 1: Stage 1 — Foundation, Paths, Config, Printer Engine & App Shell
- **Files:** `requirements.txt`, `requirements-dev.txt`, `config.json`, `core/__init__.py`, `core/paths.py`, `core/config_manager.py`, `core/printer.py`, `ui/__init__.py`, `main.py`, `tests/test_stage1_foundation.py`
- **Interfaces:**
  - `core/paths.py`: `get_base_dir() -> str`, `get_resource_path(rel_path: str) -> str`, `get_session_temp_dir() -> str`, `clear_session_temp(extra_files: Optional[List[str]] = None) -> Tuple[int, List[str]]`, `get_sumatra_path() -> Optional[str]`
  - `core/config_manager.py`: `DEFAULT_CONFIG: Dict[str, Any]`, `ConfigManager(config_path: Optional[str] = None)` with `.load()`, `.save()`, `.get(key, default=None)`, `.set(key, value)`, `.get_paper_mm(paper_name: str) -> Tuple[float, float]`
  - `core/printer.py`: `list_printers() -> List[str]`, `build_print_command(sumatra_path: str, printer_name: str, pdf_path: str, settings: str = "noscale") -> List[str]`, `print_pdf(pdf_path: str, printer_name: str, settings: str = "noscale", sumatra_path: Optional[str] = None) -> Tuple[bool, str]`
- **Verification:** `pytest tests/test_stage1_foundation.py -v`

### Task 2: Stage 2 — Auto Split-Print Skripsi (`pdf_splitter.py` & `tab_split.py`)
- **Files:** `core/pdf_splitter.py`, `ui/tab_split.py`, `tests/test_stage2_splitter.py`
- **Interfaces:**
  - `core/pdf_splitter.py`: `PageScanResult`, `convert_word_to_pdf(doc_path: str, out_pdf_path: str) -> str`, `scan_pdf_colors(pdf_path: str, chroma_threshold: int = 25, area_threshold_pct: float = 0.5, thumb_width: int = 110, progress_cb=None) -> List[PageScanResult]`, `parse_page_spec(spec: str, max_pages: int) -> List[int]`, `apply_duplex_pairing(color_pages: List[int], total_pages: int) -> List[int]`, `format_page_ranges(pages: List[int]) -> str`, `split_pdf_lossless(src_pdf: str, color_pages: List[int], out_color_pdf: str, out_bw_pdf: str) -> Tuple[int, int]`
- **Verification:** `pytest tests/test_stage2_splitter.py -v`

### Task 3: Stage 3 — Photo Layout, Auto-Fit Grid, Quick Edit & Canvas Widgets
- **Files:** `core/image_ops.py`, `core/layout_engine.py`, `ui/widgets.py`, `ui/tab_photo.py`, `tests/test_stage3_photo.py`
- **Interfaces:**
  - `core/image_ops.py`: `PhotoItem`, `apply_quick_edit(img: Image.Image, item: PhotoItem, for_preview: bool = False) -> Image.Image`, `auto_enhance_params(item: PhotoItem) -> PhotoItem`, `compute_aspect_crop(img_w: int, img_h: int, ratio: Optional[Tuple[float, float]]) -> Tuple[float, float, float, float]`
  - `core/layout_engine.py`: `mm_to_px(mm: float, dpi: int = 300) -> int`, `mm_to_pt(mm: float) -> float`, `PHOTO_PRESETS_MM`, `GRID_PRESETS`, `pack_precision_photos(...)`, `layout_autofit_grid(...)`, `render_photo_pages_to_pdf(pages, paper_mm, output_pdf_path, dpi=300, draw_crop_marks=False) -> str`
- **Verification:** `pytest tests/test_stage3_photo.py -v`

### Task 4: Stage 4 — Magic Clean WA & Instant ID Card (KTP/SIM)
- **Files:** `core/doc_cleaner.py`, `core/idcard_engine.py`, `ui/tab_clean.py`, `ui/tab_idcard.py`, `tests/test_stage4_clean_idcard.py`
- **Interfaces:**
  - `core/doc_cleaner.py`: `order_points(pts: np.ndarray) -> np.ndarray`, `four_point_warp(bgr_img: np.ndarray, pts: np.ndarray) -> np.ndarray`, `clean_document_image(bgr_img: np.ndarray, keep_color: bool = False, contrast_strength: float = 1.0, denoise: bool = False) -> np.ndarray`, `save_cleaned_to_pdf(bgr_or_rgb: np.ndarray, paper_mm: Tuple[float, float], output_pdf_path: str) -> str`
  - `core/idcard_engine.py`: `ID_CARD_W_MM = 85.6`, `ID_CARD_H_MM = 54.0`, `render_idcard_pdf(front_img: Optional[Image.Image], back_img: Optional[Image.Image], paper_mm: Tuple[float, float], output_pdf_path: str, mode: str = "pair", copies: int = 2, card_w_mm: float = 85.6, card_h_mm: float = 54.0, grayscale: bool = False, draw_crop_marks: bool = True, dpi: int = 300) -> str`
- **Verification:** `pytest tests/test_stage4_clean_idcard.py -v`

### Task 5: Stage 5 — Mode PPT Mahasiswa, Memory Audit, Demo Suite & Win8 Build Packaging
- **Files:** `core/ppt_optimizer.py`, `ui/tab_ppt.py`, `demo/generate_demo_samples.py`, `FotokopiPrintHelper.spec`, `build_win8.bat`, `bin/README.txt`, `README_WIN8_BUILD.md`, `tests/test_stage5_ppt.py`
- **Interfaces:**
  - `core/ppt_optimizer.py`: `convert_pptx_to_pdf(pptx_path: str, out_pdf_path: str) -> str`, `analyze_and_optimize_slides(src_pdf: str, out_pdf_path: str, paper_mm: Tuple[float, float], n_up: int = 4, invert_dark: bool = True, dark_luma_threshold: float = 110.0, draw_border: bool = True, margin_mm: float = 10.0, dpi: int = 200, progress_cb=None) -> Dict[str, Any]`
- **Verification:** Full `pytest -v`, headless demo generation test, and launching `main.py` GUI to verify startup, theme, printers, and all 5 tabs.

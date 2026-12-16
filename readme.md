# PrintDesk Lite

![Python](https://img.shields.io/badge/Python-3.8.10_(32--bit)-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Windows-8%20%7C%208.1%20%7C%2010%20%7C%2011-0078D6?logo=windows&logoColor=white)
![UI](https://img.shields.io/badge/UI-Native%20Tkinter%20ttk-4B8BBE)
![License](https://img.shields.io/badge/License-MIT-green)

**PrintDesk Lite** is an ultra-lightweight, portable Windows desktop utility built specifically for copy shops and print counters. Designed to run smoothly on low-spec legacy hardware (starting from **Windows 8** with under 80 MB idle RAM), it replaces slow manual workflows in Photoshop, Word, and standard Windows print dialogs with one-click operational tools.

---

## Why This Exists

Day-to-day copy shop operations suffer from repetitive bottlenecks:
* Opening Photoshop or manually building tables in MS Word just to print mixed ID photo sizes (`3x4`, `4x6`, `4R`).
* Manually scanning 100+ page student theses to separate color pages for an inkjet printer and black-and-white pages for a high-speed photocopier.
* Wasting toner printing dark, skewed document photos sent via WhatsApp or dark-themed PowerPoint lecture slides.
* Accumulating sensitive customer files (IDs, official records) inside the Downloads folder.

**PrintDesk Lite** solves all of these inside a single, fast-launching native desktop app.

---

## Key Features

### 1. Photo Layout, Auto-Fit Grid & Quick Edit
* **Precision Size Mode (Bin-Packing):** Drag-and-drop multiple photos, assign individual quantities, and auto-arrange standard sizes (`2x3`, `3x4`, `4x6`, `2R`, `3R`, `4R`, or custom `mm`) tightly onto A4, F4, or photo paper with optional cutting crop marks.
* **Auto-Fit Grid Mode (Ink-Saving):** Rapidly fit `2`, `4`, `6`, `8`, `9`, or custom `Rows × Cols` images per sheet with adjustable outer margins (default `20 mm`), image gaps, smart auto-rotation, and a 1-click **Ink-Saver Preset** (`25 mm` margin + slight brightness boost).
* **Built-In Quick Edit:** Interactive ratio-locked cropping, real-time **Brightness / Contrast / Sharpness** sliders, and 1-click **Auto-Enhance** to rescue dark or blurry smartphone photos before printing.

### 2. Auto Split-Print (Color vs. High-Speed B&W Copier)
* **PDF & DOCX Input:** Silently converts `.docx`/`.doc` files via native MS Word COM Automation to preserve exact page margins and formatting.
* **Fast Color Detection (72 DPI):** Scans entire documents in seconds using chroma and area thresholds to ignore faint colored links or borders.
* **3-Second Verification & Duplex Pairing:** Displays a thumbnail checklist of detected color pages for quick manual overrides, plus **Duplex Mode** pairing so front-and-back sheets never split across machines.
* **One-Click Dual-Spooling + Collation Helper:** Splits losslessly into `temp_warna.pdf` and `temp_bw.pdf`, dispatches both silently to their respective printers, and displays a bold page-insertion guide (e.g., *"Insert color pages at: 1–3, 14, 22, 45–47"*).

### 3. Magic Clean WA Document Scanner
* **4-Point Perspective Warp:** Click four corners to straighten skewed photos of documents, certificates, or assignments.
* **Illumination Normalization:** Removes gray/shadowed desk backgrounds into crisp white while optionally preserving colored stamps or signatures, paired with a text-contrast slider.

### 4. Instant ID Card Printer (KTP / SIM / NPWP)
* Locks physical print output to exact **ISO/IEC 7810 ID-1** dimensions (`85.6 × 54.0 mm`).
* Integrates 4-point straightening for front and back sides, supporting either a single front-back pair or mass duplicates (`2`, `4`, `6`, `8` cards per A4/F4 sheet).

### 5. Student PPT Optimizer
* **Auto Dark-Slide Inversion:** Detects dark-background presentation slides by mean luminance and inverts them to white backgrounds with dark text to save toner.
* **Fast N-Up Layout:** Combines `1`, `2`, `4`, or `6` slides per sheet with clean margins and thin borders.

### 6. Global Privacy & Session Cleanup
* A persistent **"Clear Session"** button flushes image handles from RAM (`gc.collect()`), permanently wipes `session_temp/` (bypassing the Recycle Bin), and optionally deletes imported customer source files once a transaction finishes.

---

## Performance & Design Principles

* **Windows 8 First:** Built on **Python 3.8.10 (32-bit)** and native **Tkinter (`ttk`)** so a single portable build runs reliably on both 32-bit and 64-bit Windows 8, 8.1, 10, and 11 without WebView2 or Electron overhead.
* **Separated Preview vs. Print Pipeline:** UI sliders and crop overlays operate on lightweight `800 px` preview proxies for lag-free editing; full **300 DPI** rendering executes strictly on print/export inside background threads.
* **Silent Printing:** Bundles portable **SumatraPDF (32-bit)** via `subprocess` (`CREATE_NO_WINDOW`) for reliable headless printing with exact `noscale` (ID cards/photos) or `fit` (Letter/Legal to A4/F4) control.

---

## Project Structure

```text
printdesk-lite/
├── main.py                  # Entry point, global top bar, notebook tabs & cleanup
├── config.json              # Persistent printer defaults, paper sizes & thresholds
├── requirements.txt         # Python 3.8 compatible dependencies
├── bin/
│   └── SumatraPDF.exe       # Portable 32-bit silent print engine (user-supplied)
├── session_temp/            # Ephemeral working directory (auto-wiped)
├── core/
│   ├── config_manager.py    # JSON configuration loader/saver
│   ├── paths.py             # PyInstaller-safe path resolution
│   ├── printer.py           # win32print enumeration & SumatraPDF wrapper
│   ├── image_ops.py         # Crop, brightness, contrast, sharpness & auto-enhance
│   ├── layout_engine.py     # Bin-packing, auto-fit grid & 300 DPI PDF renderer
│   ├── pdf_splitter.py      # Word COM conversion, 72 DPI color scan & PDF split
│   ├── doc_cleaner.py       # 4-point perspective transform & background whitening
│   ├── idcard_engine.py     # Exact 85.6 × 54.0 mm card layout generator
│   └── ppt_optimizer.py     # Dark-slide luminance detection, inversion & N-Up
└── ui/
    ├── widgets.py           # Reusable 800 px canvas, crop box & 4-point picker
    ├── tab_photo.py         # Tab 1: Photo Layout & Auto-Fit Grid
    ├── tab_split.py         # Tab 2: Auto Split-Print
    ├── tab_clean.py         # Tab 3: Magic Clean Document
    ├── tab_idcard.py        # Tab 4: Instant ID Card
    └── tab_ppt.py           # Tab 5: PPT Optimizer
```

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Runtime** | Python 3.8.10 (32-bit) |
| **GUI** | Tkinter + `ttk` (Native Windows `vista` / `winnative` theme) + `tkinterdnd2` |
| **PDF Engine** | `PyMuPDF` (`fitz`) |
| **Image & CV** | `Pillow`, `opencv-python-headless`, `NumPy` |
| **Windows Integration** | `pywin32` (`win32print`, MS Word COM Automation) |
| **Print Spooler** | SumatraPDF Portable (32-bit) |
| **Packaging** | PyInstaller (`--onedir` portable mode) |

---

## Getting Started

### Prerequisites
1. **Python 3.8.10 (32-bit)** — recommended for full Windows 8 compatibility across 32-bit and 64-bit shop PCs.
2. **SumatraPDF Portable (32-bit)** — download `SumatraPDF.exe` from the official SumatraPDF website and place it inside `bin/SumatraPDF.exe`.
3. *(Optional)* **Microsoft Word** installed locally if you want direct `.docx`/`.doc` conversion inside the Auto Split-Print tab.

### Installation (Development)
```bash
git clone [https://github.com/YOUR_USERNAME/printdesk-lite.git](https://github.com/YOUR_USERNAME/printdesk-lite.git)
cd printdesk-lite

python -m venv venv
venv\Scripts\activate

pip install -r requirements.txt
python main.py
```

### Building a Portable `.exe`
Always compile with `--onedir` (avoid `--onefile`) to ensure instant startup on older HDD shop machines:

```bash
pyinstaller --onedir --windowed --noconfirm ^
  --name "PrintDeskLite" ^
  --add-data "bin/SumatraPDF.exe;bin" ^
  main.py
```

Copy the generated `dist/PrintDeskLite/` folder directly onto any Windows 8+ computer—no installation required.

---

## Configuration (`config.json`)

Default settings are created automatically on first launch and saved locally alongside the executable:

```json
{
  "color_printer": "",
  "bw_printer": "",
  "default_paper": "A4",
  "papers_mm": {
    "A4": [210.0, 297.0],
    "F4": [215.0, 330.0],
    "4R": [102.0, 152.0]
  },
  "split_color_area_threshold_pct": 0.5,
  "split_chroma_threshold": 25,
  "grid_default_margin_mm": 20.0,
  "grid_default_gap_mm": 8.0,
  "ppt_dark_luma_threshold": 110
}
```

# Panduan Build & Siap Pakai di Windows 8 (32-bit / 64-bit)

Seluruh kode sumber (`core/`, `ui/`, `main.py`) sudah ditulis kompatibel **Python 3.8+**.

## 1. Menjalankan Demo di Device Ini (Python 3.13)
1. Aktifkan environment `.venv` atau jalankan langsung:
   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```
2. Di baris atas aplikasi, klik tombol **Muat Contoh Demo** untuk langsung mengisi ke-5 tab dengan file sampel (`demo_samples/`).
3. Atau jalankan demo headless untuk menghasilkan contoh output PDF dari seluruh tab ke `demo_output/`:
   ```powershell
   .\.venv\Scripts\python.exe -m demo.generate_demo_samples
   ```

## 2. Langkah Final Kompilasi `.exe` untuk Windows 8
1. Pasang **Python 3.8.10 (32-bit / Windows installer x86)** di mesin build.
2. Unduh **SumatraPDF Portable 32-bit** dan letakkan di:
   `bin/SumatraPDF.exe`
3. Jalankan script otomatis:
   ```bat
   build_win8.bat
   ```
   (Atau gunakan `pyinstaller --noconfirm FotokopiPrintHelper.spec` di dalam Python 3.8 32-bit).
4. Salin seluruh folder portabel `dist\FotokopiPrintHelper\` ke komputer kasir Windows 8 (tanpa installer, langsung klik `FotokopiPrintHelper.exe`).

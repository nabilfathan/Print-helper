@echo off
setlocal
echo === Build FotokopiPrintHelper (Windows 8 32-bit --onedir) ===

if not exist "bin\SumatraPDF.exe" (
    echo [PERINGATAN] bin\SumatraPDF.exe belum ada!
    echo Letakkan SumatraPDF.exe 32-bit portable ke folder bin\ sebelum distribusi.
)

if not exist ".venv_win8" (
    echo Membuat virtualenv Python 3.8 32-bit...
    py -3.8-32 -m venv .venv_win8
    if errorlevel 1 (
        echo [GAGAL] Pastikan Python 3.8.10 32-bit sudah terpasang dan terdaftar di py launcher.
        exit /b 1
    )
)

call .venv_win8\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 exit /b 1

pyinstaller --onedir --windowed --noconfirm ^
  --name "FotokopiPrintHelper" ^
  --add-data "config.json;." ^
  --add-data "bin/SumatraPDF.exe;bin" ^
  main.py

if errorlevel 1 exit /b 1
echo.
echo [SUKSES] Hasil build siap pakai berada di: dist\FotokopiPrintHelper\
echo Salin seluruh folder dist\FotokopiPrintHelper\ ke komputer kasir Windows 8.
endlocal

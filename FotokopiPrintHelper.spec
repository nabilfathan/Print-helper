# -*- mode: python ; coding: utf-8 -*-
# PyInstaller --onedir spec for FotokopiPrintHelper (Windows 8 32-bit target)
import os

datas = [("config.json", ".")]
if os.path.isfile(os.path.join("bin", "SumatraPDF.exe")):
    datas.append(("bin/SumatraPDF.exe", "bin"))

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=["win32print", "win32com.client", "pythoncom"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FotokopiPrintHelper",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="FotokopiPrintHelper",
)

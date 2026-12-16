"""Windows printer enumeration and silent PDF printing via SumatraPDF.exe."""

import os
import subprocess
from typing import List, Optional, Tuple

from core.paths import get_sumatra_path

try:
    import win32print
except ImportError:  # pragma: no cover - fallback when pywin32 is unavailable
    win32print = None  # type: ignore


def list_printers() -> List[str]:
    """Return installed local/network Windows printer names."""
    if win32print is None:
        return []
    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    try:
        entries = win32print.EnumPrinters(flags)
    except Exception:
        try:
            entries = win32print.EnumPrinters(2)
        except Exception:
            return []
    names: List[str] = []
    seen = set()
    for entry in entries:
        # EnumPrinters level 1/2 tuple holds printer name at index 2
        if len(entry) >= 3 and entry[2]:
            name = str(entry[2])
            if name not in seen:
                seen.add(name)
                names.append(name)
    return names


def build_print_command(
    sumatra_path: str,
    printer_name: str,
    pdf_path: str,
    settings: str = "noscale",
) -> List[str]:
    """Build the SumatraPDF silent printing command list."""
    cmd = [
        sumatra_path,
        "-print-to",
        printer_name,
    ]
    if settings:
        cmd.extend(["-print-settings", settings])
    cmd.extend(["-silent", pdf_path])
    return cmd


def print_pdf(
    pdf_path: str,
    printer_name: str,
    settings: str = "noscale",
    sumatra_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """Send a PDF silently to a Windows printer via SumatraPDF.exe."""
    if not pdf_path or not os.path.isfile(pdf_path):
        return False, f"File PDF tidak ditemukan: {pdf_path}"
    if not printer_name or not printer_name.strip():
        return False, "Printer belum dipilih. Pilih printer di baris atas terlebih dahulu."

    exe_path = sumatra_path or get_sumatra_path()
    if not exe_path or not os.path.isfile(exe_path):
        return (
            False,
            "SumatraPDF.exe (32-bit portable) tidak ditemukan di folder bin/. "
            "Silakan letakkan SumatraPDF.exe di bin/SumatraPDF.exe untuk silent print, "
            "atau gunakan tombol Simpan PDF.",
        )

    cmd = build_print_command(exe_path, printer_name.strip(), pdf_path, settings=settings)
    kwargs = {"capture_output": True, "text": True, "timeout": 120}
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if creation_flags:
        kwargs["creationflags"] = creation_flags

    try:
        proc = subprocess.run(cmd, **kwargs)
    except subprocess.TimeoutExpired:
        return False, f"Timeout saat mengirim cetakan ke {printer_name}."
    except OSError as exc:
        return False, f"Gagal menjalankan SumatraPDF.exe: {exc}"

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        detail = f" ({err})" if err else ""
        return False, f"SumatraPDF mengembalikan kode {proc.returncode}{detail}."

    return True, f"Terkirim ke printer: {printer_name}"

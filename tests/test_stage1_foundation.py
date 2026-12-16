import os
import sys
import json
from unittest import mock

import pytest


def test_paths_resource_and_session_temp(tmp_path, monkeypatch):
    from core import paths

    monkeypatch.setattr(paths, "get_base_dir", lambda: str(tmp_path))
    temp_dir = paths.get_session_temp_dir()
    assert os.path.isdir(temp_dir)
    assert os.path.basename(temp_dir) == "session_temp"

    f1 = os.path.join(temp_dir, "sample.pdf")
    with open(f1, "wb") as fp:
        fp.write(b"%PDF-1.4")

    sub = os.path.join(temp_dir, "nested")
    os.makedirs(sub, exist_ok=True)
    f2 = os.path.join(sub, "img.png")
    with open(f2, "wb") as fp:
        fp.write(b"PNG")

    extra = str(tmp_path / "customer_source.jpg")
    with open(extra, "wb") as fp:
        fp.write(b"JPG")

    removed_count, errors = paths.clear_session_temp(extra_files=[extra])
    assert errors == []
    assert removed_count >= 2
    assert os.path.isdir(temp_dir)
    assert os.listdir(temp_dir) == []
    assert not os.path.exists(extra)


def test_paths_pyinstaller_meipass(tmp_path, monkeypatch):
    from core import paths

    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    resolved = paths.get_resource_path(os.path.join("bin", "SumatraPDF.exe"))
    assert resolved == os.path.join(str(tmp_path), "bin", "SumatraPDF.exe")


def test_config_manager_defaults_and_persistence(tmp_path):
    from core.config_manager import ConfigManager, DEFAULT_CONFIG

    cfg_file = tmp_path / "config.json"
    mgr = ConfigManager(str(cfg_file))
    assert mgr.get("default_paper") == "A4"
    assert mgr.get_paper_mm("A4") == (210.0, 297.0)
    assert mgr.get_paper_mm("F4") == (215.0, 330.0)
    assert mgr.get_paper_mm("4R") == (102.0, 152.0)

    mgr.set("color_printer", "Epson L3210")
    mgr.set("bw_printer", "Canon IR 2525")

    mgr2 = ConfigManager(str(cfg_file))
    assert mgr2.get("color_printer") == "Epson L3210"
    assert mgr2.get("bw_printer") == "Canon IR 2525"
    assert set(DEFAULT_CONFIG.keys()).issubset(set(mgr2.data.keys()))


def test_config_manager_recovers_corrupt_json(tmp_path):
    from core.config_manager import ConfigManager

    cfg_file = tmp_path / "config.json"
    cfg_file.write_text("{corrupt json", encoding="utf-8")

    mgr = ConfigManager(str(cfg_file))
    assert mgr.get("default_paper") == "A4"
    saved = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert saved["default_paper"] == "A4"


def test_printer_list_and_command_build(tmp_path):
    from core import printer

    printers = printer.list_printers()
    assert isinstance(printers, list)

    cmd = printer.build_print_command(
        sumatra_path="C:/bin/SumatraPDF.exe",
        printer_name="EPSON L3210",
        pdf_path="C:/temp/out.pdf",
        settings="noscale,simplex",
    )
    assert cmd == [
        "C:/bin/SumatraPDF.exe",
        "-print-to",
        "EPSON L3210",
        "-print-settings",
        "noscale,simplex",
        "-silent",
        "C:/temp/out.pdf",
    ]


def test_print_pdf_missing_sumatra_returns_friendly_error(tmp_path):
    from core import printer

    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    ok, msg = printer.print_pdf(
        str(pdf),
        printer_name="AnyPrinter",
        sumatra_path=str(tmp_path / "missing_SumatraPDF.exe"),
    )
    assert ok is False
    assert "SumatraPDF.exe" in msg


def test_print_pdf_executes_with_create_no_window(tmp_path):
    from core import printer

    exe = tmp_path / "SumatraPDF.exe"
    exe.write_bytes(b"MZ")
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    fake_proc = mock.Mock(returncode=0, stderr="", stdout="")
    with mock.patch("core.printer.subprocess.run", return_value=fake_proc) as mocked:
        ok, msg = printer.print_pdf(
            str(pdf),
            printer_name="Canon FC",
            settings="fit,duplex",
            sumatra_path=str(exe),
        )
    assert ok is True
    assert mocked.called
    kwargs = mocked.call_args.kwargs
    if hasattr(printer.subprocess, "CREATE_NO_WINDOW"):
        assert kwargs.get("creationflags") == printer.subprocess.CREATE_NO_WINDOW

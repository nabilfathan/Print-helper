import time
import tkinter as tk
import pytest


def test_gui_startup_demo_load_and_purge():
    from main import FotokopiApp, HAS_TKDND, TkinterDnD

    t0 = time.perf_counter()
    if HAS_TKDND and TkinterDnD is not None:
        root = TkinterDnD.Tk()
    else:
        root = tk.Tk()
    root.withdraw()

    try:
        app = FotokopiApp(root)
        startup_sec = time.perf_counter() - t0
        assert startup_sec < 3.0
        assert len(app.tabs) == 5

        # Load demo samples across all 5 tabs
        app._load_demo_samples()
        assert len(app.tab_photo.items) == 2
        assert app.tab_split.source_file is not None
        assert app.tab_clean.source_file is not None
        assert app.tab_idcard._front_bgr is not None
        assert app.tab_idcard._back_bgr is not None
        assert app.tab_ppt.source_file is not None

        # Pump event loop briefly so background Tab 2 scan completes
        deadline = time.perf_counter() + 2.0
        while time.perf_counter() < deadline:
            root.update()
            if app.tab_split.scan_results:
                break
            time.sleep(0.05)

        assert len(app.tab_split.scan_results) == 10

        # Run Sapu Bersih Sesi (without deleting demo source files)
        app.var_delete_sources.set(False)
        app.sapu_bersih_sesi()
        assert len(app.tab_photo.items) == 0
        assert app.tab_split.scan_results == []
        assert app.tab_clean._src_bgr is None
        assert app.tab_idcard._front_bgr is None
        assert app.tab_ppt.source_file is None
    finally:
        root.destroy()

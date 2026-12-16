"""Persistent config.json loader and saver with safe defaults."""

import copy
import json
import os
from typing import Any, Dict, Optional, Tuple

from core.paths import get_base_dir

DEFAULT_CONFIG: Dict[str, Any] = {
    "color_printer": "",
    "bw_printer": "",
    "default_paper": "A4",
    "papers_mm": {
        "A4": [210.0, 297.0],
        "F4": [215.0, 330.0],
        "4R": [102.0, 152.0],
    },
    "split_color_area_threshold_pct": 0.5,
    "split_chroma_threshold": 25,
    "grid_default_margin_mm": 20.0,
    "grid_default_gap_mm": 8.0,
    "ppt_dark_luma_threshold": 110,
}


class ConfigManager:
    """Manage reading and writing application settings in config.json."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        self.config_path = config_path or os.path.join(get_base_dir(), "config.json")
        self.data: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> Dict[str, Any]:
        """Load config from disk, falling back to defaults if missing or corrupt."""
        merged = copy.deepcopy(DEFAULT_CONFIG)
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fp:
                    loaded = json.load(fp)
                if isinstance(loaded, dict):
                    for key, val in loaded.items():
                        if key == "papers_mm" and isinstance(val, dict):
                            merged["papers_mm"].update(val)
                        else:
                            merged[key] = val
            except (OSError, ValueError, TypeError):
                self.data = merged
                self.save()
                return self.data
        else:
            self.data = merged
            self.save()
            return self.data

        self.data = merged
        return self.data

    def save(self) -> None:
        """Persist current config dictionary to disk."""
        parent = os.path.dirname(os.path.abspath(self.config_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fp:
            json.dump(self.data, fp, indent=2, ensure_ascii=False)

    def get(self, key: str, default: Any = None) -> Any:
        """Return a configuration value or default."""
        return self.data.get(key, default)

    def set(self, key: str, value: Any, autosave: bool = True) -> None:
        """Update a configuration key and optionally save to disk."""
        self.data[key] = value
        if autosave:
            self.save()

    def get_paper_mm(self, paper_name: Optional[str] = None) -> Tuple[float, float]:
        """Return (width_mm, height_mm) for the named or default paper."""
        name = paper_name or self.get("default_paper", "A4")
        papers = self.get("papers_mm", {})
        dims = papers.get(name) or DEFAULT_CONFIG["papers_mm"].get(name) or [210.0, 297.0]
        return float(dims[0]), float(dims[1])

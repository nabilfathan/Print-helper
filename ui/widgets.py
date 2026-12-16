"""Reusable Tkinter/ttk widgets: DnD helper, ScrollableFrame, CropCanvas, FourPointCanvas."""

import tkinter as tk
from tkinter import ttk
from typing import Callable, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageTk

try:
    from tkinterdnd2 import DND_FILES

    HAS_DND = True
except Exception:  # pragma: no cover
    DND_FILES = None
    HAS_DND = False


def bind_file_drop(widget: tk.Widget, callback: Callable[[List[str]], None]) -> bool:
    """Safely bind drag-and-drop file callback if tkinterdnd2 is active on the root."""
    if not HAS_DND or DND_FILES is None:
        return False
    try:
        widget.drop_target_register(DND_FILES)  # type: ignore[attr-defined]

        def _on_drop(event):
            raw = getattr(event, "data", "")
            if not raw:
                return
            try:
                paths = list(widget.tk.splitlist(raw))
            except Exception:
                paths = [raw]
            cleaned = [p.strip("{}") for p in paths if p]
            if cleaned:
                callback(cleaned)

        widget.dnd_bind("<<Drop>>", _on_drop)  # type: ignore[attr-defined]
        return True
    except Exception:
        return False


class ScrollableFrame(ttk.Frame):
    """Vertical scrollable container built with standard Canvas + ttk.Scrollbar."""

    def __init__(self, parent: tk.Widget, height: int = 240, **kwargs) -> None:
        super().__init__(parent, **kwargs)
        self.canvas = tk.Canvas(self, height=height, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)

        self.inner.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self._window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self._window_id, width=e.width),
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")


class CropCanvas(tk.Canvas):
    """Preview canvas (max 800px) with draggable interactive crop rectangle & aspect lock."""

    def __init__(
        self,
        parent: tk.Widget,
        max_w: int = 560,
        max_h: int = 400,
        on_crop_change: Optional[Callable[[Tuple[float, float, float, float]], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(parent, width=max_w, height=max_h, bg="#222222", highlightthickness=1, **kwargs)
        self.max_w = min(800, max_w)
        self.max_h = max_h
        self.on_crop_change = on_crop_change

        self._photo_tk: Optional[ImageTk.PhotoImage] = None
        self._disp_box = (0, 0, max_w, max_h)  # (ox, oy, dw, dh)
        self._crop_norm = [0.0, 0.0, 1.0, 1.0]
        self._aspect_ratio: Optional[Tuple[float, float]] = None
        self._active_handle: Optional[str] = None
        self._drag_start = (0, 0)
        self._crop_start = [0.0, 0.0, 1.0, 1.0]

        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def clear(self) -> None:
        self.delete("all")
        self._photo_tk = None

    def set_aspect_ratio(self, ratio: Optional[Tuple[float, float]]) -> None:
        self._aspect_ratio = ratio

    def set_image(
        self,
        pil_img: Optional[Image.Image],
        crop_norm: Tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
    ) -> None:
        self._crop_norm = [float(v) for v in crop_norm]
        if pil_img is None:
            self.clear()
            return

        cw = max(200, min(800, self.winfo_width() if self.winfo_width() > 50 else self.max_w))
        ch = max(200, self.winfo_height() if self.winfo_height() > 50 else self.max_h)
        scale = min(cw / float(pil_img.width), ch / float(pil_img.height))
        dw = max(1, int(round(pil_img.width * scale)))
        dh = max(1, int(round(pil_img.height * scale)))
        ox = (cw - dw) // 2
        oy = (ch - dh) // 2
        self._disp_box = (ox, oy, dw, dh)

        resampling = getattr(Image, "Resampling", Image).BILINEAR
        disp = pil_img.resize((dw, dh), resampling)
        self._photo_tk = ImageTk.PhotoImage(disp)
        disp.close()

        self._redraw()

    def _norm_to_canvas(self) -> Tuple[float, float, float, float]:
        ox, oy, dw, dh = self._disp_box
        x1, y1, x2, y2 = self._crop_norm
        return ox + x1 * dw, oy + y1 * dh, ox + x2 * dw, oy + y2 * dh

    def _redraw(self) -> None:
        self.delete("all")
        if self._photo_tk is None:
            return
        ox, oy, dw, dh = self._disp_box
        self.create_image(ox, oy, anchor="nw", image=self._photo_tk)

        cx1, cy1, cx2, cy2 = self._norm_to_canvas()
        self.create_rectangle(cx1, cy1, cx2, cy2, outline="#00e5ff", width=2)

        r = 6
        for hx, hy in [(cx1, cy1), (cx2, cy1), (cx2, cy2), (cx1, cy2)]:
            self.create_rectangle(hx - r, hy - r, hx + r, hy + r, fill="#ffeb3b", outline="#111111", width=1)

    def _on_press(self, event) -> None:
        if self._photo_tk is None:
            return
        cx1, cy1, cx2, cy2 = self._norm_to_canvas()
        handles = {
            "tl": (cx1, cy1),
            "tr": (cx2, cy1),
            "br": (cx2, cy2),
            "bl": (cx1, cy2),
        }
        self._active_handle = None
        for key, (hx, hy) in handles.items():
            if abs(event.x - hx) <= 12 and abs(event.y - hy) <= 12:
                self._active_handle = key
                break
        if self._active_handle is None and cx1 <= event.x <= cx2 and cy1 <= event.y <= cy2:
            self._active_handle = "move"
        self._drag_start = (event.x, event.y)
        self._crop_start = list(self._crop_norm)

    def _on_drag(self, event) -> None:
        if self._active_handle is None or self._photo_tk is None:
            return
        ox, oy, dw, dh = self._disp_box
        dx = (event.x - self._drag_start[0]) / float(max(1, dw))
        dy = (event.y - self._drag_start[1]) / float(max(1, dh))
        x1, y1, x2, y2 = self._crop_start
        min_span = 0.05

        if self._active_handle == "move":
            w = x2 - x1
            h = y2 - y1
            nx1 = max(0.0, min(1.0 - w, x1 + dx))
            ny1 = max(0.0, min(1.0 - h, y1 + dy))
            self._crop_norm = [nx1, ny1, nx1 + w, ny1 + h]
        else:
            nx1, ny1, nx2, ny2 = x1, y1, x2, y2
            if "l" in self._active_handle:
                nx1 = max(0.0, min(x2 - min_span, x1 + dx))
            if "r" in self._active_handle:
                nx2 = min(1.0, max(x1 + min_span, x2 + dx))
            if "t" in self._active_handle:
                ny1 = max(0.0, min(y2 - min_span, y1 + dy))
            if "b" in self._active_handle:
                ny2 = min(1.0, max(y1 + min_span, y2 + dy))

            if self._aspect_ratio is not None:
                target_px_ratio = self._aspect_ratio[0] / float(self._aspect_ratio[1])
                box_w_px = (nx2 - nx1) * dw
                box_h_px = box_w_px / target_px_ratio
                norm_h = box_h_px / float(max(1, dh))
                if "t" in self._active_handle:
                    ny1 = max(0.0, ny2 - norm_h)
                    if ny1 == 0.0:
                        box_h_px = ny2 * dh
                        norm_w = (box_h_px * target_px_ratio) / float(max(1, dw))
                        if "l" in self._active_handle:
                            nx1 = max(0.0, nx2 - norm_w)
                        else:
                            nx2 = min(1.0, nx1 + norm_w)
                else:
                    ny2 = min(1.0, ny1 + norm_h)
                    if ny2 == 1.0:
                        box_h_px = (1.0 - ny1) * dh
                        norm_w = (box_h_px * target_px_ratio) / float(max(1, dw))
                        if "l" in self._active_handle:
                            nx1 = max(0.0, nx2 - norm_w)
                        else:
                            nx2 = min(1.0, nx1 + norm_w)

            self._crop_norm = [nx1, ny1, nx2, ny2]

        self._redraw()

    def _on_release(self, _event) -> None:
        if self._active_handle is not None and self.on_crop_change is not None:
            self.on_crop_change(tuple(round(v, 4) for v in self._crop_norm))  # type: ignore[arg-type]
        self._active_handle = None


class FourPointCanvas(tk.Canvas):
    """Canvas with 4 draggable corner handles for perspective warp."""

    def __init__(self, parent: tk.Widget, max_w: int = 500, max_h: int = 380, **kwargs) -> None:
        super().__init__(parent, width=max_w, height=max_h, bg="#1e1e1e", highlightthickness=1, **kwargs)
        self.max_w = min(800, max_w)
        self.max_h = max_h
        self._photo_tk: Optional[ImageTk.PhotoImage] = None
        self._img_size = (1, 1)
        self._disp_box = (0, 0, max_w, max_h)
        self._points_norm: List[List[float]] = [
            [0.05, 0.05],
            [0.95, 0.05],
            [0.95, 0.95],
            [0.05, 0.95],
        ]
        self._active_idx: Optional[int] = None

        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_active_idx", None))

    def clear(self) -> None:
        self.delete("all")
        self._photo_tk = None

    def reset_points(self) -> None:
        self._points_norm = [[0.04, 0.04], [0.96, 0.04], [0.96, 0.96], [0.04, 0.96]]
        self._redraw()

    def set_image(self, pil_img: Optional[Image.Image], reset_pts: bool = True) -> None:
        if pil_img is None:
            self.clear()
            return
        self._img_size = (pil_img.width, pil_img.height)
        if reset_pts:
            self._points_norm = [[0.04, 0.04], [0.96, 0.04], [0.96, 0.96], [0.04, 0.96]]

        cw = max(200, min(800, self.winfo_width() if self.winfo_width() > 50 else self.max_w))
        ch = max(200, self.winfo_height() if self.winfo_height() > 50 else self.max_h)
        scale = min(cw / float(pil_img.width), ch / float(pil_img.height))
        dw = max(1, int(round(pil_img.width * scale)))
        dh = max(1, int(round(pil_img.height * scale)))
        ox = (cw - dw) // 2
        oy = (ch - dh) // 2
        self._disp_box = (ox, oy, dw, dh)

        resampling = getattr(Image, "Resampling", Image).BILINEAR
        disp = pil_img.resize((dw, dh), resampling)
        self._photo_tk = ImageTk.PhotoImage(disp)
        disp.close()
        self._redraw()

    def get_image_points(self) -> np.ndarray:
        """Return 4x2 float32 pixel coordinates in the original image."""
        w, h = self._img_size
        return np.array([[p[0] * w, p[1] * h] for p in self._points_norm], dtype=np.float32)

    def _canvas_pts(self) -> List[Tuple[float, float]]:
        ox, oy, dw, dh = self._disp_box
        return [(ox + p[0] * dw, oy + p[1] * dh) for p in self._points_norm]

    def _redraw(self) -> None:
        self.delete("all")
        if self._photo_tk is None:
            return
        ox, oy, _, _ = self._disp_box
        self.create_image(ox, oy, anchor="nw", image=self._photo_tk)

        cpts = self._canvas_pts()
        flat = [coord for pt in cpts for coord in pt]
        self.create_polygon(*flat, outline="#00e676", fill="", width=2)
        labels = ["1", "2", "3", "4"]
        for i, (cx, cy) in enumerate(cpts):
            self.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, fill="#ff3b30", outline="#ffffff", width=2)
            self.create_text(cx, cy, text=labels[i], fill="#ffffff", font=("Segoe UI", 8, "bold"))

    def _on_press(self, event) -> None:
        if self._photo_tk is None:
            return
        cpts = self._canvas_pts()
        best_idx = None
        best_dist = 20.0
        for i, (cx, cy) in enumerate(cpts):
            dist = ((event.x - cx) ** 2 + (event.y - cy) ** 2) ** 0.5
            if dist <= best_dist:
                best_dist = dist
                best_idx = i
        self._active_idx = best_idx

    def _on_drag(self, event) -> None:
        if self._active_idx is None:
            return
        ox, oy, dw, dh = self._disp_box
        nx = max(0.0, min(1.0, (event.x - ox) / float(max(1, dw))))
        ny = max(0.0, min(1.0, (event.y - oy) / float(max(1, dh))))
        self._points_norm[self._active_idx] = [nx, ny]
        self._redraw()

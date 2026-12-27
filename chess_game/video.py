"""Safe background video / animated backdrop renderer for Tkinter."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from typing import Optional

from .config import UI_PALETTE


class VideoBackground:
    """Plays an MP4 via OpenCV+Pillow if available, with clean stop() and fallback."""

    def __init__(self, parent: tk.Misc, video_path: Optional[Path] = None, fps: int = 24) -> None:
        self.parent = parent
        self.video_path = video_path
        self.interval_ms = max(25, int(1000 / max(1, fps)))
        self._after_id: Optional[str] = None
        self._cap = None
        self._label: Optional[tk.Label] = None
        self._photo = None
        self._running = False
        self._cv2 = None
        self._Image = None
        self._ImageTk = None

        self._label = tk.Label(parent, bg=UI_PALETTE["bg"], bd=0, highlightthickness=0)
        self._label.place(x=0, y=0, relwidth=1, relheight=1)

        if video_path is not None and video_path.is_file():
            try:
                import cv2  # type: ignore
                from PIL import Image, ImageTk  # type: ignore

                self._cv2 = cv2
                self._Image = Image
                self._ImageTk = ImageTk
                cap = cv2.VideoCapture(str(video_path))
                if cap.isOpened():
                    self._cap = cap
                    self._running = True
                    self._schedule_next(10)
                else:
                    cap.release()
            except Exception:
                self._cap = None
                self._running = False

    def _schedule_next(self, delay_ms: Optional[int] = None) -> None:
        if not self._running:
            return
        try:
            self._after_id = self.parent.after(
                self.interval_ms if delay_ms is None else delay_ms,
                self._render_frame,
            )
        except tk.TclError:
            self.stop()

    def _render_frame(self) -> None:
        if not self._running or self._cap is None or self._label is None:
            return
        try:
            if not self._label.winfo_exists():
                self.stop()
                return
            w = max(1, self._label.winfo_width())
            h = max(1, self._label.winfo_height())
            ok, frame = self._cap.read()
            if not ok:
                self._cap.set(self._cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self._cap.read()
            if ok and w > 10 and h > 10:
                rgb = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2RGB)
                resized = self._cv2.resize(rgb, (w, h), interpolation=self._cv2.INTER_LINEAR)
                image = self._Image.fromarray(resized)
                # Keep strong reference so Tkinter doesn't garbage-collect the frame
                self._photo = self._ImageTk.PhotoImage(image=image)
                self._label.configure(image=self._photo)
        except tk.TclError:
            self.stop()
            return
        except Exception:
            self.stop()
            return
        self._schedule_next()

    def stop(self) -> None:
        self._running = False
        if self._after_id is not None:
            try:
                self.parent.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        self._photo = None

"""Safe audio manager supporting pygame MP3/BGM with optional winsound fallback."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Dict, Optional

from .config import ASSET_FILES, resolve_asset


class AudioManager:
    """Loads SFX/BGM lazily and gracefully handles missing files or pygame."""

    def __init__(self, base_dir: Optional[Path] = None, muted: bool = False) -> None:
        self.muted = muted
        self._pygame = None
        self._mixer_ready = False
        self._sounds: Dict[str, object] = {}
        self._bgm_path: Optional[Path] = resolve_asset(ASSET_FILES["bgm_sound"], base_dir=base_dir)
        self._winsound = None

        try:
            import pygame  # type: ignore

            self._pygame = pygame
            pygame.mixer.init()
            self._mixer_ready = True
        except Exception:
            self._mixer_ready = False

        if self._mixer_ready and self._pygame is not None:
            for key in ("move", "capture", "check", "gameover"):
                asset_key = f"{key}_sound"
                path = resolve_asset(ASSET_FILES[asset_key], base_dir=base_dir)
                if path is not None:
                    try:
                        self._sounds[key] = self._pygame.mixer.Sound(str(path))
                    except Exception:
                        pass
            self._start_bgm()
        else:
            try:
                import winsound  # type: ignore

                self._winsound = winsound
            except Exception:
                self._winsound = None

    def _start_bgm(self) -> None:
        if not self._mixer_ready or self._pygame is None or self._bgm_path is None:
            return
        try:
            self._pygame.mixer.music.load(str(self._bgm_path))
            self._pygame.mixer.music.set_volume(0.0 if self.muted else 0.35)
            self._pygame.mixer.music.play(-1)
        except Exception:
            pass

    def set_muted(self, muted: bool) -> None:
        self.muted = muted
        if self._mixer_ready and self._pygame is not None:
            try:
                self._pygame.mixer.music.set_volume(0.0 if muted else 0.35)
            except Exception:
                pass

    def toggle_mute(self) -> bool:
        self.set_muted(not self.muted)
        return self.muted

    def play(self, event: str) -> None:
        """Play one of: 'move', 'capture', 'check', 'gameover'."""
        if self.muted:
            return

        if self._mixer_ready:
            sound = self._sounds.get(event) or self._sounds.get("move")
            if sound is not None:
                try:
                    sound.play()  # type: ignore[attr-defined]
                    return
                except Exception:
                    pass

        # Subtle Windows tone fallback when MP3/pygame are unavailable
        if self._winsound is not None:
            freqs = {
                "move": (520, 45),
                "capture": (340, 75),
                "check": (740, 110),
                "gameover": (440, 180),
            }
            freq, dur = freqs.get(event, (520, 45))

            def _beep() -> None:
                try:
                    self._winsound.Beep(freq, dur)  # type: ignore[attr-defined]
                except Exception:
                    pass

            threading.Thread(target=_beep, daemon=True).start()

    def close(self) -> None:
        if self._mixer_ready and self._pygame is not None:
            try:
                self._pygame.mixer.music.stop()
                self._pygame.mixer.quit()
            except Exception:
                pass
            self._mixer_ready = False

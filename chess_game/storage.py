"""Persistent JSON scoreboard, user settings, and PGN export helpers."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from .config import BOARD_THEMES, PGN_EXPORT_DIR, SCORES_FILE, SETTINGS_FILE


DEFAULT_SETTINGS: Dict[str, Any] = {
    "username": "Player",
    "difficulty": 4,
    "theme": "Classic Wood",
    "side": "White",
    "muted": False,
    "fullscreen": False,
    "prefer_stockfish": True,
}


def _safe_read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return dict(default)


def _safe_write_json(path: Path, data: Dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


class StorageManager:
    """Manages persistent player scores and app settings."""

    def __init__(
        self,
        scores_file: Optional[Path] = None,
        settings_file: Optional[Path] = None,
        export_dir: Optional[Path] = None,
    ) -> None:
        self.scores_file = scores_file if scores_file is not None else SCORES_FILE
        self.settings_file = settings_file if settings_file is not None else SETTINGS_FILE
        self.export_dir = export_dir if export_dir is not None else PGN_EXPORT_DIR
        self._scores: Dict[str, Dict[str, int]] = self._load_scores()
        self.settings: Dict[str, Any] = self._load_settings()

    def _load_scores(self) -> Dict[str, Dict[str, int]]:
        raw = _safe_read_json(self.scores_file, {})
        cleaned: Dict[str, Dict[str, int]] = {}
        for name, stats in raw.items():
            if isinstance(name, str) and isinstance(stats, dict):
                cleaned[name] = {
                    "wins": int(stats.get("wins", 0)),
                    "losses": int(stats.get("losses", 0)),
                    "draws": int(stats.get("draws", 0)),
                    "streak": int(stats.get("streak", 0)),
                    "best_streak": int(stats.get("best_streak", 0)),
                }
        return cleaned

    def _load_settings(self) -> Dict[str, Any]:
        loaded = _safe_read_json(self.settings_file, DEFAULT_SETTINGS)
        merged = dict(DEFAULT_SETTINGS)
        merged.update(loaded)
        if merged["theme"] not in BOARD_THEMES:
            merged["theme"] = "Classic Wood"
        if merged["side"] not in ("White", "Black", "Random"):
            merged["side"] = "White"
        merged["difficulty"] = max(1, min(10, int(merged.get("difficulty", 4))))
        merged["muted"] = bool(merged.get("muted", False))
        merged["fullscreen"] = bool(merged.get("fullscreen", False))
        merged["prefer_stockfish"] = bool(merged.get("prefer_stockfish", True))
        merged["username"] = str(merged.get("username", "Player")).strip() or "Player"
        return merged

    def save_settings(self, **updates: Any) -> None:
        self.settings.update(updates)
        _safe_write_json(self.settings_file, self.settings)

    def get_stats(self, username: str) -> Dict[str, int]:
        key = username.strip() or "Player"
        stats = self._scores.get(key)
        if stats is None:
            return {"wins": 0, "losses": 0, "draws": 0, "streak": 0, "best_streak": 0}
        return dict(stats)

    def record_result(self, username: str, outcome: str) -> Dict[str, int]:
        """Record 'win', 'loss', or 'draw' and return updated stats."""
        key = username.strip() or "Player"
        stats = self._scores.setdefault(
            key,
            {"wins": 0, "losses": 0, "draws": 0, "streak": 0, "best_streak": 0},
        )
        if outcome == "win":
            stats["wins"] += 1
            stats["streak"] += 1
            stats["best_streak"] = max(stats["best_streak"], stats["streak"])
        elif outcome == "loss":
            stats["losses"] += 1
            stats["streak"] = 0
        else:
            stats["draws"] += 1
            stats["streak"] = 0

        _safe_write_json(self.scores_file, self._scores)
        return dict(stats)

    def export_pgn(self, pgn_text: str, username: str = "Player") -> Path:
        self.export_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", username.strip() or "Player")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = self.export_dir / f"chess_{safe_name}_{stamp}.pgn"
        out_path.write_text(pgn_text, encoding="utf-8")
        return out_path

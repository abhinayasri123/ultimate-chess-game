"""Configuration, themes, difficulty presets, and smart asset resolution."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
DATA_DIR = BASE_DIR / "data"
PGN_EXPORT_DIR = BASE_DIR / "exports"
SCORES_FILE = DATA_DIR / "scores.json"
SETTINGS_FILE = DATA_DIR / "settings.json"

APP_TITLE = "♛ Ultimate Chess Battle ♚"
APP_VERSION = "2.0.0"
AUTHOR_CREDIT = "Based on the original project by Abhinaya Gasi • Enhanced v2.0"

# Supported asset filenames (matches the original project contract)
ASSET_FILES = {
    "move_sound": "move.mp3",
    "capture_sound": "capture.mp3",
    "check_sound": "check.mp3",
    "gameover_sound": "gameover.mp3",
    "bgm_sound": "bgm.mp3",
    "launcher_bg": "launcher_bg.mp4",
    "game_bg": "bg.mp4",
    "stockfish_win": "stockfish.exe",
    "stockfish_unix": "stockfish",
}

BOARD_THEMES: Dict[str, Dict[str, str]] = {
    "Classic Wood": {
        "light": "#f0d9b5",
        "dark": "#b58863",
        "selected": "#f6f669",
        "last_move_light": "#cdd26a",
        "last_move_dark": "#aaa23a",
        "coord_light": "#b58863",
        "coord_dark": "#f0d9b5",
        "border": "#5c3d2e",
        "hint_arrow": "#22c55e",
        "best_arrow": "#f97316",
    },
    "Emerald": {
        "light": "#eeeed2",
        "dark": "#769656",
        "selected": "#f6f669",
        "last_move_light": "#d6d96a",
        "last_move_dark": "#baca44",
        "coord_light": "#769656",
        "coord_dark": "#eeeed2",
        "border": "#364a24",
        "hint_arrow": "#38bdf8",
        "best_arrow": "#f97316",
    },
    "Midnight Slate": {
        "light": "#cbd5e1",
        "dark": "#475569",
        "selected": "#fde047",
        "last_move_light": "#7dd3fc",
        "last_move_dark": "#0284c7",
        "coord_light": "#475569",
        "coord_dark": "#cbd5e1",
        "border": "#1e293b",
        "hint_arrow": "#22c55e",
        "best_arrow": "#fb923c",
    },
}

UI_PALETTE = {
    "bg": "#0f172a",
    "panel": "#1e293b",
    "panel_alt": "#162033",
    "border": "#334155",
    "text": "#f8fafc",
    "muted": "#94a3b8",
    "accent": "#f59e0b",
    "accent_hover": "#d97706",
    "success": "#10b981",
    "danger": "#ef4444",
    "info": "#0ea5e9",
    "purple": "#8b5cf6",
    "warning": "#eab308",
}

DIFFICULTY_LABELS: Dict[int, str] = {
    1: "1 · Novice",
    2: "2 · Beginner",
    3: "3 · Casual",
    4: "4 · Intermediate",
    5: "5 · Club Player",
    6: "6 · Advanced",
    7: "7 · Tactical",
    8: "8 · Expert",
    9: "9 · Master",
    10: "10 · Grandmaster",
}

PIECE_SYMBOLS = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
}

# Solid filled symbols used for crisp color-differentiated rendering on canvas
SOLID_PIECE_SYMBOLS = {
    "K": "♚", "Q": "♛", "R": "♜", "B": "♝", "N": "♞", "P": "♟",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
}

PIECE_VALUES = {"P": 1, "N": 3, "B": 3, "R": 5, "Q": 9, "K": 0}


def ensure_dirs() -> None:
    """Create runtime data/export/assets directories if missing."""
    for directory in (ASSETS_DIR, DATA_DIR, PGN_EXPORT_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def resolve_asset(filename: str, base_dir: Optional[Path] = None) -> Optional[Path]:
    """Locate an asset file across assets/, project root, and legacy subfolder."""
    root = base_dir if base_dir is not None else BASE_DIR
    candidates = [
        root / "assets" / filename,
        root / filename,
        root / "mychessgame" / filename,
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def resolve_stockfish(base_dir: Optional[Path] = None) -> Optional[Path]:
    """Locate a Stockfish binary in project folders or system PATH."""
    for name in (ASSET_FILES["stockfish_win"], ASSET_FILES["stockfish_unix"]):
        found = resolve_asset(name, base_dir=base_dir)
        if found is not None:
            return found
    for cmd in ("stockfish", "stockfish.exe"):
        on_path = shutil.which(cmd)
        if on_path:
            return Path(on_path)
    return None

# ♛ Ultimate Chess Battle ♚

A complete, end-to-end desktop chess application built with Python & Tkinter.
It preserves full compatibility with your original `mychessgame` assets (`stockfish.exe`, `move.mp3`, `bgm.mp3`, `launcher_bg.mp4`, `bg.mp4`) while running out-of-the-box with **zero required external packages**.

## Key Features

- **Full Chess Rules Engine** (`chess_game/core.py`):
  - Exact legal move generation (castling, en passant, promotions)
  - Checkmate, stalemate, 50-move rule, threefold repetition, and insufficient material detection
  - Standard Algebraic Notation (SAN) with disambiguation, FEN import/export, and PGN export
  - Exact `push`/`pop` undo stack and `perft` rule verification
- **Dual AI Engine** (`chess_game/engine_manager.py`):
  - Automatically detects and uses **Stockfish UCI** (`stockfish.exe` in `assets/`, project root, or system `PATH`) via a zero-dependency subprocess wrapper
  - Gracefully falls back to the built-in **Negamax Alpha-Beta AI** with piece-square tables, MVV-LVA move ordering, and quiescence search (10 difficulty levels)
- **Responsive Dark-Themed UI** (`chess_game/ui.py`):
  - Scales cleanly on any resolution (with optional `F11` fullscreen) — no hardcoded 1920×1080 layout
  - Play as **White**, **Black**, or **Random** + **Flip Board** anytime
  - 3 board themes (**Classic Wood**, **Emerald**, **Midnight Slate**)
  - Crisp outlined chess glyphs, coordinate labels, last-move highlight, legal move dots & capture rings, red check highlight
  - **Exact Hint & Best Move arrows**, All Legal Moves toggle, **Pawn Promotion Picker**, **Undo**, **Move History** panel, captured pieces & material advantage
  - Background-threaded AI so the window never freezes, with click locking and generation cancellation
- **Audio & Video Backends** (`audio.py`, `video.py`):
  - MP3 SFX/BGM via `pygame` (with mute toggle and subtle Windows tone fallback)
  - Resizable MP4 video backgrounds via `opencv-python` + `Pillow`, with safe start/stop cleanup
- **Persistence** (`storage.py`):
  - Saves player stats (`W / L / D / best streak`) in `data/scores.json`
  - Remembers player name, difficulty, side, theme, mute, and fullscreen preferences in `data/settings.json`
  - Exports full games to `.pgn`

## Project Structure

```text
mychessgame/
├── main.py                      # Application entry point (DPI-aware)
├── requirements.txt             # Optional extras (pygame, opencv-python, Pillow, pytest)
├── README.md                    # Documentation
├── assets/                      # Optional drop-in media & Stockfish binary
│   └── README.md
├── chess_game/
│   ├── __init__.py
│   ├── config.py                # Themes, difficulty labels, smart asset resolver
│   ├── core.py                  # Pure-Python chess engine, FEN, SAN, PGN, perft
│   ├── ai.py                    # Built-in Negamax Alpha-Beta AI
│   ├── stockfish.py             # Zero-dep Stockfish UCI subprocess client
│   ├── engine_manager.py        # Unified AI facade with fallback
│   ├── audio.py                 # Safe audio manager + mute toggle
│   ├── video.py                 # Safe OpenCV/Pillow video background player
│   ├── storage.py               # JSON scoreboard, settings, PGN exporter
│   └── ui.py                    # Responsive Tkinter GUI
└── tests/
    ├── test_core.py             # Perft benchmarks, special moves, draws, SAN/PGN
    ├── test_ai_and_engine.py    # Tactical mate-in-1, promotions, fallback engine
    └── test_storage_config.py   # Persistence, asset lookup, settings sanitization
```

## Quick Start

### 1. Run Immediately (no install required)
```powershell
cd C:\Users\VIJAY\.gemini\antigravity\scratch\mychessgame
python main.py
```

### 2. Optional: Copy Your Existing Assets
Copy any of `stockfish.exe`, `move.mp3`, `bgm.mp3`, `launcher_bg.mp4`, and `bg.mp4` into:
```text
C:\Users\VIJAY\.gemini\antigravity\scratch\mychessgame\assets\
```
To enable MP3 audio and MP4 video backgrounds:
```powershell
pip install -r requirements.txt
```

### 3. Run Automated Tests
```powershell
pytest -v
```

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `F11` | Toggle fullscreen |
| `Esc` | Deselect piece / exit fullscreen |
| `Ctrl+Z` | Undo last move pair |
| `H` | Show Hint arrow + popup |
| `F` | Flip board |
| `M` | Mute / Unmute audio |

## Credits

Enhanced end-to-end version based on the original `mychessgame` concept by Abhinaya Gasi.

## Web Edition & Free Deployment

A standalone, zero-backend browser edition is included in [`web/`](web/) (full chess rules, built-in AI, 3 themes, sound effects, Hint/Best Move arrows, pawn promotion picker, Undo, Flip, localStorage scoreboard, and PGN download).

### Preview Locally
```powershell
python -m http.server 8080 --directory web
# Open http://localhost:8080
```

### Deploy to a Live HTTPS URL
1. **Netlify Drop (fastest, ~15s):** Visit https://app.netlify.com/drop and drag the `web/` folder onto the page to get an instant live URL.
2. **Netlify CLI / Connected Plugin:** Uses the included `netlify.toml` (`publish = "web"`).
3. **GitHub Pages (automatic):** Push this folder to a GitHub repo (`main` branch), enable **Settings → Pages → Source: GitHub Actions**; `.github/workflows/deploy-pages.yml` automatically publishes `web/`.


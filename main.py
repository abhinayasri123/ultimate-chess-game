"""Entry point for Ultimate Chess Battle."""

from __future__ import annotations

import os
import sys


def _enable_windows_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> int:
    _enable_windows_dpi_awareness()
    try:
        from chess_game.ui import ChessApp
    except ImportError as exc:
        print(f"Failed to import application modules: {exc}", file=sys.stderr)
        return 1

    app = ChessApp()
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

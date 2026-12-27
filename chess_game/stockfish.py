"""Zero-dependency Stockfish UCI engine wrapper using stdlib subprocess."""

from __future__ import annotations

import atexit
import os
import subprocess
import threading
from pathlib import Path
from typing import Optional

from .core import Board, Move


class StockfishError(RuntimeError):
    """Raised when Stockfish fails to start or respond."""


class StockfishUCI:
    """Thread-safe UCI protocol client for Stockfish."""

    def __init__(self, binary_path: Path | str, startup_timeout: float = 5.0) -> None:
        self.binary_path = Path(binary_path)
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._start(startup_timeout)
        atexit.register(self.close)

    def _start(self, startup_timeout: float) -> None:
        if not self.binary_path.is_file():
            raise StockfishError(f"Stockfish binary not found: {self.binary_path}")

        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        try:
            self._proc = subprocess.Popen(
                [str(self.binary_path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise StockfishError(f"Failed to launch Stockfish: {exc}") from exc

        self._send("uci")
        self._wait_for("uciok", timeout=startup_timeout)
        self._send("isready")
        self._wait_for("readyok", timeout=startup_timeout)

    def _send(self, command: str) -> None:
        if self._proc is None or self._proc.stdin is None or self._proc.poll() is not None:
            raise StockfishError("Stockfish process is not running")
        try:
            self._proc.stdin.write(command + "\n")
            self._proc.stdin.flush()
        except OSError as exc:
            raise StockfishError(f"Failed writing to Stockfish: {exc}") from exc

    def _wait_for(self, token: str, timeout: float = 10.0) -> str:
        if self._proc is None or self._proc.stdout is None:
            raise StockfishError("Stockfish stdout unavailable")

        result_holder: list[str] = []
        err_holder: list[Exception] = []

        def _reader() -> None:
            assert self._proc is not None and self._proc.stdout is not None
            try:
                for line in self._proc.stdout:
                    stripped = line.strip()
                    if stripped.startswith(token):
                        result_holder.append(stripped)
                        return
            except Exception as exc:  # pragma: no cover - defensive
                err_holder.append(exc)

        thread = threading.Thread(target=_reader, daemon=True)
        thread.start()
        thread.join(timeout=timeout)
        if err_holder:
            raise StockfishError(f"Stockfish read error: {err_holder[0]}")
        if not result_holder:
            raise StockfishError(f"Timed out waiting for Stockfish '{token}'")
        return result_holder[0]

    @property
    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def set_skill_level(self, difficulty: int) -> None:
        """Map UI difficulty 1..10 onto Stockfish Skill Level 0..20."""
        d = max(1, min(10, difficulty))
        skill = min(20, (d - 1) * 2 + (2 if d == 10 else 0))
        self._send(f"setoption name Skill Level value {skill}")

    def best_move(
        self,
        board: Board,
        difficulty: int = 4,
        movetime_ms: Optional[int] = None,
    ) -> Optional[Move]:
        with self._lock:
            if not self.is_alive:
                raise StockfishError("Stockfish process terminated")
            d = max(1, min(10, difficulty))
            self.set_skill_level(d)
            self._send(f"position fen {board.to_fen()}")

            if movetime_ms is not None:
                self._send(f"go movetime {max(50, int(movetime_ms))}")
                timeout = max(5.0, movetime_ms / 1000.0 + 4.0)
            else:
                # Cap both depth and time so high difficulties never hang forever
                depth = min(14, d + 1)
                mt = min(3000, 150 + d * 250)
                self._send(f"go depth {depth} movetime {mt}")
                timeout = max(6.0, mt / 1000.0 + 5.0)

            line = self._wait_for("bestmove", timeout=timeout)
            parts = line.split()
            if len(parts) < 2 or parts[1] in ("(none)", "0000"):
                return None
            move = Move.from_uci(parts[1])
            return board.find_legal_move(move.from_sq, move.to_sq, move.promotion)

    def new_game(self) -> None:
        with self._lock:
            if self.is_alive:
                try:
                    self._send("ucinewgame")
                    self._send("isready")
                    self._wait_for("readyok", timeout=3.0)
                except StockfishError:
                    pass

    def close(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
            if proc is None:
                return
            try:
                if proc.poll() is None and proc.stdin is not None:
                    proc.stdin.write("quit\n")
                    proc.stdin.flush()
                    proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

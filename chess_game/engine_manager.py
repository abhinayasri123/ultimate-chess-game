"""Unified chess engine facade combining Stockfish UCI with built-in AI fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .ai import MinimaxAI
from .config import resolve_stockfish
from .core import Board, Move
from .stockfish import StockfishError, StockfishUCI


class EngineManager:
    """Provides moves, hints, and clean shutdown regardless of Stockfish presence."""

    def __init__(self, base_dir: Optional[Path] = None, prefer_stockfish: bool = True) -> None:
        self._stockfish: Optional[StockfishUCI] = None
        self._fallback = MinimaxAI()
        self._engine_name = "Built-in AI"
        self.stockfish_path: Optional[Path] = resolve_stockfish(base_dir=base_dir)
        self.last_error: Optional[str] = None

        if prefer_stockfish and self.stockfish_path is not None:
            try:
                self._stockfish = StockfishUCI(self.stockfish_path)
                self._engine_name = "Stockfish"
            except StockfishError as exc:
                self.last_error = str(exc)
                self._stockfish = None
                self._engine_name = "Built-in AI"

    @property
    def engine_name(self) -> str:
        return self._engine_name

    @property
    def using_stockfish(self) -> bool:
        return self._stockfish is not None and self._stockfish.is_alive

    def best_move(
        self,
        board: Board,
        difficulty: int = 4,
        movetime_ms: Optional[int] = None,
    ) -> Optional[Move]:
        if board.is_game_over():
            return None

        if self._stockfish is not None:
            try:
                move = self._stockfish.best_move(
                    board,
                    difficulty=difficulty,
                    movetime_ms=movetime_ms,
                )
                if move is not None:
                    return move
            except StockfishError as exc:
                self.last_error = str(exc)
                self._stockfish.close()
                self._stockfish = None
                self._engine_name = "Built-in AI"

        time_limit = (movetime_ms / 1000.0) if movetime_ms is not None else None
        return self._fallback.choose_move(board, difficulty=difficulty, time_limit=time_limit)

    def get_hint(self, board: Board, movetime_ms: int = 350) -> Optional[Move]:
        return self.best_move(board, difficulty=8, movetime_ms=movetime_ms)

    def new_game(self) -> None:
        if self._stockfish is not None:
            self._stockfish.new_game()

    def close(self) -> None:
        if self._stockfish is not None:
            self._stockfish.close()
            self._stockfish = None

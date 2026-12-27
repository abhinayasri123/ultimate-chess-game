"""Tests for built-in AI and EngineManager fallback."""

from __future__ import annotations

from chess_game.ai import MinimaxAI
from chess_game.core import Board
from chess_game.engine_manager import EngineManager


def test_ai_finds_mate_in_one() -> None:
    # White queen on g6, king on f6, black king on h8 -> Qg7# or Qh7#
    board = Board.from_fen("7k/8/5KQ1/8/8/8/8/8 w - - 0 1")
    ai = MinimaxAI(seed=42)
    move = ai.choose_move(board, difficulty=5, time_limit=1.0)
    assert move is not None
    board.push(move)
    assert board.outcome() == ("1-0", "Checkmate")


def test_ai_promotes_pawn_when_winning() -> None:
    board = Board.from_fen("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    ai = MinimaxAI(seed=7)
    move = ai.choose_move(board, difficulty=4, time_limit=0.8)
    assert move is not None
    assert move.uci() == "a7a8q"


def test_ai_returns_none_on_finished_game() -> None:
    board = Board.from_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    ai = MinimaxAI()
    assert ai.choose_move(board, difficulty=4) is None


def test_engine_manager_falls_back_cleanly(tmp_path) -> None:
    mgr = EngineManager(base_dir=tmp_path, prefer_stockfish=True)
    try:
        assert mgr.engine_name == "Built-in AI"
        assert not mgr.using_stockfish
        board = Board()
        move = mgr.best_move(board, difficulty=2, movetime_ms=250)
        assert move is not None
        assert board.find_legal_move(move.from_sq, move.to_sq, move.promotion) is not None
        hint = mgr.get_hint(board, movetime_ms=200)
        assert hint is not None
    finally:
        mgr.close()

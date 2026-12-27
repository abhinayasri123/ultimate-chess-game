"""Automated tests for the pure-Python chess rules engine."""

from __future__ import annotations

import pytest

from chess_game.core import BLACK, WHITE, Board, Move, parse_square


def test_startpos_perft() -> None:
    board = Board()
    assert board.perft(1) == 20
    assert board.perft(2) == 400
    assert board.perft(3) == 8902


def test_kiwipete_perft() -> None:
    # Famous stress-test position covering castling, promotions, captures, en passant
    fen = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
    board = Board.from_fen(fen)
    assert board.perft(1) == 48
    assert board.perft(2) == 2039


def test_position3_en_passant_pin_perft() -> None:
    fen = "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"
    board = Board.from_fen(fen)
    assert board.perft(1) == 14
    assert board.perft(2) == 191
    assert board.perft(3) == 2812


def test_fen_roundtrip() -> None:
    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
    board = Board.from_fen(fen)
    assert board.to_fen() == fen


def test_fools_mate_checkmate_and_san() -> None:
    board = Board()
    for uci in ("f2f3", "e7e5", "g2g4", "d8h4"):
        board.push_uci(uci)
    assert board.move_history_san == ["f3", "e5", "g4", "Qh4#"]
    assert board.outcome() == ("0-1", "Checkmate")
    assert board.is_game_over()


def test_stalemate_detection() -> None:
    board = Board.from_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert board.outcome() == ("1/2-1/2", "Stalemate")


def test_insufficient_material() -> None:
    assert Board.from_fen("8/8/4k3/8/8/3K4/8/8 w - - 0 1").outcome() == (
        "1/2-1/2",
        "Insufficient material",
    )
    assert Board.from_fen("8/8/4k3/8/8/3KB3/8/8 w - - 0 1").outcome() == (
        "1/2-1/2",
        "Insufficient material",
    )
    assert Board.from_fen("8/8/4k3/8/8/3KN3/8/8 w - - 0 1").outcome() == (
        "1/2-1/2",
        "Insufficient material",
    )
    # Same-color bishops draw
    assert Board.from_fen("8/8/4k3/2b5/8/3KB3/8/8 w - - 0 1").outcome() == (
        "1/2-1/2",
        "Insufficient material",
    )
    # Opposite-color bishops are NOT automatic insufficient material
    assert Board.from_fen("8/8/4k3/3b4/8/3KB3/8/8 w - - 0 1").outcome() is None


def test_threefold_repetition() -> None:
    board = Board()
    cycle = ("g1f3", "g8f6", "f3g1", "f6g8")
    for _ in range(2):
        for uci in cycle:
            board.push_uci(uci)
    assert board.is_threefold_repetition()
    assert board.outcome() == ("1/2-1/2", "Threefold repetition")


def test_fifty_move_rule() -> None:
    board = Board.from_fen("4k3/8/8/8/8/8/4R3/4K3 w - - 100 60")
    assert board.is_fifty_move_rule()
    assert board.outcome() == ("1/2-1/2", "50-move rule")


def test_pawn_promotion_and_undo() -> None:
    board = Board.from_fen("7k/P7/8/8/8/8/8/4K3 w - - 0 1")
    assert board.is_promotion_move(parse_square("a7"), parse_square("a8"))
    orig_fen = board.to_fen()
    board.push_uci("a7a8q")
    assert board.piece_at(parse_square("a8")) == "Q"
    assert board.move_history_san[-1].startswith("a8=Q")
    board.pop()
    assert board.to_fen() == orig_fen


def test_en_passant_capture_and_undo() -> None:
    board = Board.from_fen("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    orig_fen = board.to_fen()
    move = board.push_uci("e5d6")
    assert move.is_ep
    assert board.piece_at(parse_square("d5")) is None
    assert board.piece_at(parse_square("d6")) == "P"
    assert board.move_history_san[-1] == "exd6"
    board.pop()
    assert board.to_fen() == orig_fen


def test_castling_and_san_disambiguation() -> None:
    board = Board.from_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    board.push_uci("e1g1")
    assert board.move_history_san[-1] == "O-O"
    assert board.piece_at(parse_square("f1")) == "R"
    assert board.piece_at(parse_square("g1")) == "K"
    board.push_uci("e8c8")
    assert board.move_history_san[-1] == "O-O-O"
    assert board.piece_at(parse_square("d8")) == "r"
    assert board.piece_at(parse_square("c8")) == "k"

    # Disambiguation: two knights can move to d2
    knight_board = Board.from_fen("4k3/8/8/8/8/5N2/8/1N2K3 w - - 0 1")
    san = knight_board.to_san(Move.from_uci("b1d2"))
    assert san == "Nbd2"


def test_castling_through_check_forbidden() -> None:
    board = Board.from_fen("4k3/8/8/8/8/5r2/8/R3K2R w KQ - 0 1")
    assert board.find_legal_move(parse_square("e1"), parse_square("g1")) is None


def test_captured_pieces_and_material_diff() -> None:
    board = Board()
    for uci in ("e2e4", "d7d5", "e4d5"):
        board.push_uci(uci)
    cap_w, cap_b, diff_w = board.captured_pieces()
    assert cap_w == ["p"]
    assert cap_b == []
    assert diff_w == 1


def test_pgn_export() -> None:
    board = Board()
    for uci in ("e2e4", "e7e5", "g1f3"):
        board.push_uci(uci)
    pgn = board.to_pgn(white="Alice", black="Bot", date_str="2026.12.27")
    assert '[White "Alice"]' in pgn
    assert '[Black "Bot"]' in pgn
    assert '[Date "2026.12.27"]' in pgn
    assert "1. e4 e5 2. Nf3 *" in pgn


def test_invalid_move_raises() -> None:
    board = Board()
    with pytest.raises(ValueError):
        board.push_uci("e2e5")
    assert board.turn == WHITE
    board.push_uci("e2e4")
    assert board.turn == BLACK

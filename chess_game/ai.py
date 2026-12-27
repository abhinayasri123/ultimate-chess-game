"""Built-in pure-Python chess AI using Negamax with Alpha-Beta pruning.

Used automatically whenever Stockfish is unavailable (or when the user
chooses the Built-in AI). Scales cleanly across difficulty levels 1..10.
"""

from __future__ import annotations

import random
import time
from typing import Dict, List, Optional, Tuple

from .core import BLACK, WHITE, Board, Move, piece_color, square_file, square_rank

PIECE_VALUES_CP: Dict[str, int] = {
    "P": 100,
    "N": 320,
    "B": 330,
    "R": 500,
    "Q": 900,
    "K": 20000,
}

# Piece-square tables from White's perspective (rank 8 at index 0 .. rank 1 at index 7)
PST_PAWN = [
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0,
]

PST_KNIGHT = [
    -50,-40,-30,-30,-30,-30,-40,-50,
    -40,-20,  0,  0,  0,  0,-20,-40,
    -30,  0, 10, 15, 15, 10,  0,-30,
    -30,  5, 15, 20, 20, 15,  5,-30,
    -30,  0, 15, 20, 20, 15,  0,-30,
    -30,  5, 10, 15, 15, 10,  5,-30,
    -40,-20,  0,  5,  5,  0,-20,-40,
    -50,-40,-30,-30,-30,-30,-40,-50,
]

PST_BISHOP = [
    -20,-10,-10,-10,-10,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5, 10, 10,  5,  0,-10,
    -10,  5,  5, 10, 10,  5,  5,-10,
    -10,  0, 10, 10, 10, 10,  0,-10,
    -10, 10, 10, 10, 10, 10, 10,-10,
    -10,  5,  0,  0,  0,  0,  5,-10,
    -20,-10,-10,-10,-10,-10,-10,-20,
]

PST_ROOK = [
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0,
]

PST_QUEEN = [
    -20,-10,-10, -5, -5,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5,  5,  5,  5,  0,-10,
     -5,  0,  5,  5,  5,  5,  0, -5,
      0,  0,  5,  5,  5,  5,  0, -5,
    -10,  5,  5,  5,  5,  5,  0,-10,
    -10,  0,  5,  0,  0,  0,  0,-10,
    -20,-10,-10, -5, -5,-10,-10,-20,
]

PST_KING_MID = [
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -20,-30,-30,-40,-40,-30,-30,-20,
    -10,-20,-20,-20,-20,-20,-20,-10,
     20, 20,  0,  0,  0,  0, 20, 20,
     20, 30, 10,  0,  0, 10, 30, 20,
]

PST_KING_END = [
    -50,-40,-30,-20,-20,-30,-40,-50,
    -30,-20,-10,  0,  0,-10,-20,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-30,  0,  0,  0,  0,-30,-30,
    -50,-30,-30,-30,-30,-30,-30,-50,
]

PST_MAP: Dict[str, List[int]] = {
    "P": PST_PAWN,
    "N": PST_KNIGHT,
    "B": PST_BISHOP,
    "R": PST_ROOK,
    "Q": PST_QUEEN,
    "K": PST_KING_MID,
}

MATE_SCORE = 100000
INF = 1000000


def _is_endgame(board: Board) -> bool:
    queens = 0
    minor_or_rook = 0
    for p in board.squares:
        if p is None:
            continue
        pt = p.upper()
        if pt == "Q":
            queens += 1
        elif pt in ("R", "B", "N"):
            minor_or_rook += 1
    return queens == 0 or (queens <= 2 and minor_or_rook <= 2)


def evaluate(board: Board) -> int:
    """Evaluate position in centipawns from the side-to-move's perspective."""
    endgame = _is_endgame(board)
    score = 0
    for sq, piece in enumerate(board.squares):
        if piece is None:
            continue
        pt = piece.upper()
        val = PIECE_VALUES_CP[pt]
        f = square_file(sq)
        r = square_rank(sq)
        if pt == "K" and endgame:
            table = PST_KING_END
        else:
            table = PST_MAP[pt]
        if piece.isupper():
            pst_idx = (7 - r) * 8 + f
            score += val + table[pst_idx]
        else:
            pst_idx = r * 8 + f
            score -= val + table[pst_idx]
    return score if board.turn == WHITE else -score


def _score_move(board: Board, move: Move) -> int:
    """MVV-LVA + promotion heuristic for alpha-beta move ordering."""
    score = 0
    victim = board.squares[move.to_sq]
    if victim is not None:
        attacker = board.squares[move.from_sq]
        att_val = PIECE_VALUES_CP[attacker.upper()] if attacker else 0
        score += 10 * PIECE_VALUES_CP[victim.upper()] - att_val
    elif move.is_ep:
        score += 10 * PIECE_VALUES_CP["P"] - PIECE_VALUES_CP["P"]
    if move.promotion is not None:
        score += 800 + PIECE_VALUES_CP[move.promotion]
    if move.is_castle:
        score += 60
    return score


class _SearchTimeout(Exception):
    pass


class MinimaxAI:
    """Iterative-deepening Negamax AI with Alpha-Beta and quiescence search."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self._deadline: Optional[float] = None
        self._nodes = 0

    @staticmethod
    def _difficulty_params(difficulty: int) -> Tuple[int, float, int]:
        """Return (max_depth, time_limit_sec, noise_cp) for difficulty 1..10."""
        d = max(1, min(10, difficulty))
        table = {
            1: (1, 0.20, 220),
            2: (1, 0.30, 110),
            3: (2, 0.45, 70),
            4: (2, 0.65, 35),
            5: (2, 0.90, 12),
            6: (3, 1.20, 5),
            7: (3, 1.60, 0),
            8: (3, 2.20, 0),
            9: (4, 3.00, 0),
            10: (4, 4.50, 0),
        }
        return table[d]

    def choose_move(
        self,
        board: Board,
        difficulty: int = 4,
        time_limit: Optional[float] = None,
    ) -> Optional[Move]:
        legal = board.legal_moves()
        if not legal:
            return None
        if len(legal) == 1:
            return legal[0]

        max_depth, default_time, noise_cp = self._difficulty_params(difficulty)
        budget = time_limit if time_limit is not None else default_time
        self._deadline = time.monotonic() + max(0.05, budget)
        self._nodes = 0

        work_board = board.copy()
        ordered = sorted(legal, key=lambda m: _score_move(work_board, m), reverse=True)
        best_scores: List[Tuple[Move, int]] = [(ordered[0], -INF)]

        best_move: Move = ordered[0]
        try:
            for depth in range(1, max_depth + 1):
                depth_results: List[Tuple[Move, int]] = []
                # Keep full window at shallow noisy roots so noise selection
                # compares true scores instead of fail-low bounds.
                use_full_window = noise_cp > 0 and depth <= 2
                alpha = -INF
                beta = INF
                iter_best_move = ordered[0]
                iter_best_val = -INF
                for move in ordered:
                    self._check_time()
                    work_board.push(move)
                    if use_full_window:
                        val = -self._negamax(work_board, depth - 1, -INF, INF, ply=1)
                    else:
                        val = -self._negamax(work_board, depth - 1, -beta, -alpha, ply=1)
                    work_board.pop()
                    depth_results.append((move, val))
                    if val > iter_best_val:
                        iter_best_val = val
                        iter_best_move = move
                    if not use_full_window and val > alpha:
                        alpha = val
                depth_results.sort(key=lambda item: item[1], reverse=True)
                best_scores = depth_results
                best_move = iter_best_move
                ordered = [m for m, _ in depth_results]
                # Stop early if forced mate found
                if iter_best_val >= MATE_SCORE - 100:
                    break
        except _SearchTimeout:
            pass

        if noise_cp > 0 and len(best_scores) > 1:
            top_score = best_scores[0][1]
            # Avoid blundering away a forced mate even on low levels
            if top_score < MATE_SCORE - 100:
                candidates = [
                    (m, s) for m, s in best_scores if top_score - s <= noise_cp
                ]
                if candidates:
                    return self._rng.choice(candidates)[0]

        return best_move

    def _check_time(self) -> None:
        self._nodes += 1
        if self._deadline is not None and (self._nodes & 255) == 0:
            if time.monotonic() >= self._deadline:
                raise _SearchTimeout()

    def _negamax(self, board: Board, depth: int, alpha: int, beta: int, ply: int) -> int:
        self._check_time()

        if board.is_fifty_move_rule() or board.is_threefold_repetition() or board.is_insufficient_material():
            return 0

        legal = board.legal_moves()
        if not legal:
            if board.is_in_check(board.turn):
                return -(MATE_SCORE - ply)
            return 0

        if depth <= 0:
            return self._quiescence(board, alpha, beta, q_depth=2)

        ordered = sorted(legal, key=lambda m: _score_move(board, m), reverse=True)
        best = -INF
        for move in ordered:
            board.push(move)
            val = -self._negamax(board, depth - 1, -beta, -alpha, ply + 1)
            board.pop()
            if val > best:
                best = val
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best

    def _quiescence(self, board: Board, alpha: int, beta: int, q_depth: int) -> int:
        self._check_time()
        stand_pat = evaluate(board)
        if q_depth <= 0:
            return stand_pat
        if stand_pat >= beta:
            return beta
        if stand_pat > alpha:
            alpha = stand_pat

        captures = [m for m in board.legal_moves() if board.is_capture(m)]
        captures.sort(key=lambda m: _score_move(board, m), reverse=True)

        for move in captures:
            board.push(move)
            score = -self._quiescence(board, -beta, -alpha, q_depth - 1)
            board.pop()
            if score >= beta:
                return beta
            if score > alpha:
                alpha = score
        return alpha

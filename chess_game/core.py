"""Pure-Python, zero-dependency chess rules engine.

Supports:
- Full legal move generation (castling, en passant, promotions)
- Exact check, checkmate, stalemate, 50-move, threefold repetition,
  and insufficient material detection
- Push / pop (undo) with full state restoration
- FEN import / export
- Standard Algebraic Notation (SAN) and PGN export
- Captured pieces & material balance
- Perft benchmarking for rule verification
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple

WHITE = True
BLACK = False

CASTLE_WK = 1
CASTLE_WQ = 2
CASTLE_BK = 4
CASTLE_BQ = 8

STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

FILES = "abcdefgh"
RANKS = "12345678"

KNIGHT_OFFSETS = [
    (-2, -1), (-2, 1), (-1, -2), (-1, 2),
    (1, -2), (1, 2), (2, -1), (2, 1),
]
KING_OFFSETS = [
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1),           (0, 1),
    (1, -1),  (1, 0),  (1, 1),
]
BISHOP_DIRS = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
ROOK_DIRS = [(-1, 0), (1, 0), (0, -1), (0, 1)]
QUEEN_DIRS = BISHOP_DIRS + ROOK_DIRS

MATERIAL_SCORE = {"P": 1, "N": 3, "B": 3, "R": 5, "Q": 9, "K": 0}


def square_index(file_idx: int, rank_idx: int) -> int:
    """Convert (file 0..7, rank 0..7) where rank 0 is rank '1' to 0..63."""
    return rank_idx * 8 + file_idx


def square_file(sq: int) -> int:
    return sq & 7


def square_rank(sq: int) -> int:
    return sq >> 3


def square_name(sq: int) -> str:
    return FILES[square_file(sq)] + RANKS[square_rank(sq)]


def parse_square(name: str) -> int:
    if len(name) != 2 or name[0] not in FILES or name[1] not in RANKS:
        raise ValueError(f"Invalid square name: {name!r}")
    return square_index(FILES.index(name[0]), RANKS.index(name[1]))


def piece_color(piece: str) -> bool:
    return piece.isupper()


def is_opponent(piece: Optional[str], side: bool) -> bool:
    return piece is not None and piece_color(piece) != side


@dataclass(frozen=True)
class Move:
    from_sq: int
    to_sq: int
    promotion: Optional[str] = None  # uppercase: 'Q', 'R', 'B', 'N'
    is_ep: bool = False
    is_castle: bool = False

    def uci(self) -> str:
        promo = self.promotion.lower() if self.promotion else ""
        return f"{square_name(self.from_sq)}{square_name(self.to_sq)}{promo}"

    @classmethod
    def from_uci(cls, uci: str) -> "Move":
        text = uci.strip()
        if len(text) not in (4, 5):
            raise ValueError(f"Invalid UCI move: {uci!r}")
        from_sq = parse_square(text[:2])
        to_sq = parse_square(text[2:4])
        promo = text[4].upper() if len(text) == 5 else None
        if promo is not None and promo not in ("Q", "R", "B", "N"):
            raise ValueError(f"Invalid promotion piece: {promo!r}")
        return cls(from_sq=from_sq, to_sq=to_sq, promotion=promo)


@dataclass
class _UndoState:
    move: Move
    moved_piece: str
    captured_piece: Optional[str]
    captured_sq: Optional[int]
    castling: int
    ep_square: Optional[int]
    halfmove: int
    fullmove: int
    san: Optional[str]
    position_key: Tuple


@dataclass
class Board:
    squares: List[Optional[str]] = field(default_factory=lambda: [None] * 64)
    turn: bool = WHITE
    castling: int = CASTLE_WK | CASTLE_WQ | CASTLE_BK | CASTLE_BQ
    ep_square: Optional[int] = None
    halfmove: int = 0
    fullmove: int = 1
    _undo_stack: List[_UndoState] = field(default_factory=list, repr=False)
    _position_counts: Dict[Tuple, int] = field(default_factory=dict, repr=False)
    move_history_san: List[str] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if all(p is None for p in self.squares) and not self._position_counts:
            self.load_fen(STARTING_FEN)
        elif not self._position_counts:
            key = self.position_key()
            self._position_counts[key] = 1

    # ------------------------------------------------------------------
    # Copying & reset
    # ------------------------------------------------------------------
    def reset(self) -> None:
        self.load_fen(STARTING_FEN)

    def copy(self) -> "Board":
        new_board = Board.__new__(Board)
        new_board.squares = self.squares.copy()
        new_board.turn = self.turn
        new_board.castling = self.castling
        new_board.ep_square = self.ep_square
        new_board.halfmove = self.halfmove
        new_board.fullmove = self.fullmove
        new_board._undo_stack = list(self._undo_stack)
        new_board._position_counts = dict(self._position_counts)
        new_board.move_history_san = list(self.move_history_san)
        return new_board

    # ------------------------------------------------------------------
    # FEN
    # ------------------------------------------------------------------
    @classmethod
    def from_fen(cls, fen: str) -> "Board":
        board = cls.__new__(cls)
        board.squares = [None] * 64
        board._undo_stack = []
        board._position_counts = {}
        board.move_history_san = []
        board.load_fen(fen)
        return board

    def load_fen(self, fen: str) -> None:
        parts = fen.strip().split()
        if len(parts) < 4:
            raise ValueError(f"Invalid FEN: {fen!r}")
        placement, turn_str, castle_str, ep_str = parts[:4]
        halfmove_str = parts[4] if len(parts) > 4 else "0"
        fullmove_str = parts[5] if len(parts) > 5 else "1"

        ranks = placement.split("/")
        if len(ranks) != 8:
            raise ValueError(f"Invalid FEN board placement: {placement!r}")

        squares: List[Optional[str]] = [None] * 64
        for r_idx, rank_str in enumerate(ranks):
            rank = 7 - r_idx
            file_i = 0
            for ch in rank_str:
                if ch.isdigit():
                    file_i += int(ch)
                elif ch in "PNBRQKpnbrqk":
                    if file_i >= 8:
                        raise ValueError(f"FEN rank overflow: {rank_str!r}")
                    squares[square_index(file_i, rank)] = ch
                    file_i += 1
                else:
                    raise ValueError(f"Invalid FEN piece char: {ch!r}")
            if file_i != 8:
                raise ValueError(f"FEN rank incomplete: {rank_str!r}")

        self.squares = squares
        self.turn = WHITE if turn_str == "w" else BLACK
        self.castling = 0
        if "K" in castle_str:
            self.castling |= CASTLE_WK
        if "Q" in castle_str:
            self.castling |= CASTLE_WQ
        if "k" in castle_str:
            self.castling |= CASTLE_BK
        if "q" in castle_str:
            self.castling |= CASTLE_BQ
        self.ep_square = None if ep_str == "-" else parse_square(ep_str)
        self.halfmove = int(halfmove_str)
        self.fullmove = int(fullmove_str)
        self._undo_stack = []
        self.move_history_san = []
        self._position_counts = {self.position_key(): 1}

    def to_fen(self) -> str:
        rows: List[str] = []
        for rank in range(7, -1, -1):
            empty = 0
            row_chars: List[str] = []
            for file_i in range(8):
                piece = self.squares[square_index(file_i, rank)]
                if piece is None:
                    empty += 1
                else:
                    if empty:
                        row_chars.append(str(empty))
                        empty = 0
                    row_chars.append(piece)
            if empty:
                row_chars.append(str(empty))
            rows.append("".join(row_chars))
        turn_str = "w" if self.turn == WHITE else "b"
        castle_str = (
            ("K" if self.castling & CASTLE_WK else "")
            + ("Q" if self.castling & CASTLE_WQ else "")
            + ("k" if self.castling & CASTLE_BK else "")
            + ("q" if self.castling & CASTLE_BQ else "")
        ) or "-"
        ep_str = "-" if self.ep_square is None else square_name(self.ep_square)
        return f"{'/'.join(rows)} {turn_str} {castle_str} {ep_str} {self.halfmove} {self.fullmove}"

    def position_key(self) -> Tuple:
        """Hashable key for threefold repetition (includes meaningful ep square)."""
        ep = self.ep_square
        if ep is not None:
            # Only include ep square if an opposing pawn can legally capture it
            pawn = "P" if self.turn == WHITE else "p"
            ep_file = square_file(ep)
            src_rank = 4 if self.turn == WHITE else 3
            can_ep = False
            for df in (-1, 1):
                nf = ep_file + df
                if 0 <= nf < 8 and self.squares[square_index(nf, src_rank)] == pawn:
                    can_ep = True
                    break
            if not can_ep:
                ep = None
        return (tuple(self.squares), self.turn, self.castling, ep)

    # ------------------------------------------------------------------
    # Piece queries & attacks
    # ------------------------------------------------------------------
    def piece_at(self, sq: int) -> Optional[str]:
        return self.squares[sq]

    def king_square(self, color: bool) -> Optional[int]:
        target = "K" if color == WHITE else "k"
        for sq, piece in enumerate(self.squares):
            if piece == target:
                return sq
        return None

    def is_square_attacked(self, sq: int, by_color: bool) -> bool:
        f, r = square_file(sq), square_rank(sq)
        sq_list = self.squares

        # Pawn attacks
        pawn = "P" if by_color == WHITE else "p"
        pawn_src_r = r - 1 if by_color == WHITE else r + 1
        if 0 <= pawn_src_r < 8:
            for df in (-1, 1):
                nf = f + df
                if 0 <= nf < 8 and sq_list[pawn_src_r * 8 + nf] == pawn:
                    return True

        # Knight attacks
        knight = "N" if by_color == WHITE else "n"
        for df, dr in KNIGHT_OFFSETS:
            nf, nr = f + df, r + dr
            if 0 <= nf < 8 and 0 <= nr < 8 and sq_list[nr * 8 + nf] == knight:
                return True

        # King attacks
        king = "K" if by_color == WHITE else "k"
        for df, dr in KING_OFFSETS:
            nf, nr = f + df, r + dr
            if 0 <= nf < 8 and 0 <= nr < 8 and sq_list[nr * 8 + nf] == king:
                return True

        # Bishop / Queen diagonals
        bishop = "B" if by_color == WHITE else "b"
        queen = "Q" if by_color == WHITE else "q"
        for df, dr in BISHOP_DIRS:
            nf, nr = f + df, r + dr
            while 0 <= nf < 8 and 0 <= nr < 8:
                p = sq_list[nr * 8 + nf]
                if p is not None:
                    if p == bishop or p == queen:
                        return True
                    break
                nf += df
                nr += dr

        # Rook / Queen orthogonals
        rook = "R" if by_color == WHITE else "r"
        for df, dr in ROOK_DIRS:
            nf, nr = f + df, r + dr
            while 0 <= nf < 8 and 0 <= nr < 8:
                p = sq_list[nr * 8 + nf]
                if p is not None:
                    if p == rook or p == queen:
                        return True
                    break
                nf += df
                nr += dr

        return False

    def is_in_check(self, color: Optional[bool] = None) -> bool:
        side = self.turn if color is None else color
        ksq = self.king_square(side)
        if ksq is None:
            return False
        return self.is_square_attacked(ksq, not side)

    # ------------------------------------------------------------------
    # Move generation
    # ------------------------------------------------------------------
    def _pseudo_legal_moves(self) -> List[Move]:
        moves: List[Move] = []
        side = self.turn
        sq_list = self.squares

        for sq in range(64):
            piece = sq_list[sq]
            if piece is None or piece_color(piece) != side:
                continue
            ptype = piece.upper()
            f, r = square_file(sq), square_rank(sq)

            if ptype == "P":
                direction = 1 if side == WHITE else -1
                start_rank = 1 if side == WHITE else 6
                promo_rank = 7 if side == WHITE else 0
                nr = r + direction

                if 0 <= nr < 8:
                    # Single push
                    fwd = nr * 8 + f
                    if sq_list[fwd] is None:
                        if nr == promo_rank:
                            for promo in ("Q", "R", "B", "N"):
                                moves.append(Move(sq, fwd, promotion=promo))
                        else:
                            moves.append(Move(sq, fwd))
                            # Double push
                            if r == start_rank:
                                fwd2 = (r + 2 * direction) * 8 + f
                                if sq_list[fwd2] is None:
                                    moves.append(Move(sq, fwd2))

                    # Captures & en passant
                    for df in (-1, 1):
                        nf = f + df
                        if 0 <= nf < 8:
                            target_sq = nr * 8 + nf
                            target = sq_list[target_sq]
                            if is_opponent(target, side):
                                if nr == promo_rank:
                                    for promo in ("Q", "R", "B", "N"):
                                        moves.append(Move(sq, target_sq, promotion=promo))
                                else:
                                    moves.append(Move(sq, target_sq))
                            elif target_sq == self.ep_square:
                                moves.append(Move(sq, target_sq, is_ep=True))

            elif ptype == "N":
                for df, dr in KNIGHT_OFFSETS:
                    nf, nr = f + df, r + dr
                    if 0 <= nf < 8 and 0 <= nr < 8:
                        target_sq = nr * 8 + nf
                        target = sq_list[target_sq]
                        if target is None or piece_color(target) != side:
                            moves.append(Move(sq, target_sq))

            elif ptype in ("B", "R", "Q"):
                dirs = BISHOP_DIRS if ptype == "B" else (ROOK_DIRS if ptype == "R" else QUEEN_DIRS)
                for df, dr in dirs:
                    nf, nr = f + df, r + dr
                    while 0 <= nf < 8 and 0 <= nr < 8:
                        target_sq = nr * 8 + nf
                        target = sq_list[target_sq]
                        if target is None:
                            moves.append(Move(sq, target_sq))
                        elif piece_color(target) != side:
                            moves.append(Move(sq, target_sq))
                            break
                        else:
                            break
                        nf += df
                        nr += dr

            elif ptype == "K":
                for df, dr in KING_OFFSETS:
                    nf, nr = f + df, r + dr
                    if 0 <= nf < 8 and 0 <= nr < 8:
                        target_sq = nr * 8 + nf
                        target = sq_list[target_sq]
                        if target is None or piece_color(target) != side:
                            moves.append(Move(sq, target_sq))

                # Castling
                if side == WHITE and sq == 4:
                    if (self.castling & CASTLE_WK) and sq_list[5] is None and sq_list[6] is None:
                        if sq_list[7] == "R":
                            if not (
                                self.is_square_attacked(4, BLACK)
                                or self.is_square_attacked(5, BLACK)
                                or self.is_square_attacked(6, BLACK)
                            ):
                                moves.append(Move(4, 6, is_castle=True))
                    if (
                        (self.castling & CASTLE_WQ)
                        and sq_list[3] is None
                        and sq_list[2] is None
                        and sq_list[1] is None
                    ):
                        if sq_list[0] == "R":
                            if not (
                                self.is_square_attacked(4, BLACK)
                                or self.is_square_attacked(3, BLACK)
                                or self.is_square_attacked(2, BLACK)
                            ):
                                moves.append(Move(4, 2, is_castle=True))
                elif side == BLACK and sq == 60:
                    if (self.castling & CASTLE_BK) and sq_list[61] is None and sq_list[62] is None:
                        if sq_list[63] == "r":
                            if not (
                                self.is_square_attacked(60, WHITE)
                                or self.is_square_attacked(61, WHITE)
                                or self.is_square_attacked(62, WHITE)
                            ):
                                moves.append(Move(60, 62, is_castle=True))
                    if (
                        (self.castling & CASTLE_BQ)
                        and sq_list[59] is None
                        and sq_list[58] is None
                        and sq_list[57] is None
                    ):
                        if sq_list[56] == "r":
                            if not (
                                self.is_square_attacked(60, WHITE)
                                or self.is_square_attacked(59, WHITE)
                                or self.is_square_attacked(58, WHITE)
                            ):
                                moves.append(Move(60, 58, is_castle=True))

        return moves

    def legal_moves(self) -> List[Move]:
        side = self.turn
        legal: List[Move] = []
        for move in self._pseudo_legal_moves():
            self._push_raw(move, record_san=False, track_repetition=False)
            if not self.is_in_check(side):
                legal.append(move)
            self._pop_raw(track_repetition=False)
        return legal

    def legal_moves_from(self, sq: int) -> List[Move]:
        return [m for m in self.legal_moves() if m.from_sq == sq]

    def find_legal_move(
        self, from_sq: int, to_sq: int, promotion: Optional[str] = None
    ) -> Optional[Move]:
        matches = [m for m in self.legal_moves() if m.from_sq == from_sq and m.to_sq == to_sq]
        if not matches:
            return None
        if promotion is not None:
            promo_upper = promotion.upper()
            for m in matches:
                if m.promotion == promo_upper:
                    return m
            return None
        return matches[0]

    def is_promotion_move(self, from_sq: int, to_sq: int) -> bool:
        return any(
            m.from_sq == from_sq and m.to_sq == to_sq and m.promotion is not None
            for m in self.legal_moves()
        )

    def is_capture(self, move: Move) -> bool:
        return self.squares[move.to_sq] is not None or move.is_ep

    # ------------------------------------------------------------------
    # Push / Pop
    # ------------------------------------------------------------------
    def _push_raw(self, move: Move, record_san: bool, track_repetition: bool) -> _UndoState:
        moved_piece = self.squares[move.from_sq]
        if moved_piece is None:
            raise ValueError(f"No piece on source square {square_name(move.from_sq)}")

        san: Optional[str] = None
        if record_san:
            san = self.to_san(move)

        captured_sq: Optional[int] = move.to_sq
        if move.is_ep:
            captured_sq = move.to_sq - 8 if self.turn == WHITE else move.to_sq + 8
        captured_piece = self.squares[captured_sq] if captured_sq is not None else None
        if captured_piece is None:
            captured_sq = None

        undo = _UndoState(
            move=move,
            moved_piece=moved_piece,
            captured_piece=captured_piece,
            captured_sq=captured_sq,
            castling=self.castling,
            ep_square=self.ep_square,
            halfmove=self.halfmove,
            fullmove=self.fullmove,
            san=san,
            position_key=(),
        )

        # Remove moved piece
        self.squares[move.from_sq] = None

        # Remove captured en passant pawn
        if move.is_ep and captured_sq is not None:
            self.squares[captured_sq] = None

        # Place piece (handling promotion)
        if move.promotion is not None:
            self.squares[move.to_sq] = move.promotion if self.turn == WHITE else move.promotion.lower()
        else:
            self.squares[move.to_sq] = moved_piece

        # Move rook on castling
        if move.is_castle:
            if move.to_sq == 6:
                self.squares[5] = self.squares[7]
                self.squares[7] = None
            elif move.to_sq == 2:
                self.squares[3] = self.squares[0]
                self.squares[0] = None
            elif move.to_sq == 62:
                self.squares[61] = self.squares[63]
                self.squares[63] = None
            elif move.to_sq == 58:
                self.squares[59] = self.squares[56]
                self.squares[56] = None

        # Update castling rights
        if moved_piece == "K":
            self.castling &= ~(CASTLE_WK | CASTLE_WQ)
        elif moved_piece == "k":
            self.castling &= ~(CASTLE_BK | CASTLE_BQ)

        for sq in (move.from_sq, move.to_sq):
            if sq == 0:
                self.castling &= ~CASTLE_WQ
            elif sq == 7:
                self.castling &= ~CASTLE_WK
            elif sq == 56:
                self.castling &= ~CASTLE_BQ
            elif sq == 63:
                self.castling &= ~CASTLE_BK

        # Update en passant target square
        self.ep_square = None
        if moved_piece.upper() == "P" and abs(move.to_sq - move.from_sq) == 16:
            self.ep_square = (move.from_sq + move.to_sq) // 2

        # Update halfmove & fullmove clocks
        if moved_piece.upper() == "P" or captured_piece is not None:
            self.halfmove = 0
        else:
            self.halfmove += 1

        if self.turn == BLACK:
            self.fullmove += 1

        self.turn = not self.turn

        if track_repetition:
            key = self.position_key()
            undo.position_key = key
            self._position_counts[key] = self._position_counts.get(key, 0) + 1

        if record_san and san is not None:
            self.move_history_san.append(san)

        self._undo_stack.append(undo)
        return undo

    def _pop_raw(self, track_repetition: bool) -> _UndoState:
        if not self._undo_stack:
            raise IndexError("No moves to undo")
        undo = self._undo_stack.pop()
        move = undo.move

        if track_repetition and undo.position_key:
            count = self._position_counts.get(undo.position_key, 0)
            if count <= 1:
                self._position_counts.pop(undo.position_key, None)
            else:
                self._position_counts[undo.position_key] = count - 1

        if undo.san is not None and self.move_history_san:
            self.move_history_san.pop()

        self.turn = not self.turn
        self.castling = undo.castling
        self.ep_square = undo.ep_square
        self.halfmove = undo.halfmove
        self.fullmove = undo.fullmove

        # Restore rook on castling
        if move.is_castle:
            if move.to_sq == 6:
                self.squares[7] = self.squares[5]
                self.squares[5] = None
            elif move.to_sq == 2:
                self.squares[0] = self.squares[3]
                self.squares[3] = None
            elif move.to_sq == 62:
                self.squares[63] = self.squares[61]
                self.squares[61] = None
            elif move.to_sq == 58:
                self.squares[56] = self.squares[59]
                self.squares[59] = None

        self.squares[move.from_sq] = undo.moved_piece
        if move.is_ep:
            self.squares[move.to_sq] = None
            if undo.captured_sq is not None:
                self.squares[undo.captured_sq] = undo.captured_piece
        else:
            self.squares[move.to_sq] = undo.captured_piece

        return undo

    def push(self, move: Move) -> None:
        """Push a validated move (normalizes ep/castle flags)."""
        resolved = self.find_legal_move(move.from_sq, move.to_sq, move.promotion)
        if resolved is None:
            raise ValueError(f"Illegal move: {move.uci()} in FEN {self.to_fen()}")
        self._push_raw(resolved, record_san=True, track_repetition=True)

    def push_uci(self, uci: str) -> Move:
        move = Move.from_uci(uci)
        resolved = self.find_legal_move(move.from_sq, move.to_sq, move.promotion)
        if resolved is None:
            raise ValueError(f"Illegal UCI move: {uci!r} in FEN {self.to_fen()}")
        self._push_raw(resolved, record_san=True, track_repetition=True)
        return resolved

    def pop(self) -> Move:
        undo = self._pop_raw(track_repetition=True)
        return undo.move

    @property
    def last_move(self) -> Optional[Move]:
        return self._undo_stack[-1].move if self._undo_stack else None

    @property
    def move_count(self) -> int:
        return len(self._undo_stack)

    # ------------------------------------------------------------------
    # SAN & PGN
    # ------------------------------------------------------------------
    def to_san(self, move: Move) -> str:
        resolved = self.find_legal_move(move.from_sq, move.to_sq, move.promotion)
        if resolved is None:
            raise ValueError(f"Illegal move for SAN: {move.uci()}")
        move = resolved
        piece = self.squares[move.from_sq]
        assert piece is not None
        ptype = piece.upper()
        capture = self.is_capture(move)

        if move.is_castle:
            base = "O-O" if square_file(move.to_sq) == 6 else "O-O-O"
        elif ptype == "P":
            if capture:
                base = f"{FILES[square_file(move.from_sq)]}x{square_name(move.to_sq)}"
            else:
                base = square_name(move.to_sq)
            if move.promotion:
                base += f"={move.promotion.upper()}"
        else:
            disambig = ""
            others = [
                m
                for m in self.legal_moves()
                if m.from_sq != move.from_sq
                and m.to_sq == move.to_sq
                and self.squares[m.from_sq] == piece
            ]
            if others:
                same_file = any(square_file(m.from_sq) == square_file(move.from_sq) for m in others)
                same_rank = any(square_rank(m.from_sq) == square_rank(move.from_sq) for m in others)
                if not same_file:
                    disambig = FILES[square_file(move.from_sq)]
                elif not same_rank:
                    disambig = RANKS[square_rank(move.from_sq)]
                else:
                    disambig = square_name(move.from_sq)
            cap_str = "x" if capture else ""
            base = f"{ptype}{disambig}{cap_str}{square_name(move.to_sq)}"

        # Check / Checkmate suffix
        self._push_raw(move, record_san=False, track_repetition=False)
        if self.is_in_check(self.turn):
            suffix = "#" if not self.legal_moves() else "+"
        else:
            suffix = ""
        self._pop_raw(track_repetition=False)
        return base + suffix

    def formatted_move_pairs(self) -> List[Tuple[int, str, str]]:
        pairs: List[Tuple[int, str, str]] = []
        sans = self.move_history_san
        for idx in range(0, len(sans), 2):
            white_move = sans[idx]
            black_move = sans[idx + 1] if idx + 1 < len(sans) else ""
            pairs.append((idx // 2 + 1, white_move, black_move))
        return pairs

    def to_pgn(
        self,
        white: str = "Player",
        black: str = "AI",
        event: str = "Ultimate Chess Battle",
        result: Optional[str] = None,
        date_str: Optional[str] = None,
    ) -> str:
        res = result if result is not None else self.result()
        dt = date_str or date.today().strftime("%Y.%m.%d")
        headers = [
            f'[Event "{event}"]',
            '[Site "Desktop"]',
            f'[Date "{dt}"]',
            '[Round "-"]',
            f'[White "{white}"]',
            f'[Black "{black}"]',
            f'[Result "{res}"]',
        ]
        body_tokens: List[str] = []
        for num, w_san, b_san in self.formatted_move_pairs():
            body_tokens.append(f"{num}. {w_san}")
            if b_san:
                body_tokens.append(b_san)
        body_tokens.append(res)
        return "\n".join(headers) + "\n\n" + " ".join(body_tokens) + "\n"

    # ------------------------------------------------------------------
    # Game-over detection
    # ------------------------------------------------------------------
    def is_insufficient_material(self) -> bool:
        pieces: List[Tuple[str, int]] = [
            (p, sq) for sq, p in enumerate(self.squares) if p is not None and p.upper() != "K"
        ]
        if not pieces:
            return True
        if len(pieces) == 1 and pieces[0][0].upper() in ("B", "N"):
            return True
        if len(pieces) == 2:
            (p1, s1), (p2, s2) = pieces
            if p1.upper() == "B" and p2.upper() == "B":
                # Same square color for both bishops
                c1 = (square_file(s1) + square_rank(s1)) & 1
                c2 = (square_file(s2) + square_rank(s2)) & 1
                if c1 == c2:
                    return True
        return False

    def is_threefold_repetition(self) -> bool:
        return self._position_counts.get(self.position_key(), 0) >= 3

    def is_fifty_move_rule(self) -> bool:
        return self.halfmove >= 100

    def outcome(self) -> Optional[Tuple[str, str]]:
        """Return (result_str, reason) if game is over, else None."""
        legal = self.legal_moves()
        if not legal:
            if self.is_in_check(self.turn):
                winner = "0-1" if self.turn == WHITE else "1-0"
                return (winner, "Checkmate")
            return ("1/2-1/2", "Stalemate")
        if self.is_insufficient_material():
            return ("1/2-1/2", "Insufficient material")
        if self.is_fifty_move_rule():
            return ("1/2-1/2", "50-move rule")
        if self.is_threefold_repetition():
            return ("1/2-1/2", "Threefold repetition")
        return None

    def is_game_over(self) -> bool:
        return self.outcome() is not None

    def result(self) -> str:
        out = self.outcome()
        return out[0] if out is not None else "*"

    # ------------------------------------------------------------------
    # Captured pieces & material balance
    # ------------------------------------------------------------------
    def captured_pieces(self) -> Tuple[List[str], List[str], int]:
        """Return (captured_by_white, captured_by_black, material_diff_for_white)."""
        initial = {"P": 8, "N": 2, "B": 2, "R": 2, "Q": 1}
        current_w = {k: 0 for k in initial}
        current_b = {k: 0 for k in initial}
        score_w = 0
        score_b = 0

        for p in self.squares:
            if p is None or p.upper() == "K":
                continue
            pt = p.upper()
            if p.isupper():
                current_w[pt] += 1
                score_w += MATERIAL_SCORE[pt]
            else:
                current_b[pt] += 1
                score_b += MATERIAL_SCORE[pt]

        captured_by_white: List[str] = []
        captured_by_black: List[str] = []
        for pt in ("Q", "R", "B", "N", "P"):
            missing_b = max(0, initial[pt] - current_b[pt])
            missing_w = max(0, initial[pt] - current_w[pt])
            captured_by_white.extend([pt.lower()] * missing_b)
            captured_by_black.extend([pt] * missing_w)

        return captured_by_white, captured_by_black, score_w - score_b

    # ------------------------------------------------------------------
    # Perft (rule verification)
    # ------------------------------------------------------------------
    def perft(self, depth: int) -> int:
        if depth <= 0:
            return 1
        moves = self.legal_moves()
        if depth == 1:
            return len(moves)
        total = 0
        for m in moves:
            self._push_raw(m, record_san=False, track_repetition=False)
            total += self.perft(depth - 1)
            self._pop_raw(track_repetition=False)
        return total

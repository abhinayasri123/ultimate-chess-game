/* Pure JavaScript chess rules engine (zero dependencies, browser + Node compatible). */
(function (root, factory) {
  if (typeof module !== "undefined" && module.exports) {
    module.exports = factory();
  } else {
    root.ChessCore = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const WHITE = true;
  const BLACK = false;
  const CASTLE_WK = 1, CASTLE_WQ = 2, CASTLE_BK = 4, CASTLE_BQ = 8;
  const STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  const FILES = "abcdefgh";
  const RANKS = "12345678";
  const KNIGHT_OFFSETS = [[-2,-1],[-2,1],[-1,-2],[-1,2],[1,-2],[1,2],[2,-1],[2,1]];
  const KING_OFFSETS = [[-1,-1],[-1,0],[-1,1],[0,-1],[0,1],[1,-1],[1,0],[1,1]];
  const BISHOP_DIRS = [[-1,-1],[-1,1],[1,-1],[1,1]];
  const ROOK_DIRS = [[-1,0],[1,0],[0,-1],[0,1]];
  const QUEEN_DIRS = BISHOP_DIRS.concat(ROOK_DIRS);
  const MATERIAL = { P: 1, N: 3, B: 3, R: 5, Q: 9, K: 0 };

  const sqIndex = (f, r) => r * 8 + f;
  const sqFile = (sq) => sq & 7;
  const sqRank = (sq) => sq >> 3;
  const sqName = (sq) => FILES[sqFile(sq)] + RANKS[sqRank(sq)];
  const parseSq = (name) => sqIndex(FILES.indexOf(name[0]), RANKS.indexOf(name[1]));
  const isWhite = (p) => p !== null && p === p.toUpperCase();
  const isOpp = (p, side) => p !== null && isWhite(p) !== side;
  const moveUci = (m) => sqName(m.from) + sqName(m.to) + (m.promotion ? m.promotion.toLowerCase() : "");

  class Board {
    constructor(fen = STARTING_FEN) {
      this.loadFen(fen);
    }

    reset() {
      this.loadFen(STARTING_FEN);
    }

    clone() {
      const b = Object.create(Board.prototype);
      b.squares = this.squares.slice();
      b.turn = this.turn;
      b.castling = this.castling;
      b.ep = this.ep;
      b.halfmove = this.halfmove;
      b.fullmove = this.fullmove;
      b.undoStack = this.undoStack.slice();
      b.historySan = this.historySan.slice();
      b.posCounts = new Map(this.posCounts);
      return b;
    }

    loadFen(fen) {
      const parts = fen.trim().split(/\s+/);
      const ranks = parts[0].split("/");
      this.squares = new Array(64).fill(null);
      for (let ri = 0; ri < 8; ri++) {
        const rank = 7 - ri;
        let f = 0;
        for (const ch of ranks[ri]) {
          if (ch >= "1" && ch <= "8") {
            f += parseInt(ch, 10);
          } else {
            this.squares[sqIndex(f, rank)] = ch;
            f++;
          }
        }
      }
      this.turn = parts[1] === "w" ? WHITE : BLACK;
      const c = parts[2] || "-";
      this.castling =
        (c.includes("K") ? CASTLE_WK : 0) |
        (c.includes("Q") ? CASTLE_WQ : 0) |
        (c.includes("k") ? CASTLE_BK : 0) |
        (c.includes("q") ? CASTLE_BQ : 0);
      this.ep = !parts[3] || parts[3] === "-" ? null : parseSq(parts[3]);
      this.halfmove = parseInt(parts[4] || "0", 10);
      this.fullmove = parseInt(parts[5] || "1", 10);
      this.undoStack = [];
      this.historySan = [];
      this.posCounts = new Map([[this.positionKey(), 1]]);
    }

    toFen() {
      const rows = [];
      for (let r = 7; r >= 0; r--) {
        let empty = 0;
        let row = "";
        for (let f = 0; f < 8; f++) {
          const p = this.squares[sqIndex(f, r)];
          if (p === null) empty++;
          else {
            if (empty) { row += empty; empty = 0; }
            row += p;
          }
        }
        if (empty) row += empty;
        rows.push(row);
      }
      const c =
        ((this.castling & CASTLE_WK) ? "K" : "") +
        ((this.castling & CASTLE_WQ) ? "Q" : "") +
        ((this.castling & CASTLE_BK) ? "k" : "") +
        ((this.castling & CASTLE_BQ) ? "q" : "") || "-";
      return `${rows.join("/")} ${this.turn ? "w" : "b"} ${c} ${this.ep === null ? "-" : sqName(this.ep)} ${this.halfmove} ${this.fullmove}`;
    }

    positionKey() {
      let ep = this.ep;
      if (ep !== null) {
        const pawn = this.turn ? "P" : "p";
        const ef = sqFile(ep);
        const sr = this.turn ? 4 : 3;
        const canEp = [-1, 1].some((df) => {
          const nf = ef + df;
          return nf >= 0 && nf < 8 && this.squares[sqIndex(nf, sr)] === pawn;
        });
        if (!canEp) ep = null;
      }
      return `${this.squares.map((p) => p || ".").join("")}|${this.turn ? "w" : "b"}|${this.castling}|${ep === null ? "-" : ep}`;
    }

    kingSquare(color) {
      const target = color ? "K" : "k";
      return this.squares.indexOf(target);
    }

    isSquareAttacked(sq, byColor) {
      const f = sqFile(sq), r = sqRank(sq);
      const s = this.squares;

      const pawn = byColor ? "P" : "p";
      const pr = byColor ? r - 1 : r + 1;
      if (pr >= 0 && pr < 8) {
        if (f > 0 && s[pr * 8 + f - 1] === pawn) return true;
        if (f < 7 && s[pr * 8 + f + 1] === pawn) return true;
      }

      const knight = byColor ? "N" : "n";
      for (const [df, dr] of KNIGHT_OFFSETS) {
        const nf = f + df, nr = r + dr;
        if (nf >= 0 && nf < 8 && nr >= 0 && nr < 8 && s[nr * 8 + nf] === knight) return true;
      }

      const king = byColor ? "K" : "k";
      for (const [df, dr] of KING_OFFSETS) {
        const nf = f + df, nr = r + dr;
        if (nf >= 0 && nf < 8 && nr >= 0 && nr < 8 && s[nr * 8 + nf] === king) return true;
      }

      const bishop = byColor ? "B" : "b";
      const queen = byColor ? "Q" : "q";
      for (const [df, dr] of BISHOP_DIRS) {
        let nf = f + df, nr = r + dr;
        while (nf >= 0 && nf < 8 && nr >= 0 && nr < 8) {
          const p = s[nr * 8 + nf];
          if (p !== null) { if (p === bishop || p === queen) return true; break; }
          nf += df; nr += dr;
        }
      }

      const rook = byColor ? "R" : "r";
      for (const [df, dr] of ROOK_DIRS) {
        let nf = f + df, nr = r + dr;
        while (nf >= 0 && nf < 8 && nr >= 0 && nr < 8) {
          const p = s[nr * 8 + nf];
          if (p !== null) { if (p === rook || p === queen) return true; break; }
          nf += df; nr += dr;
        }
      }
      return false;
    }

    isInCheck(color = this.turn) {
      const ksq = this.kingSquare(color);
      return ksq >= 0 && this.isSquareAttacked(ksq, !color);
    }

    isCapture(move) {
      return this.squares[move.to] !== null || !!move.isEp;
    }

    pseudoMoves() {
      const moves = [];
      const side = this.turn;
      const s = this.squares;
      for (let sq = 0; sq < 64; sq++) {
        const p = s[sq];
        if (p === null || isWhite(p) !== side) continue;
        const pt = p.toUpperCase();
        const f = sqFile(sq), r = sqRank(sq);

        if (pt === "P") {
          const dir = side ? 1 : -1;
          const startR = side ? 1 : 6;
          const promoR = side ? 7 : 0;
          const nr = r + dir;
          if (nr >= 0 && nr < 8) {
            const fwd = nr * 8 + f;
            if (s[fwd] === null) {
              if (nr === promoR) {
                for (const pr of ["Q", "R", "B", "N"]) moves.push({ from: sq, to: fwd, promotion: pr });
              } else {
                moves.push({ from: sq, to: fwd });
                if (r === startR) {
                  const fwd2 = (r + 2 * dir) * 8 + f;
                  if (s[fwd2] === null) moves.push({ from: sq, to: fwd2 });
                }
              }
            }
            for (const df of [-1, 1]) {
              const nf = f + df;
              if (nf < 0 || nf > 7) continue;
              const t = nr * 8 + nf;
              if (isOpp(s[t], side)) {
                if (nr === promoR) {
                  for (const pr of ["Q", "R", "B", "N"]) moves.push({ from: sq, to: t, promotion: pr });
                } else {
                  moves.push({ from: sq, to: t });
                }
              } else if (t === this.ep) {
                moves.push({ from: sq, to: t, isEp: true });
              }
            }
          }
        } else if (pt === "N") {
          for (const [df, dr] of KNIGHT_OFFSETS) {
            const nf = f + df, nr = r + dr;
            if (nf >= 0 && nf < 8 && nr >= 0 && nr < 8) {
              const t = nr * 8 + nf;
              if (s[t] === null || isWhite(s[t]) !== side) moves.push({ from: sq, to: t });
            }
          }
        } else if (pt === "B" || pt === "R" || pt === "Q") {
          const dirs = pt === "B" ? BISHOP_DIRS : (pt === "R" ? ROOK_DIRS : QUEEN_DIRS);
          for (const [df, dr] of dirs) {
            let nf = f + df, nr = r + dr;
            while (nf >= 0 && nf < 8 && nr >= 0 && nr < 8) {
              const t = nr * 8 + nf;
              if (s[t] === null) moves.push({ from: sq, to: t });
              else {
                if (isWhite(s[t]) !== side) moves.push({ from: sq, to: t });
                break;
              }
              nf += df; nr += dr;
            }
          }
        } else if (pt === "K") {
          for (const [df, dr] of KING_OFFSETS) {
            const nf = f + df, nr = r + dr;
            if (nf >= 0 && nf < 8 && nr >= 0 && nr < 8) {
              const t = nr * 8 + nf;
              if (s[t] === null || isWhite(s[t]) !== side) moves.push({ from: sq, to: t });
            }
          }
          if (side === WHITE && sq === 4) {
            if ((this.castling & CASTLE_WK) && !s[5] && !s[6] && s[7] === "R" &&
                !this.isSquareAttacked(4, BLACK) && !this.isSquareAttacked(5, BLACK) && !this.isSquareAttacked(6, BLACK)) {
              moves.push({ from: 4, to: 6, isCastle: true });
            }
            if ((this.castling & CASTLE_WQ) && !s[3] && !s[2] && !s[1] && s[0] === "R" &&
                !this.isSquareAttacked(4, BLACK) && !this.isSquareAttacked(3, BLACK) && !this.isSquareAttacked(2, BLACK)) {
              moves.push({ from: 4, to: 2, isCastle: true });
            }
          } else if (side === BLACK && sq === 60) {
            if ((this.castling & CASTLE_BK) && !s[61] && !s[62] && s[63] === "r" &&
                !this.isSquareAttacked(60, WHITE) && !this.isSquareAttacked(61, WHITE) && !this.isSquareAttacked(62, WHITE)) {
              moves.push({ from: 60, to: 62, isCastle: true });
            }
            if ((this.castling & CASTLE_BQ) && !s[59] && !s[58] && !s[57] && s[56] === "r" &&
                !this.isSquareAttacked(60, WHITE) && !this.isSquareAttacked(59, WHITE) && !this.isSquareAttacked(58, WHITE)) {
              moves.push({ from: 60, to: 58, isCastle: true });
            }
          }
        }
      }
      return moves;
    }

    legalMoves() {
      const side = this.turn;
      const out = [];
      for (const m of this.pseudoMoves()) {
        this._pushRaw(m, false, false);
        if (!this.isInCheck(side)) out.push(m);
        this._popRaw(false);
      }
      return out;
    }

    legalMovesFrom(sq) {
      return this.legalMoves().filter((m) => m.from === sq);
    }

    findLegalMove(from, to, promotion = null) {
      const matches = this.legalMoves().filter((m) => m.from === from && m.to === to);
      if (!matches.length) return null;
      if (promotion) return matches.find((m) => m.promotion === promotion.toUpperCase()) || null;
      return matches[0];
    }

    isPromotionMove(from, to) {
      return this.legalMoves().some((m) => m.from === from && m.to === to && m.promotion);
    }

    _pushRaw(m, recordSan, trackRep) {
      const moved = this.squares[m.from];
      const san = recordSan ? this.toSan(m) : null;
      let capSq = m.isEp ? (this.turn ? m.to - 8 : m.to + 8) : m.to;
      const capPiece = this.squares[capSq];
      if (capPiece === null) capSq = null;

      const undo = {
        move: m, moved, capPiece, capSq,
        castling: this.castling, ep: this.ep,
        halfmove: this.halfmove, fullmove: this.fullmove,
        san, posKey: null,
      };

      this.squares[m.from] = null;
      if (m.isEp && capSq !== null) this.squares[capSq] = null;
      this.squares[m.to] = m.promotion ? (this.turn ? m.promotion : m.promotion.toLowerCase()) : moved;

      if (m.isCastle) {
        if (m.to === 6) { this.squares[5] = this.squares[7]; this.squares[7] = null; }
        else if (m.to === 2) { this.squares[3] = this.squares[0]; this.squares[0] = null; }
        else if (m.to === 62) { this.squares[61] = this.squares[63]; this.squares[63] = null; }
        else if (m.to === 58) { this.squares[59] = this.squares[56]; this.squares[56] = null; }
      }

      if (moved === "K") this.castling &= ~(CASTLE_WK | CASTLE_WQ);
      else if (moved === "k") this.castling &= ~(CASTLE_BK | CASTLE_BQ);
      for (const sq of [m.from, m.to]) {
        if (sq === 0) this.castling &= ~CASTLE_WQ;
        else if (sq === 7) this.castling &= ~CASTLE_WK;
        else if (sq === 56) this.castling &= ~CASTLE_BQ;
        else if (sq === 63) this.castling &= ~CASTLE_BK;
      }

      this.ep = moved.toUpperCase() === "P" && Math.abs(m.to - m.from) === 16 ? (m.from + m.to) / 2 : null;
      this.halfmove = (moved.toUpperCase() === "P" || capPiece !== null) ? 0 : this.halfmove + 1;
      if (this.turn === BLACK) this.fullmove++;
      this.turn = !this.turn;

      if (trackRep) {
        const key = this.positionKey();
        undo.posKey = key;
        this.posCounts.set(key, (this.posCounts.get(key) || 0) + 1);
      }
      if (recordSan && san) this.historySan.push(san);
      this.undoStack.push(undo);
      return undo;
    }

    _popRaw(trackRep) {
      const undo = this.undoStack.pop();
      if (!undo) return null;
      const m = undo.move;
      if (trackRep && undo.posKey) {
        const c = this.posCounts.get(undo.posKey) || 0;
        if (c <= 1) this.posCounts.delete(undo.posKey);
        else this.posCounts.set(undo.posKey, c - 1);
      }
      if (undo.san) this.historySan.pop();

      this.turn = !this.turn;
      this.castling = undo.castling;
      this.ep = undo.ep;
      this.halfmove = undo.halfmove;
      this.fullmove = undo.fullmove;

      if (m.isCastle) {
        if (m.to === 6) { this.squares[7] = this.squares[5]; this.squares[5] = null; }
        else if (m.to === 2) { this.squares[0] = this.squares[3]; this.squares[3] = null; }
        else if (m.to === 62) { this.squares[63] = this.squares[61]; this.squares[61] = null; }
        else if (m.to === 58) { this.squares[56] = this.squares[59]; this.squares[59] = null; }
      }

      this.squares[m.from] = undo.moved;
      if (m.isEp) {
        this.squares[m.to] = null;
        if (undo.capSq !== null) this.squares[undo.capSq] = undo.capPiece;
      } else {
        this.squares[m.to] = undo.capPiece;
      }
      return undo;
    }

    push(m) {
      const resolved = this.findLegalMove(m.from, m.to, m.promotion);
      if (!resolved) throw new Error(`Illegal move: ${moveUci(m)}`);
      this._pushRaw(resolved, true, true);
      return resolved;
    }

    pop() {
      const u = this._popRaw(true);
      return u ? u.move : null;
    }

    get lastMove() {
      return this.undoStack.length ? this.undoStack[this.undoStack.length - 1].move : null;
    }

    toSan(move) {
      const m = this.findLegalMove(move.from, move.to, move.promotion);
      if (!m) throw new Error(`Illegal move for SAN: ${moveUci(move)}`);
      const p = this.squares[m.from];
      const pt = p.toUpperCase();
      const cap = this.isCapture(m);
      let base;
      if (m.isCastle) {
        base = sqFile(m.to) === 6 ? "O-O" : "O-O-O";
      } else if (pt === "P") {
        base = (cap ? `${FILES[sqFile(m.from)]}x` : "") + sqName(m.to) + (m.promotion ? `=${m.promotion}` : "");
      } else {
        const others = this.legalMoves().filter(
          (o) => o.from !== m.from && o.to === m.to && this.squares[o.from] === p
        );
        let d = "";
        if (others.length) {
          const sameF = others.some((o) => sqFile(o.from) === sqFile(m.from));
          const sameR = others.some((o) => sqRank(o.from) === sqRank(m.from));
          d = !sameF ? FILES[sqFile(m.from)] : (!sameR ? RANKS[sqRank(m.from)] : sqName(m.from));
        }
        base = `${pt}${d}${cap ? "x" : ""}${sqName(m.to)}`;
      }
      this._pushRaw(m, false, false);
      const suffix = this.isInCheck(this.turn) ? (this.legalMoves().length ? "+" : "#") : "";
      this._popRaw(false);
      return base + suffix;
    }

    isInsufficientMaterial() {
      const pcs = [];
      for (let sq = 0; sq < 64; sq++) {
        const p = this.squares[sq];
        if (p && p.toUpperCase() !== "K") pcs.push([p, sq]);
      }
      if (pcs.length === 0) return true;
      if (pcs.length === 1 && (pcs[0][0].toUpperCase() === "B" || pcs[0][0].toUpperCase() === "N")) return true;
      if (pcs.length === 2 && pcs[0][0].toUpperCase() === "B" && pcs[1][0].toUpperCase() === "B") {
        const c1 = (sqFile(pcs[0][1]) + sqRank(pcs[0][1])) & 1;
        const c2 = (sqFile(pcs[1][1]) + sqRank(pcs[1][1])) & 1;
        return c1 === c2;
      }
      return false;
    }

    isThreefold() {
      return (this.posCounts.get(this.positionKey()) || 0) >= 3;
    }

    outcome() {
      const legal = this.legalMoves();
      if (!legal.length) {
        if (this.isInCheck(this.turn)) return { result: this.turn ? "0-1" : "1-0", reason: "Checkmate" };
        return { result: "1/2-1/2", reason: "Stalemate" };
      }
      if (this.isInsufficientMaterial()) return { result: "1/2-1/2", reason: "Insufficient material" };
      if (this.halfmove >= 100) return { result: "1/2-1/2", reason: "50-move rule" };
      if (this.isThreefold()) return { result: "1/2-1/2", reason: "Threefold repetition" };
      return null;
    }

    capturedPieces() {
      const init = { P: 8, N: 2, B: 2, R: 2, Q: 1 };
      const cw = { P: 0, N: 0, B: 0, R: 0, Q: 0 };
      const cb = { P: 0, N: 0, B: 0, R: 0, Q: 0 };
      let sw = 0, sb = 0;
      for (const p of this.squares) {
        if (!p || p.toUpperCase() === "K") continue;
        const pt = p.toUpperCase();
        if (isWhite(p)) { cw[pt]++; sw += MATERIAL[pt]; }
        else { cb[pt]++; sb += MATERIAL[pt]; }
      }
      const byWhite = [], byBlack = [];
      for (const pt of ["Q", "R", "B", "N", "P"]) {
        for (let i = 0; i < Math.max(0, init[pt] - cb[pt]); i++) byWhite.push(pt.toLowerCase());
        for (let i = 0; i < Math.max(0, init[pt] - cw[pt]); i++) byBlack.push(pt);
      }
      return { byWhite, byBlack, diffWhite: sw - sb };
    }

    toPgn(white = "Player", black = "AI") {
      const out = this.outcome();
      const res = out ? out.result : "*";
      const d = new Date();
      const dt = `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, "0")}.${String(d.getDate()).padStart(2, "0")}`;
      const tokens = [];
      for (let i = 0; i < this.historySan.length; i += 2) {
        tokens.push(`${i / 2 + 1}. ${this.historySan[i]}`);
        if (this.historySan[i + 1]) tokens.push(this.historySan[i + 1]);
      }
      tokens.push(res);
      return `[Event "Ultimate Chess Battle Web"]\n[Site "Browser"]\n[Date "${dt}"]\n[White "${white}"]\n[Black "${black}"]\n[Result "${res}"]\n\n${tokens.join(" ")}\n`;
    }

    perft(depth) {
      if (depth <= 0) return 1;
      const moves = this.legalMoves();
      if (depth === 1) return moves.length;
      let total = 0;
      for (const m of moves) {
        this._pushRaw(m, false, false);
        total += this.perft(depth - 1);
        this._popRaw(false);
      }
      return total;
    }
  }

  return { WHITE, BLACK, FILES, RANKS, STARTING_FEN, Board, sqIndex, sqFile, sqRank, sqName, parseSq, isWhite, moveUci };
});

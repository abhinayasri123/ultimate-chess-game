/* Pure JavaScript Negamax Alpha-Beta Chess AI (browser + Node compatible). */
(function (root, factory) {
  if (typeof module !== "undefined" && module.exports) {
    module.exports = factory(require("./chess-core"));
  } else {
    root.ChessAI = factory(root.ChessCore);
  }
})(typeof self !== "undefined" ? self : this, function (Core) {
  "use strict";

  const VAL = { P: 100, N: 320, B: 330, R: 500, Q: 900, K: 20000 };
  const PST = {
    P: [0,0,0,0,0,0,0,0,50,50,50,50,50,50,50,50,10,10,20,30,30,20,10,10,5,5,10,25,25,10,5,5,0,0,0,20,20,0,0,0,5,-5,-10,0,0,-10,-5,5,5,10,10,-20,-20,10,10,5,0,0,0,0,0,0,0,0],
    N: [-50,-40,-30,-30,-30,-30,-40,-50,-40,-20,0,0,0,0,-20,-40,-30,0,10,15,15,10,0,-30,-30,5,15,20,20,15,5,-30,-30,0,15,20,20,15,0,-30,-30,5,10,15,15,10,5,-30,-40,-20,0,5,5,0,-20,-40,-50,-40,-30,-30,-30,-30,-40,-50],
    B: [-20,-10,-10,-10,-10,-10,-10,-20,-10,0,0,0,0,0,0,-10,-10,0,5,10,10,5,0,-10,-10,5,5,10,10,5,5,-10,-10,0,10,10,10,10,0,-10,-10,10,10,10,10,10,10,-10,-10,5,0,0,0,0,5,-10,-20,-10,-10,-10,-10,-10,-10,-20],
    R: [0,0,0,0,0,0,0,0,5,10,10,10,10,10,10,5,-5,0,0,0,0,0,0,-5,-5,0,0,0,0,0,0,-5,-5,0,0,0,0,0,0,-5,-5,0,0,0,0,0,0,-5,-5,0,0,0,0,0,0,-5,0,0,0,5,5,0,0,0],
    Q: [-20,-10,-10,-5,-5,-10,-10,-20,-10,0,0,0,0,0,0,-10,-10,0,5,5,5,5,0,-10,-5,0,5,5,5,5,0,-5,0,0,5,5,5,5,0,-5,-10,5,5,5,5,5,0,-10,-10,0,5,0,0,0,0,-10,-20,-10,-10,-5,-5,-10,-10,-20],
    K: [-30,-40,-40,-50,-50,-40,-40,-30,-30,-40,-40,-50,-50,-40,-40,-30,-30,-40,-40,-50,-50,-40,-40,-30,-30,-40,-40,-50,-50,-40,-40,-30,-20,-30,-30,-40,-40,-30,-30,-20,-10,-20,-20,-20,-20,-20,-20,-10,20,20,0,0,0,0,20,20,20,30,10,0,0,10,30,20],
    KE: [-50,-40,-30,-20,-20,-30,-40,-50,-30,-20,-10,0,0,-10,-20,-30,-30,-10,20,30,30,20,-10,-30,-30,-10,30,40,40,30,-10,-30,-30,-10,30,40,40,30,-10,-30,-30,-10,20,30,30,20,-10,-30,-30,-30,0,0,0,0,-30,-30,-50,-30,-30,-30,-30,-30,-30,-50],
  };
  const MATE = 100000;
  const INF = 1000000;
  const PARAMS = {
    1: [1, 180, 220], 2: [1, 260, 110], 3: [2, 400, 65], 4: [2, 550, 30], 5: [2, 800, 10],
    6: [3, 1000, 0], 7: [3, 1400, 0], 8: [3, 1800, 0], 9: [4, 2400, 0], 10: [4, 3200, 0],
  };

  function evaluate(board) {
    let queens = 0, minors = 0;
    for (const p of board.squares) {
      if (!p) continue;
      const pt = p.toUpperCase();
      if (pt === "Q") queens++;
      else if (pt === "R" || pt === "B" || pt === "N") minors++;
    }
    const end = queens === 0 || (queens <= 2 && minors <= 2);
    let score = 0;
    for (let sq = 0; sq < 64; sq++) {
      const p = board.squares[sq];
      if (!p) continue;
      const pt = p.toUpperCase();
      const tbl = pt === "K" && end ? PST.KE : PST[pt];
      const f = Core.sqFile(sq), r = Core.sqRank(sq);
      if (Core.isWhite(p)) score += VAL[pt] + tbl[(7 - r) * 8 + f];
      else score -= VAL[pt] + tbl[r * 8 + f];
    }
    return board.turn === Core.WHITE ? score : -score;
  }

  function scoreMove(board, m) {
    let s = 0;
    const v = board.squares[m.to];
    if (v) {
      const a = board.squares[m.from];
      s += 10 * VAL[v.toUpperCase()] - (a ? VAL[a.toUpperCase()] : 0);
    } else if (m.isEp) {
      s += 900;
    }
    if (m.promotion) s += 800 + VAL[m.promotion];
    if (m.isCastle) s += 60;
    return s;
  }

  function chooseMove(board, difficulty = 4, budgetMs = null) {
    const legal = board.legalMoves();
    if (!legal.length) return null;
    if (legal.length === 1) return legal[0];

    const d = Math.max(1, Math.min(10, difficulty));
    const [maxDepth, defMs, noiseCp] = PARAMS[d];
    const deadline = Date.now() + (budgetMs !== null ? budgetMs : defMs);
    let nodes = 0;

    function checkTime() {
      if ((++nodes & 255) === 0 && Date.now() >= deadline) throw new Error("TIMEOUT");
    }

    function quiescence(b, alpha, beta, qd) {
      checkTime();
      const stand = evaluate(b);
      if (qd <= 0) return stand;
      if (stand >= beta) return beta;
      if (stand > alpha) alpha = stand;
      const caps = b.legalMoves().filter((m) => b.isCapture(m)).sort((a, c) => scoreMove(b, c) - scoreMove(b, a));
      for (const m of caps) {
        b._pushRaw(m, false, false);
        const sc = -quiescence(b, -beta, -alpha, qd - 1);
        b._popRaw(false);
        if (sc >= beta) return beta;
        if (sc > alpha) alpha = sc;
      }
      return alpha;
    }

    function negamax(b, depth, alpha, beta, ply) {
      checkTime();
      if (b.halfmove >= 100 || b.isThreefold() || b.isInsufficientMaterial()) return 0;
      const moves = b.legalMoves();
      if (!moves.length) return b.isInCheck(b.turn) ? -(MATE - ply) : 0;
      if (depth <= 0) return quiescence(b, alpha, beta, 2);
      moves.sort((a, c) => scoreMove(b, c) - scoreMove(b, a));
      let best = -INF;
      for (const m of moves) {
        b._pushRaw(m, false, false);
        const v = -negamax(b, depth - 1, -beta, -alpha, ply + 1);
        b._popRaw(false);
        if (v > best) best = v;
        if (best > alpha) alpha = best;
        if (alpha >= beta) break;
      }
      return best;
    }

    const wb = board.clone();
    let ordered = legal.slice().sort((a, c) => scoreMove(wb, c) - scoreMove(wb, a));
    let bestScores = ordered.map((m) => ({ move: m, val: -INF }));
    let bestMove = ordered[0];

    try {
      for (let depth = 1; depth <= maxDepth; depth++) {
        const useFull = noiseCp > 0 && depth <= 2;
        const results = [];
        let alpha = -INF;
        let iterBest = ordered[0];
        let iterVal = -INF;
        for (const m of ordered) {
          checkTime();
          wb._pushRaw(m, false, false);
          const v = useFull
            ? -negamax(wb, depth - 1, -INF, INF, 1)
            : -negamax(wb, depth - 1, -INF, -alpha, 1);
          wb._popRaw(false);
          results.push({ move: m, val: v });
          if (v > iterVal) { iterVal = v; iterBest = m; }
          if (!useFull && v > alpha) alpha = v;
        }
        results.sort((a, c) => c.val - a.val);
        bestScores = results;
        bestMove = iterBest;
        ordered = results.map((r) => r.move);
        if (iterVal >= MATE - 100) break;
      }
    } catch (e) {
      if (e.message !== "TIMEOUT") throw e;
    }

    if (noiseCp > 0 && bestScores.length > 1 && bestScores[0].val < MATE - 100) {
      const top = bestScores[0].val;
      const cands = bestScores.filter((r) => top - r.val <= noiseCp);
      if (cands.length) return cands[Math.floor(Math.random() * cands.length)].move;
    }
    return bestMove;
  }

  return { chooseMove, evaluate };
});

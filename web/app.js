/* Browser UI controller for Ultimate Chess Battle Web Edition. */
(function () {
  "use strict";

  const Core = window.ChessCore;
  const AI = window.ChessAI;

  const THEMES = {
    wood: { light: "#f0d9b5", dark: "#b58863", sel: "#f6f669", lastL: "#cdd26a", lastD: "#aaa23a", border: "#5c3d2e", hint: "#22c55e", best: "#f97316" },
    emerald: { light: "#eeeed2", dark: "#769656", sel: "#f6f669", lastL: "#d6d96a", lastD: "#baca44", border: "#364a24", hint: "#38bdf8", best: "#f97316" },
    slate: { light: "#cbd5e1", dark: "#475569", sel: "#fde047", lastL: "#7dd3fc", lastD: "#0284c7", border: "#1e293b", hint: "#22c55e", best: "#fb923c" },
  };
  const DIFF_LABELS = {
    1: "1 · Novice", 2: "2 · Beginner", 3: "3 · Casual", 4: "4 · Intermediate", 5: "5 · Club Player",
    6: "6 · Advanced", 7: "7 · Tactical", 8: "8 · Expert", 9: "9 · Master", 10: "10 · Grandmaster",
  };
  const PIECE_GLYPH = { K: "♔", Q: "♕", R: "♖", B: "♗", N: "♘", P: "♙", k: "♚", q: "♛", r: "♜", b: "♝", n: "♞", p: "♟" };
  const SOLID_GLYPH = { K: "♚", Q: "♛", R: "♜", B: "♝", N: "♞", P: "♟", k: "♚", q: "♛", r: "♜", b: "♝", n: "♞", p: "♟" };

  const $ = (id) => document.getElementById(id);
  const storeKey = "ultimate_chess_web_v1";

  function loadState() {
    try {
      const data = JSON.parse(localStorage.getItem(storeKey) || "{}");
      return {
        username: data.username || "Player",
        difficulty: Math.max(1, Math.min(10, Number(data.difficulty) || 4)),
        theme: THEMES[data.theme] ? data.theme : "wood",
        side: ["White", "Black", "Random"].includes(data.side) ? data.side : "White",
        muted: Boolean(data.muted),
        wins: Number(data.wins) || 0,
        losses: Number(data.losses) || 0,
        draws: Number(data.draws) || 0,
      };
    } catch {
      return { username: "Player", difficulty: 4, theme: "wood", side: "White", muted: false, wins: 0, losses: 0, draws: 0 };
    }
  }

  function saveState() {
    try { localStorage.setItem(storeKey, JSON.stringify(prefs)); } catch {}
  }

  const prefs = loadState();
  let board = new Core.Board();
  let playerColor = Core.WHITE;
  let flipped = false;
  let selectedSq = null;
  let legalForSelected = [];
  let showAllLegal = false;
  let suggestedMove = null;
  let aiThinking = false;
  let gameEnded = false;
  let generation = 0;

  let audioCtx = null;
  const moveSfx = new Audio("assets/move.mp3");
  moveSfx.preload = "auto";
  const bgmAudio = new Audio("assets/bgm.mp3");
  bgmAudio.loop = true;
  bgmAudio.volume = 0.28;
  let bgmStarted = false;

  function ensureBgm() {
    if (prefs.muted) { bgmAudio.pause(); return; }
    if (!bgmStarted) {
      bgmStarted = true;
      bgmAudio.play().catch(() => { bgmStarted = false; });
    } else if (bgmAudio.paused) {
      bgmAudio.play().catch(() => {});
    }
  }

  function playTone(kind) {
    if (prefs.muted) return;
    ensureBgm();
    if (kind === "move") {
      try {
        moveSfx.currentTime = 0;
        const p = moveSfx.play();
        if (p && typeof p.catch === "function") p.catch(() => fallbackBeep(kind));
        return;
      } catch {}
    }
    fallbackBeep(kind);
  }

  function fallbackBeep(kind) {
    try {
      if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      const map = { move: [460, 0.05], capture: [260, 0.09], check: [680, 0.12], over: [390, 0.18] };
      const [freq, dur] = map[kind] || map.move;
      osc.type = kind === "capture" ? "triangle" : "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.08, audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + dur);
      osc.connect(gain); gain.connect(audioCtx.destination);
      osc.start(); osc.stop(audioCtx.currentTime + dur);
    } catch {}
  }

  // Moving background video (shared launcher_bg.mp4 across Home & Game) + smooth animated fallback canvas
  const bgVideo = $("bg-video-home");

  function setupBgVideo(videoEl) {
    if (!videoEl) return;
    const markReady = () => {
      videoEl.classList.add("ready");
      videoEl.play().catch(() => {});
    };
    videoEl.addEventListener("loadeddata", markReady);
    videoEl.addEventListener("canplay", markReady);
    videoEl.addEventListener("error", () => videoEl.classList.remove("ready"));
    if (videoEl.readyState >= 2) markReady();
  }

  setupBgVideo(bgVideo);

  function setBackgroundMode(_mode) {
    // Keep the first video playing seamlessly across both Home and Game screens
    if (bgVideo && bgVideo.paused) {
      bgVideo.play().catch(() => {});
    }
  }

  function startAnimatedBackdrop() {
    const canvas = $("bg-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const glyphs = ["♔", "♕", "♖", "♗", "♘", "♙", "♚", "♛", "♜", "♝", "♞", "♟"];
    const particles = [];

    function resize() {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
    }
    resize();
    window.addEventListener("resize", resize);

    for (let i = 0; i < 24; i++) {
      particles.push({
        x: Math.random() * canvas.width,
        y: Math.random() * canvas.height,
        vx: (Math.random() - 0.5) * 0.35,
        vy: -0.2 - Math.random() * 0.45,
        size: 24 + Math.random() * 44,
        alpha: 0.05 + Math.random() * 0.11,
        angle: (Math.random() - 0.5) * 0.4,
        spin: (Math.random() - 0.5) * 0.004,
        glyph: glyphs[i % glyphs.length],
        tint: i % 3 === 0 ? "245, 158, 11" : i % 3 === 1 ? "56, 189, 248" : "226, 232, 240",
      });
    }

    let offset = 0;
    function frame() {
      const w = canvas.width, h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      // Subtle drifting diagonal chess grid
      offset = (offset + 0.18) % 64;
      ctx.strokeStyle = "rgba(148, 163, 184, 0.05)";
      ctx.lineWidth = 1;
      for (let x = -64 + offset; x < w + 64; x += 64) {
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
      }
      for (let y = -64 + offset; y < h + 64; y += 64) {
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
      }

      // Floating chess piece silhouettes
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (const pt of particles) {
        pt.x += pt.vx;
        pt.y += pt.vy;
        pt.angle += pt.spin;
        if (pt.y < -60) { pt.y = h + 60; pt.x = Math.random() * w; }
        if (pt.x < -60) pt.x = w + 60;
        if (pt.x > w + 60) pt.x = -60;
        ctx.save();
        ctx.translate(pt.x, pt.y);
        ctx.rotate(pt.angle);
        ctx.font = `${Math.round(pt.size)}px "Segoe UI Symbol", "Apple Symbols", sans-serif`;
        ctx.fillStyle = `rgba(${pt.tint}, ${pt.alpha})`;
        ctx.fillText(pt.glyph, 0, 0);
        ctx.restore();
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }
  startAnimatedBackdrop();

  function syncMuteButtons() {
    const txt = prefs.muted ? "🔇 Unmute" : "🔊 Mute";
    $("mute-btn").textContent = txt;
    $("home-mute-btn").textContent = txt;
  }

  function syncStats() {
    $("home-stats").textContent = `🏆 Wins: ${prefs.wins}   ❌ Losses: ${prefs.losses}   🤝 Draws: ${prefs.draws}`;
    $("score-box").textContent = `Player: ${prefs.username}\n🏆 W: ${prefs.wins}  ❌ L: ${prefs.losses}  🤝 D: ${prefs.draws}`;
  }

  function boardToRC(sq) {
    const f = Core.sqFile(sq), r = Core.sqRank(sq);
    return flipped ? [r, 7 - f] : [7 - r, f];
  }

  function rcToSq(row, col) {
    if (row < 0 || row > 7 || col < 0 || col > 7) return null;
    const f = flipped ? 7 - col : col;
    const r = flipped ? row : 7 - row;
    return Core.sqIndex(f, r);
  }

  function drawBoard() {
    const canvas = $("board-canvas");
    const ctx = canvas.getContext("2d");
    const size = canvas.width;
    const pad = 10;
    const sqSz = (size - pad * 2) / 8;
    const theme = THEMES[prefs.theme] || THEMES.wood;
    const last = board.lastMove;
    const checkSq = board.isInCheck(board.turn) ? board.kingSquare(board.turn) : -1;

    ctx.fillStyle = theme.border;
    ctx.fillRect(0, 0, size, size);

    for (let row = 0; row < 8; row++) {
      for (let col = 0; col < 8; col++) {
        const isLight = (row + col) % 2 === 0;
        const sq = rcToSq(row, col);
        let fill = isLight ? theme.light : theme.dark;
        if (last && (sq === last.from || sq === last.to)) fill = isLight ? theme.lastL : theme.lastD;
        if (sq === selectedSq) fill = theme.sel;
        if (sq === checkSq) fill = "#ef4444";

        const x = pad + col * sqSz, y = pad + row * sqSz;
        ctx.fillStyle = fill;
        ctx.fillRect(x, y, sqSz, sqSz);

        ctx.font = `bold ${Math.round(sqSz * 0.16)}px "Segoe UI", sans-serif`;
        ctx.fillStyle = isLight ? theme.dark : theme.light;
        if (col === 0) {
          ctx.textAlign = "left"; ctx.textBaseline = "top";
          ctx.fillText(Core.RANKS[Core.sqRank(sq)], x + 4, y + 3);
        }
        if (row === 7) {
          ctx.textAlign = "right"; ctx.textBaseline = "bottom";
          ctx.fillText(Core.FILES[Core.sqFile(sq)], x + sqSz - 4, y + sqSz - 2);
        }
      }
    }

    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = `${Math.round(sqSz * 0.76)}px "Segoe UI Symbol", "Apple Symbols", "DejaVu Sans", sans-serif`;
    for (let sq = 0; sq < 64; sq++) {
      const p = board.squares[sq];
      if (!p) continue;
      const [row, col] = boardToRC(sq);
      const cx = pad + col * sqSz + sqSz / 2;
      const cy = pad + row * sqSz + sqSz / 2 + 2;
      const glyph = SOLID_GLYPH[p];
      ctx.lineWidth = Math.max(2, sqSz * 0.045);
      if (Core.isWhite(p)) {
        ctx.strokeStyle = "#1f2937";
        ctx.fillStyle = "#ffffff";
      } else {
        ctx.strokeStyle = "#e2e8f0";
        ctx.fillStyle = "#0f172a";
      }
      ctx.strokeText(glyph, cx, cy);
      ctx.fillText(glyph, cx, cy);
    }

    if (selectedSq !== null) {
      const seen = new Set();
      for (const m of legalForSelected) {
        if (seen.has(m.to)) continue;
        seen.add(m.to);
        const [row, col] = boardToRC(m.to);
        const cx = pad + col * sqSz + sqSz / 2;
        const cy = pad + row * sqSz + sqSz / 2;
        if (board.isCapture(m)) {
          ctx.strokeStyle = "#16a34a";
          ctx.lineWidth = Math.max(4, sqSz * 0.07);
          ctx.beginPath();
          ctx.arc(cx, cy, sqSz * 0.4, 0, Math.PI * 2);
          ctx.stroke();
        } else {
          ctx.fillStyle = "rgba(22, 163, 74, 0.85)";
          ctx.beginPath();
          ctx.arc(cx, cy, sqSz * 0.16, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    } else if (showAllLegal) {
      const seen = new Set(board.legalMoves().map((m) => m.to));
      ctx.fillStyle = "rgba(2, 132, 199, 0.85)";
      for (const sq of seen) {
        const [row, col] = boardToRC(sq);
        const cx = pad + col * sqSz + sqSz / 2;
        const cy = pad + row * sqSz + sqSz / 2;
        ctx.beginPath();
        ctx.arc(cx, cy, sqSz * 0.13, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    if (suggestedMove) {
      const [r1, c1] = boardToRC(suggestedMove.move.from);
      const [r2, c2] = boardToRC(suggestedMove.move.to);
      const x1 = pad + c1 * sqSz + sqSz / 2, y1 = pad + r1 * sqSz + sqSz / 2;
      const x2 = pad + c2 * sqSz + sqSz / 2, y2 = pad + r2 * sqSz + sqSz / 2;
      const color = suggestedMove.kind === "hint" ? theme.hint : theme.best;
      const angle = Math.atan2(y2 - y1, x2 - x1);
      const headLen = sqSz * 0.3;

      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = sqSz * 0.11;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2 - headLen * 0.6 * Math.cos(angle), y2 - headLen * 0.6 * Math.sin(angle));
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(x2, y2);
      ctx.lineTo(x2 - headLen * Math.cos(angle - Math.PI / 6), y2 - headLen * Math.sin(angle - Math.PI / 6));
      ctx.lineTo(x2 - headLen * Math.cos(angle + Math.PI / 6), y2 - headLen * Math.sin(angle + Math.PI / 6));
      ctx.closePath();
      ctx.fill();
    }
  }

  function refreshHud() {
    syncStats();
    $("engine-meta").textContent = `Built-in AI • Level ${prefs.difficulty}`;
    const cap = board.capturedPieces();
    const wStr = cap.byWhite.map((p) => PIECE_GLYPH[p]).join("") || "—";
    const bStr = cap.byBlack.map((p) => PIECE_GLYPH[p]).join("") || "—";
    $("cap-top").textContent = flipped ? `White captured: ${wStr}` : `Black captured: ${bStr}`;
    $("cap-bottom").textContent = flipped ? `Black captured: ${bStr}` : `White captured: ${wStr}`;
    $("material-badge").textContent =
      cap.diffWhite > 0 ? `White +${cap.diffWhite}` : cap.diffWhite < 0 ? `Black +${-cap.diffWhite}` : "Material Equal";

    if (gameEnded) {
      const out = board.outcome();
      $("status-pill").textContent = out ? `Game Over • ${out.reason} (${out.result})` : "Game Over";
    } else if (aiThinking) {
      $("status-pill").textContent = "🤔 AI is thinking...";
    } else {
      const sideTxt = playerColor ? "White" : "Black";
      $("status-pill").textContent = board.isInCheck(board.turn) ? `⚠️ Check! Your Turn (${sideTxt})` : `Your Turn (${sideTxt})`;
    }

    const lines = [];
    for (let i = 0; i < board.historySan.length; i += 2) {
      const num = String(i / 2 + 1).padStart(2, " ");
      const w = (board.historySan[i] || "").padEnd(8, " ");
      const b = board.historySan[i + 1] || "";
      lines.push(`${num}. ${w} ${b}`);
    }
    const histEl = $("move-history");
    histEl.textContent = lines.length ? lines.join("\n") : "No moves yet.";
    histEl.scrollTop = histEl.scrollHeight;
  }

  function askPromotion(color) {
    return new Promise((resolve) => {
      const modal = $("promo-modal");
      const row = $("promo-options");
      row.innerHTML = "";
      for (const code of ["Q", "R", "B", "N"]) {
        const sym = color ? PIECE_GLYPH[code] : PIECE_GLYPH[code.toLowerCase()];
        const btn = document.createElement("button");
        btn.className = "promo-btn";
        btn.textContent = sym;
        btn.onclick = () => { modal.classList.add("hidden"); resolve(code); };
        row.appendChild(btn);
      }
      modal.classList.remove("hidden");
    });
  }

  function applyMove(move) {
    const wasCap = board.isCapture(move);
    board.push(move);
    selectedSq = null;
    legalForSelected = [];
    suggestedMove = null;
    showAllLegal = false;

    const out = board.outcome();
    if (out) {
      gameEnded = true;
      playTone("over");
      refreshHud();
      drawBoard();
      let outcomeKey = "draw";
      if (out.result === "1-0") outcomeKey = playerColor === Core.WHITE ? "win" : "loss";
      else if (out.result === "0-1") outcomeKey = playerColor === Core.BLACK ? "win" : "loss";
      if (outcomeKey === "win") prefs.wins++;
      else if (outcomeKey === "loss") prefs.losses++;
      else prefs.draws++;
      saveState();
      syncStats();
      $("gameover-title").textContent = outcomeKey === "win" ? "🏆 You Win!" : outcomeKey === "loss" ? "❌ You Lost!" : "🤝 Draw!";
      $("gameover-reason").textContent = `${out.reason} (${out.result})`;
      $("gameover-modal").classList.remove("hidden");
      return;
    }

    if (board.isInCheck(board.turn)) playTone("check");
    else if (wasCap) playTone("capture");
    else playTone("move");

    refreshHud();
    drawBoard();
  }

  function scheduleAiMove() {
    if (gameEnded || board.turn === playerColor) return;
    aiThinking = true;
    refreshHud();
    const gen = generation;
    const snap = board.clone();
    setTimeout(() => {
      if (gen !== generation || gameEnded) return;
      const mv = AI.chooseMove(snap, prefs.difficulty);
      aiThinking = false;
      if (gen !== generation || gameEnded || !mv) { refreshHud(); return; }
      applyMove(mv);
    }, 60);
  }

  function suggest(kind, popup) {
    if (aiThinking || gameEnded || board.turn !== playerColor) return;
    const mv = AI.chooseMove(board.clone(), 7, 350);
    if (!mv) return;
    suggestedMove = { move: mv, kind };
    drawBoard();
    if (popup) alert(`Hint: ${board.toSan(mv)} (${Core.sqName(mv.from)} → ${Core.sqName(mv.to)})`);
  }

  function undoMove() {
    if (aiThinking || !board.undoStack.length) return;
    generation++;
    gameEnded = false;
    $("gameover-modal").classList.add("hidden");
    selectedSq = null; legalForSelected = []; suggestedMove = null;
    if (board.turn === playerColor && board.undoStack.length >= 2) { board.pop(); board.pop(); }
    else board.pop();
    refreshHud(); drawBoard();
  }

  function downloadPgn() {
    const w = playerColor ? prefs.username : "AI";
    const b = playerColor ? "AI" : prefs.username;
    const blob = new Blob([board.toPgn(w, b)], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `chess_${prefs.username.replace(/[^a-z0-9_-]+/gi, "_")}.pgn`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  function startGame() {
    prefs.username = $("player-name").value.trim() || "Player";
    prefs.difficulty = Number($("difficulty").value) || 4;
    prefs.theme = $("theme-select").value;
    const sideEl = document.querySelector('input[name="side"]:checked');
    prefs.side = sideEl ? sideEl.value : "White";
    saveState();

    playerColor = prefs.side === "Random" ? (Math.random() < 0.5 ? Core.WHITE : Core.BLACK) : (prefs.side === "White" ? Core.WHITE : Core.BLACK);
    flipped = playerColor === Core.BLACK;
    board.reset();
    selectedSq = null; legalForSelected = []; showAllLegal = false; suggestedMove = null;
    aiThinking = false; gameEnded = false; generation++;
    $("gameover-modal").classList.add("hidden");
    $("home-screen").classList.add("hidden");
    $("game-screen").classList.remove("hidden");
    setBackgroundMode("game");
    ensureBgm();
    refreshHud();
    drawBoard();
    if (playerColor === Core.BLACK) scheduleAiMove();
  }

  function resetGame() {
    generation++;
    aiThinking = false; gameEnded = false;
    selectedSq = null; legalForSelected = []; showAllLegal = false; suggestedMove = null;
    $("gameover-modal").classList.add("hidden");
    board.reset();
    refreshHud(); drawBoard();
    if (playerColor === Core.BLACK) scheduleAiMove();
  }

  function goHome() {
    generation++;
    aiThinking = false;
    $("gameover-modal").classList.add("hidden");
    $("game-screen").classList.add("hidden");
    $("home-screen").classList.remove("hidden");
    setBackgroundMode("home");
    syncStats();
  }

  function toggleMute() {
    prefs.muted = !prefs.muted;
    saveState();
    syncMuteButtons();
    if (prefs.muted) bgmAudio.pause();
    else ensureBgm();
  }

  $("board-canvas").addEventListener("click", async (e) => {
    if (aiThinking || gameEnded || board.turn !== playerColor) return;
    const rect = e.target.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * e.target.width;
    const y = ((e.clientY - rect.top) / rect.height) * e.target.height;
    const pad = 10, sqSz = (e.target.width - pad * 2) / 8;
    const col = Math.floor((x - pad) / sqSz);
    const row = Math.floor((y - pad) / sqSz);
    const sq = rcToSq(row, col);
    if (sq === null) return;
    const p = board.squares[sq];

    if (selectedSq === null) {
      if (p && Core.isWhite(p) === playerColor) {
        selectedSq = sq; legalForSelected = board.legalMovesFrom(sq); showAllLegal = false; drawBoard();
      }
      return;
    }
    if (sq === selectedSq) { selectedSq = null; legalForSelected = []; drawBoard(); return; }
    if (p && Core.isWhite(p) === playerColor) {
      selectedSq = sq; legalForSelected = board.legalMovesFrom(sq); drawBoard(); return;
    }

    let move = null;
    if (board.isPromotionMove(selectedSq, sq)) {
      const promo = await askPromotion(playerColor);
      move = board.findLegalMove(selectedSq, sq, promo);
    } else {
      move = board.findLegalMove(selectedSq, sq);
    }
    if (!move) { selectedSq = null; legalForSelected = []; drawBoard(); return; }
    applyMove(move);
    if (!gameEnded) scheduleAiMove();
  });

  // Wire controls
  $("player-name").value = prefs.username;
  $("difficulty").value = String(prefs.difficulty);
  $("diff-label").textContent = DIFF_LABELS[prefs.difficulty];
  $("theme-select").value = prefs.theme;
  const savedSide = document.querySelector(`input[name="side"][value="${prefs.side}"]`);
  if (savedSide) savedSide.checked = true;
  syncMuteButtons();
  syncStats();

  $("difficulty").addEventListener("input", (e) => {
    $("diff-label").textContent = DIFF_LABELS[Number(e.target.value)] || "";
  });
  $("start-btn").addEventListener("click", startGame);
  $("home-mute-btn").addEventListener("click", toggleMute);
  $("home-help-btn").addEventListener("click", () => alert("Click a piece to see legal moves. Castling, en passant, promotions, draws, Undo, Hint, Best Move arrow, Flip Board, and PGN export are all supported!"));
  $("hint-btn").addEventListener("click", () => suggest("hint", true));
  $("best-btn").addEventListener("click", () => suggest("best", false));
  $("legal-btn").addEventListener("click", () => { selectedSq = null; legalForSelected = []; showAllLegal = !showAllLegal; drawBoard(); });
  $("undo-btn").addEventListener("click", undoMove);
  $("flip-btn").addEventListener("click", () => { flipped = !flipped; refreshHud(); drawBoard(); });
  $("pgn-btn").addEventListener("click", downloadPgn);
  $("reset-btn").addEventListener("click", resetGame);
  $("mute-btn").addEventListener("click", toggleMute);
  $("home-btn").addEventListener("click", goHome);
  $("play-again-btn").addEventListener("click", resetGame);
  $("modal-pgn-btn").addEventListener("click", downloadPgn);
  $("modal-home-btn").addEventListener("click", goHome);

  window.addEventListener("keydown", (e) => {
    if ($("game-screen").classList.contains("hidden")) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); undoMove(); }
    else if (e.key.toLowerCase() === "h") suggest("hint", true);
    else if (e.key.toLowerCase() === "f") { flipped = !flipped; refreshHud(); drawBoard(); }
    else if (e.key.toLowerCase() === "m") toggleMute();
  });
})();

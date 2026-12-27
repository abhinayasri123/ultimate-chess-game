"""Responsive dark-themed Tkinter GUI for Ultimate Chess Battle."""

from __future__ import annotations

import random
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import List, Optional, Tuple

from .audio import AudioManager
from .config import (
    APP_TITLE,
    APP_VERSION,
    ASSET_FILES,
    AUTHOR_CREDIT,
    BOARD_THEMES,
    DIFFICULTY_LABELS,
    PIECE_SYMBOLS,
    SOLID_PIECE_SYMBOLS,
    UI_PALETTE,
    ensure_dirs,
    resolve_asset,
)
from .core import (
    BLACK,
    FILES,
    RANKS,
    WHITE,
    Board,
    Move,
    piece_color,
    square_file,
    square_index,
    square_name,
    square_rank,
)
from .engine_manager import EngineManager
from .storage import StorageManager
from .video import VideoBackground


def _make_button(
    parent: tk.Misc,
    text: str,
    command,
    bg: str,
    fg: str = "#ffffff",
    font: Tuple[str, int, str] = ("Segoe UI", 10, "bold"),
    pady: int = 7,
    padx: int = 12,
    width: Optional[int] = None,
) -> tk.Button:
    kwargs = dict(
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        activebackground=bg,
        activeforeground=fg,
        relief=tk.FLAT,
        bd=0,
        cursor="hand2",
        font=font,
        padx=padx,
        pady=pady,
    )
    if width is not None:
        kwargs["width"] = width
    btn = tk.Button(parent, **kwargs)
    return btn


class ChessApp:
    """Main desktop application controller and Tkinter views."""

    def __init__(self, root: Optional[tk.Tk] = None) -> None:
        ensure_dirs()
        self.root = root if root is not None else tk.Tk()
        self.root.title(APP_TITLE)
        self.root.configure(bg=UI_PALETTE["bg"])

        # Responsive default window size (centered, resizable)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        win_w = min(1360, max(980, int(sw * 0.88)))
        win_h = min(840, max(660, int(sh * 0.86)))
        pos_x = max(0, (sw - win_w) // 2)
        pos_y = max(0, (sh - win_h) // 2)
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.root.minsize(920, 620)

        self.storage = StorageManager()
        self.audio = AudioManager(muted=bool(self.storage.settings.get("muted", False)))
        self.engine = EngineManager(
            prefer_stockfish=bool(self.storage.settings.get("prefer_stockfish", True))
        )

        self.username: str = str(self.storage.settings["username"])
        self.difficulty: int = int(self.storage.settings["difficulty"])
        self.theme_name: str = str(self.storage.settings["theme"])
        self.side_choice: str = str(self.storage.settings["side"])
        self.fullscreen: bool = bool(self.storage.settings.get("fullscreen", False))
        if self.fullscreen:
            self.root.attributes("-fullscreen", True)

        # Runtime game state
        self.board: Board = Board()
        self.player_color: bool = WHITE
        self.flipped: bool = False
        self.selected_sq: Optional[int] = None
        self.legal_for_selected: List[Move] = []
        self.show_all_legal: bool = False
        self.suggested_move: Optional[Tuple[Move, str]] = None  # (move, "hint"|"best")
        self.ai_thinking: bool = False
        self.game_ended: bool = False
        self._game_generation: int = 0
        self._square_size: int = 72
        self._board_origin: Tuple[int, int] = (24, 24)

        # Active screen widgets
        self._active_frame: Optional[tk.Frame] = None
        self._video_bg: Optional[VideoBackground] = None
        self._canvas: Optional[tk.Canvas] = None
        self._status_var = tk.StringVar(value="")
        self._score_var = tk.StringVar(value="")
        self._cap_top_var = tk.StringVar(value="")
        self._cap_bottom_var = tk.StringVar(value="")
        self._mat_var = tk.StringVar(value="")
        self._mute_btn: Optional[tk.Button] = None
        self._moves_text: Optional[tk.Text] = None
        self._winner_overlay: Optional[tk.Toplevel] = None
        self._diff_label_var = tk.StringVar(value=DIFFICULTY_LABELS[self.difficulty])
        self._name_var = tk.StringVar(value=self.username)
        self._side_var = tk.StringVar(value=self.side_choice)
        self._theme_var = tk.StringVar(value=self.theme_name)
        self._diff_var = tk.IntVar(value=self.difficulty)

        # Piece glyph font selection
        self._piece_font_family = self._pick_piece_font()

        # Window lifecycle & keyboard shortcuts
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<F11>", lambda _e: self.toggle_fullscreen())
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<Control-z>", lambda _e: self._shortcut_undo())
        self.root.bind("<Control-Z>", lambda _e: self._shortcut_undo())
        self.root.bind("<h>", lambda _e: self._shortcut_hint())
        self.root.bind("<f>", lambda _e: self._shortcut_flip())
        self.root.bind("<m>", lambda _e: self.toggle_mute())

        self.show_home()

    def _pick_piece_font(self) -> str:
        import tkinter.font as tkfont

        families = set(tkfont.families(self.root))
        for candidate in ("Segoe UI Symbol", "DejaVu Sans", "Apple Symbols", "Noto Sans Symbols 2", "Arial"):
            if candidate in families:
                return candidate
        return "Arial"

    def run(self) -> None:
        self.root.mainloop()

    # ------------------------------------------------------------------
    # Lifecycle helpers
    # ------------------------------------------------------------------
    def _clear_screen(self) -> None:
        self._close_winner_overlay()
        if self._video_bg is not None:
            self._video_bg.stop()
            self._video_bg = None
        if self._active_frame is not None:
            self._active_frame.destroy()
            self._active_frame = None
        self._canvas = None
        self._moves_text = None
        self._mute_btn = None

    def _close_winner_overlay(self) -> None:
        if self._winner_overlay is not None:
            try:
                self._winner_overlay.destroy()
            except tk.TclError:
                pass
            self._winner_overlay = None

    def on_close(self) -> None:
        self._game_generation += 1
        self._clear_screen()
        self.storage.save_settings(
            username=self.username,
            difficulty=self.difficulty,
            theme=self.theme_name,
            side=self.side_choice,
            muted=self.audio.muted,
            fullscreen=self.fullscreen,
        )
        self.engine.close()
        self.audio.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def toggle_fullscreen(self) -> None:
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)
        self.storage.save_settings(fullscreen=self.fullscreen)

    def _on_escape(self, _event=None) -> None:
        if self.selected_sq is not None:
            self.selected_sq = None
            self.legal_for_selected = []
            self.draw_board()
        elif self.fullscreen:
            self.toggle_fullscreen()

    def _shortcut_undo(self) -> None:
        if self._canvas is not None and not self.ai_thinking:
            self.undo_move()

    def _shortcut_hint(self) -> None:
        if self._canvas is not None and not self.ai_thinking and not self.game_ended:
            self.show_hint()

    def _shortcut_flip(self) -> None:
        if self._canvas is not None:
            self.flip_board()

    def toggle_mute(self) -> None:
        muted = self.audio.toggle_mute()
        self.storage.save_settings(muted=muted)
        if self._mute_btn is not None and self._mute_btn.winfo_exists():
            self._mute_btn.configure(text="🔇 Unmute" if muted else "🔊 Mute")

    # ------------------------------------------------------------------
    # Home screen
    # ------------------------------------------------------------------
    def show_home(self) -> None:
        self._game_generation += 1
        self.ai_thinking = False
        self._clear_screen()

        frame = tk.Frame(self.root, bg=UI_PALETTE["bg"])
        frame.pack(fill="both", expand=True)
        self._active_frame = frame

        launcher_video = resolve_asset(ASSET_FILES["launcher_bg"])
        self._video_bg = VideoBackground(frame, launcher_video)

        # Centered card container
        card = tk.Frame(
            frame,
            bg=UI_PALETTE["panel"],
            highlightbackground=UI_PALETTE["border"],
            highlightthickness=2,
            padx=42,
            pady=32,
        )
        card.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(
            card,
            text=APP_TITLE,
            font=("Segoe UI", 30, "bold"),
            fg=UI_PALETTE["accent"],
            bg=UI_PALETTE["panel"],
        ).pack(pady=(0, 4))

        engine_badge = f"Engine: {self.engine.engine_name}"
        if self.engine.using_stockfish:
            engine_badge += "  ✓"
        else:
            engine_badge += "  (add stockfish.exe to assets/ for UCI)"
        tk.Label(
            card,
            text=engine_badge,
            font=("Segoe UI", 10),
            fg=UI_PALETTE["success"] if self.engine.using_stockfish else UI_PALETTE["muted"],
            bg=UI_PALETTE["panel"],
        ).pack(pady=(0, 18))

        # Settings form
        form = tk.Frame(card, bg=UI_PALETTE["panel"])
        form.pack(fill="x", pady=(0, 14))
        form.columnconfigure(1, weight=1)

        def _row_label(r: int, text: str) -> None:
            tk.Label(
                form,
                text=text,
                font=("Segoe UI", 11, "bold"),
                fg=UI_PALETTE["text"],
                bg=UI_PALETTE["panel"],
                anchor="w",
            ).grid(row=r, column=0, sticky="w", padx=(0, 16), pady=8)

        _row_label(0, "Player Name")
        name_entry = tk.Entry(
            form,
            textvariable=self._name_var,
            font=("Segoe UI", 11),
            bg=UI_PALETTE["panel_alt"],
            fg=UI_PALETTE["text"],
            insertbackground=UI_PALETTE["text"],
            relief=tk.FLAT,
            highlightbackground=UI_PALETTE["border"],
            highlightthickness=1,
            width=24,
        )
        name_entry.grid(row=0, column=1, sticky="ew", pady=8, ipady=4)

        _row_label(1, "Play As")
        side_frame = tk.Frame(form, bg=UI_PALETTE["panel"])
        side_frame.grid(row=1, column=1, sticky="w", pady=8)
        for opt in ("White", "Black", "Random"):
            tk.Radiobutton(
                side_frame,
                text=opt,
                value=opt,
                variable=self._side_var,
                font=("Segoe UI", 10),
                fg=UI_PALETTE["text"],
                bg=UI_PALETTE["panel"],
                selectcolor=UI_PALETTE["panel_alt"],
                activebackground=UI_PALETTE["panel"],
                activeforeground=UI_PALETTE["accent"],
            ).pack(side="left", padx=(0, 12))

        _row_label(2, "Difficulty")
        diff_box = tk.Frame(form, bg=UI_PALETTE["panel"])
        diff_box.grid(row=2, column=1, sticky="ew", pady=6)
        self._diff_var.set(self.difficulty)
        self._diff_label_var.set(DIFFICULTY_LABELS[self.difficulty])

        def _on_diff(val: str) -> None:
            level = int(float(val))
            self.difficulty = level
            self._diff_label_var.set(DIFFICULTY_LABELS[level])

        slider = tk.Scale(
            diff_box,
            from_=1,
            to=10,
            orient=tk.HORIZONTAL,
            variable=self._diff_var,
            command=_on_diff,
            showvalue=False,
            bg=UI_PALETTE["panel"],
            fg=UI_PALETTE["text"],
            troughcolor=UI_PALETTE["panel_alt"],
            activebackground=UI_PALETTE["accent"],
            highlightthickness=0,
            length=220,
        )
        slider.pack(side="left")
        tk.Label(
            diff_box,
            textvariable=self._diff_label_var,
            font=("Segoe UI", 10, "bold"),
            fg=UI_PALETTE["accent"],
            bg=UI_PALETTE["panel"],
            width=18,
            anchor="w",
        ).pack(side="left", padx=(10, 0))

        _row_label(3, "Board Theme")
        theme_menu = tk.OptionMenu(form, self._theme_var, *BOARD_THEMES.keys())
        theme_menu.configure(
            font=("Segoe UI", 10),
            bg=UI_PALETTE["panel_alt"],
            fg=UI_PALETTE["text"],
            activebackground=UI_PALETTE["border"],
            activeforeground=UI_PALETTE["text"],
            highlightthickness=1,
            highlightbackground=UI_PALETTE["border"],
            bd=0,
            width=18,
        )
        theme_menu["menu"].configure(
            bg=UI_PALETTE["panel_alt"],
            fg=UI_PALETTE["text"],
            activebackground=UI_PALETTE["accent"],
            activeforeground="#000000",
        )
        theme_menu.grid(row=3, column=1, sticky="w", pady=8)

        # Saved stats summary
        stats = self.storage.get_stats(self._name_var.get() or "Player")
        tk.Label(
            card,
            text=(
                f"🏆 Wins: {stats['wins']}    ❌ Losses: {stats['losses']}    "
                f"🤝 Draws: {stats['draws']}    🔥 Best Streak: {stats['best_streak']}"
            ),
            font=("Segoe UI", 10),
            fg=UI_PALETTE["muted"],
            bg=UI_PALETTE["panel_alt"],
            padx=14,
            pady=8,
        ).pack(fill="x", pady=(6, 18))

        # Action buttons
        _make_button(
            card,
            "▶  Start Game",
            self.start_game,
            bg=UI_PALETTE["success"],
            font=("Segoe UI", 13, "bold"),
            pady=11,
            width=26,
        ).pack(pady=(0, 12))

        row_btns = tk.Frame(card, bg=UI_PALETTE["panel"])
        row_btns.pack()
        _make_button(row_btns, "❓ Help", self.show_help, bg=UI_PALETTE["info"], width=10).pack(
            side="left", padx=4
        )
        _make_button(row_btns, "👤 About", self.show_about, bg=UI_PALETTE["purple"], width=10).pack(
            side="left", padx=4
        )
        self._mute_btn = _make_button(
            row_btns,
            "🔇 Unmute" if self.audio.muted else "🔊 Mute",
            self.toggle_mute,
            bg="#475569",
            width=10,
        )
        self._mute_btn.pack(side="left", padx=4)
        _make_button(row_btns, "❌ Exit", self.on_close, bg=UI_PALETTE["danger"], width=10).pack(
            side="left", padx=4
        )

        tk.Label(
            card,
            text="Shortcuts: F11 Fullscreen • Esc Deselect • Ctrl+Z Undo • H Hint • F Flip • M Mute",
            font=("Segoe UI", 9),
            fg=UI_PALETTE["muted"],
            bg=UI_PALETTE["panel"],
        ).pack(pady=(16, 0))

    # ------------------------------------------------------------------
    # Game screen
    # ------------------------------------------------------------------
    def start_game(self) -> None:
        self.username = self._name_var.get().strip() or "Player"
        self.difficulty = max(1, min(10, int(self._diff_var.get())))
        self.theme_name = self._theme_var.get()
        if self.theme_name not in BOARD_THEMES:
            self.theme_name = "Classic Wood"
        self.side_choice = self._side_var.get()
        if self.side_choice == "Random":
            self.player_color = random.choice([WHITE, BLACK])
        else:
            self.player_color = WHITE if self.side_choice == "White" else BLACK
        self.flipped = self.player_color == BLACK

        self.storage.save_settings(
            username=self.username,
            difficulty=self.difficulty,
            theme=self.theme_name,
            side=self.side_choice,
        )

        self.board = Board()
        self.selected_sq = None
        self.legal_for_selected = []
        self.show_all_legal = False
        self.suggested_move = None
        self.ai_thinking = False
        self.game_ended = False
        self._game_generation += 1
        self.engine.new_game()

        self._clear_screen()
        frame = tk.Frame(self.root, bg=UI_PALETTE["bg"])
        frame.pack(fill="both", expand=True)
        self._active_frame = frame

        game_video = resolve_asset(ASSET_FILES["game_bg"])
        if game_video is not None:
            self._video_bg = VideoBackground(frame, game_video)

        # Three-column responsive layout
        container = tk.Frame(frame, bg=UI_PALETTE["bg"])
        container.pack(fill="both", expand=True, padx=16, pady=14)
        container.columnconfigure(0, weight=0, minsize=230)
        container.columnconfigure(1, weight=1, minsize=400)
        container.columnconfigure(2, weight=0, minsize=250)
        container.rowconfigure(0, weight=1)

        # --- Left Sidebar (Controls & Info) ---
        left = tk.Frame(
            container,
            bg=UI_PALETTE["panel"],
            highlightbackground=UI_PALETTE["border"],
            highlightthickness=1,
            padx=14,
            pady=14,
        )
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        tk.Label(
            left,
            text="♛ Ultimate Chess",
            font=("Segoe UI", 15, "bold"),
            fg=UI_PALETTE["accent"],
            bg=UI_PALETTE["panel"],
        ).pack(anchor="w")

        tk.Label(
            left,
            text=f"{self.engine.engine_name} • Level {self.difficulty}",
            font=("Segoe UI", 9),
            fg=UI_PALETTE["muted"],
            bg=UI_PALETTE["panel"],
        ).pack(anchor="w", pady=(0, 12))

        # Status pill
        status_box = tk.Frame(left, bg=UI_PALETTE["panel_alt"], padx=10, pady=10)
        status_box.pack(fill="x", pady=(0, 10))
        tk.Label(
            status_box,
            textvariable=self._status_var,
            font=("Segoe UI", 11, "bold"),
            fg=UI_PALETTE["text"],
            bg=UI_PALETTE["panel_alt"],
            wraplength=190,
            justify="left",
        ).pack(anchor="w")

        # Scoreboard
        tk.Label(
            left,
            textvariable=self._score_var,
            font=("Segoe UI", 10),
            fg=UI_PALETTE["muted"],
            bg=UI_PALETTE["panel"],
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        # Action buttons grid
        controls = [
            ("💡 Hint", self.show_hint, UI_PALETTE["warning"], "#111827"),
            ("🔥 Best Move", self.show_best_move, "#f97316", "#ffffff"),
            ("📜 Legal Moves", self.toggle_all_moves, UI_PALETTE["info"], "#ffffff"),
            ("↩ Undo Move", self.undo_move, "#6366f1", "#ffffff"),
            ("⇅ Flip Board", self.flip_board, "#0d9488", "#ffffff"),
            ("💾 Save PGN", self.save_pgn, "#3b82f6", "#ffffff"),
            ("🔄 New Game", self.reset_game, UI_PALETTE["purple"], "#ffffff"),
            ("🏠 Home", self.show_home, UI_PALETTE["success"], "#ffffff"),
        ]
        for label, cmd, bg, fg in controls:
            _make_button(left, label, cmd, bg=bg, fg=fg, pady=6).pack(fill="x", pady=3)

        self._mute_btn = _make_button(
            left,
            "🔇 Unmute" if self.audio.muted else "🔊 Mute",
            self.toggle_mute,
            bg="#475569",
            pady=6,
        )
        self._mute_btn.pack(fill="x", pady=(8, 3))

        _make_button(left, "❌ Exit", self.on_close, bg=UI_PALETTE["danger"], pady=6).pack(
            fill="x", pady=3
        )

        # --- Center Board Area ---
        center = tk.Frame(container, bg=UI_PALETTE["bg"])
        center.grid(row=0, column=1, sticky="nsew")
        center.rowconfigure(1, weight=1)
        center.columnconfigure(0, weight=1)

        top_bar = tk.Frame(center, bg=UI_PALETTE["bg"])
        top_bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        tk.Label(
            top_bar,
            textvariable=self._cap_top_var,
            font=(self._piece_font_family, 13),
            fg=UI_PALETTE["muted"],
            bg=UI_PALETTE["bg"],
        ).pack(side="left")

        canvas = tk.Canvas(
            center,
            bg=UI_PALETTE["bg"],
            highlightthickness=0,
            cursor="hand2",
        )
        canvas.grid(row=1, column=0, sticky="nsew")
        canvas.bind("<Button-1>", self.on_board_click)
        canvas.bind("<Configure>", self._on_canvas_resize)
        self._canvas = canvas

        bottom_bar = tk.Frame(center, bg=UI_PALETTE["bg"])
        bottom_bar.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        tk.Label(
            bottom_bar,
            textvariable=self._cap_bottom_var,
            font=(self._piece_font_family, 13),
            fg=UI_PALETTE["text"],
            bg=UI_PALETTE["bg"],
        ).pack(side="left")
        tk.Label(
            bottom_bar,
            textvariable=self._mat_var,
            font=("Segoe UI", 10, "bold"),
            fg=UI_PALETTE["accent"],
            bg=UI_PALETTE["bg"],
        ).pack(side="right")

        # --- Right Sidebar (Move History & Help) ---
        right = tk.Frame(
            container,
            bg=UI_PALETTE["panel"],
            highlightbackground=UI_PALETTE["border"],
            highlightthickness=1,
            padx=12,
            pady=14,
        )
        right.grid(row=0, column=2, sticky="nsew", padx=(12, 0))

        tk.Label(
            right,
            text="Move History",
            font=("Segoe UI", 12, "bold"),
            fg=UI_PALETTE["text"],
            bg=UI_PALETTE["panel"],
        ).pack(anchor="w", pady=(0, 8))

        history_wrap = tk.Frame(right, bg=UI_PALETTE["panel_alt"])
        history_wrap.pack(fill="both", expand=True)

        scrollbar = tk.Scrollbar(history_wrap)
        scrollbar.pack(side="right", fill="y")

        moves_text = tk.Text(
            history_wrap,
            bg=UI_PALETTE["panel_alt"],
            fg=UI_PALETTE["text"],
            font=("Consolas", 11),
            relief=tk.FLAT,
            bd=8,
            state=tk.DISABLED,
            yscrollcommand=scrollbar.set,
            width=22,
        )
        moves_text.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=moves_text.yview)
        self._moves_text = moves_text

        _make_button(
            right,
            "❓ Rules & Shortcuts",
            self.show_help,
            bg="#334155",
            pady=6,
        ).pack(fill="x", pady=(10, 0))

        self._refresh_hud()
        self.root.update_idletasks()
        self.draw_board()

        # If player chose Black, let AI play White's opening move
        if self.player_color == BLACK:
            self._schedule_ai_move()

    # ------------------------------------------------------------------
    # Board rendering
    # ------------------------------------------------------------------
    def _on_canvas_resize(self, _event=None) -> None:
        self.draw_board()

    def _board_to_canvas_rc(self, sq: int) -> Tuple[int, int]:
        f, r = square_file(sq), square_rank(sq)
        if not self.flipped:
            return (7 - r, f)
        return (r, 7 - f)

    def _canvas_xy_to_square(self, x: int, y: int) -> Optional[int]:
        ox, oy = self._board_origin
        sq_sz = self._square_size
        col = (x - ox) // sq_sz
        row = (y - oy) // sq_sz
        if not (0 <= col < 8 and 0 <= row < 8):
            return None
        if not self.flipped:
            f, r = col, 7 - row
        else:
            f, r = 7 - col, row
        return square_index(f, r)

    def draw_board(self) -> None:
        canvas = self._canvas
        if canvas is None or not canvas.winfo_exists():
            return

        canvas.delete("all")
        cw = max(200, canvas.winfo_width())
        ch = max(200, canvas.winfo_height())
        margin = 24
        sq_sz = max(32, min((cw - margin * 2) // 8, (ch - margin * 2) // 8))
        board_px = sq_sz * 8
        ox = (cw - board_px) // 2
        oy = (ch - board_px) // 2
        self._square_size = sq_sz
        self._board_origin = (ox, oy)

        theme = BOARD_THEMES.get(self.theme_name, BOARD_THEMES["Classic Wood"])
        last = self.board.last_move
        check_sq = self.board.king_square(self.board.turn) if self.board.is_in_check(self.board.turn) else None

        # Outer border
        canvas.create_rectangle(
            ox - 5,
            oy - 5,
            ox + board_px + 5,
            oy + board_px + 5,
            fill=theme["border"],
            outline=UI_PALETTE["border"],
            width=2,
        )

        # Squares
        for row in range(8):
            for col in range(8):
                is_light = (row + col) % 2 == 0
                f = col if not self.flipped else 7 - col
                r = (7 - row) if not self.flipped else row
                sq = square_index(f, r)

                color = theme["light"] if is_light else theme["dark"]
                if last is not None and sq in (last.from_sq, last.to_sq):
                    color = theme["last_move_light"] if is_light else theme["last_move_dark"]
                if sq == self.selected_sq:
                    color = theme["selected"]
                if sq == check_sq:
                    color = "#ef4444"

                x1 = ox + col * sq_sz
                y1 = oy + row * sq_sz
                canvas.create_rectangle(x1, y1, x1 + sq_sz, y1 + sq_sz, fill=color, outline="")

                # Coordinates inside edge squares
                coord_color = theme["coord_light"] if is_light else theme["coord_dark"]
                coord_font = ("Segoe UI", max(8, sq_sz // 8), "bold")
                if col == 0:
                    canvas.create_text(
                        x1 + 5, y1 + 4, text=RANKS[r], anchor="nw", fill=coord_color, font=coord_font
                    )
                if row == 7:
                    canvas.create_text(
                        x1 + sq_sz - 4,
                        y1 + sq_sz - 3,
                        text=FILES[f],
                        anchor="se",
                        fill=coord_color,
                        font=coord_font,
                    )

        # Pieces (crisp outlined solid glyphs for maximum readability)
        font_sz = max(18, int(sq_sz * 0.66))
        piece_font = (self._piece_font_family, font_sz)
        for sq in range(64):
            piece = self.board.piece_at(sq)
            if piece is None:
                continue
            row, col = self._board_to_canvas_rc(sq)
            cx = ox + col * sq_sz + sq_sz // 2
            cy = oy + row * sq_sz + sq_sz // 2
            symbol = SOLID_PIECE_SYMBOLS[piece]

            if piece_color(piece) == WHITE:
                outline_col = "#1f2937"
                fill_col = "#ffffff"
                offsets = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))
            else:
                outline_col = "#e2e8f0"
                fill_col = "#0f172a"
                offsets = ((0, 1), (1, 0), (-1, 0), (0, -1))

            for dx, dy in offsets:
                canvas.create_text(cx + dx, cy + dy, text=symbol, font=piece_font, fill=outline_col)
            canvas.create_text(cx, cy, text=symbol, font=piece_font, fill=fill_col)

        # Legal move highlights for selected square
        if self.selected_sq is not None:
            seen_targets = set()
            for move in self.legal_for_selected:
                if move.to_sq in seen_targets:
                    continue
                seen_targets.add(move.to_sq)
                row, col = self._board_to_canvas_rc(move.to_sq)
                cx = ox + col * sq_sz + sq_sz // 2
                cy = oy + row * sq_sz + sq_sz // 2
                if self.board.is_capture(move):
                    pad = max(4, sq_sz // 10)
                    canvas.create_oval(
                        ox + col * sq_sz + pad,
                        oy + row * sq_sz + pad,
                        ox + (col + 1) * sq_sz - pad,
                        oy + (row + 1) * sq_sz - pad,
                        outline="#16a34a",
                        width=max(3, sq_sz // 16),
                    )
                else:
                    rad = max(5, sq_sz // 6)
                    canvas.create_oval(
                        cx - rad, cy - rad, cx + rad, cy + rad, fill="#16a34a", outline=""
                    )
        elif self.show_all_legal:
            seen_targets = {m.to_sq for m in self.board.legal_moves()}
            for tsq in seen_targets:
                row, col = self._board_to_canvas_rc(tsq)
                cx = ox + col * sq_sz + sq_sz // 2
                cy = oy + row * sq_sz + sq_sz // 2
                rad = max(4, sq_sz // 8)
                canvas.create_oval(
                    cx - rad, cy - rad, cx + rad, cy + rad, fill="#0284c7", outline=""
                )

        # Suggested move arrow (Hint or Best Move)
        if self.suggested_move is not None:
            smove, kind = self.suggested_move
            r1, c1 = self._board_to_canvas_rc(smove.from_sq)
            r2, c2 = self._board_to_canvas_rc(smove.to_sq)
            x1 = ox + c1 * sq_sz + sq_sz // 2
            y1 = oy + r1 * sq_sz + sq_sz // 2
            x2 = ox + c2 * sq_sz + sq_sz // 2
            y2 = oy + r2 * sq_sz + sq_sz // 2
            arrow_color = theme["hint_arrow"] if kind == "hint" else theme["best_arrow"]
            canvas.create_line(
                x1,
                y1,
                x2,
                y2,
                fill=arrow_color,
                width=max(5, sq_sz // 11),
                arrow=tk.LAST,
                arrowshape=(16, 20, 7),
                capstyle=tk.ROUND,
            )

    # ------------------------------------------------------------------
    # HUD updates
    # ------------------------------------------------------------------
    def _refresh_hud(self) -> None:
        stats = self.storage.get_stats(self.username)
        self._score_var.set(
            f"Player: {self.username}\n"
            f"🏆 W: {stats['wins']}   ❌ L: {stats['losses']}   🤝 D: {stats['draws']}"
        )

        # Captured pieces display
        cap_by_white, cap_by_black, diff_w = self.board.captured_pieces()
        white_cap_str = "".join(PIECE_SYMBOLS[p] for p in cap_by_white)
        black_cap_str = "".join(PIECE_SYMBOLS[p] for p in cap_by_black)

        if not self.flipped:
            top_label = f"Black captured: {black_cap_str or '—'}"
            bot_label = f"White captured: {white_cap_str or '—'}"
        else:
            top_label = f"White captured: {white_cap_str or '—'}"
            bot_label = f"Black captured: {black_cap_str or '—'}"

        self._cap_top_var.set(top_label)
        self._cap_bottom_var.set(bot_label)

        if diff_w > 0:
            self._mat_var.set(f"White +{diff_w}")
        elif diff_w < 0:
            self._mat_var.set(f"Black +{-diff_w}")
        else:
            self._mat_var.set("Material Equal")

        # Turn status
        if self.game_ended:
            out = self.board.outcome()
            if out:
                res, reason = out
                self._status_var.set(f"Game Over • {reason} ({res})")
        elif self.ai_thinking:
            self._status_var.set("🤔 AI is thinking...")
        else:
            in_check = self.board.is_in_check(self.board.turn)
            if self.board.turn == self.player_color:
                side_txt = "White" if self.player_color == WHITE else "Black"
                self._status_var.set(
                    f"⚠️ Check! Your Turn ({side_txt})" if in_check else f"Your Turn ({side_txt})"
                )
            else:
                self._status_var.set("AI Turn...")

        # Move history text box
        if self._moves_text is not None and self._moves_text.winfo_exists():
            lines = []
            for num, w_san, b_san in self.board.formatted_move_pairs():
                lines.append(f"{num:>2}. {w_san:<8} {b_san}")
            self._moves_text.configure(state=tk.NORMAL)
            self._moves_text.delete("1.0", tk.END)
            self._moves_text.insert(tk.END, "\n".join(lines) if lines else "No moves yet.")
            self._moves_text.see(tk.END)
            self._moves_text.configure(state=tk.DISABLED)

    # ------------------------------------------------------------------
    # Player interaction & promotion picker
    # ------------------------------------------------------------------
    def on_board_click(self, event: tk.Event) -> None:
        if self.ai_thinking or self.game_ended:
            return
        if self.board.turn != self.player_color:
            return

        sq = self._canvas_xy_to_square(event.x, event.y)
        if sq is None:
            return

        piece = self.board.piece_at(sq)

        if self.selected_sq is None:
            if piece is not None and piece_color(piece) == self.player_color:
                self.selected_sq = sq
                self.legal_for_selected = self.board.legal_moves_from(sq)
                self.show_all_legal = False
                self.draw_board()
            return

        if sq == self.selected_sq:
            self.selected_sq = None
            self.legal_for_selected = []
            self.draw_board()
            return

        # Re-select another friendly piece directly
        if piece is not None and piece_color(piece) == self.player_color:
            self.selected_sq = sq
            self.legal_for_selected = self.board.legal_moves_from(sq)
            self.draw_board()
            return

        # Check legality
        if self.board.is_promotion_move(self.selected_sq, sq):
            promo = self._ask_promotion(self.player_color)
            if promo is None:
                return
            move = self.board.find_legal_move(self.selected_sq, sq, promotion=promo)
        else:
            move = self.board.find_legal_move(self.selected_sq, sq)

        if move is None:
            self.selected_sq = None
            self.legal_for_selected = []
            self.draw_board()
            return

        self._apply_move(move)
        if not self.game_ended:
            self._schedule_ai_move()

    def _ask_promotion(self, color: bool) -> Optional[str]:
        choice: List[Optional[str]] = [None]
        dialog = tk.Toplevel(self.root)
        dialog.title("Promote Pawn")
        dialog.configure(bg=UI_PALETTE["panel"])
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(
            dialog,
            text="Choose promotion piece:",
            font=("Segoe UI", 12, "bold"),
            fg=UI_PALETTE["text"],
            bg=UI_PALETTE["panel"],
        ).pack(padx=20, pady=(16, 10))

        row = tk.Frame(dialog, bg=UI_PALETTE["panel"])
        row.pack(padx=16, pady=(0, 16))

        options = [("Q", "Queen"), ("R", "Rook"), ("B", "Bishop"), ("N", "Knight")]
        for code, name in options:
            sym_key = code if color == WHITE else code.lower()

            def _select(c: str = code) -> None:
                choice[0] = c
                dialog.destroy()

            btn = tk.Button(
                row,
                text=f"{PIECE_SYMBOLS[sym_key]}\n{name}",
                font=(self._piece_font_family, 18),
                width=5,
                bg=UI_PALETTE["panel_alt"],
                fg=UI_PALETTE["text"],
                activebackground=UI_PALETTE["accent"],
                activeforeground="#000000",
                relief=tk.FLAT,
                cursor="hand2",
                command=_select,
            )
            btn.pack(side="left", padx=6)

        dialog.update_idletasks()
        px = self.root.winfo_x() + (self.root.winfo_width() - dialog.winfo_width()) // 2
        py = self.root.winfo_y() + (self.root.winfo_height() - dialog.winfo_height()) // 2
        dialog.geometry(f"+{max(0, px)}+{max(0, py)}")
        self.root.wait_window(dialog)
        return choice[0]

    def _apply_move(self, move: Move) -> None:
        was_capture = self.board.is_capture(move)
        self.board.push(move)
        self.selected_sq = None
        self.legal_for_selected = []
        self.suggested_move = None
        self.show_all_legal = False

        if self.board.is_game_over():
            self.game_ended = True
            self.audio.play("gameover")
            self._refresh_hud()
            self.draw_board()
            self._handle_game_over()
            return

        if self.board.is_in_check(self.board.turn):
            self.audio.play("check")
        elif was_capture:
            self.audio.play("capture")
        else:
            self.audio.play("move")

        self._refresh_hud()
        self.draw_board()

    # ------------------------------------------------------------------
    # AI & analysis (threaded so UI stays responsive)
    # ------------------------------------------------------------------
    def _schedule_ai_move(self) -> None:
        if self.game_ended or self.board.turn == self.player_color:
            return
        self.ai_thinking = True
        self._refresh_hud()
        gen = self._game_generation
        snapshot = self.board.copy()
        diff = self.difficulty

        def _worker() -> None:
            move = self.engine.best_move(snapshot, difficulty=diff)
            try:
                self.root.after(0, lambda: self._on_ai_move_ready(gen, move))
            except tk.TclError:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_ai_move_ready(self, gen: int, move: Optional[Move]) -> None:
        if gen != self._game_generation:
            return
        self.ai_thinking = False
        if self.game_ended or move is None:
            self._refresh_hud()
            return
        resolved = self.board.find_legal_move(move.from_sq, move.to_sq, move.promotion)
        if resolved is not None:
            self._apply_move(resolved)
        else:
            self._refresh_hud()

    def _request_suggestion(self, kind: str, show_popup: bool) -> None:
        if self.ai_thinking or self.game_ended or self.board.turn != self.player_color:
            return
        gen = self._game_generation
        snapshot = self.board.copy()
        self._status_var.set("Analyzing position...")

        def _worker() -> None:
            move = self.engine.get_hint(snapshot, movetime_ms=350)
            try:
                self.root.after(0, lambda: self._on_suggestion_ready(gen, move, kind, show_popup))
            except tk.TclError:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_suggestion_ready(
        self, gen: int, move: Optional[Move], kind: str, show_popup: bool
    ) -> None:
        if gen != self._game_generation or self.game_ended:
            return
        self._refresh_hud()
        if move is None:
            return
        resolved = self.board.find_legal_move(move.from_sq, move.to_sq, move.promotion)
        if resolved is None:
            return
        self.suggested_move = (resolved, kind)
        self.draw_board()
        if show_popup:
            san = self.board.to_san(resolved)
            messagebox.showinfo(
                "Hint",
                f"Suggested move: {san}\n"
                f"({square_name(resolved.from_sq)} → {square_name(resolved.to_sq)})",
            )

    def show_hint(self) -> None:
        self._request_suggestion(kind="hint", show_popup=True)

    def show_best_move(self) -> None:
        self._request_suggestion(kind="best", show_popup=False)

    def toggle_all_moves(self) -> None:
        if self.game_ended:
            return
        self.selected_sq = None
        self.legal_for_selected = []
        self.show_all_legal = not self.show_all_legal
        self.draw_board()

    # ------------------------------------------------------------------
    # Board actions
    # ------------------------------------------------------------------
    def undo_move(self) -> None:
        if self.ai_thinking or self.board.move_count == 0:
            return
        self._close_winner_overlay()
        self.game_ended = False
        self._game_generation += 1
        self.selected_sq = None
        self.legal_for_selected = []
        self.suggested_move = None

        # Undo AI's reply + player's last move so turn returns to player
        if self.board.turn == self.player_color and self.board.move_count >= 2:
            self.board.pop()
            self.board.pop()
        elif self.board.move_count >= 1:
            self.board.pop()

        self._refresh_hud()
        self.draw_board()

    def flip_board(self) -> None:
        self.flipped = not self.flipped
        self._refresh_hud()
        self.draw_board()

    def reset_game(self) -> None:
        self._close_winner_overlay()
        self._game_generation += 1
        self.ai_thinking = False
        self.game_ended = False
        self.selected_sq = None
        self.legal_for_selected = []
        self.suggested_move = None
        self.show_all_legal = False
        self.board.reset()
        self.engine.new_game()
        self._refresh_hud()
        self.draw_board()
        if self.player_color == BLACK:
            self._schedule_ai_move()

    def save_pgn(self) -> None:
        white_name = self.username if self.player_color == WHITE else self.engine.engine_name
        black_name = self.engine.engine_name if self.player_color == WHITE else self.username
        pgn_text = self.board.to_pgn(white=white_name, black=black_name)
        chosen = filedialog.asksaveasfilename(
            title="Save Game as PGN",
            initialdir=str(self.storage.export_dir),
            initialfile=f"chess_{self.username}.pgn",
            defaultextension=".pgn",
            filetypes=[("PGN Files", "*.pgn"), ("All Files", "*.*")],
        )
        if chosen:
            try:
                from pathlib import Path

                Path(chosen).write_text(pgn_text, encoding="utf-8")
                messagebox.showinfo("PGN Saved", f"Game saved to:\n{chosen}")
            except OSError as exc:
                messagebox.showerror("Save Error", f"Could not save PGN file:\n{exc}")

    # ------------------------------------------------------------------
    # Game over
    # ------------------------------------------------------------------
    def _handle_game_over(self) -> None:
        out = self.board.outcome()
        if out is None:
            return
        res, reason = out
        if res == "1-0":
            outcome_key = "win" if self.player_color == WHITE else "loss"
        elif res == "0-1":
            outcome_key = "win" if self.player_color == BLACK else "loss"
        else:
            outcome_key = "draw"

        self.storage.record_result(self.username, outcome_key)
        self._refresh_hud()

        if outcome_key == "win":
            headline = "🏆 You Win!"
            accent = UI_PALETTE["accent"]
        elif outcome_key == "loss":
            headline = "❌ You Lost!"
            accent = UI_PALETTE["danger"]
        else:
            headline = "🤝 Draw!"
            accent = UI_PALETTE["info"]

        overlay = tk.Toplevel(self.root)
        overlay.title("Game Over")
        overlay.configure(bg=UI_PALETTE["panel"])
        overlay.resizable(False, False)
        overlay.transient(self.root)
        overlay.grab_set()
        self._winner_overlay = overlay

        tk.Label(
            overlay,
            text=headline,
            font=("Segoe UI", 28, "bold"),
            fg=accent,
            bg=UI_PALETTE["panel"],
        ).pack(padx=40, pady=(26, 6))

        tk.Label(
            overlay,
            text=f"{reason} ({res})",
            font=("Segoe UI", 13),
            fg=UI_PALETTE["muted"],
            bg=UI_PALETTE["panel"],
        ).pack(pady=(0, 18))

        btn_row = tk.Frame(overlay, bg=UI_PALETTE["panel"])
        btn_row.pack(padx=28, pady=(0, 24))
        _make_button(btn_row, "🔄 Play Again", self.reset_game, bg=UI_PALETTE["success"]).pack(
            side="left", padx=6
        )
        _make_button(btn_row, "💾 Save PGN", self.save_pgn, bg=UI_PALETTE["info"]).pack(
            side="left", padx=6
        )
        _make_button(btn_row, "🏠 Home", self.show_home, bg=UI_PALETTE["purple"]).pack(
            side="left", padx=6
        )

        overlay.update_idletasks()
        px = self.root.winfo_x() + (self.root.winfo_width() - overlay.winfo_width()) // 2
        py = self.root.winfo_y() + (self.root.winfo_height() - overlay.winfo_height()) // 2
        overlay.geometry(f"+{max(0, px)}+{max(0, py)}")

    # ------------------------------------------------------------------
    # Dialogs
    # ------------------------------------------------------------------
    def show_help(self) -> None:
        messagebox.showinfo(
            "Help & Shortcuts",
            "How to Play:\n"
            "• Click one of your pieces to see legal moves (dots) and captures (rings).\n"
            "• Click a highlighted square to move.\n"
            "• Pawns reaching the back rank open a promotion picker.\n"
            "• Castling, en passant, checkmate, stalemate, 50-move, threefold\n"
            "  repetition, and insufficient material rules are all enforced.\n\n"
            "Buttons:\n"
            "• Hint: shows an arrow & popup with a strong move.\n"
            "• Best Move: draws an orange arrow on the board.\n"
            "• Legal Moves: highlights all reachable squares.\n"
            "• Undo / Flip / Save PGN / New Game / Mute.\n\n"
            "Shortcuts:\n"
            "• F11: Toggle Fullscreen\n"
            "• Esc: Deselect / Exit Fullscreen\n"
            "• Ctrl+Z: Undo Move\n"
            "• H: Hint   • F: Flip Board   • M: Mute Audio",
        )

    def show_about(self) -> None:
        messagebox.showinfo(
            "About Ultimate Chess Battle",
            f"{APP_TITLE}\n"
            f"Version {APP_VERSION}\n\n"
            f"{AUTHOR_CREDIT}\n\n"
            f"Active Engine: {self.engine.engine_name}\n"
            "Drop optional stockfish.exe, move.mp3, bgm.mp3, launcher_bg.mp4,\n"
            "and bg.mp4 into the assets/ folder to enable enhanced audio/video/AI.",
        )

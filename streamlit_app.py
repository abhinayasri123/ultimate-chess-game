"""Streamlit Community Cloud entry point for Ultimate Chess Battle.

Renders the responsive web edition (with moving background, light-black
frosted cards, light professional buttons, full chess rules, and AI) inside
a full-width Streamlit page.
"""

from __future__ import annotations

import base64
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT_DIR = Path(__file__).resolve().parent
WEB_DIR = ROOT_DIR / "web"
ASSETS_DIR = WEB_DIR / "assets"
MAX_INLINE_VIDEO_BYTES = 8 * 1024 * 1024  # 8 MB cap for fast iframe load


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _file_to_data_uri(path: Path, mime: str) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


@st.cache_data(show_spinner=False)
def build_game_html() -> str:
    """Inline web HTML/CSS/JS (and optional media assets) for Streamlit iframe."""
    html = _read_text(WEB_DIR / "index.html")
    css = _read_text(WEB_DIR / "styles.css")
    core_js = _read_text(WEB_DIR / "chess-core.js")
    ai_js = _read_text(WEB_DIR / "ai.js")
    app_js = _read_text(WEB_DIR / "app.js")

    # Inline stylesheet
    html = html.replace(
        '<link rel="stylesheet" href="styles.css" />',
        f"<style>\n{css}\n</style>",
    )

    # Inline move sound if present (tiny ~15 KB)
    move_mp3 = ASSETS_DIR / "move.mp3"
    if move_mp3.is_file() and move_mp3.stat().st_size <= 512 * 1024:
        app_js = app_js.replace(
            'new Audio("assets/move.mp3")',
            f'new Audio("{_file_to_data_uri(move_mp3, "audio/mpeg")}")',
        )

    # Inline BGM only when small to keep initial Streamlit page load snappy
    bgm_mp3 = ASSETS_DIR / "bgm.mp3"
    if bgm_mp3.is_file() and bgm_mp3.stat().st_size <= 2 * 1024 * 1024:
        app_js = app_js.replace(
            'new Audio("assets/bgm.mp3")',
            f'new Audio("{_file_to_data_uri(bgm_mp3, "audio/mpeg")}")',
        )
    else:
        app_js = app_js.replace('new Audio("assets/bgm.mp3")', "new Audio()")

    # Inline first moving background video if within safe size
    launcher_mp4 = ASSETS_DIR / "launcher_bg.mp4"
    if launcher_mp4.is_file() and launcher_mp4.stat().st_size <= MAX_INLINE_VIDEO_BYTES:
        html = html.replace(
            'src="assets/launcher_bg.mp4"',
            f'src="{_file_to_data_uri(launcher_mp4, "video/mp4")}"',
        )
    else:
        html = html.replace('src="assets/launcher_bg.mp4"', "")

    # Inline scripts in load order
    html = html.replace(
        '<script src="chess-core.js"></script>',
        f"<script>\n{core_js}\n</script>",
    )
    html = html.replace(
        '<script src="ai.js"></script>',
        f"<script>\n{ai_js}\n</script>",
    )
    html = html.replace(
        '<script src="app.js"></script>',
        f"<script>\n{app_js}\n</script>",
    )

    return html


def main() -> None:
    st.set_page_config(
        page_title="♛ Ultimate Chess Battle",
        page_icon="♛",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    # Remove default Streamlit padding/header chrome so the moving background fills cleanly
    st.markdown(
        """
        <style>
          #MainMenu, footer, header { visibility: hidden; height: 0; }
          .block-container { padding: 0 !important; max-width: 100% !important; }
          iframe { border: none !important; display: block; width: 100% !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    game_html = build_game_html()
    components.html(game_html, height=860, scrolling=True)


if __name__ == "__main__":
    main()

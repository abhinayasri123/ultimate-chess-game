"""Tests for storage persistence and asset resolution."""

from __future__ import annotations

from chess_game.config import resolve_asset
from chess_game.storage import StorageManager


def test_score_persistence_and_streaks(tmp_path) -> None:
    scores = tmp_path / "scores.json"
    settings = tmp_path / "settings.json"
    exports = tmp_path / "exports"

    store = StorageManager(scores_file=scores, settings_file=settings, export_dir=exports)
    assert store.get_stats("Alice") == {
        "wins": 0,
        "losses": 0,
        "draws": 0,
        "streak": 0,
        "best_streak": 0,
    }
    store.record_result("Alice", "win")
    store.record_result("Alice", "win")
    store.record_result("Alice", "loss")
    store.record_result("Alice", "draw")

    reloaded = StorageManager(scores_file=scores, settings_file=settings, export_dir=exports)
    stats = reloaded.get_stats("Alice")
    assert stats["wins"] == 2
    assert stats["losses"] == 1
    assert stats["draws"] == 1
    assert stats["streak"] == 0
    assert stats["best_streak"] == 2


def test_settings_persistence_and_sanitization(tmp_path) -> None:
    scores = tmp_path / "scores.json"
    settings = tmp_path / "settings.json"
    store = StorageManager(scores_file=scores, settings_file=settings)
    store.save_settings(username="Vijay", difficulty=99, theme="InvalidTheme", side="Black", muted=True)

    reloaded = StorageManager(scores_file=scores, settings_file=settings)
    assert reloaded.settings["username"] == "Vijay"
    assert reloaded.settings["difficulty"] == 10
    assert reloaded.settings["theme"] == "Classic Wood"
    assert reloaded.settings["side"] == "Black"
    assert reloaded.settings["muted"] is True


def test_pgn_export_writes_file(tmp_path) -> None:
    store = StorageManager(
        scores_file=tmp_path / "s.json",
        settings_file=tmp_path / "cfg.json",
        export_dir=tmp_path / "exports",
    )
    out = store.export_pgn('[Event "Test"]\n\n1. e4 e5 *\n', username="Alice Player")
    assert out.is_file()
    assert "Alice_Player" in out.name
    assert "1. e4 e5 *" in out.read_text(encoding="utf-8")


def test_resolve_asset_priority(tmp_path) -> None:
    assert resolve_asset("move.mp3", base_dir=tmp_path) is None
    root_file = tmp_path / "move.mp3"
    root_file.write_bytes(b"root")
    assert resolve_asset("move.mp3", base_dir=tmp_path) == root_file

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    assets_file = assets_dir / "move.mp3"
    assets_file.write_bytes(b"assets")
    assert resolve_asset("move.mp3", base_dir=tmp_path) == assets_file

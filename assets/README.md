# Optional Assets Folder

Drop any of your original `mychessgame` assets into this folder (or the project root).
They are automatically detected at startup, and the game works cleanly without them.

| Filename | Purpose | Notes |
| --- | --- | --- |
| `stockfish.exe` (or `stockfish`) | Stronger UCI chess engine | Falls back to built-in Alpha-Beta AI if missing |
| `move.mp3` | Standard move sound | Requires `pygame` |
| `capture.mp3` | Piece capture sound (optional) | Falls back to `move.mp3` |
| `check.mp3` | Check warning sound (optional) | Falls back to `move.mp3` |
| `gameover.mp3` | End-of-game sound (optional) | Falls back to `move.mp3` |
| `bgm.mp3` | Looping background music | Mute/unmute anytime (`M`) |
| `launcher_bg.mp4` | Animated Home screen video | Requires `opencv-python` + `Pillow` |
| `bg.mp4` | Animated Game screen video | Requires `opencv-python` + `Pillow` |

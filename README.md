# zoneclicker

Mouse-free clicking for Windows, like Vim for the desktop. Nothing leaves the machine.

Run:

    uv sync
    uv run python -m zoneclicker

The first `uv sync` needs internet to fetch the Python libraries. After that, zoneclicker runs fully offline.

Press Right Alt. A grid of boxes covers the main monitor. Type two home-row letters
(row, then column) to pick a box. A mini keyboard appears in it. Type a letter to
highlight a key, Arrow keys to nudge the keyboard, Space to click, Enter to double-click. Press ? (or /) for help.
Esc goes back one step (and closes at the top); Right Alt closes it. Ctrl+C in the console to quit.

Hotkey(s), colours, opacity and logging: edit settings.toml, then restart. Windows only for now.
Log: every action goes to log/YYYY-MM-DD.jsonl. Replay one:
`uv run python -m zoneclicker.replay log/<file>.jsonl`.

License: MIT. See LICENSE.

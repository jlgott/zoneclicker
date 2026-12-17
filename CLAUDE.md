# zoneclicker — rules for every agent

Mouse-free clicking for Windows, like Vim for the desktop. Press Right Alt: a translucent grid of home-row boxes covers the screen. Type two letters to pick a box, a mini keyboard appears inside it, type a letter to highlight a spot, then Space to click or Enter to double-click. Nothing leaves the machine.

## The one architecture rule: state + action -> new state

The whole app is an Elm-style state machine (like Elm, or a React reducer):

```
update(state, action) -> (new_state, effects)
```

- `State` is plain, immutable, typed data (`@dataclass(frozen=True, slots=True)`).
- `Action` is a closed set of small typed dataclasses: things that happened ("Right Alt pressed", "letter typed", "arrow pressed").
- `Effect` is a closed set of small typed dataclasses: things to do ("draw the grid", "draw the keyboard", "hide", "click here").
- `update` is PURE. No IO, no clocks, no randomness, no globals. Use `match`.
- All geometry (box rectangles, key positions, click points) is pure functions in the core, in whole-desktop pixel coordinates.
- All IO lives in **edges**: keyboard hook, overlay window, mouse. Edges turn events into `Action`s on one queue and carry out `Effect`s.
- `main` only wires.
- Every action is appended to `log/YYYY-MM-DD.jsonl` before `update`; `replay` runs a log through `update` without effects. The log is the truth.

Don't break this rule unless there is a written reason here why it cannot work.

## Write it to port to Rust

Python first, all bugs fixed in Python, then a straight port to Rust. So:

- Every function, argument, return and field is typed. `ruff` and `ty` must be clean.
- Unions of dataclasses stand in for Rust enums. `match` stands in for Rust `match`.
- No dicts as state, no inheritance, no nested functions or factories, no decorators beyond `dataclass`, no monkey-patching, no `Any`.
- Super simple, typed out in full. Readable beats clever. Short files, one job each.

## Behaviour (v1)

- **Right Alt** opens the overlay; pressed again closes it. **Esc** goes back one level (keyboard → grid with the row chosen → empty grid → off) (an in-memory trail of the actions since the overlay opened; Esc rebuilds the state without the last level's actions). While the overlay is open, all keys are swallowed so they never reach other apps. Right Alt is always swallowed.
- **Grid:** 9×9 boxes over the main monitor, labelled with home-row pairs from `a s d f g h j k l`. First letter = row, second = column ("df" = row d, column f). Labels are light gray outlined letters; the whole overlay is translucent.
- While open, a very light white translucent layer covers the whole screen, so you can see it's active.
- The hotkey(s), colours, opacity and whether to keep the action log are set in `settings.toml`.
- **Mini keyboard:** inside the chosen box, the 26 letters in QWERTY rows (10, 9, 7), sized to fit the box. Typing a letter highlights that key; typing another moves the highlight.
- **Arrows** move the whole mini keyboard a few pixels per press; holding an arrow slides it (normal key repeat). No other movement tricks.
- **Space** = single left click at the centre of the highlighted key. **Enter** = double click. With no key highlighted they do nothing. After a click the overlay closes.
- **?** or **/** opens a help panel listing the keys; Esc (or ? again) closes it and returns to where you were. A large "press ? for help" hint shows at the top centre.
- **Multi-monitor later, but ready now:** v1 draws on the main monitor only, but all coordinates are whole-desktop pixels and the process is per-monitor DPI aware, so more monitors means more grids, not a rewrite.

## Other rules

- Fully offline. No network, no telemetry.
- Hyper portable: copy the folder, `uv sync`, run. Python only via a `uv` venv in this folder, never system pip.
- Few dependencies. Ask before adding one.
- One change per commit. Commits use the neutral identity `zoneclicker-dev <zoneclicker-dev@localhost>`, UTC dates (`TZ=UTC`), and no `Claude-Session` line. No personal info anywhere: this repo may go public.

## Layout

- `zoneclicker/core.py` — State, Action, Effect types, geometry, and the pure `update`. No IO imports.
- `zoneclicker/edges.py` — keyboard hook, overlay window, mouse clicks, effect runner.
- `zoneclicker/settings.py` — read and check `settings.toml`.
- `settings.toml` — the user's choices: hotkey(s), colours, opacity, log on/off.
- `zoneclicker/log.py` — append actions to the log, read them back.
- `zoneclicker/replay.py` — run a log through `update`, print each step.
- `zoneclicker/main.py` — wiring and the loop only.

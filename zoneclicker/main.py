"""Wiring and the loop only."""

import queue
import tkinter
from dataclasses import dataclass
from pathlib import Path

from zoneclicker.core import Action, Hidden, State, update
from zoneclicker.edges import (
    Capture,
    Edges,
    make_overlay,
    run_effect,
    set_dpi_aware,
    start_hook,
)
from zoneclicker.log import LOG_DIR, append_action
from zoneclicker.settings import load_settings

ROOT = Path(__file__).resolve().parent.parent


@dataclass(slots=True)
class Loop:
    state: State
    log: bool


def pump(
    root: tkinter.Tk, actions: queue.Queue[Action], edges: Edges, loop: Loop
) -> None:
    """Every 10 ms: log, update, run effects for each queued action."""
    while not actions.empty():
        action = actions.get()
        if loop.log:
            append_action(LOG_DIR, action)
        loop.state, effects = update(loop.state, action)
        for effect in effects:
            run_effect(effect, edges)
    root.after(10, pump, root, actions, edges, loop)


def main() -> None:
    set_dpi_aware()
    settings = load_settings(ROOT / "settings.toml")
    actions: queue.Queue[Action] = queue.Queue()
    capture = Capture(False)
    overlay = make_overlay(settings.colors)
    edges = Edges(actions, capture, overlay, settings.hotkeys)
    start_hook(actions, capture, settings.hotkeys)
    print(
        f"Ready. Press {', '.join(settings.hotkeys)} to open. "
        "Close this window to quit."
    )
    overlay.wash.after(
        10, pump, overlay.wash, actions, edges, Loop(Hidden(), settings.log)
    )
    overlay.wash.mainloop()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass

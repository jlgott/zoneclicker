"""Wiring and the loop only."""

import queue
import sys
import tkinter
import traceback
from dataclasses import dataclass
from pathlib import Path

from pynput import keyboard

from zoneclicker.core import Action, Failed, Hidden, State, update
from zoneclicker.edges import (
    Capture,
    Edges,
    acquire_single_instance,
    make_overlay,
    run_effect,
    set_dpi_aware,
    shutdown,
    start_hook,
)
from zoneclicker.log import LOG_DIR, append_action
from zoneclicker.settings import Settings, load_settings

ROOT = Path(__file__).resolve().parent.parent


@dataclass(slots=True)
class Loop:
    state: State
    log: bool
    exit_code: int


def handle(action: Action, edges: Edges, loop: Loop) -> list[Failed]:
    """Log, update, run effects for one action. Returns what the effects reported."""
    if loop.log:
        try:
            append_action(LOG_DIR, action)
        except OSError as error:  # the log cannot log its own failure
            print(f"zoneclicker: note: log write failed: {error}", flush=True)
    loop.state, effects = update(loop.state, action)
    results = [run_effect(effect, edges) for effect in effects]
    return [result for result in results if result is not None]


def pump(
    root: tkinter.Tk,
    actions: queue.Queue[Action],
    edges: Edges,
    loop: Loop,
    listener: keyboard.Listener,
) -> None:
    """Every 10 ms: handle each queued action. Failures go back on the queue."""
    if not listener.is_alive():
        actions.put(Failed("hook", "keyboard hook stopped"))
    while not actions.empty():
        action = actions.get()
        try:
            for failed in handle(action, edges, loop):
                if isinstance(action, Failed):
                    print(f"zoneclicker: {failed}", flush=True)  # no failure loops
                else:
                    actions.put(failed)
        except Exception:  # noqa: BLE001 - last line of defence: report, never die
            text = traceback.format_exc()
            print(text, flush=True)
            if isinstance(action, Failed):
                loop.exit_code = 1  # failing while handling a failure: give up
                root.quit()
                return
            actions.put(Failed("crash", text.strip().splitlines()[-1]))
    root.after(10, pump, root, actions, edges, loop, listener)


def read_settings() -> Settings | None:
    try:
        return load_settings(ROOT / "settings.toml")
    except (OSError, ValueError, TypeError) as error:
        print(f"zoneclicker: cannot start: {error}")
        return None


def main() -> int:
    print("zoneclicker (Python)", flush=True)
    mutex = acquire_single_instance()  # keep this handle for the whole process
    if mutex is None:
        print(
            "zoneclicker is already running (Python or Rust version). Close it first."
        )
        return 1
    dpi = set_dpi_aware()
    if dpi != 0:
        print(
            f"zoneclicker: note: DPI awareness not set (HRESULT {dpi & 0xFFFFFFFF:#x})"
        )
    settings = read_settings()
    if settings is None:
        return 1
    try:
        overlay = make_overlay(settings.colors)
    except tkinter.TclError as error:
        print(f"zoneclicker: cannot start: overlay window failed: {error}")
        return 1
    actions: queue.Queue[Action] = queue.Queue()
    capture = Capture(False)
    edges = Edges(actions, capture, overlay, settings.hotkeys)
    listener = start_hook(actions, capture, settings.hotkeys)
    loop = Loop(Hidden(), settings.log, 0)
    print(
        f"Ready. Press {', '.join(settings.hotkeys)} to open. "
        "Close this window to quit."
    )
    try:
        overlay.wash.after(10, pump, overlay.wash, actions, edges, loop, listener)
        overlay.wash.mainloop()
    finally:
        shutdown(capture, overlay, listener)
    return loop.exit_code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass

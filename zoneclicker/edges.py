"""All IO: keyboard hook, overlay windows, mouse. Edges post Actions to one queue."""

import ctypes
import queue
import time
import tkinter
from ctypes import wintypes
from dataclasses import dataclass, field
from functools import partial
from typing import Literal, Protocol

from pynput import keyboard

from zoneclicker.core import (
    HOME,
    QWERTY_ROWS,
    Action,
    Arrow,
    Click,
    DrawGrid,
    DrawHelp,
    DrawKeyboard,
    Effect,
    Enter,
    Escape,
    Failed,
    Gate,
    Help,
    Hide,
    Letter,
    Opened,
    QueryScreen,
    Quit,
    Rect,
    Report,
    SetCapture,
    Space,
    Toggle,
    box_rect,
    click_result,
    gate,
    key_rect,
    prune,
)
from zoneclicker.settings import Colors

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

KEY_COLOR = "#010101"  # drawn see-through on the drawing window
LLKHF_INJECTED = 0x10
MONITOR_DEFAULTTOPRIMARY = 1
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x20
WS_EX_NOACTIVATE = 0x08000000
INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "Local\\zoneclicker"  # the Rust port uses the same name

Anchor = Literal["w", "e", "center"]

# Screen


def win_error() -> str:
    return f"win32 error {ctypes.get_last_error()}"


class MONITORINFO(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    )


def monitor_rect(monitor: int) -> Rect | Failed:
    """Rect of one monitor in whole-desktop pixels. Later: call it for every monitor."""
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(wintypes.HANDLE(monitor), ctypes.byref(info)):
        return Failed("screen", f"GetMonitorInfoW failed ({win_error()})")
    r = info.rcMonitor
    return Rect(r.left, r.top, r.right - r.left, r.bottom - r.top)


def primary_monitor_rect() -> Rect | Failed:
    user32.MonitorFromPoint.restype = wintypes.HANDLE
    monitor = user32.MonitorFromPoint(wintypes.POINT(0, 0), MONITOR_DEFAULTTOPRIMARY)
    return monitor_rect(int(monitor))


def set_dpi_aware() -> int:
    """Returns the HRESULT: 0 is fine, anything else is only worth a note."""
    return int(ctypes.WinDLL("shcore").SetProcessDpiAwareness(2))  # per-monitor


# Single instance


def acquire_single_instance() -> int | None:
    """Take the named mutex. Returns its handle (keep it), or None if already running."""
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return None
    return int(handle or 0)


# Keyboard hook


@dataclass(slots=True)
class Capture:
    on: bool
    gate: Gate = field(default_factory=lambda: Gate(frozenset(), frozenset()))


@dataclass(slots=True)
class Hook:
    listener: keyboard.Listener | None
    hotkeys_down: set[int]


class KeyData(Protocol):
    vkCode: int
    flags: int


def action_for_vk(vk: int) -> Action | None:
    match vk:
        case 0x1B:
            return Escape()
        case 0x0D:
            return Enter()
        case 0x20:
            return Space()
        case 0xBF:
            return Help()
        case 0x25:
            return Arrow(-1, 0)
        case 0x26:
            return Arrow(0, -1)
        case 0x27:
            return Arrow(1, 0)
        case 0x28:
            return Arrow(0, 1)
        case _ if 0x41 <= vk <= 0x5A:
            return Letter(chr(vk).lower())
        case _:
            return None


def suppress(hook: Hook) -> None:
    if hook.listener is not None:
        hook.listener.suppress_event()  # raises; pynput then eats the event system wide


def on_key(
    actions: queue.Queue[Action],
    capture: Capture,
    hook: Hook,
    hotkey_vks: frozenset[int],
    msg: int,
    data: KeyData,
) -> bool:
    """pynput win32 filter, runs on the hook thread. Always returns False: no callbacks."""
    if data.flags & LLKHF_INJECTED:
        return False
    is_down = msg in (0x100, 0x104)
    if data.vkCode in hotkey_vks:
        if is_down and data.vkCode not in hook.hotkeys_down:
            actions.put(Toggle())  # key repeat must not toggle again
        if is_down:
            hook.hotkeys_down.add(data.vkCode)
        else:
            hook.hotkeys_down.discard(data.vkCode)
        suppress(hook)
    capture.gate, swallow = gate(capture.gate, data.vkCode, is_down, capture.on)
    if swallow:
        action = action_for_vk(data.vkCode) if is_down and capture.on else None
        if action is not None:
            actions.put(action)
        suppress(hook)
    return False


def forget_released(capture: Capture) -> None:
    """Drop gate keys that are no longer physically down (a release was lost)."""
    tracked = capture.gate.owned | capture.gate.passed
    down = frozenset(vk for vk in tracked if user32.GetAsyncKeyState(vk) & 0x8000)
    capture.gate = prune(capture.gate, down, capture.on)


def hotkey_vk(name: str) -> int:
    vk = keyboard.Key[name].value.vk
    if vk is None:
        raise ValueError(f"hotkey {name} has no virtual key code")
    return vk


def start_hook(
    actions: queue.Queue[Action], capture: Capture, hotkeys: tuple[str, ...]
) -> keyboard.Listener:
    vks = frozenset(hotkey_vk(name) for name in hotkeys)
    hook = Hook(None, set())
    hook.listener = keyboard.Listener(
        win32_event_filter=partial(on_key, actions, capture, hook, vks)
    )
    hook.listener.start()
    return hook.listener


# Overlay: a white wash window with the drawing window lifted above it


@dataclass(slots=True)
class Overlay:
    colors: Colors
    wash: tkinter.Tk
    draw: tkinter.Toplevel
    canvas: tkinter.Canvas
    visible: bool


def click_through(window: tkinter.Misc) -> None:
    """Never take focus, never catch clicks."""
    hwnd = user32.GetParent(window.winfo_id())
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(
        hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
    )


def make_overlay(colors: Colors) -> Overlay:
    wash = tkinter.Tk()
    wash.configure(bg=colors.wash)
    draw = tkinter.Toplevel(wash)
    draw.configure(bg=KEY_COLOR)
    for window, alpha in ((wash, colors.wash_opacity), (draw, colors.draw_opacity)):
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.attributes("-alpha", alpha)
    draw.attributes("-transparentcolor", KEY_COLOR)
    canvas = tkinter.Canvas(draw, bg=KEY_COLOR, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    wash.update()
    click_through(wash)
    click_through(draw)
    wash.withdraw()
    draw.withdraw()
    return Overlay(colors, wash, draw, canvas, False)


def show(overlay: Overlay, screen: Rect) -> None:
    if overlay.visible:
        return
    place = f"{screen.w}x{screen.h}{screen.x:+d}{screen.y:+d}"
    overlay.wash.geometry(place)
    overlay.draw.geometry(place)
    overlay.wash.deiconify()
    overlay.draw.deiconify()
    overlay.wash.lift()
    overlay.draw.lift(overlay.wash)
    overlay.visible = True


def hide(overlay: Overlay) -> None:
    overlay.draw.withdraw()
    overlay.wash.withdraw()
    overlay.wash.update()  # the windows must be gone before any click
    overlay.visible = False


def draw_text(
    overlay: Overlay, x: int, y: int, text: str, size: int, anchor: Anchor = "center"
) -> None:
    """Light text with a dark outline, so it reads on any background."""
    font = ("Segoe UI", -size)
    for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        overlay.canvas.create_text(
            x + ox, y + oy, text=text, font=font, fill="#404040", anchor=anchor
        )
    overlay.canvas.create_text(
        x, y, text=text, font=font, fill=overlay.colors.label, anchor=anchor
    )


def draw_hint(overlay: Overlay, screen: Rect) -> None:
    draw_text(overlay, screen.w // 2, 28, "press ?  for help", 32)


HELP_LINES: tuple[tuple[str, str], ...] = (
    ("two letters", "pick a box (row, then column)"),
    ("a letter", "highlight a key in the mini keyboard"),
    ("arrows", "nudge the mini keyboard"),
    ("space", "click"),
    ("enter", "double-click"),
    ("esc", "back one step (closes at the top)"),
    ("? or /", "this help"),
)


def draw_help(overlay: Overlay, screen: Rect, hotkeys: tuple[str, ...]) -> None:
    overlay.canvas.delete("all")
    colors = overlay.colors
    lines = (("  ".join(hotkeys), "open / close"), *HELP_LINES)
    size = 22
    step = size * 2
    w, h = size * 30, step * (len(lines) + 1)
    x, y = (screen.w - w) // 2, (screen.h - h) // 2
    overlay.canvas.create_rectangle(
        x, y, x + w, y + h, fill=colors.wash, outline=colors.line
    )
    for index, (keys, meaning) in enumerate(lines):
        line_y = y + step * (index + 1)
        draw_text(overlay, x + size * 8, line_y, keys, size, "e")
        draw_text(overlay, x + size * 9, line_y, meaning, size, "w")


def draw_grid(overlay: Overlay, screen: Rect, row: str | None) -> None:
    overlay.canvas.delete("all")
    local = Rect(0, 0, screen.w, screen.h)
    for row_letter in HOME:
        for col_letter in HOME:
            box = box_rect(local, row_letter, col_letter)
            overlay.canvas.create_rectangle(
                box.x, box.y, box.x + box.w, box.y + box.h, outline=overlay.colors.line
            )
            if row is None or row == row_letter:
                x, y = box.x + box.w // 2, box.y + box.h // 2
                draw_text(overlay, x, y, row_letter + col_letter, box.h // 3)
    draw_hint(overlay, screen)


def draw_keyboard(
    overlay: Overlay, screen: Rect, box: Rect, highlighted: str | None, dx: int, dy: int
) -> None:
    overlay.canvas.delete("all")
    colors = overlay.colors
    local = Rect(box.x - screen.x, box.y - screen.y, box.w, box.h)
    overlay.canvas.create_rectangle(
        local.x,
        local.y,
        local.x + local.w,
        local.y + local.h,
        fill=colors.wash,
        outline=colors.line,
    )
    for letter in "".join(QWERTY_ROWS):
        key = key_rect(local, letter, dx, dy)
        fill = colors.highlight if letter == highlighted else ""
        overlay.canvas.create_rectangle(
            key.x, key.y, key.x + key.w, key.y + key.h, fill=fill, outline=colors.line
        )
        draw_text(overlay, key.x + key.w // 2, key.y + key.h // 2, letter, key.h // 2)
    draw_hint(overlay, screen)


# Mouse


class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    )


class INPUT(ctypes.Structure):
    _fields_ = (("type", wintypes.DWORD), ("mi", MOUSEINPUT))


def mouse_input(flags: int) -> INPUT:
    item = INPUT()
    item.type = INPUT_MOUSE
    item.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
    return item


def click(x: int, y: int, count: int) -> Failed | None:
    moved = click_result(bool(user32.SetCursorPos(x, y)), 0, 0)
    if moved is not None:  # never click where the cursor happens to be
        return Failed("click", f"{moved.detail} ({win_error()})")
    items = [mouse_input(MOUSEEVENTF_LEFTDOWN), mouse_input(MOUSEEVENTF_LEFTUP)] * count
    array = (INPUT * len(items))(*items)
    sent = int(user32.SendInput(len(items), array, ctypes.sizeof(INPUT)))
    failed = click_result(True, sent, len(items))
    if failed is None:
        return None
    return Failed("click", f"{failed.detail} ({win_error()})")


# Effects


@dataclass(frozen=True, slots=True)
class Edges:
    actions: queue.Queue[Action]
    capture: Capture
    overlay: Overlay
    hotkeys: tuple[str, ...]


def run_draw(effect: Effect, edges: Edges) -> Failed | None:
    """Show the overlay, then draw. A tkinter error becomes a Failed, never a crash."""
    try:
        match effect:
            case DrawGrid(screen=s) | DrawKeyboard(screen=s) | DrawHelp(screen=s):
                show(edges.overlay, s)
    except tkinter.TclError as error:
        return Failed("overlay", f"show failed: {error}")
    try:
        match effect:
            case DrawGrid(screen=screen, row=row):
                draw_grid(edges.overlay, screen, row)
            case DrawKeyboard(
                screen=screen, box=box, highlighted=highlighted, dx=dx, dy=dy
            ):
                draw_keyboard(edges.overlay, screen, box, highlighted, dx, dy)
            case DrawHelp(screen=screen):
                draw_help(edges.overlay, screen, edges.hotkeys)
    except tkinter.TclError as error:
        return Failed("draw", str(error))
    return None


def run_effect(effect: Effect, edges: Edges) -> Failed | None:
    match effect:
        case QueryScreen():
            screen = primary_monitor_rect()
            if isinstance(screen, Failed):
                return screen
            edges.actions.put(Opened(screen))
        case SetCapture(on=on):
            edges.capture.on = on
            forget_released(edges.capture)
        case DrawGrid() | DrawKeyboard() | DrawHelp():
            return run_draw(effect, edges)
        case Hide():
            try:
                hide(edges.overlay)
            except tkinter.TclError as error:
                return Failed("overlay", f"hide failed: {error}")
        case Click(x=x, y=y, count=count):
            time.sleep(0.03)  # let the desktop repaint under the gone overlay
            return click(x, y, count)
        case Report(text=text):
            print(f"zoneclicker: {text}", flush=True)
        case Quit():
            edges.overlay.wash.quit()
    return None


def shutdown(capture: Capture, overlay: Overlay, listener: keyboard.Listener) -> None:
    """Every exit path: stop swallowing keys, hide the overlay, stop the hook."""
    capture.on = False
    try:
        hide(overlay)
    except tkinter.TclError:
        pass
    listener.stop()

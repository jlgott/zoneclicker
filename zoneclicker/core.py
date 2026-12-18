"""Pure state machine: update(state, action) -> (new_state, effects). No IO here."""

from dataclasses import dataclass, replace
from typing import Literal

HOME: str = "asdfghjkl"
QWERTY_ROWS: tuple[str, ...] = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
ARROW_STEP_PX: int = 3
MARGIN_PX: int = 4


@dataclass(frozen=True, slots=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


# State


@dataclass(frozen=True, slots=True)
class Hidden:
    pass


@dataclass(frozen=True, slots=True)
class Grid:
    screen: Rect
    row: str | None
    trail: "tuple[Action, ...]"


@dataclass(frozen=True, slots=True)
class Keyboard:
    screen: Rect
    box: Rect
    highlighted: str | None
    dx: int
    dy: int
    trail: "tuple[Action, ...]"


@dataclass(frozen=True, slots=True)
class HelpOpen:
    under: Grid | Keyboard


State = Hidden | Grid | Keyboard | HelpOpen

FailKind = Literal["click", "draw", "screen", "overlay", "crash", "hook"]
Severity = Literal["note", "reset", "fatal"]


# Actions: things that happened


@dataclass(frozen=True, slots=True)
class Toggle:
    pass


@dataclass(frozen=True, slots=True)
class Letter:
    ch: str


@dataclass(frozen=True, slots=True)
class Arrow:
    dx: int
    dy: int


@dataclass(frozen=True, slots=True)
class Space:
    pass


@dataclass(frozen=True, slots=True)
class Enter:
    pass


@dataclass(frozen=True, slots=True)
class Escape:
    pass


@dataclass(frozen=True, slots=True)
class Help:
    pass


@dataclass(frozen=True, slots=True)
class Opened:
    screen: Rect


@dataclass(frozen=True, slots=True)
class Failed:
    kind: FailKind
    detail: str


Action = Toggle | Letter | Arrow | Space | Enter | Escape | Help | Opened | Failed


# Effects: things to do


@dataclass(frozen=True, slots=True)
class QueryScreen:
    pass


@dataclass(frozen=True, slots=True)
class SetCapture:
    on: bool


@dataclass(frozen=True, slots=True)
class DrawGrid:
    screen: Rect
    row: str | None


@dataclass(frozen=True, slots=True)
class DrawKeyboard:
    screen: Rect
    box: Rect
    highlighted: str | None
    dx: int
    dy: int


@dataclass(frozen=True, slots=True)
class DrawHelp:
    screen: Rect


@dataclass(frozen=True, slots=True)
class Hide:
    pass


@dataclass(frozen=True, slots=True)
class Click:
    x: int
    y: int
    count: int


@dataclass(frozen=True, slots=True)
class Report:
    text: str


@dataclass(frozen=True, slots=True)
class Quit:
    pass


Effect = (
    QueryScreen
    | SetCapture
    | DrawGrid
    | DrawKeyboard
    | DrawHelp
    | Hide
    | Click
    | Report
    | Quit
)


# Geometry: pure functions, whole-desktop pixels


def cell_span(start: int, size: int, index: int, count: int) -> tuple[int, int]:
    """Start and length of cell `index` when `size` pixels split into `count` cells."""
    first = start + index * size // count
    last = start + (index + 1) * size // count
    return first, last - first


def box_rect(screen: Rect, row_letter: str, col_letter: str) -> Rect:
    count = len(HOME)
    x, w = cell_span(screen.x, screen.w, HOME.index(col_letter), count)
    y, h = cell_span(screen.y, screen.h, HOME.index(row_letter), count)
    return Rect(x, y, w, h)


def key_rect(box: Rect, letter: str, dx: int, dy: int) -> Rect:
    """Rows are offset like a real keyboard: row 1 half a key right, row 2 one key."""
    half_units = max(2 * len(row) + index for index, row in enumerate(QWERTY_ROWS))
    half_w = (box.w - 2 * MARGIN_PX) // half_units
    key_h = (box.h - 2 * MARGIN_PX) // len(QWERTY_ROWS)
    for index, row in enumerate(QWERTY_ROWS):
        if letter in row:
            x = box.x + MARGIN_PX + (2 * row.index(letter) + index) * half_w + dx
            y = box.y + MARGIN_PX + index * key_h + dy
            return Rect(x, y, 2 * half_w, key_h)
    raise ValueError(f"letter not on the keyboard: {letter}")


def key_center(box: Rect, letter: str, dx: int, dy: int) -> tuple[int, int]:
    rect = key_rect(box, letter, dx, dy)
    return rect.x + rect.w // 2, rect.y + rect.h // 2


def inside(screen: Rect, x: int, y: int) -> bool:
    return screen.x <= x < screen.x + screen.w and screen.y <= y < screen.y + screen.h


def clamp_nudge(screen: Rect, box: Rect, dx: int, dy: int) -> tuple[int, int]:
    """Limit a nudge so the box shifted by (dx, dy) stays fully inside the screen."""
    low_x, high_x = screen.x - box.x, screen.x + screen.w - box.x - box.w
    low_y, high_y = screen.y - box.y, screen.y + screen.h - box.y - box.h
    return max(low_x, min(high_x, dx)), max(low_y, min(high_y, dy))


# Transitions


def close() -> list[Effect]:
    return [Hide(), SetCapture(False)]


def on_letter(state: Grid | Keyboard, ch: str) -> tuple[State, list[Effect]]:
    match state:
        case Grid(screen=screen, row=None) if ch in HOME:
            return Grid(screen, ch, ()), [DrawGrid(screen, ch)]
        case Grid(screen=screen, row=str() as row) if ch in HOME:
            box = box_rect(screen, row, ch)
            return Keyboard(screen, box, None, 0, 0, ()), [
                DrawKeyboard(screen, box, None, 0, 0)
            ]
        case Keyboard(screen=screen, box=box, dx=dx, dy=dy) if ch in "".join(
            QWERTY_ROWS
        ):
            return replace(state, highlighted=ch), [
                DrawKeyboard(screen, box, ch, dx, dy)
            ]
        case _:
            return state, []


def on_arrow(state: Keyboard, ax: int, ay: int) -> tuple[State, list[Effect]]:
    dx, dy = clamp_nudge(
        state.screen,
        state.box,
        state.dx + ax * ARROW_STEP_PX,
        state.dy + ay * ARROW_STEP_PX,
    )
    moved = replace(state, dx=dx, dy=dy)
    draw = DrawKeyboard(moved.screen, moved.box, moved.highlighted, moved.dx, moved.dy)
    return moved, [draw]


def on_click(state: Keyboard, count: int) -> tuple[State, list[Effect]]:
    if state.highlighted is None:
        return state, []
    x, y = key_center(state.box, state.highlighted, state.dx, state.dy)
    if not inside(state.screen, x, y):
        return state, [Report("click point off screen")]
    return Hidden(), [*close(), Click(x, y, count)]


def level(state: State) -> int:
    match state:
        case Hidden():
            return 0
        case Grid(row=None):
            return 1
        case Grid():
            return 2
        case Keyboard():
            return 3
        case HelpOpen(under=under):
            return level(under)


def trail_of(state: State) -> tuple[Action, ...]:
    match state:
        case Hidden():
            return ()
        case Grid(trail=trail) | Keyboard(trail=trail):
            return trail
        case HelpOpen(under=under):
            return under.trail


def rebuild(trail: tuple[Action, ...]) -> State:
    """Fold the normal update over the trail, starting from Hidden. Effects are dropped."""
    state: State = Hidden()
    for action in trail:
        state, _ = update(state, action)
    return state


def draw_effect(state: Grid | Keyboard) -> Effect:
    match state:
        case Grid(screen=screen, row=row):
            return DrawGrid(screen, row)
        case Keyboard(screen=screen, box=box, highlighted=hl, dx=dx, dy=dy):
            return DrawKeyboard(screen, box, hl, dx, dy)


def on_escape(state: State) -> tuple[State, list[Effect]]:
    """Back up one level: the longest trail prefix that rebuilds to a lower level."""
    match state:
        case Hidden():
            return state, []
        case HelpOpen(under=under):
            return under, [draw_effect(under)]
        case Grid(row=None):
            return Hidden(), close()
        case Grid(trail=trail) | Keyboard(trail=trail):
            for size in range(len(trail) - 1, 0, -1):
                earlier = rebuild(trail[:size])
                if level(earlier) < level(state) and isinstance(
                    earlier, Grid | Keyboard
                ):
                    return earlier, [draw_effect(earlier)]
            return Hidden(), close()


def extend_trail(trail: tuple[Action, ...], action: Action) -> tuple[Action, ...]:
    """Add an action; consecutive arrow nudges merge into one entry (deltas summed)."""
    match trail[-1:], action:
        case (Arrow(dx=px, dy=py),), Arrow(dx=ax, dy=ay):
            return (*trail[:-1], Arrow(px + ax, py + ay))
        case _:
            return (*trail, action)


def step(state: State, action: Action) -> tuple[State, list[Effect]]:
    match state, action:
        case Hidden(), Toggle():
            return state, [QueryScreen()]
        case Hidden(), Opened(screen=screen):
            return Grid(screen, None, ()), [SetCapture(True), DrawGrid(screen, None)]
        case Grid() | Keyboard() | HelpOpen(), Toggle():
            return Hidden(), close()
        case Grid() | Keyboard(), Help():
            return HelpOpen(state), [DrawHelp(state.screen)]
        case HelpOpen(under=under), Help():
            return under, [draw_effect(under)]
        case Grid() | Keyboard(), Letter(ch=ch):
            return on_letter(state, ch)
        case Keyboard(), Arrow(dx=ax, dy=ay):
            return on_arrow(state, ax, ay)
        case Keyboard(), Space():
            return on_click(state, 1)
        case Keyboard(), Enter():
            return on_click(state, 2)
        case _:
            return state, []


def severity(kind: FailKind) -> Severity:
    """note: tell the user, change nothing. reset: close the overlay. fatal: quit."""
    match kind:
        case "click" | "draw":
            return "note"
        case "screen" | "overlay" | "crash":
            return "reset"
        case "hook":
            return "fatal"


def on_failed(state: State, failed: Failed) -> tuple[State, list[Effect]]:
    """No retries: report, and reset or quit when the failure is serious."""
    report = Report(f"{failed.kind} failed: {failed.detail}")
    match severity(failed.kind):
        case "note":
            return state, [report]
        case "reset":
            return Hidden(), [*close(), report]
        case "fatal":
            return Hidden(), [*close(), report, Quit()]


def update(state: State, action: Action) -> tuple[State, list[Effect]]:
    if isinstance(action, Escape):
        return on_escape(state)
    if isinstance(action, Failed):
        return on_failed(state, action)
    new_state, effects = step(state, action)
    if new_state == state:
        return state, effects  # ignored action: nothing to remember
    match new_state:
        case Grid() | Keyboard():
            trail = extend_trail(trail_of(state), action)
            return replace(new_state, trail=trail), effects
        case _:
            return new_state, effects


def click_result(set_ok: bool, sent: int, expected: int) -> Failed | None:
    """Judge the Win32 click calls: did SetCursorPos work, and did SendInput send all?"""
    if not set_ok:
        return Failed("click", "SetCursorPos failed")
    if sent != expected:
        return Failed("click", f"SendInput sent {sent} of {expected} events")
    return None


def check(state: State) -> list[str]:
    """Invariants every reachable state must hold. Returns violations (empty = ok)."""
    problems: list[str] = []
    match state:
        case Hidden():
            pass
        case Grid(row=row):
            if row is not None and row not in HOME:
                problems.append(f"grid row not on the home row: {row!r}")
        case Keyboard(screen=screen, box=box, highlighted=hl, dx=dx, dy=dy):
            if hl is not None and hl not in "".join(QWERTY_ROWS):
                problems.append(f"highlighted key not on the keyboard: {hl!r}")
            if clamp_nudge(screen, box, dx, dy) != (dx, dy):
                problems.append(f"keyboard off screen: dx={dx} dy={dy}")
        case HelpOpen(under=under):
            if not isinstance(under, Grid | Keyboard):
                problems.append("help is not over a grid or keyboard")
            else:
                problems.extend(check(under))
    return problems


# Key gate: a key's release goes where its press went


@dataclass(frozen=True, slots=True)
class Gate:
    owned: frozenset[int]  # vk codes pressed while capturing: the overlay owns them
    passed: frozenset[int]  # vk codes pressed while not capturing: the app owns them


def gate(g: Gate, vk: int, down: bool, capturing: bool) -> tuple[Gate, bool]:
    """Decide whether to swallow one key event. Returns (new gate, swallow)."""
    if down:
        if vk in g.owned:
            return g, True
        if vk in g.passed:
            return g, False
        if capturing:
            return replace(g, owned=g.owned | {vk}), True
        return replace(g, passed=g.passed | {vk}), False
    if vk in g.owned:
        return replace(g, owned=g.owned - {vk}), True
    if vk in g.passed:
        return replace(g, passed=g.passed - {vk}), False
    return g, False


def prune(g: Gate, down_now: frozenset[int], capture_on: bool) -> Gate:
    """Forget keys that are no longer physically down (their release was lost).

    Keys the hook swallows never show as down in GetAsyncKeyState. So when
    capture turns OFF, a held owned key looks up even though it is still held;
    keep `owned` so its repeats and release stay swallowed. Only `passed` keys
    are real, so prune those. When capture turns ON, prune both.
    """
    if capture_on:
        return Gate(g.owned & down_now, g.passed & down_now)
    return Gate(g.owned, g.passed & down_now)

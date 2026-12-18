"""Action log: one JSON line per action, in log/YYYY-MM-DD.jsonl (UTC date)."""

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from zoneclicker.core import (
    Action,
    Arrow,
    Enter,
    Escape,
    Failed,
    FailKind,
    Help,
    Letter,
    Opened,
    Rect,
    Space,
    Toggle,
)

LOG_DIR = Path(__file__).resolve().parent.parent / "log"


def action_line(action: Action, now: datetime) -> str:
    line: dict[str, object] = {
        "t": now.isoformat(),
        "action": type(action).__name__,
    }
    line.update(asdict(action))
    return json.dumps(line)


def append_action(log_dir: Path, action: Action) -> None:
    now = datetime.now(UTC)
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"{now.date().isoformat()}.jsonl"
    with path.open("a", encoding="utf-8") as file:
        file.write(action_line(action, now) + "\n")


def as_int(value: object) -> int:
    if not isinstance(value, int):
        raise TypeError(f"log field should be an int: {value!r}")
    return value


def as_dict(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise TypeError(f"log field should be an object: {value!r}")
    return value


def parse_rect(value: object) -> Rect:
    data = as_dict(value)
    return Rect(
        as_int(data["x"]), as_int(data["y"]), as_int(data["w"]), as_int(data["h"])
    )


def parse_kind(value: object) -> FailKind:
    match value:
        case "click":
            return "click"
        case "draw":
            return "draw"
        case "screen":
            return "screen"
        case "overlay":
            return "overlay"
        case "crash":
            return "crash"
        case "hook":
            return "hook"
        case _:
            raise ValueError(f"unknown failure kind in log: {value!r}")


def parse_action(line: str) -> Action:
    """Read one log line back into an action."""
    data = as_dict(json.loads(line))
    match data["action"]:
        case "Toggle":
            return Toggle()
        case "Letter":
            return Letter(str(data["ch"]))
        case "Arrow":
            return Arrow(as_int(data["dx"]), as_int(data["dy"]))
        case "Space":
            return Space()
        case "Enter":
            return Enter()
        case "Escape":
            return Escape()
        case "Help":
            return Help()
        case "Opened":
            return Opened(parse_rect(data["screen"]))
        case "Failed":
            return Failed(parse_kind(data["kind"]), str(data["detail"]))
        case name:
            raise ValueError(f"unknown action in log: {name}")

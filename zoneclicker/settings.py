"""Read settings.toml. Fails at startup with a clear message if anything is wrong."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from pynput import keyboard

COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass(frozen=True, slots=True)
class Colors:
    wash: str
    line: str
    label: str
    highlight: str
    wash_opacity: float
    draw_opacity: float


@dataclass(frozen=True, slots=True)
class Settings:
    hotkeys: tuple[str, ...]
    log: bool
    colors: Colors


def read_color(name: str, value: object) -> str:
    if not isinstance(value, str) or COLOR_PATTERN.fullmatch(value) is None:
        raise ValueError(
            f"settings.toml: colors.{name} must look like #rrggbb, got {value!r}"
        )
    return value


def read_opacity(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"settings.toml: colors.{name} must be a number from 0 to 1")
    if not 0 <= value <= 1:
        raise ValueError(
            f"settings.toml: colors.{name} must be from 0 to 1, got {value!r}"
        )
    return float(value)


def read_hotkeys(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) == 0:
        raise ValueError("settings.toml: hotkeys must be a list with at least one key")
    for name in value:
        if name not in keyboard.Key.__members__:
            raise ValueError(f"settings.toml: hotkey '{name}' is not a pynput Key name")
    return tuple(str(name) for name in value)


def read_log(value: object) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"settings.toml: log must be true or false, got {value!r}")
    return value


def read_colors(value: object) -> Colors:
    if not isinstance(value, dict):
        raise TypeError("settings.toml: missing [colors] section")
    return Colors(
        read_color("wash", value["wash"]),
        read_color("line", value["line"]),
        read_color("label", value["label"]),
        read_color("highlight", value["highlight"]),
        read_opacity("wash_opacity", value["wash_opacity"]),
        read_opacity("draw_opacity", value["draw_opacity"]),
    )


def load_settings(path: Path) -> Settings:
    with path.open("rb") as file:
        data: dict[str, object] = tomllib.load(file)
    return Settings(
        read_hotkeys(data["hotkeys"]),
        read_log(data["log"]),
        read_colors(data["colors"]),
    )

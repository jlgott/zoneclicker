"""Random runs: many seeded action sequences, every step checked against the rules."""

import random
import string
import unittest

from zoneclicker.core import (
    Action,
    Arrow,
    Click,
    Effect,
    Enter,
    Escape,
    Failed,
    FailKind,
    Help,
    HelpOpen,
    Hidden,
    Letter,
    Opened,
    Quit,
    Rect,
    SetCapture,
    Space,
    State,
    Toggle,
    check,
    inside,
    level,
    severity,
    update,
)

KINDS: list[FailKind] = ["click", "draw", "screen", "overlay", "crash", "hook"]
SCREENS: list[Rect] = [Rect(0, 0, 1920, 1080), Rect(-1920, 0, 1920, 1080)]
STEPS = 200


def random_action(rng: random.Random) -> Action:
    match rng.randrange(9):
        case 0:
            return Toggle()
        case 1:
            return Letter(rng.choice(string.ascii_lowercase))
        case 2:
            return (
                Arrow(rng.choice([-1, 1]), 0)
                if rng.random() < 0.5
                else Arrow(0, rng.choice([-1, 1]))
            )
        case 3:
            return Space()
        case 4:
            return Enter()
        case 5:
            return Escape()
        case 6:
            return Help()
        case 7:
            return Opened(rng.choice(SCREENS))
        case _:
            return Failed(rng.choice(KINDS), "x")


def screen_of(state: State) -> Rect | None:
    match state:
        case Hidden():
            return None
        case HelpOpen(under=under):
            return under.screen
        case _:
            return state.screen


def rule_problems(
    before: State, action: Action, after: State, effects: list[Effect]
) -> list[str]:
    """Rules one step must obey. Returns what was broken."""
    problems = [f"check: {p}" for p in check(after)]
    for effect in effects:
        if isinstance(effect, Click):
            screen = screen_of(before)
            if screen is None or not inside(screen, effect.x, effect.y):
                problems.append(f"click off screen: {effect}")
    match action:
        case Escape():
            match before:
                case HelpOpen(under=under):
                    if after != under:
                        problems.append("escape from help must return to under")
                case Hidden():
                    if after != before:
                        problems.append("escape from hidden must stay hidden")
                case _:
                    if level(after) >= level(before):
                        problems.append("escape must drop a level")
        case Failed(kind=kind):
            match severity(kind):
                case "note":
                    if after != before:
                        problems.append("note changed the state")
                case "reset" | "fatal":
                    if after != Hidden() or SetCapture(False) not in effects:
                        problems.append("reset must hide and stop capture")
                    if (Quit() in effects) != (severity(kind) == "fatal"):
                        problems.append("only fatal quits")
    return problems


class RandomRunTests(unittest.TestCase):
    def test_random_runs_keep_every_rule(self) -> None:
        for seed in range(500):
            rng = random.Random(seed)
            state: State = Hidden()
            capturing = False
            for step in range(STEPS):
                action = random_action(rng)
                after, effects = update(state, action)
                for effect in effects:
                    if isinstance(effect, SetCapture):
                        capturing = effect.on
                problems = rule_problems(state, action, after, effects)
                if capturing != (not isinstance(after, Hidden)):
                    problems.append(f"capturing={capturing} but state is {after}")
                self.assertEqual(
                    problems, [], f"seed={seed} step={step} action={action}"
                )
                state = after


if __name__ == "__main__":
    unittest.main()

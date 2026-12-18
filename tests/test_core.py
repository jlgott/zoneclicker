"""Tests for the pure core. Run: uv run python -m unittest discover -s tests -v"""

import unittest
from datetime import UTC, datetime

from zoneclicker.core import (
    Action,
    Arrow,
    Enter,
    Escape,
    Failed,
    FailKind,
    Gate,
    Grid,
    HelpOpen,
    Hidden,
    Hide,
    Keyboard,
    Letter,
    Opened,
    Quit,
    Rect,
    Report,
    SetCapture,
    Space,
    State,
    check,
    clamp_nudge,
    click_result,
    gate,
    prune,
    severity,
    trail_of,
    update,
)
from zoneclicker.log import action_line, parse_action

CTRL = 0xA2
LETTER = 0x41
ENTER = 0x0D


def feed(events: list[tuple[int, bool, bool]]) -> list[bool]:
    """Run (vk, down, capturing) events through the gate; return the swallow flags."""
    g = Gate(frozenset(), frozenset())
    out: list[bool] = []
    for vk, down, capturing in events:
        g, swallow = gate(g, vk, down, capturing)
        out.append(swallow)
    return out


class GateTests(unittest.TestCase):
    def test_modifier_held_across_open_passes_its_release(self) -> None:
        self.assertEqual(
            feed([(CTRL, True, False), (CTRL, False, True)]), [False, False]
        )

    def test_letter_pressed_in_overlay_release_after_close_is_swallowed(self) -> None:
        self.assertEqual(
            feed([(LETTER, True, True), (LETTER, False, False)]), [True, True]
        )

    def test_held_enter_repeats_after_close_are_swallowed(self) -> None:
        events = [
            (ENTER, True, True),
            (ENTER, True, False),
            (ENTER, True, False),
            (ENTER, False, False),
        ]
        self.assertEqual(feed(events), [True, True, True, True])

    def test_repeat_of_outside_key_during_capture_passes(self) -> None:
        events = [(LETTER, True, False), (LETTER, True, True), (LETTER, False, True)]
        self.assertEqual(feed(events), [False, False, False])

    def test_plain_typing_with_capture_off_passes(self) -> None:
        events = [(LETTER, True, False), (LETTER, False, False), (ENTER, True, False)]
        self.assertEqual(feed(events), [False, False, False])

    def test_gate_forgets_key_after_release(self) -> None:
        g = Gate(frozenset(), frozenset())
        g, _ = gate(g, LETTER, True, True)
        g, _ = gate(g, LETTER, False, True)
        self.assertEqual(g, Gate(frozenset(), frozenset()))

    def test_stray_release_passes(self) -> None:
        self.assertEqual(feed([(LETTER, False, True)]), [False])


class PruneTests(unittest.TestCase):
    def test_prune_drops_released_keys_and_keeps_held_ones(self) -> None:
        g = Gate(frozenset({CTRL, LETTER}), frozenset({ENTER, 0x10}))
        self.assertEqual(
            prune(g, frozenset({LETTER, ENTER}), capture_on=True),
            Gate(frozenset({LETTER}), frozenset({ENTER})),
        )

    def test_prune_with_nothing_down_empties_the_gate(self) -> None:
        g = Gate(frozenset({CTRL}), frozenset({LETTER}))
        self.assertEqual(
            prune(g, frozenset(), capture_on=True), Gate(frozenset(), frozenset())
        )

    def test_prune_with_capture_off_keeps_owned_and_prunes_passed(self) -> None:
        g = Gate(frozenset({ENTER}), frozenset({LETTER}))
        self.assertEqual(
            prune(g, frozenset(), capture_on=False),
            Gate(frozenset({ENTER}), frozenset()),
        )

    def test_held_enter_survives_close_prune_and_repeats_stay_swallowed(self) -> None:
        g = Gate(frozenset(), frozenset())
        g, first = gate(g, ENTER, True, True)
        g = prune(g, frozenset(), capture_on=False)
        g, repeat1 = gate(g, ENTER, True, False)
        g, repeat2 = gate(g, ENTER, True, False)
        g, release = gate(g, ENTER, False, False)
        self.assertEqual([first, repeat1, repeat2, release], [True, True, True, True])
        self.assertEqual(g, Gate(frozenset(), frozenset()))


SCREEN = Rect(0, 0, 900, 900)


def run(actions: list[Action]) -> State:
    state: State = Hidden()
    for action in actions:
        state, _ = update(state, action)
    return state


class TrailTests(unittest.TestCase):
    def test_escape_goes_back_one_level_as_before(self) -> None:
        opened: list[Action] = [Opened(SCREEN), Letter("d"), Letter("f"), Letter("k")]
        state = run(opened)
        self.assertIsInstance(state, Keyboard)
        back, _ = update(state, Escape())
        self.assertEqual(back, run(opened[:2]))
        self.assertIsInstance(back, Grid)

    def test_many_arrows_keep_trail_small_and_escape_is_fast(self) -> None:
        state = run([Opened(SCREEN), Letter("d"), Letter("f"), Letter("k")])
        for _ in range(20_000):
            state, _ = update(state, Arrow(1, 0))
        self.assertLess(len(trail_of(state)), 10)
        assert isinstance(state, Keyboard)
        self.assertEqual(state.dx, SCREEN.w - state.box.x - state.box.w)  # clamped
        back, _ = update(state, Escape())
        self.assertIsInstance(back, Grid)

    def test_ignored_actions_are_not_remembered(self) -> None:
        state = run([Opened(SCREEN), Letter("d")])
        before = trail_of(state)
        state, _ = update(state, Enter())
        state, _ = update(state, Letter("1"))
        self.assertEqual(trail_of(state), before)


class ClampTests(unittest.TestCase):
    BOX = Rect(100, 200, 50, 40)

    def test_inside_is_unchanged(self) -> None:
        self.assertEqual(clamp_nudge(SCREEN, self.BOX, 10, -20), (10, -20))

    def test_far_nudges_stop_at_each_edge(self) -> None:
        self.assertEqual(clamp_nudge(SCREEN, self.BOX, 5000, 5000), (750, 660))
        self.assertEqual(clamp_nudge(SCREEN, self.BOX, -5000, -5000), (-100, -200))

    def test_arrows_cannot_push_the_keyboard_off_screen(self) -> None:
        state = run([Opened(SCREEN), Letter("l"), Letter("l"), Letter("p")])
        for _ in range(1000):
            state, _ = update(state, Arrow(1, 1))
        assert isinstance(state, Keyboard)
        self.assertEqual(check(state), [])
        self.assertEqual(
            (
                state.box.x + state.dx + state.box.w,
                state.box.y + state.dy + state.box.h,
            ),
            (900, 900),
        )


class CheckTests(unittest.TestCase):
    BOX = Rect(100, 100, 90, 90)

    def test_reachable_states_are_ok(self) -> None:
        state = run([Opened(SCREEN), Letter("d"), Letter("f"), Letter("q")])
        self.assertEqual(check(state), [])
        self.assertEqual(check(HelpOpen(Grid(SCREEN, None, ()))), [])

    def test_each_violation_is_named(self) -> None:
        self.assertEqual(len(check(Grid(SCREEN, "z", ()))), 1)
        self.assertEqual(len(check(Keyboard(SCREEN, self.BOX, "1", 0, 0, ()))), 1)
        self.assertEqual(len(check(Keyboard(SCREEN, self.BOX, None, 9999, 0, ()))), 1)


class ClickGuardTests(unittest.TestCase):
    def test_click_off_screen_is_reported_not_sent(self) -> None:
        state = Keyboard(SCREEN, Rect(100, 100, 90, 90), "p", 9999, 0, ())
        new_state, effects = update(state, Space())
        self.assertEqual(new_state, state)
        self.assertEqual(effects, [Report("click point off screen")])


KINDS: list[FailKind] = ["click", "draw", "screen", "overlay", "crash", "hook"]


class FailedTests(unittest.TestCase):
    def test_severity_of_every_kind(self) -> None:
        got = [severity(kind) for kind in KINDS]
        self.assertEqual(got, ["note", "note", "reset", "reset", "reset", "fatal"])

    def test_note_reports_and_changes_nothing(self) -> None:
        state = run([Opened(SCREEN), Letter("d")])
        new_state, effects = update(state, Failed("click", "boom"))
        self.assertEqual(new_state, state)
        self.assertEqual(effects, [Report("click failed: boom")])

    def test_reset_hides_and_stops_capture(self) -> None:
        state = run([Opened(SCREEN), Letter("d")])
        new_state, effects = update(state, Failed("screen", "no monitor"))
        self.assertEqual(new_state, Hidden())
        self.assertEqual(
            effects,
            [Hide(), SetCapture(False), Report("screen failed: no monitor")],
        )

    def test_fatal_also_quits(self) -> None:
        new_state, effects = update(Hidden(), Failed("hook", "stopped"))
        self.assertEqual(new_state, Hidden())
        self.assertEqual(
            effects,
            [Hide(), SetCapture(False), Report("hook failed: stopped"), Quit()],
        )

    def test_failed_never_enters_the_trail(self) -> None:
        state = run([Opened(SCREEN), Letter("d")])
        before = trail_of(state)
        state, _ = update(state, Failed("draw", "x"))
        self.assertEqual(trail_of(state), before)


class LogTests(unittest.TestCase):
    def test_every_kind_of_failed_round_trips(self) -> None:
        for kind in KINDS:
            action = Failed(kind, 'bad "quote" \u00e9')
            line = action_line(action, datetime(2026, 1, 1, tzinfo=UTC))
            self.assertEqual(parse_action(line), action)

    def test_unknown_kind_is_rejected(self) -> None:
        line = '{"action": "Failed", "kind": "nope", "detail": ""}'
        with self.assertRaises(ValueError):
            parse_action(line)


class ClickResultTests(unittest.TestCase):
    def test_all_good_is_none(self) -> None:
        self.assertIsNone(click_result(True, 4, 4))

    def test_cursor_failure(self) -> None:
        self.assertEqual(
            click_result(False, 4, 4), Failed("click", "SetCursorPos failed")
        )

    def test_short_send(self) -> None:
        self.assertEqual(
            click_result(True, 1, 4), Failed("click", "SendInput sent 1 of 4 events")
        )

    def test_cursor_failure_wins_over_short_send(self) -> None:
        self.assertEqual(
            click_result(False, 0, 2), Failed("click", "SetCursorPos failed")
        )


if __name__ == "__main__":
    unittest.main()

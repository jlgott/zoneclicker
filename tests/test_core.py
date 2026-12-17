"""Tests for the pure core. Run: uv run python -m unittest discover -s tests -v"""

import unittest

from zoneclicker.core import (
    Action,
    Arrow,
    Enter,
    Escape,
    Gate,
    Grid,
    Hidden,
    Keyboard,
    Letter,
    Opened,
    Rect,
    State,
    gate,
    prune,
    trail_of,
    update,
)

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
            prune(g, frozenset({LETTER, ENTER})),
            Gate(frozenset({LETTER}), frozenset({ENTER})),
        )

    def test_prune_with_nothing_down_empties_the_gate(self) -> None:
        g = Gate(frozenset({CTRL}), frozenset({LETTER}))
        self.assertEqual(prune(g, frozenset()), Gate(frozenset(), frozenset()))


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
        self.assertEqual(state.dx, 60_000)
        back, _ = update(state, Escape())
        self.assertIsInstance(back, Grid)

    def test_ignored_actions_are_not_remembered(self) -> None:
        state = run([Opened(SCREEN), Letter("d")])
        before = trail_of(state)
        state, _ = update(state, Enter())
        state, _ = update(state, Letter("1"))
        self.assertEqual(trail_of(state), before)


if __name__ == "__main__":
    unittest.main()

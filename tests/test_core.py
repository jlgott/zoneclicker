"""Tests for the pure core. Run: uv run python -m unittest discover -s tests -v"""

import unittest

from zoneclicker.core import Gate, gate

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


if __name__ == "__main__":
    unittest.main()

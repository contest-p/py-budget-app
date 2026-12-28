"""방향키 메뉴와 now 확인: python -m unittest discover tests"""

import unittest
from collections.abc import Callable
from contextlib import contextmanager, redirect_stdout
from datetime import date
from io import StringIO
from unittest.mock import Mock, patch

from budget_app import menu, prompts
from budget_app.menu import BACKSPACE, ENTER, IGNORED, NEXT, PREVIOUS, Cancelled, GoBack

FOODS = ("food", "transport", "rent", "salary", "etc")


class MenuTest(unittest.TestCase):
    def type_text(self, keys: list[str]) -> str:
        with patch.object(menu, "can_use_menu", lambda: True):
            return self.run_with(keys, lambda: menu.read_text("? "))

    def pick(self, keys: list[str], choices: tuple[str, ...] = FOODS) -> str:
        return self.run_with(keys, lambda: menu.choose("? ", choices))

    def run_with(self, keys: list[str], action: Callable[[], str]) -> str:
        @contextmanager
        def fake_reader():
            yield iter(keys).__next__

        with patch.object(menu, "_key_reader", fake_reader), redirect_stdout(StringIO()):
            return action()

    def test_arrows_move_and_wrap_around(self) -> None:
        self.assertEqual(self.pick([ENTER]), "food")
        self.assertEqual(self.pick([NEXT, NEXT, ENTER]), "rent")
        self.assertEqual(self.pick([PREVIOUS, ENTER]), "etc")
        self.assertEqual(self.pick([IGNORED, NEXT, IGNORED, ENTER]), "transport")

    def test_menu_back_and_cancel_are_typed_not_listed(self) -> None:
        shown = menu._draw("? ", FOODS, 0, "")
        self.assertNotIn("back", shown)
        self.assertNotIn("cancel", shown)
        for word, expected in (("back", GoBack), ("cancel", Cancelled), ("BACK", GoBack)):
            with self.assertRaises(expected):
                self.pick([*word, ENTER], ("cafe", "book"))

    def test_unknown_word_is_not_picked(self) -> None:
        self.assertEqual(self.pick([*"dd", ENTER, NEXT, ENTER]), "transport")
        self.assertEqual(self.pick([*"rx", BACKSPACE, ENTER]), "rent")
        self.assertEqual(self.pick([*"bac", NEXT, ENTER]), "transport")

    def test_text_box_ignores_arrows_and_deletes(self) -> None:
        keys = [PREVIOUS, *"15", NEXT, "점", BACKSPACE, IGNORED, "0", ENTER]
        self.assertEqual(self.type_text(keys), "150")
        self.assertEqual(self.type_text([BACKSPACE, ENTER]), "")
        with self.assertRaises(GoBack):
            self.type_text([*"Back", ENTER])

    def test_typing_the_whole_word_works(self) -> None:
        for word in ("income", "expense"):
            self.assertEqual(self.pick([*word, ENTER], ("income", "expense")), word)
        for word in FOODS:
            self.assertEqual(self.pick([*word, ENTER]), word)

    def test_windows_keys(self) -> None:
        keys = ["\xe0", "P", "\x00", "H", "\t", "\x00", "\x0f", "\r", "f", "\x03"]
        with patch.object(menu, "msvcrt", Mock(getwch=Mock(side_effect=keys))):
            got = [menu._read_windows_key() for _ in range(6)]
            self.assertEqual(got, [NEXT, PREVIOUS, NEXT, PREVIOUS, ENTER, "f"])
            with self.assertRaises(KeyboardInterrupt):
                menu._read_windows_key()

    def test_now_means_today(self) -> None:
        for word in ("now", " NOW ", "오늘"):
            with patch("builtins.input", return_value=word), redirect_stdout(StringIO()):
                self.assertEqual(prompts.ask_date(), date.today().isoformat())


if __name__ == "__main__":
    unittest.main()

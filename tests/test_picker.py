"""목록에서 고르기 확인: 엑셀 규칙, 윈도우 키, 실제 화면"""

import json
import os
import sys
import time
import unittest

from budget_app.picker import Key, Selection, windows_key
from helper import ROOT, SampleTestCase


class SelectionTest(unittest.TestCase):
    def make(self, multiple: bool = True) -> Selection:
        return Selection(6, multiple)

    def test_shift_extends_and_shrinks(self) -> None:
        s = self.make()
        s.move(1)
        for _ in range(3):
            s.move(1, shift=True)
        self.assertEqual(s.chosen, {1, 2, 3, 4})
        s.move(-1, shift=True)
        s.move(-1, shift=True)
        self.assertEqual(s.chosen, {1, 2})
        s.move(1)
        self.assertEqual(s.chosen, {3})

    def test_shift_can_cross_start(self) -> None:
        s = self.make()
        s.move(1); s.move(1); s.move(1, shift=True)
        for _ in range(3):
            s.move(-1, shift=True)
        self.assertEqual(s.chosen, {0, 1, 2})

    def test_ctrl_picks_separately(self) -> None:
        s = self.make()
        s.move(1, ctrl=True); s.move(1, ctrl=True)
        self.assertEqual(s.chosen, {0})
        s.toggle()
        self.assertEqual(s.chosen, {0, 2})
        s.move(1, ctrl=True); s.move(1, ctrl=True); s.toggle(); s.move(1, shift=True)
        self.assertEqual(s.chosen, {0, 2, 4, 5})
        s.move(-1, shift=True); s.toggle()
        self.assertEqual(s.chosen, {0, 2})

    def test_single_mode_and_edges(self) -> None:
        s = self.make(multiple=False)
        s.move(1, shift=True); s.toggle()
        self.assertEqual(s.chosen, {1})
        s.move(-1); s.move(-1)
        self.assertEqual(s.chosen, {5})
        s.move(1)
        self.assertEqual(s.chosen, {0})

    def test_wraps_except_when_extending(self) -> None:
        s = self.make()
        s.move(-1)
        self.assertEqual(s.chosen, {5})
        s.move(1, shift=True)
        self.assertEqual(s.chosen, {5})
        s.move(1, ctrl=True); s.toggle()
        self.assertEqual(s.chosen, {0, 5})

    def test_windows_keys(self) -> None:
        self.assertEqual(windows_key(0x28, "\0", 0x10), Key("down", shift=True))
        self.assertEqual(windows_key(0x26, "\0", 0x08 | 0x20), Key("up", ctrl=True))
        self.assertEqual(windows_key(0x20, " ", 0x04), Key("space", ctrl=True))
        self.assertEqual(windows_key(0x09, "\t", 0x10), Key("up"))
        self.assertEqual(windows_key(0x43, "c", 0), Key("c"))
        self.assertEqual(windows_key(0x10, "\0", 0x10), Key("ignored"))
        with self.assertRaises(KeyboardInterrupt):
            windows_key(0x43, "\x03", 0x08)


@unittest.skipIf(os.name == "nt", "가짜 화면(pty)은 맥/리눅스에만 있다")
class ScreenTest(SampleTestCase):
    """목록 순서(최신순): TX 4, 3, 5, 2, 1"""

    def play(self, command: str, *keys: str) -> str:
        import pty
        import select
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(ROOT)
            os.execv(sys.executable, [sys.executable, "-m", "budget_app", command,
                                      "--data-dir", str(self.data)])
        screen = b""
        deadline = time.monotonic() + 15
        pending = list(keys)
        try:
            while time.monotonic() < deadline:
                if select.select([fd], [], [], 0.15)[0]:
                    screen += os.read(fd, 65536)
                elif pending and screen:
                    os.write(fd, pending.pop(0).encode())
        except OSError:
            pass  # 프로그램이 끝나 화면이 닫혔다.
        else:
            os.kill(pid, 9)
        self.status = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        return screen.decode("utf-8", "replace")

    def left(self) -> list[str]:
        text = (self.data / "transactions.jsonl").read_text("utf-8")
        return [json.loads(line)["id"][-1] for line in text.splitlines()]

    def test_shift_delete(self) -> None:
        keys = ["\t", "\x1b[1;2B", "\x1b[1;2B", "\x1b[1;2A", "\n", "\x1b[A", "\n"]
        self.assertIn("모두 2건", self.play("삭제", *keys))
        self.assertEqual(self.left(), ["1", "2", "4"])

    def test_ctrl_delete(self) -> None:
        self.play("삭제", "\x1b[1;5B", "\x1b[1;5B", " ", "\n", "지", "\n")
        self.assertEqual(self.left(), ["1", "2", "3"])

    def test_delete_can_be_stopped(self) -> None:
        for keys in (["\n", "\n"], ["\x1b"], ["cancel", "\n"], ["\n", "back", "\n", "\x1b"]):
            self.assertIn("[취소]", self.play("삭제", *keys))
            self.assertEqual(self.status, 0)
        self.assertEqual(len(self.left()), 5)

    def test_update_from_list(self) -> None:
        screen = self.play("수정", "\t", "\n", "back", "\n", "\t", "\t", "\n", "금", "\n", "777\n", "\n")
        self.assertIn("[수정 완료] id=TX-000005", screen)
        self.assertIn('"amount": 777', (self.data / "transactions.jsonl").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()

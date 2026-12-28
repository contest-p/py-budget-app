"""테스트가 함께 쓰는 도구: 임시 폴더에서 프로그램을 실제로 실행한다."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class AppTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.data = self.folder / "data"

    def run_app(self, *args: str, typed: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "budget_app", *args,
             "--data-dir", str(self.data)],
            input=typed, capture_output=True, encoding="utf-8", cwd=ROOT,
        )

    def rows(self, *args: str) -> list[str]:
        """표에서 제목 줄을 뺀 거래 줄만 돌려준다."""
        lines = self.run_app(*args).stdout.splitlines()
        return [line for line in lines if line.startswith("TX-")]

    def add(self, day: str, memo: str = "") -> subprocess.CompletedProcess[str]:
        return self.run_app("add", typed=f"{day}\nexpense\nfood\n15000\n{memo}\nmeal\n")


ROWS = [
    ("2024-01-10", "income", 3000000, "salary", "월급", []),
    ("2024-01-12", "expense", 150000, "rent", "월세", ["집"]),
    ("2024-01-31", "expense", 45000, "food", "점심 Pizza", ["meal", "친구"]),
    ("2024-02-01", "expense", 9000, "food", "점심", ["meal"]),
    ("2024-01-15", "expense", 20000, "transport", "", []),
]


class SampleTestCase(AppTestCase):
    """거래 5건이 이미 저장된 상태에서 시작한다."""

    def setUp(self) -> None:
        super().setUp()
        self.data.mkdir()
        keys = ("date", "type", "amount", "category", "memo", "tags")
        with (self.data / "transactions.jsonl").open("w", encoding="utf-8") as file:
            for number, row in enumerate(ROWS, start=1):
                record = {"id": f"TX-{number:06d}", **dict(zip(keys, row))}
                file.write(json.dumps(record, ensure_ascii=False) + "\n")

    def assert_fails(self, *args: str, typed: str = "") -> str:
        result = self.run_app(*args, typed=typed)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[힌트]", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def play(self, command: str, *keys: str) -> str:
        """가짜 화면에서 키를 하나씩 눌러 보고, 화면에 나온 글자를 돌려준다(맥/리눅스)."""
        import pty
        import select
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(self.folder)
            os.environ["PYTHONPATH"] = str(ROOT)
            os.execv(sys.executable, [sys.executable, "-m", "budget_app", *command.split(),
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

"""1단계 확인: python -m unittest discover tests"""

import unittest

from helper import AppTestCase


class Step1Test(AppTestCase):
    def test_add_is_kept_after_exit(self) -> None:
        self.assertIn("[저장 완료] id=TX-000001", self.add("2024-01-15", "점심").stdout)
        self.assertEqual(
            self.run_app("list").stdout.strip(),
            "TX-000001 | 2024-01-15 | expense | food | 15000 | 점심",
        )

    def test_korean_short_commands(self) -> None:
        typed = "2024-01-15\nexpense\nfood\n15000\n\n\n"
        self.assertIn("[저장 완료]", self.run_app("추가", typed=typed).stdout)
        self.assertEqual(self.run_app("목록").stdout, self.run_app("list").stdout)
        self.assertIn("TX-000001", self.run_app("목록").stdout)

    def test_back_and_cancel(self) -> None:
        typed = "back\n2024-01-15\nback\n2024-01-16\nexpense\nrent\nback\nfood\n500\n\n\n"
        self.assertEqual(self.run_app("add", typed=typed).returncode, 0)
        result = self.run_app("add", typed="2024-01-15\nexpense\nfood\n500\nCANCEL\n")
        self.assertEqual(result.returncode, 0)
        self.assertIn("[취소]", result.stdout)
        self.assertEqual(self.run_app("list").stdout.strip(),
                         "TX-000001 | 2024-01-16 | expense | food | 500 |")

    def test_three_files_are_created(self) -> None:
        self.assertEqual(self.run_app("list").returncode, 0)
        self.assertEqual(
            sorted(p.name for p in self.data.glob("*.jsonl")),
            ["budgets.jsonl", "categories.jsonl", "transactions.jsonl"],
        )

    def test_list_is_newest_first_with_limit(self) -> None:
        for day in ("2024-01-10", "2024-03-01", "2024-02-01", "2024-03-01"):
            self.add(day)
        lines = self.run_app("list", "--limit", "3").stdout.splitlines()
        self.assertEqual([line[:9] for line in lines], ["TX-000004", "TX-000002", "TX-000003"])

    def test_wrong_input_is_asked_again(self) -> None:
        typed = "2024-13-40\n2024-01-15\nspend\nexpense\ngame\nfood\n-5\n0\n15000\n\n\n"
        result = self.run_app("add", typed=typed)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr.count("[오류]"), 5)
        self.assertEqual(result.stderr.count("[힌트]"), 5)

    def test_interrupted_add_saves_nothing(self) -> None:
        result = self.run_app("add", typed="2024-01-15\n")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual((self.data / "transactions.jsonl").read_text("utf-8"), "")

    def test_broken_file_and_bad_command(self) -> None:
        self.add("2024-01-15")
        with (self.data / "transactions.jsonl").open("a", encoding="utf-8") as file:
            file.write("{깨진 줄\n")
        for result in (self.run_app("list"), self.run_app("list", "--limit", "0"),
                       self.run_app("hello")):
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("[힌트]", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_missing_last_newline_does_not_merge_lines(self) -> None:
        self.add("2024-01-15")
        path = self.data / "transactions.jsonl"
        path.write_text(path.read_text("utf-8").rstrip("\n"), "utf-8")
        self.add("2024-01-16")
        self.assertEqual(len(self.run_app("list").stdout.splitlines()), 2)


if __name__ == "__main__":
    unittest.main()

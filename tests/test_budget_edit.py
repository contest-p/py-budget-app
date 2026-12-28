"""예산 수정과 삭제 확인"""

import os
import unittest

from helper import SampleTestCase


class BudgetEditTest(SampleTestCase):
    def setUp(self) -> None:
        super().setUp()
        for month, amount in (("2024-01", "500000"), ("2024-02", "300000"), ("2024-03", "100000")):
            self.run_app("budget", "set", "--month", month, "--amount", amount)

    def budgets(self) -> list[str]:
        return self.run_app("budget", "list").stdout.splitlines()

    def test_options(self) -> None:
        result = self.run_app("budget", "update", "--month", "2024-01", "--amount", "600000")
        self.assertIn("500,000원 -> 600,000원", result.stdout)
        self.assertIn("[삭제 완료] 2024-02", self.run_app("예산", "삭제", "--month", "2024-02").stdout)
        self.assertEqual(self.budgets(), ["2024-01 | 600,000원", "2024-03 | 100,000원"])
        self.assertNotIn("예산", self.run_app("summary", "--month", "2024-02").stdout)

    def test_errors_change_nothing(self) -> None:
        before = self.budgets()
        self.assert_fails("budget", "update", "--month", "2030-01", "--amount", "1")
        self.assert_fails("budget", "update", "--month", "2024-01", "--amount", "0")
        self.assert_fails("budget", "remove", "--month", "2030-01")
        self.assertEqual(self.budgets(), before)

    @unittest.skipIf(os.name == "nt", "가짜 화면(pty)은 맥/리눅스에만 있다")
    def test_pick_from_list(self) -> None:
        screen = self.play("예산 수정", "\n", "back\n", "\t", "\n", "0\n", "350000\n")
        self.assertIn("2024-02 예산 300,000원 -> 350,000원", screen)
        self.play("예산 삭제", "\t", "\x1b[1;2B", "\n", "지", "\n")
        self.assertEqual(self.budgets(), ["2024-01 | 500,000원"])
        self.assertIn("[취소]", self.play("예산 삭제", "\n", "\n"))
        self.assertIn("[취소]", self.play("예산 수정", "\n", "cancel\n"))
        self.assertEqual(self.budgets(), ["2024-01 | 500,000원"])


if __name__ == "__main__":
    unittest.main()

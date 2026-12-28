"""2단계 확인: 검색, 월별 요약, 예산, 카테고리"""

import unittest
from datetime import date

from helper import SampleTestCase

class Step2Test(SampleTestCase):
    def found(self, *args: str) -> list[int]:
        result = self.run_app("search", *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [int(x[3:9]) for x in result.stdout.splitlines() if x.startswith("TX-")]

    def test_search_conditions(self) -> None:
        self.assertEqual(self.found(), [4, 3, 5, 2, 1])
        self.assertEqual(self.found("--from", "2024-01-12", "--to", "2024-01-31"), [3, 5, 2])
        self.assertEqual(self.found("--category", "food"), [4, 3])
        self.assertEqual(self.found("--type", "income"), [1])
        self.assertEqual(self.found("--tag", "친구"), [3])
        for keyword in (["-q", "pizza"], ["--q", "pizza"], ["pizza"]):
            self.assertEqual(self.found(*keyword), [3])
        self.assertEqual(self.found("점심", "--from", "2024-02-01"), [4])
        self.assertEqual(self.found("--tag", "없음"), [])

    def test_search_word_looks_everywhere(self) -> None:
        self.assertEqual(self.found("food"), [4, 3])
        self.assertEqual(self.found("친구"), [3])
        self.assertEqual(self.found("-q", "food"), [])
        empty = self.run_app("search", "커피").stdout
        self.assertIn("'커피'", empty)
        self.assertIn("[힌트]", empty)

    def test_search_errors(self) -> None:
        self.assertIn("날짜 형식", self.assert_fails("search", "--from", "2024-13-40"))
        self.assert_fails("search", "--from", "2024-02-01", "--to", "2024-01-01")
        self.assert_fails("search", "--category", "game")
        self.assert_fails("search", "--type", "spend")

    def test_summary_and_budget(self) -> None:
        self.assertIn("500,000원", self.run_app(
            "budget", "set", "--month", "2024-01", "--amount", "500000").stdout)
        lines = self.run_app("summary", "--month", "2024-01", "--top", "2").stdout.splitlines()
        self.assertEqual(lines, [
            "[2024-01 요약]", "총 수입: 3,000,000원", "총 지출: 215,000원", "잔액: 2,785,000원",
            "예산: 500,000원 (사용률 43.0%)", "", "지출 TOP 2", "1) rent 150,000원", "2) food 45,000원",
        ])

    def test_budget_is_replaced_and_warns(self) -> None:
        for amount in ("500000", "215000"):
            self.run_app("budget", "set", "--month", "2024-01", "--amount", amount)
        self.assertNotIn("[경고]", self.run_app("summary", "--month", "2024-01").stdout)
        self.run_app("예산", "설정", typed="2024-01\n-1\n200000\n")
        self.assertIn("[경고] 예산을 15,000원 초과", self.run_app("요약", "--month", "2024-01").stdout)
        self.assertEqual(self.run_app("예산", "목록").stdout.strip(), "2024-01 | 200,000원")
        self.assertEqual([p.name for p in self.data.glob("*.tmp")], [])

    def test_empty_month_and_default_month(self) -> None:
        self.assertIn("데이터 없음", self.run_app("summary", "--month", "2030-01").stdout)
        self.assertIn(date.today().isoformat()[:7], self.run_app("summary").stdout)
        self.assert_fails("summary", "--month", "2024-13")
        self.assert_fails("summary", "--month", "2024-01", "--top", "0")

    def test_category(self) -> None:
        self.assertIn("[저장 완료]", self.run_app("category", "add", typed="food\n간식\n").stdout)
        self.assertIn("- 간식", self.run_app("카테고리", "목록").stdout)
        for bad in ("간식", "FOOD", "back", "Cancel", " "):
            self.assert_fails("category", "add", bad)
        self.assertIn("2건", self.assert_fails("category", "remove", "food"))
        self.assertIn("[삭제 완료]", self.run_app("카테고리", "삭제", "간식").stdout)
        self.assertNotIn("간식", self.run_app("category", "list").stdout)
        self.assert_fails("category", "remove", "간식")

    def test_back_on_single_question_and_help(self) -> None:
        self.assertEqual(self.run_app("category", "add", typed="back\n책\n").returncode, 0)
        for command in (["search"], ["summary"], ["budget", "set"], ["category", "remove"]):
            for flag in ("--help", "-help"):
                self.assertEqual(self.run_app(*command, flag).returncode, 0)


if __name__ == "__main__":
    unittest.main()

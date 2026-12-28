"""지출 그래프 확인"""

import unittest

from budget_app.graph import BAR_WIDTH, bar_chart, budget_gauge
from helper import SampleTestCase


class GraphTest(SampleTestCase):
    def test_bar_length_follows_amount(self) -> None:
        lines = bar_chart([("food", 1000), ("간식", 500), ("etc", 1)])
        self.assertEqual([line.count("█") for line in lines], [BAR_WIDTH, BAR_WIDTH // 2, 1])
        self.assertEqual(bar_chart([]), [])

    def test_gauge_stops_at_full(self) -> None:
        self.assertEqual(budget_gauge(50, 100).count("█"), BAR_WIDTH // 2)
        over = budget_gauge(300, 100)
        self.assertEqual(over.count("█"), BAR_WIDTH)
        self.assertIn("300.0%", over)

    def test_graph_command(self) -> None:
        self.run_app("budget", "set", "--month", "2024-01", "--amount", "200000")
        lines = self.run_app("그래프", "--month", "2024-01").stdout.splitlines()
        self.assertEqual([x.split()[0] for x in lines[1:4]], ["rent", "food", "transport"])
        self.assertIn("107.5%", lines[-2])
        self.assertIn("15,000원 초과", lines[-1])
        days = self.run_app("graph", "날짜", "--month", "2024-01").stdout.splitlines()
        self.assertEqual([x[:10] for x in days[1:4]], ["2024-01-12", "2024-01-15", "2024-01-31"])
        self.assertIn("데이터 없음", self.run_app("graph", "--month", "2030-01").stdout)
        self.assert_fails("graph", "이상한말")


if __name__ == "__main__":
    unittest.main()

"""보너스 확인: 백업과 복구, 반복 내역, 표 정렬"""

import json
import re
import unittest
from pathlib import Path

from budget_app.formatter import format_table
from budget_app.menu import text_width
from helper import SampleTestCase

SALARY = "income\nsalary\n3000000\n31\n월급\n회사\n"


class BonusTest(SampleTestCase):
    def saved(self) -> str:
        return (self.data / "transactions.jsonl").read_text("utf-8")

    def backup(self) -> Path:
        result = self.run_app("backup")
        self.assertEqual(result.returncode, 0, result.stderr)
        return Path(result.stdout.strip().removeprefix("[백업 완료] "))

    def test_backup_and_restore(self) -> None:
        before = self.saved()
        first, second = self.backup(), self.backup()
        self.assertRegex(first.name, r"^backup-\d{8}-\d{6}\.zip$")
        self.assertNotEqual(first, second)
        self.run_app("delete", "1")
        self.run_app("category", "add", "간식")
        self.assertIn("[복구 완료]", self.run_app("복구", str(first)).stdout)
        self.assertEqual(self.saved(), before)
        self.assertNotIn("간식", self.run_app("category", "list").stdout)
        self.assertEqual(len(list((self.data / "backups").glob("*.zip"))), 3)
        self.assertEqual([p.name for p in self.data.glob("*.restore")], [])

    def test_restore_fixes_damaged_files(self) -> None:
        good = self.backup()
        for name in ("transactions", "categories"):
            (self.data / f"{name}.jsonl").write_text("깨짐\n", "utf-8")
        self.assert_fails("list")
        self.assertEqual(self.run_app("restore", str(good)).returncode, 0)
        self.assertEqual(len(self.rows("list")), 5)

    def test_bad_backup_changes_nothing(self) -> None:
        self.assert_fails("restore")
        before = self.saved()
        bad = self.data / "bad.zip"
        bad.write_bytes(b"not a zip")
        self.assert_fails("restore", str(bad))
        self.assert_fails("restore", "없음.zip")
        self.assertEqual(self.saved(), before)

    def test_recurring_uses_last_day_and_never_repeats(self) -> None:
        self.assertIn("id=R-001", self.run_app("recurring", "add", typed=SALARY).stdout)
        self.run_app("반복", "추가", typed="expense\nrent\n0\n500000\n32\n5\n월세\n\n")
        result = self.run_app("반복", "생성", "--month", "2024-02").stdout
        self.assertIn("2건 생성, 0건 건너뜀", result)
        self.assertIn("2024-02-29", result)
        self.assertIn("2024-02-05", result)
        self.assertIn("0건 생성, 2건 건너뜀", self.run_app("recurring", "apply", "--month", "2024-02").stdout)
        self.assertIn("2건 생성", self.run_app("recurring", "apply", "--month", "2024-04").stdout)
        self.assertEqual(len(self.rows("search", "--from", "2024-04-30", "--to", "2024-04-30")), 1)

    def test_recurring_remake_after_delete_and_edit(self) -> None:
        self.run_app("recurring", "add", typed=SALARY)
        self.run_app("recurring", "apply", "--month", "2024-05")
        self.run_app("update", "6", typed="날짜\n2024-06-01\n저장\n")
        self.assertIn("0건 생성", self.run_app("recurring", "apply", "--month", "2024-05").stdout)
        self.run_app("delete", "6")
        self.assertIn("1건 생성", self.run_app("recurring", "apply", "--month", "2024-05").stdout)

    def test_recurring_remove_and_errors(self) -> None:
        self.run_app("category", "add", "구독")
        self.run_app("recurring", "add", typed="expense\n구독\n9900\n1\n\n\n")
        self.assertIn("R-001", self.assert_fails("category", "remove", "구독"))
        self.run_app("recurring", "apply", "--month", "2024-05")
        self.assertIn("[삭제 완료] R-001", self.run_app("recurring", "remove", "1").stdout)
        self.assert_fails("recurring", "remove", "1")
        self.assert_fails("recurring", "apply", "--month", "2024-13")
        # 지운 규칙의 번호를 다시 쓰지 않아야 새 규칙이 제대로 만들어진다.
        self.assertIn("id=R-002", self.run_app("recurring", "add", typed=SALARY).stdout)
        self.assertIn("1건 생성", self.run_app("recurring", "apply", "--month", "2024-05").stdout)
        (self.data / "recurring.jsonl").write_text(json.dumps({"id": "R-001"}) + "\n", "utf-8")
        self.assert_fails("recurring", "list")

    def test_recurring_update(self) -> None:
        self.run_app("recurring", "add", typed=SALARY)
        self.run_app("recurring", "apply", "--month", "2024-05")
        typed = "금액\n3500000\n며칠\n40\n10\n저장\n"
        self.assertIn("[수정 완료] id=R-001", self.run_app("반복", "수정", "1", typed=typed).stdout)
        self.run_app("recurring", "apply", "--month", "2024-06")
        saved = [json.loads(line) for line in self.saved().splitlines()][-2:]
        self.assertEqual([(t["date"], t["amount"], t["memo"]) for t in saved],
                         [("2024-05-31", 3000000, "월급"), ("2024-06-10", 3500000, "월급")])
        self.assertIn("바뀐 내용이 없습니다", self.run_app("반복", "수정", "1", typed="저장\n").stdout)
        self.assertIn("[취소]", self.run_app("반복", "수정", typed="cancel\n").stdout)
        self.assert_fails("recurring", "update", "9")

    def test_missing_category_is_skipped(self) -> None:
        self.run_app("recurring", "add", typed=SALARY)
        (self.data / "categories.jsonl").write_text('{"name": "etc"}\n', "utf-8")
        self.assertIn("[건너뜀] R-001", self.run_app("recurring", "apply", "--month", "2024-05").stdout)

    def test_columns_line_up_with_korean(self) -> None:
        lines = format_table(["이름", "금액"], [["food", "5"], ["간식비", "1,000"]], right=["금액"])
        self.assertEqual(lines, ["이름   |  금액", "-------+------", "food   |     5", "간식비 | 1,000"])
        table = [x for x in self.run_app("list").stdout.splitlines() if "|" in x]
        places = {tuple(text_width(x[:m.start()]) for m in re.finditer(r"\|", x))[:5] for x in table}
        self.assertEqual(len(places), 1)


if __name__ == "__main__":
    unittest.main()

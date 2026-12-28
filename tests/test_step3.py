"""3단계 확인: 수정, 삭제, CSV 가져오기와 내보내기, 데코레이터"""

import unittest
from pathlib import Path
from unittest.mock import patch

from budget_app.models import Transaction
from budget_app.storage import TransactionRepository
from helper import SampleTestCase


class Step3Test(SampleTestCase):
    def saved(self) -> str:
        return (self.data / "transactions.jsonl").read_text("utf-8")

    def csv(self, text: str, encoding: str = "utf-8") -> str:
        path = self.data / "in.csv"
        path.write_text(text, encoding)
        return str(path)

    def test_delete(self) -> None:
        self.assertIn("[삭제 완료] TX-000002", self.run_app("delete", "--id", "TX-000002").stdout)
        self.assertIn("[삭제 완료] TX-000003", self.run_app("삭제", "3").stdout)
        self.assertEqual(len(self.saved().splitlines()), 3)
        before = self.saved()
        self.assertIn("없는 데이터", self.assert_fails("delete", "--id", "TX-000002"))
        self.assert_fails("delete", "--id", "abc")
        self.assertEqual(self.saved(), before)

    def test_update_only_chosen_fields(self) -> None:
        typed = "금액\n0\n7000\n메모\nback\n태그\n간식, 친구\n저장\n"
        result = self.run_app("update", "--id", "TX-000004", typed=typed)
        self.assertIn("[수정 완료] id=TX-000004", result.stdout)
        lines = self.saved().splitlines()
        self.assertEqual(len(lines), 5)
        self.assertIn('"date": "2024-02-01", "amount": 7000, "category": "food", '
                      '"memo": "점심", "tags": ["간식", "친구"]', lines[3])

    def test_update_cancel_no_change_and_missing(self) -> None:
        before = self.saved()
        self.assertIn("[취소]", self.run_app("수정", "4", typed="금액\n1\ncancel\n").stdout)
        self.assertIn("바뀐 내용이 없습니다", self.run_app("수정", "4", typed="저장\n").stdout)
        self.assertIn("없는 데이터", self.assert_fails("update", "--id", "99"))
        self.assertEqual(self.saved(), before)

    def test_original_survives_failed_rewrite(self) -> None:
        before = self.saved()
        repository = TransactionRepository(self.data)
        with patch("os.replace", side_effect=OSError("꺼짐")), self.assertRaises(OSError):
            repository.delete({"TX-000001"})
        with patch("json.dumps", side_effect=OSError("꺼짐")), self.assertRaises(OSError):
            repository.update(Transaction("TX-000001", "income", "2024-01-01", 1, "etc"))
        self.assertEqual(self.saved(), before)
        self.assertEqual(list(self.data.glob("*.tmp")), [])

    def test_export_then_import(self) -> None:
        out = self.data / "out.csv"
        result = self.run_app("export", "--out", str(out), "--month", "2024-01")
        self.assertIn("(4 records)", result.stdout)
        lines = out.read_text("utf-8-sig").splitlines()
        self.assertEqual(lines[0], "date,type,category,amount,memo,tags")
        self.assertIn('2024-01-31,expense,food,45000,점심 Pizza,"meal,친구"', lines)
        self.assertIn("imported=4, skipped=0", self.run_app("import", "--from", str(out)).stdout)
        self.assertIn('"id": "TX-000009"', self.saved())
        self.assertEqual(self.saved().count('["meal", "친구"]'), 2)

    def test_export_conditions(self) -> None:
        out = str(self.data / "out.csv")
        count = lambda *args: self.run_app("export", "--out", out, *args).stdout.split("(")[1][0]
        self.assertEqual(count("--from", "2024-01-15", "--to", "2024-02-01"), "3")
        self.assertEqual(count("--from", "2024-02-01"), "1")
        self.assertEqual(count("--month", "2024-01", "--from", "2024-01-15"), "2")
        self.assertEqual(count("--month", "2030-01"), "0")
        self.assert_fails("export", "--out", out)
        self.assert_fails("export", "--out", out, "--from", "2024-02-01", "--to", "2024-01-01")
        before = self.saved()
        self.assert_fails("export", "--month", "2024-01", "--out", str(self.data / "transactions.jsonl"))
        self.assert_fails("export", "--month", "2024-01", "--out", str(self.data / "no" / "x.csv"))
        self.assertEqual(self.saved(), before)

    def test_import_skips_bad_rows(self) -> None:
        path = self.csv("date,type,category,amount\n2024-03-01,expense,food,100\n"
                        "2024-13-01,expense,food,100\n2024-03-01,expense,game,100\n"
                        "2024-03-01,expense,food,-5\n2024-03-01\n2024-03-02,income,etc,7\n", "utf-8-sig")
        result = self.run_app("가져오기", path)
        self.assertEqual(result.returncode, 0)
        self.assertIn("imported=2, skipped=4", result.stdout)
        self.assertIn("3번째 줄: 날짜 형식", result.stdout)

    def test_import_errors_save_nothing(self) -> None:
        before = self.saved()
        self.assert_fails("import", "--from", "없는파일.csv")
        self.assert_fails("import")
        self.assertIn("amount", self.assert_fails("import", "--from", self.csv("date,type,category\n")))
        korean = "date,type,category,amount,memo\n2024-01-01,expense,food,1,점심\n"
        self.assertIn("UTF-8", self.assert_fails("import", "--from", self.csv(korean, "cp949")))
        self.assertEqual(self.saved(), before)

    def test_damaged_record_is_explained(self) -> None:
        for bad in ('{"id": "x", "type": "income", "date": "2024-01-01", "amount": 1, "category": "etc"}',
                    '{"id": "TX-1", "type": "income", "date": "2024-01-01", "amount": "1", "category": "etc"}'):
            (self.data / "transactions.jsonl").write_text(bad + "\n", "utf-8")
            self.assert_fails("list")
            self.assert_fails("summary")

    def test_runs_are_recorded(self) -> None:
        self.run_app("list")
        self.run_app("delete", "--id", "99")
        self.run_app("add", typed="cancel\n")
        log = (self.data / "budget.log").read_text("utf-8").splitlines()
        self.assertEqual([line.split(" | ")[1::2] for line in log],
                         [["list", "성공"], ["delete", "실패"], ["add", "취소"]])


if __name__ == "__main__":
    unittest.main()

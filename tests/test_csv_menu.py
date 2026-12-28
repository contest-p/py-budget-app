"""내보내기와 가져오기를 고르기만 해서 쓰는 화면 확인"""

import os
import unittest
from datetime import date

from helper import SampleTestCase


@unittest.skipIf(os.name == "nt", "가짜 화면(pty)은 맥/리눅스에만 있다")
class CsvMenuTest(SampleTestCase):
    def count(self) -> int:
        return len((self.data / "transactions.jsonl").read_text("utf-8").splitlines())

    def test_export_all_then_import_without_same(self) -> None:
        screen = self.play("내보내기", "\t", "\t", "\n")
        self.assertIn("export-all.csv (5 records)", screen)
        self.assertIn(str((self.folder / "export-all.csv").resolve()), screen.replace("\r\n", ""))
        self.run_app("delete", "1")
        screen = self.play("가져오기", "\n", "\n")
        self.assertIn("똑같은 것이 4건", screen)
        self.assertIn("imported=1, skipped=4", screen)
        self.assertEqual(self.count(), 5)
        self.assertIn("imported=5, skipped=0", self.play("가져오기", "\n", "\t", "\n"))
        self.assertEqual(self.count(), 10)

    def test_export_periods(self) -> None:
        self.assertIn(f"export-{date.today():%Y-%m}.csv (0 records)", self.play("내보내기", "\n"))
        screen = self.play("내보내기", "직", "\n", "back\n", "직", "\n", "2024-01-12\n", "2024-01-31\n")
        self.assertIn("export-2024-01-12_2024-01-31.csv (3 records)", screen)

    def test_import_without_files_or_cancel(self) -> None:
        self.assertIn("CSV 파일이 없습니다", self.play("가져오기"))
        self.play("내보내기", "전", "\n")
        self.assertIn("[취소]", self.play("가져오기", "\n", "cancel\n"))
        self.assertEqual(self.count(), 5)


if __name__ == "__main__":
    unittest.main()

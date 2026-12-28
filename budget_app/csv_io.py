"""CSV: 엑셀에서도 열 수 있는 표 파일을 읽고 쓴다."""

import csv
import os
from collections.abc import Iterable, Iterator
from pathlib import Path

from .errors import BudgetError
from .models import Transaction

COLUMNS = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED = COLUMNS[:4]


def read_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    """CSV를 한 줄씩 (줄 번호, 내용)으로 건네준다."""
    if not path.is_file():
        raise BudgetError(f"CSV 파일을 찾을 수 없습니다: {path}", "파일 이름과 위치를 확인해 주세요.")
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            missing = [name for name in REQUIRED if name not in (reader.fieldnames or [])]
            if missing:
                raise BudgetError(
                    f"CSV 첫 줄에 필요한 칸이 없습니다: {', '.join(missing)}",
                    f"첫 줄을 이렇게 적어 주세요: {','.join(COLUMNS)}",
                )
            for row in reader:
                yield reader.line_num, {name: row.get(name) or "" for name in COLUMNS}
    except UnicodeDecodeError:
        raise BudgetError(
            "CSV 파일이 UTF-8 형식이 아닙니다.",
            "엑셀이라면 '다른 이름으로 저장'에서 'CSV UTF-8'을 골라 저장해 주세요.",
        ) from None
    except csv.Error as error:
        raise BudgetError(f"CSV 파일을 읽을 수 없습니다: {error}", "파일 내용을 확인해 주세요.") from None


def write_transactions(path: Path, transactions: Iterable[Transaction]) -> int:
    """거래를 CSV로 저장하고 건수를 돌려준다."""
    if path.suffix.lower() != ".csv":
        raise BudgetError("내보낼 파일 이름은 .csv로 끝나야 합니다.", "예: export.csv")
    if not path.parent.is_dir():
        raise BudgetError(f"폴더가 없습니다: {path.parent}", "이미 있는 폴더를 적어 주세요.")
    count = 0
    temp = path.with_name(path.name + ".tmp")
    try:
        # utf-8-sig는 엑셀이 한글을 알아보도록 파일 맨 앞에 표시를 붙인 UTF-8이다.
        with temp.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(COLUMNS)
            for t in transactions:
                writer.writerow([t.date, t.type, t.category, t.amount, t.memo, ",".join(t.tags)])
                count += 1
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return count

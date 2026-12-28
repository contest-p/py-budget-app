"""저장소: 파일을 읽고 쓰는 일만 맡는다. 한 줄에 데이터 하나씩 적는 JSONL 형식을 쓴다."""

import json
import os
from collections.abc import Iterable, Iterator
from itertools import chain
from pathlib import Path
from typing import Any

from .errors import BudgetError
from .models import RecurringRule, Transaction

DEFAULT_CATEGORIES = ("food", "transport", "rent", "salary", "etc")


class JsonlFile:
    """JSONL 파일 하나를 다루는 공통 도구."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def create_if_missing(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def read(self) -> Iterator[dict[str, Any]]:
        """파일을 통째로 읽지 않고 한 줄씩 건네준다(제너레이터)."""
        with self.path.open(encoding="utf-8-sig") as file:
            for number, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError
                except ValueError:
                    raise self.broken_line(number) from None
                yield row

    def append(self, row: dict[str, Any]) -> None:
        """기존 내용은 그대로 두고 맨 끝에 한 줄을 더한다."""
        text = json.dumps(row, ensure_ascii=False) + "\n"
        if not self._ends_with_newline():
            text = "\n" + text
        with self.path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(text)

    def rewrite(self, rows: Iterable[dict[str, Any]]) -> None:
        """새 파일을 다 쓴 다음 한 번에 바꿔치기한다. 도중에 꺼져도 원래 파일은 멀쩡하다."""
        temp = self.path.with_suffix(".tmp")
        try:
            with temp.open("w", encoding="utf-8", newline="\n") as file:
                for row in rows:
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, self.path)
        finally:
            temp.unlink(missing_ok=True)

    def _ends_with_newline(self) -> bool:
        with self.path.open("rb") as file:
            if file.seek(0, os.SEEK_END) == 0:
                return True
            file.seek(-1, os.SEEK_END)
            return file.read(1) == b"\n"

    def broken_line(self, number: int | None = None) -> BudgetError:
        where = f" {number}번째 줄" if number else ""
        return BudgetError(
            f"저장 파일을 읽을 수 없습니다: {self.path}{where}",
            "파일을 직접 고쳤다면 원래대로 되돌려 주세요.",
        )


class TransactionRepository:
    """거래 내역 보관함 (transactions.jsonl)."""

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / "transactions.jsonl")
        self._file.create_if_missing()

    def stream(self) -> Iterator[Transaction]:
        for row in self._file.read():
            try:
                yield Transaction.from_dict(row)
            except (KeyError, ValueError):
                raise self._file.broken_line() from None

    def add(self, transaction: Transaction) -> None:
        self._file.append(transaction.to_dict())

    def add_many(self, transactions: list[Transaction]) -> None:
        """전부 저장되거나 하나도 저장되지 않게, 새 파일로 한 번에 바꾼다."""
        self._file.rewrite(t.to_dict() for t in chain(self.stream(), transactions))

    def find(self, id: str) -> Transaction | None:
        return next((t for t in self.stream() if t.id == id), None)

    def update(self, changed: Transaction) -> None:
        self._file.rewrite(
            (changed if t.id == changed.id else t).to_dict() for t in self.stream()
        )

    def delete(self, ids: set[str]) -> None:
        """여러 건이어도 파일은 한 번만 바꾼다."""
        self._file.rewrite(t.to_dict() for t in self.stream() if t.id not in ids)


class CategoryStore:
    """카테고리 보관함 (categories.jsonl). 비어 있으면 기본 카테고리를 채운다."""

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / "categories.jsonl")
        self._file.create_if_missing()
        if self._file.path.stat().st_size == 0:
            for name in DEFAULT_CATEGORIES:
                self._file.append({"name": name})

    def names(self) -> list[str]:
        try:
            return [row["name"] for row in self._file.read()]
        except KeyError:
            raise self._file.broken_line() from None

    def add(self, name: str) -> None:
        self._file.append({"name": name})

    def remove(self, name: str) -> None:
        self._file.rewrite([{"name": n} for n in self.names() if n != name])


class BudgetStore:
    """월 예산 보관함 (budgets.jsonl)."""

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / "budgets.jsonl")
        self._file.create_if_missing()

    def all(self) -> dict[str, int]:
        """{"2024-01": 500000} 처럼 월별 예산을 돌려준다."""
        try:
            return {row["month"]: row["amount"] for row in self._file.read()}
        except KeyError:
            raise self._file.broken_line() from None

    def delete(self, months: set[str]) -> None:
        self._save({m: a for m, a in self.all().items() if m not in months})

    def set(self, month: str, amount: int) -> None:
        self._save({**self.all(), month: amount})

    def _save(self, budgets: dict[str, int]) -> None:
        self._file.rewrite({"month": m, "amount": a} for m, a in sorted(budgets.items()))


class RecurringStore:
    """반복 내역 보관함 (recurring.jsonl)."""

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / "recurring.jsonl")
        self._file.create_if_missing()

    def all(self) -> list[RecurringRule]:
        try:
            return [RecurringRule.from_dict(row) for row in self._file.read()]
        except (KeyError, ValueError):
            raise self._file.broken_line() from None

    def add(self, rule: RecurringRule) -> None:
        self._file.append(rule.to_dict())

    def delete(self, ids: set[str]) -> None:
        self._file.rewrite([rule.to_dict() for rule in self.all() if rule.id not in ids])

    def update(self, changed: RecurringRule) -> None:
        self._file.rewrite(
            [(changed if rule.id == changed.id else rule).to_dict() for rule in self.all()]
        )

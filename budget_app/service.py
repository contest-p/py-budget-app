"""서비스: 용돈 기입장의 규칙을 맡는다. 화면 출력이나 파일 형식은 알지 못한다."""

import heapq
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from .csv_io import read_rows, write_transactions
from .errors import BudgetError
from .models import (
    MonthlySummary,
    SearchFilter,
    Transaction,
    parse_amount,
    parse_date,
    parse_tags,
    parse_type,
)
from .storage import BudgetStore, CategoryStore, TransactionRepository

RESERVED_NAMES = ("back", "cancel")


def _id_number(transaction: Transaction) -> int:
    return int(transaction.id.removeprefix("TX-"))


def _newest_key(transaction: Transaction) -> tuple[str, int]:
    return transaction.date, _id_number(transaction)


class BudgetService:
    def __init__(self, data_dir: Path) -> None:
        self.transactions = TransactionRepository(data_dir)
        self.categories = CategoryStore(data_dir)
        self.budgets = BudgetStore(data_dir)

    def check_category(self, text: str) -> str:
        name = text.strip()
        names = self.categories.names()
        if name not in names:
            raise BudgetError(
                f"등록되지 않은 카테고리입니다: {name or '(빈칸)'}",
                "다음 중에서 고르세요: " + ", ".join(names),
            )
        return name

    def add_transaction(
        self,
        date: str,
        type: str,
        category: str,
        amount: int,
        memo: str = "",
        tags: list[str] | None = None,
    ) -> Transaction:
        transaction = Transaction(
            id=self._next_id(),
            type=type,
            date=date,
            amount=amount,
            category=category,
            memo=memo,
            tags=tags or [],
        )
        self.transactions.add(transaction)
        return transaction

    def list_recent(self, limit: int) -> list[Transaction]:
        """한 줄씩 읽으면서 가장 최신인 limit개만 손에 쥐고 있는다."""
        return heapq.nlargest(
            limit,
            self.transactions.stream(),
            key=_newest_key,
        )

    def stream_matching(self, condition: SearchFilter) -> Iterator[Transaction]:
        """한 줄씩 넘겨 보다가 조건에 맞는 거래만 건네준다(제너레이터)."""
        for transaction in self.transactions.stream():
            if condition.matches(transaction):
                yield transaction

    def search(self, condition: SearchFilter) -> list[Transaction]:
        """최신순으로 줄 세우려면 결과가 다 있어야 해서, 조건에 맞는 거래만 모은다."""
        self._check_period(condition)
        if condition.category is not None:
            self.check_category(condition.category)
        return sorted(self.stream_matching(condition), key=_newest_key, reverse=True)

    def _check_period(self, condition: SearchFilter) -> None:
        if condition.date_from and condition.date_to and condition.date_from > condition.date_to:
            raise BudgetError(
                "시작 날짜가 끝 날짜보다 늦습니다.", "--from과 --to의 날짜를 확인해 주세요."
            )

    def get_transaction(self, id: str) -> Transaction:
        transaction = self.transactions.find(id)
        if transaction is None:
            raise BudgetError(f"없는 데이터입니다: {id}", "list 명령으로 id를 확인해 주세요.")
        return transaction

    def update_transaction(self, changed: Transaction) -> None:
        self.get_transaction(changed.id)
        self.transactions.update(changed)

    def delete_transaction(self, id: str) -> Transaction:
        transaction = self.get_transaction(id)
        self.transactions.delete(id)
        return transaction

    def export_csv(self, path: Path, condition: SearchFilter) -> int:
        self._check_period(condition)
        return write_transactions(path, self.stream_matching(condition))

    def import_csv(self, path: Path) -> tuple[int, list[str]]:
        """올바른 줄만 저장하고, (저장한 건수, 건너뛴 이유들)을 돌려준다."""
        number = self._last_number()
        added: list[Transaction] = []
        skipped: list[str] = []
        for line, row in read_rows(path):
            try:
                added.append(Transaction(
                    id=f"TX-{number + len(added) + 1:06d}",
                    type=parse_type(row["type"]),
                    date=parse_date(row["date"]),
                    amount=parse_amount(row["amount"]),
                    category=self.check_category(row["category"]),
                    memo=row["memo"].strip(),
                    tags=parse_tags(row["tags"]),
                ))
            except BudgetError as error:
                skipped.append(f"{line}번째 줄: {error.reason}")
        if added:
            self.transactions.add_many(added)
        return len(added), skipped

    def summarize(self, month: str, top: int) -> MonthlySummary:
        """장부를 한 줄씩 넘기며 합계만 더해 간다."""
        count = income = 0
        expenses: Counter[str] = Counter()
        for transaction in self.transactions.stream():
            if not transaction.date.startswith(month):
                continue
            count += 1
            if transaction.type == "income":
                income += transaction.amount
            else:
                expenses[transaction.category] += transaction.amount
        return MonthlySummary(
            month=month,
            count=count,
            income=income,
            expense=expenses.total(),
            top_expenses=expenses.most_common(top),
            budget=self.budgets.all().get(month),
        )

    def add_category(self, text: str) -> str:
        name = text.strip()
        if not name or not name.isprintable():
            raise BudgetError("카테고리 이름이 비어 있거나 쓸 수 없는 글자가 있습니다.", "예: 간식")
        if name.lower() in RESERVED_NAMES:
            raise BudgetError(
                f"{name}은(는) 명령어라서 카테고리 이름으로 쓸 수 없습니다.", "다른 이름을 정해 주세요."
            )
        if name.lower() in (existing.lower() for existing in self.categories.names()):
            raise BudgetError(f"이미 있는 카테고리입니다: {name}", "다른 이름을 정해 주세요.")
        self.categories.add(name)
        return name

    def remove_category(self, text: str) -> str:
        name = self.check_category(text)
        used = sum(1 for _ in self.stream_matching(SearchFilter(category=name)))
        if used:
            raise BudgetError(
                f"{name} 카테고리를 쓰는 거래가 {used}건 있어 삭제할 수 없습니다.",
                "그 거래의 카테고리를 먼저 바꾸거나 거래를 삭제해 주세요.",
            )
        if len(self.categories.names()) == 1:
            raise BudgetError(
                "마지막 남은 카테고리는 삭제할 수 없습니다.", "다른 카테고리를 먼저 추가해 주세요."
            )
        self.categories.remove(name)
        return name

    def _last_number(self) -> int:
        return max((_id_number(t) for t in self.transactions.stream()), default=0)

    def _next_id(self) -> str:
        return f"TX-{self._last_number() + 1:06d}"

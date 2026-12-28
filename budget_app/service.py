"""서비스: 용돈 기입장의 규칙을 맡는다. 화면 출력이나 파일 형식은 알지 못한다."""

import heapq
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from .csv_io import read_rows, write_transactions
from .errors import BudgetError
from .models import (
    MonthlySummary,
    RecurringRule,
    SearchFilter,
    Transaction,
    parse_amount,
    parse_date,
    parse_tags,
    parse_type,
)
from .storage import BudgetStore, CategoryStore, RecurringStore, TransactionRepository

RESERVED_NAMES = ("back", "cancel")

Content = tuple[str, str, str, int, str, tuple[str, ...]]  # id를 뺀 거래 내용


def _id_number(transaction: Transaction) -> int:
    return int(transaction.id.removeprefix("TX-"))


def _newest_key(transaction: Transaction) -> tuple[str, int]:
    return transaction.date, _id_number(transaction)


def _content(t: Transaction) -> Content:
    return t.date, t.type, t.category, t.amount, t.memo, tuple(t.tags)


class BudgetService:
    def __init__(self, data_dir: Path) -> None:
        self.transactions = TransactionRepository(data_dir)
        self.categories = CategoryStore(data_dir)
        self.budgets = BudgetStore(data_dir)
        self.rules = RecurringStore(data_dir)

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

    def delete_transactions(self, transactions: list[Transaction]) -> None:
        self.transactions.delete({t.id for t in transactions})

    def export_csv(self, path: Path, condition: SearchFilter) -> int:
        self._check_period(condition)
        return write_transactions(path, self.stream_matching(condition))

    def import_csv(self, path: Path, skip_same: bool = False) -> tuple[int, list[str]]:
        """올바른 줄만 저장하고, (저장한 건수, 건너뛴 이유들)을 돌려준다."""
        number = self._last_number()
        same = self._known_contents() if skip_same else set()
        added: list[Transaction] = []
        skipped: list[str] = []
        for line, result in self._check_rows(path):
            if isinstance(result, BudgetError):
                skipped.append(f"{line}번째 줄: {result.reason}")
            elif _content(result) in same:
                skipped.append(f"{line}번째 줄: 이미 있는 내역입니다.")
            else:
                added.append(replace(result, id=f"TX-{number + len(added) + 1:06d}"))
        if added:
            self.transactions.add_many(added)
        return len(added), skipped

    def count_same(self, path: Path) -> int:
        """CSV 안에 이미 저장된 거래와 내용이 똑같은 줄이 몇 개인지 센다."""
        known = self._known_contents()
        return sum(
            1 for _, result in self._check_rows(path)
            if isinstance(result, Transaction) and _content(result) in known
        )

    def _known_contents(self) -> set[Content]:
        return {_content(transaction) for transaction in self.transactions.stream()}

    def _check_rows(self, path: Path) -> Iterator[tuple[int, Transaction | BudgetError]]:
        """CSV를 한 줄씩 검사해서 거래 또는 오류로 건네준다. id는 저장할 때 붙인다."""
        for line, row in read_rows(path):
            try:
                yield line, Transaction(
                    id="",
                    type=parse_type(row["type"]),
                    date=parse_date(row["date"]),
                    amount=parse_amount(row["amount"]),
                    category=self.check_category(row["category"]),
                    memo=row["memo"].strip(),
                    tags=parse_tags(row["tags"]),
                )
            except BudgetError as error:
                yield line, error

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

    def daily_expenses(self, month: str) -> list[tuple[str, int]]:
        """날짜별 지출 합계를 날짜 순서로 돌려준다. 지출이 없는 날은 빠진다."""
        days: Counter[str] = Counter()
        for transaction in self.transactions.stream():
            if transaction.date.startswith(month) and transaction.type == "expense":
                days[transaction.date] += transaction.amount
        return sorted(days.items())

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
        rules = [rule.id for rule in self.rules.all() if rule.category == name]
        if rules:
            raise BudgetError(
                f"{name} 카테고리를 쓰는 반복 내역이 있어 삭제할 수 없습니다: {', '.join(rules)}",
                "그 반복 내역을 먼저 삭제해 주세요.",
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

    def get_budget(self, month: str) -> int:
        budgets = self.budgets.all()
        if month not in budgets:
            raise BudgetError(f"{month} 예산이 없습니다.", "budget set(예산 설정)으로 먼저 정해 주세요.")
        return budgets[month]

    def get_rule(self, id: str) -> RecurringRule:
        for rule in self.rules.all():
            if rule.id == id:
                return rule
        raise BudgetError(f"없는 반복 내역입니다: {id}", "recurring list 명령으로 id를 확인해 주세요.")

    def add_rule(
        self, type: str, category: str, amount: int, day: int, memo: str, tags: list[str]
    ) -> RecurringRule:
        # 지운 규칙의 번호를 다시 쓰면 예전에 만든 거래와 헷갈리므로 거래의 출처까지 살펴본다.
        used = [rule.id for rule in self.rules.all()]
        used += [t.made_by.split("@")[0] for t in self.transactions.stream() if t.made_by]
        number = max((int(id.removeprefix("R-")) for id in used), default=0) + 1
        rule = RecurringRule(f"R-{number:03d}", type, category, amount, day, memo, tags)
        self.rules.add(rule)
        return rule

    def apply_rules(self, month: str) -> tuple[list[Transaction], list[str]]:
        """그 달의 거래를 만든다. 이미 만든 것은 건너뛰어 두 번 생기지 않게 한다."""
        done = {t.made_by for t in self.transactions.stream() if t.made_by}
        names = self.categories.names()
        number = self._last_number()
        created: list[Transaction] = []
        skipped: list[str] = []
        for rule in self.rules.all():
            source = f"{rule.id}@{month}"
            if source in done:
                skipped.append(f"{rule.id}: {month} 거래를 이미 만들었습니다.")
            elif rule.category not in names:
                skipped.append(f"{rule.id}: 카테고리 {rule.category}이(가) 없습니다.")
            else:
                created.append(Transaction(
                    id=f"TX-{number + len(created) + 1:06d}",
                    type=rule.type,
                    date=rule.date_in(month),
                    amount=rule.amount,
                    category=rule.category,
                    memo=rule.memo,
                    tags=rule.tags,
                    made_by=source,
                ))
        if created:
            self.transactions.add_many(created)
        return created, skipped

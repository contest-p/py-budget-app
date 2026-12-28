"""모델: 거래 한 건이 어떤 칸으로 이루어지는지, 각 칸에 무엇이 들어갈 수 있는지 정한다."""

import re
from calendar import monthrange
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from .errors import BudgetError

TRANSACTION_TYPES = ("income", "expense")


@dataclass
class Transaction:
    """거래 한 건. 장부의 한 줄에 해당한다."""

    id: str
    type: str
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: list[str] = field(default_factory=list)
    made_by: str = ""  # 반복 내역이 만든 거래라면 "R-001@2024-01"처럼 출처를 남긴다.

    def to_dict(self) -> dict[str, Any]:
        row = asdict(self)
        if not self.made_by:
            del row["made_by"]
        return row

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Transaction":
        if not (
            re.fullmatch(r"TX-[0-9]+", str(data["id"]))
            and data["type"] in TRANSACTION_TYPES
            and isinstance(data["amount"], int)
            and isinstance(data["date"], str)
            and isinstance(data["category"], str)
        ):
            raise ValueError("거래 형식이 아닙니다.")
        return cls(
            id=data["id"],
            type=data["type"],
            date=data["date"],
            amount=data["amount"],
            category=data["category"],
            memo=data.get("memo", ""),
            tags=data.get("tags", []),
            made_by=data.get("made_by", ""),
        )


@dataclass
class RecurringRule:
    """매달 반복되는 내역 하나. 예: 매달 25일 월급"""

    id: str
    type: str
    category: str
    amount: int
    day: int
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RecurringRule":
        if not (
            re.fullmatch(r"R-[0-9]+", str(data["id"]))
            and data["type"] in TRANSACTION_TYPES
            and isinstance(data["amount"], int)
            and isinstance(data["category"], str)
            and isinstance(data["day"], int)
            and 1 <= data["day"] <= 31
        ):
            raise ValueError("반복 내역 형식이 아닙니다.")
        return cls(
            id=data["id"],
            type=data["type"],
            category=data["category"],
            amount=data["amount"],
            day=data["day"],
            memo=data.get("memo", ""),
            tags=data.get("tags", []),
        )

    def date_in(self, month: str) -> str:
        """그 달의 날짜를 만든다. 31일이 없는 달이면 그 달의 마지막 날로 한다."""
        last_day = monthrange(int(month[:4]), int(month[5:]))[1]
        return f"{month}-{min(self.day, last_day):02d}"


@dataclass
class SearchFilter:
    """검색 조건. None인 칸은 따지지 않는다."""

    date_from: str | None = None
    date_to: str | None = None
    category: str | None = None
    type: str | None = None
    keyword: str | None = None
    tag: str | None = None
    word: str | None = None  # 메모, 카테고리, 태그 중 어디든 들어 있으면 되는 말

    def matches(self, t: Transaction) -> bool:
        return (
            (self.date_from is None or t.date >= self.date_from)
            and (self.date_to is None or t.date <= self.date_to)
            and (self.category is None or t.category == self.category)
            and (self.type is None or t.type == self.type)
            and (self.keyword is None or self.keyword.lower() in t.memo.lower())
            and (self.tag is None or self.tag in t.tags)
            and (
                self.word is None
                or any(self.word.lower() in text.lower() for text in (t.memo, t.category, *t.tags))
            )
        )


@dataclass
class MonthlySummary:
    """한 달을 정리한 결과."""

    month: str
    count: int
    income: int
    expense: int
    top_expenses: list[tuple[str, int]]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense


def parse_date(text: str) -> str:
    text = text.strip()
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            raise ValueError
        date.fromisoformat(text)  # 2024-13-40 처럼 달력에 없는 날짜를 걸러 낸다.
    except ValueError:
        raise BudgetError(
            "날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2024-01-15"
        ) from None
    return text


def parse_month(text: str) -> str:
    text = text.strip()
    try:
        parse_date(f"{text}-01")
    except BudgetError:
        raise BudgetError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2024-01") from None
    return text


def parse_id(text: str) -> str:
    """TX-000004 대신 4만 적어도 알아듣는다."""
    match = re.fullmatch(r"(?:TX-)?([0-9]{1,12})", text.strip().upper())
    if not match:
        raise BudgetError("거래 id 형식이 올바르지 않습니다.", "예: TX-000004 또는 4 (list로 확인)")
    return f"TX-{int(match[1]):06d}"


def parse_rule_id(text: str) -> str:
    match = re.fullmatch(r"(?:R-)?([0-9]{1,9})", text.strip().upper())
    if not match:
        raise BudgetError("반복 id 형식이 올바르지 않습니다.", "예: R-001 또는 1 (recurring list로 확인)")
    return f"R-{int(match[1]):03d}"


def parse_day(text: str) -> int:
    text = text.strip()
    if not re.fullmatch(r"[0-9]{1,2}", text) or not 1 <= int(text) <= 31:
        raise BudgetError("날짜는 1부터 31 사이여야 합니다.", "예: 25 (31일이 없는 달은 마지막 날로 합니다)")
    return int(text)


def parse_type(text: str) -> str:
    text = text.strip().lower()
    if text not in TRANSACTION_TYPES:
        raise BudgetError(
            "타입은 income 또는 expense만 쓸 수 있습니다.",
            "들어온 돈은 income, 나간 돈은 expense를 입력하세요.",
        )
    return text


def parse_amount(text: str) -> int:
    text = text.strip().replace(",", "")
    if not re.fullmatch(r"[0-9]{1,15}", text) or int(text) == 0:
        raise BudgetError("금액은 1 이상의 정수여야 합니다.", "예: 15000")
    return int(text)


def parse_tags(text: str) -> list[str]:
    return [tag.strip() for tag in text.split(",") if tag.strip()]

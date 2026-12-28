"""포맷터: 데이터를 화면에 보일 글자로 바꾼다. 표의 줄 맞춤도 여기서 한다."""

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from .menu import text_width
from .models import MonthlySummary, RecurringRule, Transaction


def format_table(
    headers: Sequence[str], rows: Sequence[Sequence[str]], right: Sequence[str] = ()
) -> list[str]:
    """칸마다 가장 긴 글자에 맞춰 빈칸을 채운다. right에 적은 칸은 오른쪽으로 맞춘다."""
    widths = [max(text_width(cell) for cell in column) for column in zip(headers, *rows)]

    def line(cells: Sequence[str]) -> str:
        padded = []
        for header, cell, width in zip(headers, cells, widths):
            space = " " * (width - text_width(cell))  # 한글은 두 칸이라 len으로는 어긋난다.
            padded.append(space + cell if header in right else cell + space)
        return " | ".join(padded).rstrip()

    return [line(headers), "-+-".join("-" * width for width in widths), *map(line, rows)]


def transaction_table(transactions: Sequence[Transaction]) -> list[str]:
    headers = ["id", "날짜", "타입", "카테고리", "금액", "메모"]
    rows = [[t.id, t.date, t.type, t.category, f"{t.amount:,}", t.memo] for t in transactions]
    if any(t.tags for t in transactions):
        headers.append("태그")
        for row, t in zip(rows, transactions):
            row.append(", ".join(t.tags))
    return format_table(headers, rows, right=["금액"])


def rule_table(rules: Sequence[RecurringRule]) -> list[str]:
    return format_table(
        ["id", "매달", "타입", "카테고리", "금액", "메모"],
        [[r.id, f"{r.day}일", r.type, r.category, f"{r.amount:,}", r.memo] for r in rules],
        right=["매달", "금액"],
    )


def file_table(paths: Sequence[Path]) -> list[str]:
    rows = [
        [path.name, f"{datetime.fromtimestamp(path.stat().st_mtime):%Y-%m-%d %H:%M}"]
        for path in paths
    ]
    return format_table(["파일", "만든 때"], rows)


def format_transaction(t: Transaction, with_tags: bool = False) -> str:
    line = f"{t.id} | {t.date} | {t.type} | {t.category} | {t.amount:,} | {t.memo}"
    if with_tags:
        line += f" | 태그: {', '.join(t.tags) or '없음'}"
    return line.rstrip()


def format_rule(r: RecurringRule) -> str:
    return (
        f"{r.id} | 매달 {r.day}일 | {r.type} | {r.category} | {r.amount:,} | {r.memo}"
        f" | 태그: {', '.join(r.tags) or '없음'}"
    )


def summary_lines(summary: MonthlySummary, top: int) -> list[str]:
    lines = [f"[{summary.month} 요약]"]
    if summary.count == 0:
        lines.append("데이터 없음")
    else:
        lines += [
            f"총 수입: {summary.income:,}원",
            f"총 지출: {summary.expense:,}원",
            f"잔액: {summary.balance:,}원",
        ]
    if summary.budget is not None:
        lines.append(f"예산: {summary.budget:,}원 (사용률 {summary.expense / summary.budget:.1%})")
        if summary.expense > summary.budget:
            lines.append(f"[경고] 예산을 {summary.expense - summary.budget:,}원 초과했습니다!")
    if summary.top_expenses:
        lines += ["", f"지출 TOP {top}"]
        for rank, (category, amount) in enumerate(summary.top_expenses, start=1):
            lines.append(f"{rank}) {category} {amount:,}원")
    return lines

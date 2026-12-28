"""그래프: 숫자를 막대 길이로 바꿔 글자만으로 그린다."""

from collections.abc import Sequence

from .menu import text_width

BAR_WIDTH = 30  # 가장 긴 막대의 길이


def bar_chart(items: Sequence[tuple[str, int]], block: str = "█") -> list[str]:
    """가장 큰 값을 가장 긴 막대로 두고, 나머지는 그 비율만큼 그린다."""
    if not items:
        return []
    biggest = max(amount for _, amount in items)
    total = sum(amount for _, amount in items)
    name_width = max(text_width(name) for name, _ in items)
    amount_width = max(len(f"{amount:,}") for _, amount in items)
    lines = []
    for name, amount in items:
        space = " " * (name_width - text_width(name))
        bar = block * max(1, round(amount / biggest * BAR_WIDTH))
        lines.append(f"{name}{space} {amount:>{amount_width},}원 {amount / total:>6.1%} {bar}")
    return lines


def budget_gauge(spent: int, budget: int, block: str = "█") -> str:
    """예산을 얼마나 썼는지 배터리처럼 보여 준다."""
    filled = min(BAR_WIDTH, round(spent / budget * BAR_WIDTH))
    gauge = block * filled + "-" * (BAR_WIDTH - filled)
    return f"예산 [{gauge}] {spent / budget:.1%} ({spent:,} / {budget:,}원)"

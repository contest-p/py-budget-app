"""질문: 사용자에게 묻고, 올바른 값이 들어올 때까지 다시 묻는다."""

from collections.abc import Callable, Sequence
from datetime import date
from typing import Any, TypeVar

from .errors import BudgetError, print_error
from .menu import GoBack, can_use_menu, choose, read_text
from .models import parse_date, parse_month

T = TypeVar("T")


def ask(question: str, check: Callable[[str], T]) -> T:
    """올바른 값이 들어올 때까지 다시 묻는다."""
    while True:
        try:
            return check(read_text(question))
        except BudgetError as error:
            print_error(error)


def date_or_now(text: str) -> str:
    """now(또는 오늘)는 오늘 날짜로 바꿔 준다."""
    if text.strip().lower() in ("now", "오늘"):
        return date.today().isoformat()
    return parse_date(text)


def month_or_now(text: str) -> str:
    """now(또는 이번달)는 이번 달로 바꿔 준다."""
    if text.strip().lower() in ("now", "이번달"):
        return date.today().isoformat()[:7]
    return parse_month(text)


def ask_showing_now(question: str, check: Callable[[str], str]) -> str:
    """now를 입력했으면 어떤 값으로 바뀌었는지 보여 준다."""
    def check_and_show(text: str) -> str:
        value = check(text)
        if value != text.strip():
            print(f"  -> {value}")
        return value

    return ask(question, check_and_show)


def ask_date(name: str = "날짜") -> str:
    return ask_showing_now(f"{name}(YYYY-MM-DD, 오늘은 now): ", date_or_now)


def ask_month() -> str:
    return ask_showing_now("월(YYYY-MM, 이번 달은 now): ", month_or_now)


def ask_choice(
    name: str, choices: Sequence[str], check: Callable[[str], str], current: str | None = None
) -> str:
    """키보드 앞이면 방향키 메뉴로, 아니면 글자로 입력받는다."""
    if can_use_menu():
        start = choices.index(current) if current in choices else 0
        return choose(f"{name}(방향키/Tab+엔터): ", choices, start)
    return ask(f"{name}({'/'.join(choices)}): ", check)


def ask_in_order(questions: dict[str, Callable[[], Any]]) -> dict[str, Any]:
    """질문을 차례로 묻는다. back이면 바로 앞 질문으로 돌아간다."""
    names = list(questions)
    if len(names) > 1:
        print("앞 칸으로 돌아가려면 back, 전부 그만두려면 cancel을 입력하세요.")
    answers: dict[str, Any] = {}
    index = 0
    while index < len(names):
        try:
            answers[names[index]] = questions[names[index]]()
            index += 1
        except GoBack:
            if index == 0:
                print("  첫 번째 칸이라 더 돌아갈 곳이 없습니다.")
            else:
                index -= 1
    return answers

"""CLI: 사용자에게 묻고, 결과를 화면에 보여 주는 일만 맡는다."""

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any, TypeVar

from .decorators import handle_errors, record_run
from .errors import BudgetError, print_error
from .menu import GoBack, can_use_menu, choose, read_text
from .models import (
    TRANSACTION_TYPES,
    MonthlySummary,
    SearchFilter,
    Transaction,
    parse_amount,
    parse_date,
    parse_id,
    parse_month,
    parse_tags,
    parse_type,
)
from .service import BudgetService

T = TypeVar("T")

SAVE = "저장"
EDIT_FIELDS = ("날짜", "타입", "카테고리", "금액", "메모", "태그", SAVE)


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


def ask_date() -> str:
    return ask_showing_now("날짜(YYYY-MM-DD, 오늘은 now): ", date_or_now)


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


def format_transaction(t: Transaction, with_tags: bool = False) -> str:
    line = f"{t.id} | {t.date} | {t.type:<7} | {t.category} | {t.amount} | {t.memo}"
    if with_tags:
        line += f" | 태그: {', '.join(t.tags) or '없음'}"
    return line.rstrip()


@record_run
def run_add(service: BudgetService, args: argparse.Namespace) -> None:
    answers = ask_in_order({
        "date": ask_date,
        "type": lambda: ask_choice("타입", TRANSACTION_TYPES, parse_type),
        "category": lambda: ask_choice(
            "카테고리", service.categories.names(), service.check_category
        ),
        "amount": lambda: ask("금액(양수): ", parse_amount),
        "memo": lambda: ask("메모(선택): ", str.strip),
        "tags": lambda: ask("태그(쉼표로 구분, 없으면 엔터): ", parse_tags),
    })
    transaction = service.add_transaction(**answers)
    print(f"[저장 완료] id={transaction.id}")


@record_run
def run_list(service: BudgetService, args: argparse.Namespace) -> None:
    transactions = service.list_recent(args.limit)
    if not transactions:
        print("저장된 거래가 없습니다. add 명령으로 첫 거래를 추가해 보세요.")
    for transaction in transactions:
        print(format_transaction(transaction))


def ask_id() -> str:
    return ask_in_order({"id": lambda: ask("거래 id(예: 4): ", parse_id)})["id"]


def check_field(text: str) -> str:
    if text.strip() not in EDIT_FIELDS:
        raise BudgetError("그런 칸은 없습니다.", "다음 중에서 고르세요: " + ", ".join(EDIT_FIELDS))
    return text.strip()


def ask_new_value(service: BudgetService, field: str, now: Transaction) -> Transaction:
    """고른 칸 하나만 새로 물어서, 그 칸만 바뀐 거래를 돌려준다."""
    if field == "날짜":
        return replace(now, date=ask_date())
    if field == "타입":
        return replace(now, type=ask_choice("타입", TRANSACTION_TYPES, parse_type, now.type))
    if field == "카테고리":
        names = service.categories.names()
        return replace(
            now, category=ask_choice("카테고리", names, service.check_category, now.category)
        )
    if field == "금액":
        return replace(now, amount=ask("금액(양수): ", parse_amount))
    if field == "메모":
        return replace(now, memo=ask("메모(비우려면 엔터): ", str.strip))
    return replace(now, tags=ask("태그(쉼표로 구분, 비우려면 엔터): ", parse_tags))


@record_run
def run_update(service: BudgetService, args: argparse.Namespace) -> None:
    before = service.get_transaction(args.id or args.id_word or ask_id())
    after = before
    print("고칠 칸을 고르고, 다 고쳤으면 '저장'을 고르세요. 그만두려면 cancel을 입력하세요.")
    print(format_transaction(after, with_tags=True))
    field = EDIT_FIELDS[0]
    while True:
        try:
            field = ask_choice("고칠 칸", EDIT_FIELDS, check_field, field)
            if field == SAVE:
                break
            after = ask_new_value(service, field, after)
        except GoBack:
            continue
        print(format_transaction(after, with_tags=True))
        field = SAVE
    if after == before:
        print("바뀐 내용이 없습니다.")
        return
    service.update_transaction(after)
    print(f"[수정 완료] id={after.id}")


@record_run
def run_delete(service: BudgetService, args: argparse.Namespace) -> None:
    deleted = service.delete_transaction(args.id or args.id_word or ask_id())
    print(f"[삭제 완료] {format_transaction(deleted)}")


@record_run
def run_import(service: BudgetService, args: argparse.Namespace) -> None:
    path = args.source or args.file
    if path is None:
        raise BudgetError("가져올 CSV 파일을 적지 않았습니다.", "예: import --from import.csv")
    imported, skipped = service.import_csv(path)
    for reason in skipped:
        print(f"[건너뜀] {reason}")
    print(f"[완료] imported={imported}, skipped={len(skipped)}")


@record_run
def run_export(service: BudgetService, args: argparse.Namespace) -> None:
    if not (args.month or args.date_from or args.date_to):
        raise BudgetError(
            "내보낼 기간을 정하지 않았습니다.",
            "예: export --out export.csv --month 2024-01 (또는 --from, --to)",
        )
    starts = [args.date_from] if args.date_from else []
    ends = [args.date_to] if args.date_to else []
    if args.month:
        starts.append(f"{args.month}-01")
        ends.append(f"{args.month}-31")
    condition = SearchFilter(
        date_from=max(starts, default=None), date_to=min(ends, default=None)
    )
    count = service.export_csv(args.out, condition)
    print(f"[완료] {args.out} ({count} records)")


@record_run
def run_search(service: BudgetService, args: argparse.Namespace) -> None:
    transactions = service.search(SearchFilter(
        date_from=args.date_from,
        date_to=args.date_to,
        category=args.category,
        type=args.type,
        keyword=args.q,
        tag=args.tag,
        word=args.word,
    ))
    if not transactions:
        if args.word:
            print(f"메모, 카테고리, 태그에 '{args.word}'이(가) 들어 있는 거래를 찾지 못했습니다.")
        else:
            print("조건에 맞는 거래가 없습니다.")
        print("[힌트] 검색어 없이 search(검색)만 입력하면 모든 거래를 볼 수 있습니다.")
        return
    for transaction in transactions:
        print(format_transaction(transaction))
    print(f"[검색 완료] {len(transactions)}건")


@record_run
def run_summary(service: BudgetService, args: argparse.Namespace) -> None:
    print_summary(service.summarize(args.month or month_or_now("now"), args.top), args.top)


def print_summary(summary: MonthlySummary, top: int) -> None:
    print(f"[{summary.month} 요약]")
    if summary.count == 0:
        print("데이터 없음")
    else:
        print(f"총 수입: {summary.income:,}원")
        print(f"총 지출: {summary.expense:,}원")
        print(f"잔액: {summary.balance:,}원")
    if summary.budget is not None:
        print(f"예산: {summary.budget:,}원 (사용률 {summary.expense / summary.budget:.1%})")
        if summary.expense > summary.budget:
            print(f"[경고] 예산을 {summary.expense - summary.budget:,}원 초과했습니다!")
    if summary.top_expenses:
        print(f"\n지출 TOP {top}")
        for rank, (category, amount) in enumerate(summary.top_expenses, start=1):
            print(f"{rank}) {category} {amount:,}원")


@record_run
def run_budget_set(service: BudgetService, args: argparse.Namespace) -> None:
    questions: dict[str, Callable[[], Any]] = {}
    if args.month is None:
        questions["month"] = ask_month
    if args.amount is None:
        questions["amount"] = lambda: ask("예산 금액(양수): ", parse_amount)
    values = {"month": args.month, "amount": args.amount} | ask_in_order(questions)
    service.budgets.set(**values)
    print(f"[저장 완료] {values['month']} 예산 {values['amount']:,}원")


@record_run
def run_budget_list(service: BudgetService, args: argparse.Namespace) -> None:
    budgets = service.budgets.all()
    if not budgets:
        print("설정된 예산이 없습니다. budget set 명령으로 정해 보세요.")
    for month, amount in budgets.items():
        print(f"{month} | {amount:,}원")


@record_run
def run_category_add(service: BudgetService, args: argparse.Namespace) -> None:
    if args.name is None:
        name = ask_in_order({"name": lambda: ask("카테고리명: ", service.add_category)})["name"]
    else:
        name = service.add_category(args.name)
    print(f"[저장 완료] category={name}")


@record_run
def run_category_list(service: BudgetService, args: argparse.Namespace) -> None:
    for name in service.categories.names():
        print(f"- {name}")


@record_run
def run_category_remove(service: BudgetService, args: argparse.Namespace) -> None:
    name = args.name
    if name is None:
        name = ask_in_order({"name": lambda: ask_choice(
            "삭제할 카테고리", service.categories.names(), service.check_category
        )})["name"]
    print(f"[삭제 완료] category={service.remove_category(name)}")


def positive_int(text: str) -> int:
    if not (text.isascii() and text.isdigit() and int(text) > 0):
        raise argparse.ArgumentTypeError("1 이상의 정수를 입력하세요 (예: 10)")
    return int(text)


class KoreanParser(argparse.ArgumentParser):
    """명령을 잘못 입력했을 때도 '원인 + 힌트' 형식으로 알려 준다."""

    def __init__(self, **options: Any) -> None:
        super().__init__(add_help=False, **options)
        self.add_argument("-h", "-help", "--help", action="help", help="사용 방법 보기")

    def error(self, message: str) -> None:
        print_error(BudgetError(f"명령을 이해하지 못했습니다: {message}",
                                f"사용 방법 보기: {self.prog} --help"))
        sys.exit(2)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--data-dir", type=Path, default=Path("data"),
        help="저장 폴더 (기본값: ./data)",
    )
    parser = KoreanParser(prog="python -m budget_app", description="콘솔 용돈 기입장")
    commands = parser.add_subparsers(dest="command", required=True, metavar="<명령>")

    add = commands.add_parser("add", aliases=["추가"], parents=[common], help="거래 추가 (질문에 답하며 입력)")
    add.set_defaults(run=run_add)

    list_ = commands.add_parser("list", aliases=["목록"], parents=[common], help="최신순으로 거래 목록 보기")
    list_.add_argument("--limit", type=positive_int, default=10, help="보여 줄 개수 (기본값: 10)")
    list_.set_defaults(run=run_list)

    search = commands.add_parser("search", aliases=["검색"], parents=[common], help="조건에 맞는 거래 찾기")
    search.add_argument("word", nargs="?", metavar="찾을말", help="메모, 카테고리, 태그 어디든 들어 있는 말")
    search.add_argument("-q", "--q", metavar="메모단어", help="메모에 들어 있는 말")
    search.add_argument("--from", dest="date_from", type=date_or_now, metavar="YYYY-MM-DD", help="이 날짜부터")
    search.add_argument("--to", dest="date_to", type=date_or_now, metavar="YYYY-MM-DD", help="이 날짜까지")
    search.add_argument("--category", metavar="이름", help="카테고리")
    search.add_argument("--type", type=parse_type, metavar="income|expense", help="수입 또는 지출")
    search.add_argument("--tag", metavar="태그", help="태그")
    search.set_defaults(run=run_search)

    summary = commands.add_parser("summary", aliases=["요약"], parents=[common], help="월별 요약 보기")
    summary.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="볼 달 (기본값: 이번 달)")
    summary.add_argument("--top", type=positive_int, default=3, metavar="N", help="지출 순위 개수 (기본값: 3)")
    summary.set_defaults(run=run_summary)

    budget = commands.add_parser("budget", aliases=["예산"], help="월 예산 설정과 조회")
    actions = budget.add_subparsers(dest="action", required=True, metavar="<할 일>")
    set_ = actions.add_parser("set", aliases=["설정"], parents=[common], help="예산 정하기")
    set_.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="예산을 정할 달")
    set_.add_argument("--amount", type=parse_amount, metavar="금액", help="예산 금액")
    set_.set_defaults(run=run_budget_set)
    budget_list = actions.add_parser("list", aliases=["목록"], parents=[common], help="정한 예산 보기")
    budget_list.set_defaults(run=run_budget_list)

    category = commands.add_parser("category", aliases=["카테고리"], help="카테고리 관리")
    actions = category.add_subparsers(dest="action", required=True, metavar="<할 일>")
    category_add = actions.add_parser("add", aliases=["추가"], parents=[common], help="카테고리 추가")
    category_add.add_argument("name", nargs="?", metavar="이름", help="비워 두면 물어봄")
    category_add.set_defaults(run=run_category_add)
    category_list = actions.add_parser("list", aliases=["목록"], parents=[common], help="카테고리 목록")
    category_list.set_defaults(run=run_category_list)
    remove = actions.add_parser("remove", aliases=["삭제"], parents=[common], help="카테고리 삭제")
    remove.add_argument("name", nargs="?", metavar="이름", help="비워 두면 물어봄")
    remove.set_defaults(run=run_category_remove)

    for name, korean, run, about in (
        ("update", "수정", run_update, "거래 수정 (고칠 칸을 골라 다시 입력)"),
        ("delete", "삭제", run_delete, "거래 삭제"),
    ):
        command = commands.add_parser(name, aliases=[korean], parents=[common], help=about)
        command.add_argument("id_word", nargs="?", type=parse_id, metavar="id", help="거래 id (예: 4)")
        command.add_argument("--id", type=parse_id, metavar="id", help="거래 id (예: TX-000004)")
        command.set_defaults(run=run)

    import_ = commands.add_parser("import", aliases=["가져오기"], parents=[common], help="CSV에서 거래 가져오기")
    import_.add_argument("file", nargs="?", type=Path, metavar="파일", help="CSV 파일 (--from과 같음)")
    import_.add_argument("--from", dest="source", type=Path, metavar="파일", help="CSV 파일")
    import_.set_defaults(run=run_import)

    export = commands.add_parser("export", aliases=["내보내기"], parents=[common], help="거래를 CSV로 내보내기")
    export.add_argument("--out", type=Path, default=Path("export.csv"), metavar="파일", help="만들 파일 (기본값: export.csv)")
    export.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="내보낼 달")
    export.add_argument("--from", dest="date_from", type=date_or_now, metavar="YYYY-MM-DD", help="이 날짜부터")
    export.add_argument("--to", dest="date_to", type=date_or_now, metavar="YYYY-MM-DD", help="이 날짜까지")
    export.set_defaults(run=run_export)
    return parser


@handle_errors
def main(argv: list[str] | None = None) -> int:
    """정상 종료는 0, 오류 종료는 0이 아닌 값을 돌려준다."""
    args = build_parser().parse_args(argv)
    args.run(BudgetService(args.data_dir), args)
    return 0

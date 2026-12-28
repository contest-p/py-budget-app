"""CLI: 어떤 명령과 옵션이 있는지 정하고, 입력된 명령을 알맞은 기능에 연결한다."""

import argparse
import io
import sys
from pathlib import Path
from typing import Any

from .commands import (
    run_add,
    run_backup,
    run_budget_list,
    run_budget_remove,
    run_budget_set,
    run_budget_update,
    run_category_add,
    run_category_list,
    run_category_remove,
    run_delete,
    run_export,
    run_graph,
    run_import,
    run_list,
    run_recurring_add,
    run_recurring_apply,
    run_recurring_list,
    run_recurring_remove,
    run_recurring_update,
    run_restore,
    run_search,
    run_summary,
    run_update,
)
from .decorators import handle_errors
from .errors import BudgetError, print_error
from .models import parse_amount, parse_id, parse_rule_id, parse_type
from .prompts import date_or_now, month_or_now
from .service import BudgetService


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

    graph = commands.add_parser("graph", aliases=["그래프"], parents=[common], help="지출을 막대그래프로 보기")
    graph.add_argument(
        "by", nargs="?", choices=("category", "카테고리", "day", "날짜"), default="category",
        help="무엇별로 볼지 (기본값: 카테고리)",
    )
    graph.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="볼 달 (기본값: 이번 달)")
    graph.set_defaults(run=run_graph)

    budget = commands.add_parser("budget", aliases=["예산"], help="월 예산 설정과 조회")
    actions = budget.add_subparsers(dest="action", required=True, metavar="<할 일>")
    set_ = actions.add_parser("set", aliases=["설정"], parents=[common], help="예산 정하기")
    set_.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="예산을 정할 달")
    set_.add_argument("--amount", type=parse_amount, metavar="금액", help="예산 금액")
    set_.set_defaults(run=run_budget_set)
    budget_list = actions.add_parser("list", aliases=["목록"], parents=[common], help="정한 예산 보기")
    budget_list.set_defaults(run=run_budget_list)
    budget_update = actions.add_parser("update", aliases=["수정"], parents=[common], help="예산 고치기")
    budget_update.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="고칠 달 (비워 두면 목록에서 고름)")
    budget_update.add_argument("--amount", type=parse_amount, metavar="금액", help="새 예산 금액")
    budget_update.set_defaults(run=run_budget_update)
    budget_remove = actions.add_parser("remove", aliases=["삭제"], parents=[common], help="예산 지우기")
    budget_remove.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="지울 달 (비워 두면 목록에서 고름)")
    budget_remove.set_defaults(run=run_budget_remove)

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
        command.add_argument("id_word", nargs="?", type=parse_id, metavar="id", help="거래 id (예: 4). 비워 두면 목록에서 고름")
        command.add_argument("--id", type=parse_id, metavar="id", help="거래 id (예: TX-000004)")
        command.set_defaults(run=run)

    import_ = commands.add_parser("import", aliases=["가져오기"], parents=[common], help="CSV에서 거래 가져오기")
    import_.add_argument("file", nargs="?", type=Path, metavar="파일", help="CSV 파일 (비워 두면 목록에서 고름)")
    import_.add_argument("--from", dest="source", type=Path, metavar="파일", help="CSV 파일")
    import_.set_defaults(run=run_import)

    export = commands.add_parser("export", aliases=["내보내기"], parents=[common], help="거래를 CSV로 내보내기")
    export.add_argument("--out", type=Path, metavar="파일", help="만들 파일 (기본값: export-기간.csv)")
    export.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="내보낼 달 (기간을 모두 비워 두면 물어봄)")
    export.add_argument("--from", dest="date_from", type=date_or_now, metavar="YYYY-MM-DD", help="이 날짜부터")
    export.add_argument("--to", dest="date_to", type=date_or_now, metavar="YYYY-MM-DD", help="이 날짜까지")
    export.set_defaults(run=run_export)

    recurring = commands.add_parser("recurring", aliases=["반복"], help="월급, 월세처럼 반복되는 내역")
    actions = recurring.add_subparsers(dest="action", required=True, metavar="<할 일>")
    for name, korean, run, about in (
        ("add", "추가", run_recurring_add, "반복 내역 등록"),
        ("list", "목록", run_recurring_list, "등록한 반복 내역 보기"),
        ("update", "수정", run_recurring_update, "반복 내역 수정"),
        ("remove", "삭제", run_recurring_remove, "반복 내역 삭제"),
        ("apply", "생성", run_recurring_apply, "그 달의 거래로 만들기"),
    ):
        action = actions.add_parser(name, aliases=[korean], parents=[common], help=about)
        if name in ("update", "remove"):
            action.add_argument("id", nargs="?", type=parse_rule_id, help="반복 id (비워 두면 목록에서 고름)")
        if name == "apply":
            action.add_argument("--month", type=month_or_now, metavar="YYYY-MM", help="만들 달 (기본값: 이번 달)")
        action.set_defaults(run=run)

    backup = commands.add_parser("backup", aliases=["백업"], parents=[common], help="저장 파일을 한 묶음으로 백업")
    backup.set_defaults(run=run_backup)

    restore = commands.add_parser("restore", aliases=["복구"], parents=[common], help="백업으로 되돌리기")
    restore.add_argument("file", nargs="?", type=Path, metavar="파일", help="백업 파일 (비워 두면 목록에서 고름)")
    restore.set_defaults(run=run_restore)
    return parser


@handle_errors
def main(argv: list[str] | None = None) -> int:
    """정상 종료는 0, 오류 종료는 0이 아닌 값을 돌려준다."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")  # 표현 못 하는 글자(이모지 등)는 ?로 바꿔 보여 준다.
    args = build_parser().parse_args(argv)
    args.run(BudgetService(args.data_dir), args)
    return 0

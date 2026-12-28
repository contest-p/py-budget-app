"""명령: 추가, 검색, 삭제 같은 명령 하나하나가 하는 일을 순서대로 적는다."""

import argparse
import os
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any, TypeVar

from .backup import create_backup, list_backups, restore_backup
from .decorators import record_run
from .errors import BudgetError
from .formatter import (
    file_table,
    format_rule,
    format_transaction,
    rule_table,
    summary_lines,
    transaction_table,
)
from .graph import bar_chart, budget_gauge
from .menu import Cancelled, GoBack, can_use_menu, choose
from .models import (
    TRANSACTION_TYPES,
    RecurringRule,
    SearchFilter,
    Transaction,
    parse_amount,
    parse_day,
    parse_id,
    parse_rule_id,
    parse_tags,
    parse_type,
)
from .picker import pick
from .prompts import ask, ask_choice, ask_date, ask_in_order, ask_month, month_or_now
from .service import BudgetService

PICK_LIMIT = 1000  # 고르기 화면에 한 번에 보여 줄 최대 건수
SAVE = "저장"
SKIP_SAME = "빼고 가져오기"
EDIT_FIELDS = ("날짜", "타입", "카테고리", "금액", "메모", "태그", SAVE)
RULE_FIELDS = ("타입", "카테고리", "금액", "며칠", "메모", "태그", SAVE)

Editable = TypeVar("Editable", Transaction, RecurringRule)  # 칸을 골라 고칠 수 있는 것


def print_lines(lines: list[str]) -> None:
    for line in lines:
        print(line)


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
        return
    print_lines(transaction_table(transactions))


def ask_id() -> str:
    return ask_in_order({"id": lambda: ask("거래 id(예: 4): ", parse_id)})["id"]


def ask_new_value(service: BudgetService, field: str, now: Editable) -> Editable:
    """고른 칸 하나만 새로 물어서, 그 칸만 바뀐 것을 돌려준다."""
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
    if field == "며칠":
        return replace(now, day=ask("매달 며칠(1~31): ", parse_day))
    if field == "메모":
        return replace(now, memo=ask("메모(비우려면 엔터): ", str.strip))
    return replace(now, tags=ask("태그(쉼표로 구분, 비우려면 엔터): ", parse_tags))


def pick_transactions(service: BudgetService, multiple: bool) -> list[Transaction]:
    """목록을 보여 주고 고르게 한다. 키보드 화면이 아니면 id를 묻는다."""
    if not can_use_menu():
        return [service.get_transaction(ask_id())]
    transactions = service.list_recent(PICK_LIMIT)
    if not transactions:
        raise BudgetError("저장된 거래가 없습니다.", "add 명령으로 거래를 먼저 추가해 주세요.")
    if len(transactions) == PICK_LIMIT:
        print(f"최근 {PICK_LIMIT}건만 보여 줍니다. 더 오래된 거래는 --id로 적어 주세요.")
    header, _, *rows = transaction_table(transactions)
    return [transactions[i] for i in pick(rows, multiple, header)]


def edit_by_field(
    service: BudgetService,
    before: Editable,
    fields: tuple[str, ...],
    show: Callable[[Editable], str],
) -> Editable:
    """'저장'을 고를 때까지 칸을 하나씩 고친다. 고친 것이 없을 때 back이면 목록으로 돌아간다."""
    def check_field(text: str) -> str:
        if text.strip() not in fields:
            raise BudgetError("그런 칸은 없습니다.", "다음 중에서 고르세요: " + ", ".join(fields))
        return text.strip()

    after = before
    print("고칠 칸을 고르고, 다 고쳤으면 '저장'을 고르세요. 그만두려면 cancel을 입력하세요.")
    print(show(after))
    field = fields[0]
    while True:
        try:
            field = ask_choice("고칠 칸", fields, check_field, field)
        except GoBack:
            if after == before:
                raise
            print("  고친 내용이 있습니다. '저장'을 고르거나 cancel을 입력하세요.")
            continue
        if field == SAVE:
            return after
        try:
            after = ask_new_value(service, field, after)
        except GoBack:
            continue
        print(show(after))
        field = SAVE


@record_run
def run_update(service: BudgetService, args: argparse.Namespace) -> None:
    id = args.id or args.id_word
    while True:
        before = service.get_transaction(id) if id else pick_transactions(service, False)[0]
        try:
            after = edit_by_field(
                service, before, EDIT_FIELDS, lambda t: format_transaction(t, with_tags=True)
            )
            break
        except GoBack:
            continue
    if after == before:
        print("바뀐 내용이 없습니다.")
        return
    service.update_transaction(after)
    print(f"[수정 완료] id={after.id}")


@record_run
def run_delete(service: BudgetService, args: argparse.Namespace) -> None:
    id = args.id or args.id_word
    if id:
        chosen = [service.get_transaction(id)]
    else:
        chosen = pick_and_confirm(service)
    service.delete_transactions(chosen)
    for transaction in chosen:
        print(f"[삭제 완료] {format_transaction(transaction)}")
    if len(chosen) > 1:
        print(f"모두 {len(chosen)}건을 지웠습니다.")


def pick_and_confirm(service: BudgetService) -> list[Transaction]:
    """목록에서 고른 거래는 되돌릴 수 없으니 지우기 전에 한 번 더 묻는다."""
    while True:
        chosen = pick_transactions(service, True)
        try:
            confirm_delete(len(chosen))
        except GoBack:
            continue
        return chosen


def confirm_delete(count: int) -> None:
    if can_use_menu():
        answer = choose(f"{count}건을 지울까요? ", ("지우기", "그만두기"), start=1)
        if answer == "그만두기":
            raise Cancelled


@record_run
def run_import(service: BudgetService, args: argparse.Namespace) -> None:
    path = args.source or args.file
    skip_same = False
    if path is None:
        path = pick_csv()
        same = service.count_same(path)
        if same:
            answer = ask_in_order({"same": lambda: choose(
                f"이미 있는 내역과 똑같은 것이 {same}건 있습니다. ", (SKIP_SAME, "모두 가져오기")
            )})
            skip_same = answer["same"] == SKIP_SAME
    imported, skipped = service.import_csv(path, skip_same)
    for reason in skipped:
        print(f"[건너뜀] {reason}")
    print(f"[완료] imported={imported}, skipped={len(skipped)}")


def pick_csv() -> Path:
    """지금 폴더에 있는 CSV 파일을 최신순으로 보여 주고 고르게 한다."""
    if not can_use_menu():
        raise BudgetError("가져올 CSV 파일을 적지 않았습니다.", "예: import --from import.csv")
    paths = sorted(Path.cwd().glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not paths:
        raise BudgetError(
            f"이 폴더에 CSV 파일이 없습니다: {Path.cwd()}", "가져올 CSV 파일을 이 폴더에 넣어 주세요."
        )
    header, _, *rows = file_table(paths)
    return paths[pick(rows, header=header)[0]]


@record_run
def run_export(service: BudgetService, args: argparse.Namespace) -> None:
    starts = [args.date_from] if args.date_from else []
    ends = [args.date_to] if args.date_to else []
    if args.month:
        starts.append(f"{args.month}-01")
        ends.append(f"{args.month}-31")
    condition = SearchFilter(
        date_from=max(starts, default=None), date_to=min(ends, default=None)
    )
    name = args.month or "_".join(filter(None, (args.date_from, args.date_to)))
    asked = not name
    if asked:
        if not can_use_menu():
            raise BudgetError(
                "내보낼 기간을 정하지 않았습니다.",
                "예: export --out export.csv --month 2024-01 (또는 --from, --to)",
            )
        condition, name = ask_period()
    path = args.out or Path(f"export-{name}.csv")
    count = service.export_csv(path, condition)
    print(f"[완료] {path} ({count} records)")
    print(f"저장 위치: {path.resolve()}")
    if asked:
        offer_to_open(path)


def ask_period() -> tuple[SearchFilter, str]:
    """기간을 고르게 해서 (검색 조건, 파일 이름에 붙일 말)을 돌려준다."""
    this_month = month_or_now("now")
    last_day = date.fromisoformat(f"{this_month}-01") - timedelta(days=1)
    months = {"이번 달": this_month, "지난달": last_day.isoformat()[:7]}
    while True:
        choices = (*months, "전체", "직접 입력")
        period = ask_in_order({"period": lambda: choose("내보낼 기간: ", choices)})["period"]
        if period == "전체":
            return SearchFilter(), "all"
        if period in months:
            month = months[period]
            return SearchFilter(date_from=f"{month}-01", date_to=f"{month}-31"), month
        try:
            start = ask_date("시작 날짜")
            end = ask_date("끝 날짜")
        except GoBack:
            continue
        return SearchFilter(date_from=start, date_to=end), f"{start}_{end}"


def offer_to_open(path: Path) -> None:
    """윈도우라면 만든 파일을 바로 열어 볼 수 있게 묻는다."""
    if not hasattr(os, "startfile"):
        return
    try:
        if choose("지금 열어 볼까요? ", ("열기", "나중에")) == "열기":
            os.startfile(path.resolve())
    except (Cancelled, GoBack):
        pass  # 파일은 이미 만들어졌으니 그냥 끝낸다.
    except OSError:
        print("파일을 여는 프로그램을 찾지 못했습니다. 위 위치에서 직접 열어 주세요.")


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
    print_lines(transaction_table(transactions))
    print(f"[검색 완료] {len(transactions)}건")


@record_run
def run_summary(service: BudgetService, args: argparse.Namespace) -> None:
    summary = service.summarize(args.month or month_or_now("now"), args.top)
    print_lines(summary_lines(summary, args.top))


@record_run
def run_graph(service: BudgetService, args: argparse.Namespace) -> None:
    month = args.month or month_or_now("now")
    by_day = args.by in ("day", "날짜")
    summary = service.summarize(month, top=len(service.categories.names()))
    items = service.daily_expenses(month) if by_day else summary.top_expenses
    print(f"[{month} {'날짜별' if by_day else '카테고리별'} 지출 그래프]")
    if not items:
        print("지출 데이터 없음")
        return
    block = block_character()
    print_lines(bar_chart(items, block))
    print(f"\n총 지출: {summary.expense:,}원")
    if summary.budget is not None:
        print(budget_gauge(summary.expense, summary.budget, block))
        if summary.expense > summary.budget:
            print(f"[경고] 예산을 {summary.expense - summary.budget:,}원 초과했습니다!")


def block_character() -> str:
    """화면이나 파일이 네모 글자를 표현하지 못하면 #으로 그린다."""
    try:
        "█".encode(sys.stdout.encoding or "ascii")
        return "█"
    except UnicodeEncodeError:
        return "#"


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
    print_lines(budget_rows(budgets))


def budget_rows(budgets: dict[str, int]) -> list[str]:
    return [f"{month} | {amount:,}원" for month, amount in budgets.items()]


def pick_months(service: BudgetService, multiple: bool) -> list[str]:
    """예산을 정해 둔 달 가운데서 고르게 한다."""
    if not can_use_menu():
        month = ask_in_order({"month": ask_month})["month"]
        service.get_budget(month)
        return [month]
    budgets = service.budgets.all()
    if not budgets:
        raise BudgetError("설정된 예산이 없습니다.", "budget set(예산 설정)으로 먼저 정해 주세요.")
    months = list(budgets)
    return [months[i] for i in pick(budget_rows(budgets), multiple)]


@record_run
def run_budget_update(service: BudgetService, args: argparse.Namespace) -> None:
    amount = args.amount
    while True:
        month = args.month or pick_months(service, multiple=False)[0]
        before = service.get_budget(month)
        if amount is not None:
            break
        print(f"{month} 예산은 지금 {before:,}원입니다. 그만두려면 cancel을 입력하세요.")
        try:
            amount = ask("새 예산 금액(양수): ", parse_amount)
            break
        except GoBack:
            continue
    service.budgets.set(month, amount)
    print(f"[수정 완료] {month} 예산 {before:,}원 -> {amount:,}원")


@record_run
def run_budget_remove(service: BudgetService, args: argparse.Namespace) -> None:
    while True:
        if args.month:
            service.get_budget(args.month)
            months = [args.month]
            break
        months = pick_months(service, multiple=True)
        try:
            confirm_delete(len(months))
            break
        except GoBack:
            continue
    service.budgets.delete(set(months))
    for month in months:
        print(f"[삭제 완료] {month} 예산 (거래 내역은 그대로 둡니다)")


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


@record_run
def run_recurring_add(service: BudgetService, args: argparse.Namespace) -> None:
    rule = service.add_rule(**ask_in_order({
        "type": lambda: ask_choice("타입", TRANSACTION_TYPES, parse_type),
        "category": lambda: ask_choice(
            "카테고리", service.categories.names(), service.check_category
        ),
        "amount": lambda: ask("금액(양수): ", parse_amount),
        "day": lambda: ask("매달 며칠(1~31): ", parse_day),
        "memo": lambda: ask("메모(선택): ", str.strip),
        "tags": lambda: ask("태그(쉼표로 구분, 없으면 엔터): ", parse_tags),
    }))
    print(f"[저장 완료] id={rule.id}")
    print("recurring apply(반복 생성) 명령을 실행하면 이번 달 거래로 만들어집니다.")


@record_run
def run_recurring_list(service: BudgetService, args: argparse.Namespace) -> None:
    rules = service.rules.all()
    if not rules:
        print("등록된 반복 내역이 없습니다. recurring add(반복 추가) 명령으로 등록해 보세요.")
        return
    print_lines(rule_table(rules))


def pick_rules(service: BudgetService, multiple: bool) -> list[RecurringRule]:
    if not can_use_menu():
        answer = ask_in_order({"id": lambda: ask("반복 id(예: 1): ", parse_rule_id)})
        return [service.get_rule(answer["id"])]
    rules = service.rules.all()
    if not rules:
        raise BudgetError("등록된 반복 내역이 없습니다.", "recurring add로 먼저 등록해 주세요.")
    header, _, *rows = rule_table(rules)
    return [rules[i] for i in pick(rows, multiple, header)]


@record_run
def run_recurring_update(service: BudgetService, args: argparse.Namespace) -> None:
    while True:
        before = service.get_rule(args.id) if args.id else pick_rules(service, multiple=False)[0]
        try:
            after = edit_by_field(service, before, RULE_FIELDS, format_rule)
            break
        except GoBack:
            continue
    if after == before:
        print("바뀐 내용이 없습니다.")
        return
    service.rules.update(after)
    print(f"[수정 완료] id={after.id} (이미 만들어진 거래는 그대로이고, 다음에 만들 거래부터 바뀝니다)")


@record_run
def run_recurring_remove(service: BudgetService, args: argparse.Namespace) -> None:
    while True:
        if args.id:
            chosen = [service.get_rule(args.id)]
            break
        chosen = pick_rules(service, multiple=True)
        try:
            confirm_delete(len(chosen))
            break
        except GoBack:
            continue
    service.rules.delete({rule.id for rule in chosen})
    for rule in chosen:
        print(f"[삭제 완료] {rule.id} (이미 만들어진 거래는 그대로 둡니다)")


@record_run
def run_recurring_apply(service: BudgetService, args: argparse.Namespace) -> None:
    month = args.month or month_or_now("now")
    created, skipped = service.apply_rules(month)
    if created:
        print_lines(transaction_table(created))
    for reason in skipped:
        print(f"[건너뜀] {reason}")
    print(f"[완료] {month} 반복 내역 {len(created)}건 생성, {len(skipped)}건 건너뜀")


@record_run
def run_backup(service: BudgetService, args: argparse.Namespace) -> None:
    print(f"[백업 완료] {create_backup(args.data_dir)}")


@record_run
def run_restore(service: BudgetService, args: argparse.Namespace) -> None:
    path = args.file
    if path is None:
        backups = list_backups(args.data_dir)
        if not backups:
            raise BudgetError("백업 파일이 없습니다.", "backup(백업) 명령으로 먼저 만들어 주세요.")
        if not can_use_menu():
            raise BudgetError("되돌릴 백업 파일을 적지 않았습니다.", f"예: restore {backups[0]}")
        path = backups[pick([backup.name for backup in backups])[0]]
    saved = create_backup(args.data_dir)
    restore_backup(args.data_dir, path)
    print(f"[복구 완료] {path}")
    print(f"되돌리기 직전 상태는 여기에 남겨 두었습니다: {saved}")

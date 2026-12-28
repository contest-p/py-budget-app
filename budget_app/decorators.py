"""데코레이터: 여러 기능에 똑같이 필요한 일(오류 안내, 실행 기록)을 포장지처럼 씌운다."""

import argparse
import time
from collections.abc import Callable
from datetime import datetime
from functools import wraps

from .errors import BudgetError, print_error
from .menu import Cancelled
from .service import BudgetService

Command = Callable[[BudgetService, argparse.Namespace], None]

LOG_NAME = "budget.log"


def handle_errors(function: Callable[..., int]) -> Callable[..., int]:
    """어떤 오류가 나도 '원인 + 힌트'로 바꿔 보여 주고, 실패를 뜻하는 1을 돌려준다."""

    @wraps(function)
    def wrapper(*args: object, **kwargs: object) -> int:
        try:
            return function(*args, **kwargs)
        except Cancelled:
            print("[취소] 아무것도 저장하지 않았습니다.")
            return 0
        except BudgetError as error:
            print_error(error)
        except (EOFError, KeyboardInterrupt):
            print()
            print_error(BudgetError(
                "입력이 중간에 끝나 저장하지 않았습니다.", "명령을 다시 실행해 주세요."
            ))
        except (OSError, UnicodeError) as error:
            print_error(BudgetError(
                f"파일을 다루는 중 문제가 생겼습니다: {error}",
                "파일이 다른 프로그램(엑셀 등)에서 열려 있으면 닫고, 저장 폴더를 확인해 주세요.",
            ))
        return 1

    return wrapper


def record_run(command: Command) -> Command:
    """언제 어떤 명령이 몇 초 걸렸고 잘 끝났는지 저장 폴더의 budget.log에 한 줄 남긴다."""

    @wraps(command)
    def wrapper(service: BudgetService, args: argparse.Namespace) -> None:
        started_at = datetime.now()
        start = time.perf_counter()
        result = "실패"
        try:
            command(service, args)
            result = "성공"
        except Cancelled:
            result = "취소"
            raise
        finally:
            seconds = time.perf_counter() - start
            name = command.__name__.removeprefix("run_")
            line = f"{started_at:%Y-%m-%d %H:%M:%S} | {name} | {seconds:.3f}초 | {result}\n"
            _write_log(args, line)

    return wrapper


def _write_log(args: argparse.Namespace, line: str) -> None:
    try:
        with (args.data_dir / LOG_NAME).open("a", encoding="utf-8") as file:
            file.write(line)
    except OSError:
        pass  # 기록을 못 남겼다고 해서 정작 할 일이 실패하면 안 된다.

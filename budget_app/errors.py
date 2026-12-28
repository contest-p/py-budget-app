"""사용자에게 보여 줄 오류. 항상 '원인'과 '해결 힌트'를 함께 담는다."""

import sys


class BudgetError(Exception):
    def __init__(self, reason: str, hint: str) -> None:
        super().__init__(reason)
        self.reason = reason
        self.hint = hint


def print_error(error: BudgetError) -> None:
    print(f"[오류] {error.reason}", file=sys.stderr)
    print(f"[힌트] {error.hint}", file=sys.stderr)

"""`python -m budget_app` 을 실행하면 가장 먼저 열리는 파일."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())

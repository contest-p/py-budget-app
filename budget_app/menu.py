"""키보드 입력: 방향키로 고르는 메뉴와 글자를 치는 칸. 윈도우와 맥/리눅스에서 모두 동작한다."""

import os
import select
import shutil
import sys
import unicodedata
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager

try:
    import msvcrt  # 윈도우에만 있는 도구
except ImportError:
    msvcrt = None
    import termios
    import tty

PREVIOUS, NEXT, ENTER, BACKSPACE = "previous", "next", "enter", "backspace"
IGNORED = "ignored"
BACK, CANCEL = "back", "cancel"


class GoBack(Exception):
    """사용자가 back을 골라 바로 앞 칸으로 돌아가려 한다."""


class Cancelled(Exception):
    """사용자가 cancel을 골라 입력 전체를 그만두려 한다."""


def check_command(text: str) -> str:
    """back과 cancel은 값이 아니라 명령으로 처리하고, 나머지는 그대로 돌려준다."""
    word = text.strip().lower()
    if word == BACK:
        raise GoBack
    if word == CANCEL:
        raise Cancelled
    return text


def read_text(question: str) -> str:
    """글자를 입력받는다. 방향키처럼 글자가 아닌 키는 무시한다."""
    if not can_use_menu():
        return check_command(input(question))
    text = ""
    print(question, end="", flush=True)
    with _key_reader() as read_key:
        while True:
            key = read_key()
            if key == ENTER:
                print()
                break
            if key == BACKSPACE and text:
                # 지울 글자의 너비만큼 뒤로 가서 빈칸으로 덮는다.
                width = text_width(text[-1])
                print("\b" * width + " " * width + "\b" * width, end="", flush=True)
                text = text[:-1]
            elif len(key) == 1 and key.isprintable():
                print(key, end="", flush=True)
                text += key
    return check_command(text)


# 방향키 네 개와 Shift+Tab. Tab은 신호가 한 글자라서 읽는 곳에서 따로 처리한다.
_WINDOWS_ARROWS = {"H": PREVIOUS, "K": PREVIOUS, "\x0f": PREVIOUS, "P": NEXT, "M": NEXT}
_UNIX_ARROWS = {b"A": PREVIOUS, b"D": PREVIOUS, b"Z": PREVIOUS, b"B": NEXT, b"C": NEXT}


def can_use_menu() -> bool:
    """사람이 직접 키보드로 입력하는 화면일 때만 메뉴를 쓴다."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def choose(question: str, choices: Sequence[str], start: int = 0) -> str:
    """방향키나 Tab으로 옮기고 엔터로 고른다. 친 글자는 줄 끝에 보이고, back과 cancel도 쳐서 쓴다."""
    index = start
    typed = ""
    drawn = 0  # 직전에 그린 줄의 너비. 더 짧은 줄을 그릴 때 남은 글자를 지우는 데 쓴다.
    longest = max(len(name) for name in (*choices, BACK, CANCEL))
    with _key_reader() as read_key:
        while True:
            line = _draw(question, choices, index, typed)
            print("\r" + " " * drawn + "\r" + line, end="", flush=True)
            drawn = text_width(line)
            key = read_key()
            matches = _starting_with(choices, typed)
            if key == ENTER:
                if typed.lower() in (BACK, CANCEL):
                    print()
                    check_command(typed)
                if matches:
                    print()
                    return choices[index]
                typed = ""  # 보기에 없는 글자였으니 지우고 다시 고르게 한다.
            elif key in (PREVIOUS, NEXT):
                index = (index + (1 if key == NEXT else -1)) % len(choices)
                typed = ""
            elif key == BACKSPACE:
                typed = typed[:-1]
            elif len(key) == 1 and key.isprintable() and len(typed) < longest:
                # food처럼 글자를 치면 그 글자로 시작하는 보기로 옮겨 간다.
                typed += key
                matches = _starting_with(choices, typed)
                if matches:
                    index = matches[0]


def _starting_with(choices: Sequence[str], typed: str) -> list[int]:
    return [i for i, name in enumerate(choices) if name.lower().startswith(typed.lower())]


def _draw(question: str, choices: Sequence[str], index: int, typed: str) -> str:
    ending = f"  > {typed}" if typed else ""
    line = question + " ".join(
        f"[{name}]" if i == index else f" {name} " for i, name in enumerate(choices)
    ) + ending
    if text_width(line) < screen_size()[0]:
        return line
    # 보기가 많아 한 줄을 넘으면 지금 고른 것만 보여 준다.
    return f"{question}[{choices[index]}] {index + 1}/{len(choices)}{ending}"


def screen_size() -> tuple[int, int]:
    """화면의 (칸 수, 줄 수). 알 수 없으면 흔한 크기인 80칸 24줄로 본다."""
    size = shutil.get_terminal_size()
    return size.columns or 80, size.lines or 24


def text_width(text: str) -> int:
    """한글은 화면에서 두 칸을 차지한다."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


@contextmanager
def _key_reader() -> Iterator[Callable[[], str]]:
    if msvcrt:
        yield _read_windows_key
        return
    fd = sys.stdin.fileno()
    before = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSADRAIN)
        yield lambda: _read_unix_key(fd)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, before)


def _read_windows_key() -> str:
    key = msvcrt.getwch()
    if key in ("\x00", "\xe0"):  # 방향키는 신호가 두 번에 나뉘어 온다.
        return _WINDOWS_ARROWS.get(msvcrt.getwch(), IGNORED)
    if key == "\x03":
        raise KeyboardInterrupt
    if key == "\x1a":
        raise EOFError
    if key == "\t":
        return NEXT
    if key == "\x08":
        return BACKSPACE
    if "\ud800" <= key <= "\udbff":  # 이모지는 반쪽씩 두 번에 나뉘어 온다.
        return (key + msvcrt.getwch()).encode("utf-16", "surrogatepass").decode("utf-16", "ignore")
    return ENTER if key in "\r\n" else key


def _read_unix_key(fd: int) -> str:
    first = os.read(fd, 1)
    if first in (b"", b"\x04"):
        raise EOFError
    if first == b"\x1b":
        return _read_unix_escape(fd)
    if first == b"\t":
        return NEXT
    if first in (b"\x7f", b"\x08"):
        return BACKSPACE
    if first in (b"\r", b"\n"):
        return ENTER
    extra = 3 if first >= b"\xf0" else 2 if first >= b"\xe0" else 1 if first >= b"\xc0" else 0
    return (first + (os.read(fd, extra) if extra else b"")).decode("utf-8", "ignore")


def _read_unix_escape(fd: int) -> str:
    """방향키, Delete 같은 특수키 신호를 끝까지 읽는다."""
    if not select.select([fd], [], [], 0.05)[0]:
        return IGNORED  # Esc 키만 누른 경우
    if os.read(fd, 1) not in (b"[", b"O"):
        return IGNORED
    last = os.read(fd, 1)
    arrow = _UNIX_ARROWS.get(last, IGNORED)
    while last and not b"@" <= last <= b"~":
        last = os.read(fd, 1)
    return arrow

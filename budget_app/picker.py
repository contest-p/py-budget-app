"""목록에서 고르기: 엑셀처럼 Shift와 Ctrl로 여러 줄을 고르는 화면."""

import os
import select
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field

from .menu import BACK, CANCEL, Cancelled, screen_size, text_width

try:
    import termios
    import tty
except ImportError:  # 윈도우에서는 ctypes로 키보드 신호를 직접 읽는다.
    termios = None
    import ctypes
    from ctypes import wintypes

MAX_VISIBLE = 15


@dataclass
class Key:
    name: str  # up, down, enter, space, escape, backspace, 그 밖에는 누른 글자
    shift: bool = False
    ctrl: bool = False


@dataclass
class Selection:
    """어느 줄이 골라져 있는지 기억한다. 규칙은 엑셀과 같다."""

    size: int
    multiple: bool
    cursor: int = 0
    anchor: int = 0  # Shift로 이어서 고를 때 시작한 줄
    kept: set[int] = field(default_factory=set)  # Ctrl로 따로 골라 둔 줄
    chosen: set[int] = field(default_factory=lambda: {0})

    def move(self, step: int, shift: bool = False, ctrl: bool = False) -> None:
        extending = self.multiple and shift
        if extending:  # 이어서 고를 때는 끝에서 멈춘다. 넘어가면 전부 골라져 버린다.
            self.cursor = min(max(self.cursor + step, 0), self.size - 1)
        else:  # 맨 끝에서 더 가면 반대쪽 끝으로 돌아간다.
            self.cursor = (self.cursor + step) % self.size
        if extending:
            first, last = sorted((self.anchor, self.cursor))
            self.chosen = self.kept | set(range(first, last + 1))
        elif not (self.multiple and ctrl):
            self.anchor = self.cursor
            self.kept = set()
            self.chosen = {self.cursor}

    def toggle(self) -> None:
        """지금 줄만 골랐다 뺐다 한다. 다른 줄은 그대로 둔다."""
        if self.multiple:
            self.chosen = self.chosen ^ {self.cursor}
            self.kept = set(self.chosen)
            self.anchor = self.cursor


def pick(rows: Sequence[str], multiple: bool = False, header: str = "") -> list[int]:
    """목록을 보여 주고, 고른 줄의 번호들을 돌려준다."""
    if multiple:
        print("방향키나 Tab으로 옮기고 엔터를 누르세요. 그만두려면 cancel 또는 Esc.")
        print("  Shift+위아래: 이어서 여러 개 | Ctrl+위아래로 옮긴 뒤 스페이스: 하나씩 고르기/빼기")
    else:
        print("방향키나 Tab으로 고르고 엔터를 누르세요. 그만두려면 cancel 또는 Esc.")
    if header:
        print(_cut(("      " if multiple else "  ") + header, screen_size()[0] - 1))
    selection = Selection(len(rows), multiple)
    typed = ""
    top = 0
    with _keyboard() as read_key:
        print("\x1b[?25l", end="")  # 깜빡이는 커서를 잠시 숨긴다.
        try:
            height = _draw(rows, selection, top, typed)
            while True:
                key = read_key()
                if key.name in ("up", "down"):
                    selection.move(1 if key.name == "down" else -1, key.shift, key.ctrl)
                    typed = ""
                elif key.name == "space":
                    selection.toggle()
                elif key.name == "escape":
                    raise Cancelled
                elif key.name == "backspace":
                    typed = typed[:-1]
                elif key.name == "enter":
                    if typed.lower() in (BACK, CANCEL):
                        raise Cancelled
                    if selection.chosen and not typed:
                        return sorted(selection.chosen)
                    typed = ""
                elif len(key.name) == 1 and key.name.isprintable() and len(typed) < len(CANCEL):
                    typed += key.name
                visible = _visible_rows(len(rows))
                top = min(max(top, selection.cursor - visible + 1), selection.cursor)
                print(f"\x1b[{height}A\r\x1b[J", end="")
                height = _draw(rows, selection, top, typed)
        finally:
            print("\x1b[?25h", end="", flush=True)


def _visible_rows(size: int) -> int:
    return max(1, min(size, MAX_VISIBLE, screen_size()[1] - 5))


def _draw(rows: Sequence[str], selection: Selection, top: int, typed: str) -> int:
    """화면에 목록을 그리고, 몇 줄을 썼는지 돌려준다."""
    width = screen_size()[0] - 1
    lines = []
    for i in range(top, min(top + _visible_rows(len(rows)), len(rows))):
        arrow = ">" if i == selection.cursor else " "
        mark = ("[v] " if i in selection.chosen else "[ ] ") if selection.multiple else ""
        line = _cut(f"{arrow} {mark}{rows[i]}", width)
        # 고른 줄은 색을 뒤집어 눈에 띄게 한다.
        lines.append(f"\x1b[7m{line}\x1b[0m" if i in selection.chosen else line)
    status = f"{selection.cursor + 1}/{len(rows)}번째 줄"
    if selection.multiple:
        status += f", {len(selection.chosen)}건 고름"
    lines.append(status + (f"  > {typed}" if typed else ""))
    print("\n".join(lines), flush=True)
    return len(lines)


def _cut(text: str, width: int) -> str:
    """한 줄을 넘는 글자는 잘라서 화면이 밀리지 않게 한다."""
    while text and text_width(text) > width:
        text = text[:-1]
    return text


@contextmanager
def _keyboard() -> Iterator[Callable[[], Key]]:
    with (_unix_keyboard() if termios else _windows_keyboard()) as read_key:
        yield read_key


@contextmanager
def _unix_keyboard() -> Iterator[Callable[[], Key]]:
    fd = sys.stdin.fileno()
    before = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSADRAIN)
        yield lambda: _read_unix_key(fd)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, before)


def _read_unix_key(fd: int) -> Key:
    first = os.read(fd, 1)
    if first in (b"", b"\x04"):
        raise EOFError
    if first == b"\x1b":
        if not select.select([fd], [], [], 0.05)[0]:
            return Key("escape")
        code = os.read(fd, 2)[1:]
        while code and not b"@" <= code[-1:] <= b"~":
            code += os.read(fd, 1)
        # 예: "1;2B"는 Shift(2)를 누른 채 아래(B)를 눌렀다는 뜻이다.
        number = code[:-1].rpartition(b";")[2]
        held = int(number) - 1 if b";" in code and number.isdigit() else 0
        names = {b"A": "up", b"D": "up", b"Z": "up", b"B": "down", b"C": "down"}
        return Key(names.get(code[-1:], "ignored"), bool(held & 1), bool(held & 4))
    names = {b"\t": "down", b"\n": "enter", b"\r": "enter", b" ": "space", b"\x00": "space",
             b"\x7f": "backspace", b"\x08": "backspace"}
    return Key(names.get(first) or first.decode("ascii", "ignore") or "ignored")


# 윈도우 키 번호와 이름
WINDOWS_KEYS = {
    0x25: "up", 0x26: "up", 0x27: "down", 0x28: "down", 0x0D: "enter",
    0x20: "space", 0x1B: "escape", 0x08: "backspace",
}


def windows_key(code: int, char: str, held: int) -> Key:
    """윈도우가 알려 준 키 번호, 글자, 함께 누른 키를 Key로 바꾼다."""
    shift, ctrl = bool(held & 0x10), bool(held & 0x0C)
    if ctrl and code == ord("C"):
        raise KeyboardInterrupt
    if code == 0x09:  # Shift+Tab은 위로 가기일 뿐, 이어서 고르기가 아니다.
        return Key("up" if shift else "down")
    if code in WINDOWS_KEYS:
        return Key(WINDOWS_KEYS[code], shift, ctrl)
    return Key(char if char.isprintable() else "ignored")


if not termios:

    class _KeyEvent(ctypes.Structure):
        _fields_ = [
            ("down", wintypes.BOOL), ("repeat", wintypes.WORD), ("code", wintypes.WORD),
            ("scan", wintypes.WORD), ("char", wintypes.WCHAR), ("held", wintypes.DWORD),
        ]

    class _InputRecord(ctypes.Structure):
        _fields_ = [("type", wintypes.WORD), ("key", _KeyEvent)]


@contextmanager
def _windows_keyboard() -> Iterator[Callable[[], Key]]:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.ReadConsoleInputW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_InputRecord), wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    keyboard, screen = kernel32.GetStdHandle(-10 & 0xFFFFFFFF), kernel32.GetStdHandle(-11 & 0xFFFFFFFF)
    keyboard_mode, screen_mode = wintypes.DWORD(), wintypes.DWORD()
    kernel32.GetConsoleMode(keyboard, ctypes.byref(keyboard_mode))
    kernel32.GetConsoleMode(screen, ctypes.byref(screen_mode))

    def read_key() -> Key:
        record, count = _InputRecord(), wintypes.DWORD()
        while True:
            if not kernel32.ReadConsoleInputW(keyboard, ctypes.byref(record), 1, ctypes.byref(count)):
                raise ctypes.WinError(ctypes.get_last_error())
            if record.type == 1 and record.key.down:  # 1은 키보드 신호라는 뜻이다.
                return windows_key(record.key.code, record.key.char, record.key.held)

    try:
        kernel32.SetConsoleMode(keyboard, 0)  # Ctrl+C도 신호로 직접 받는다.
        kernel32.SetConsoleMode(screen, screen_mode.value | 0x0004)  # 줄 다시 그리기를 켠다.
        yield read_key
    finally:
        sys.stdout.flush()
        kernel32.SetConsoleMode(screen, screen_mode.value)
        kernel32.SetConsoleMode(keyboard, keyboard_mode.value)

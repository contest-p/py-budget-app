"""백업: 저장 파일들을 날짜와 시간이 붙은 zip 하나로 묶어 두고, 필요하면 되돌린다."""

import os
import zipfile
from datetime import datetime
from pathlib import Path

from .errors import BudgetError

DATA_FILES = ("transactions.jsonl", "categories.jsonl", "budgets.jsonl", "recurring.jsonl")


def create_backup(data_dir: Path) -> Path:
    folder = data_dir / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = folder / f"backup-{stamp}.zip"
    number = 2
    while path.exists():  # 같은 초에 두 번 백업해도 앞의 것을 덮어쓰지 않는다.
        path = folder / f"backup-{stamp}-{number}.zip"
        number += 1
    temp = path.with_suffix(".tmp")
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in DATA_FILES:
                if (data_dir / name).exists():
                    archive.write(data_dir / name, name)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return path


def list_backups(data_dir: Path) -> list[Path]:
    """최신 백업이 맨 앞에 온다."""
    paths = (data_dir / "backups").glob("backup-*.zip")
    return sorted(paths, key=lambda path: (path.stat().st_mtime_ns, path.name), reverse=True)


def restore_backup(data_dir: Path, path: Path) -> None:
    """백업을 모두 꺼내 확인한 다음에만 지금 파일과 바꾼다."""
    if not path.is_file():
        raise BudgetError(f"백업 파일을 찾을 수 없습니다: {path}", "파일 이름과 위치를 확인해 주세요.")
    temps: dict[Path, Path] = {}
    try:
        with zipfile.ZipFile(path) as archive:
            names = [name for name in DATA_FILES if name in archive.namelist()]
            if "transactions.jsonl" not in names:
                raise BudgetError("용돈 기입장 백업 파일이 아닙니다.", "backup-로 시작하는 파일을 골라 주세요.")
            for name in names:
                temp = data_dir / f"{name}.restore"
                temps[temp] = data_dir / name
                temp.write_bytes(archive.read(name))
        for temp, target in temps.items():
            os.replace(temp, target)
    except zipfile.BadZipFile:
        raise BudgetError(f"백업 파일이 손상됐습니다: {path}", "다른 백업 파일을 골라 주세요.") from None
    finally:
        for temp in temps:
            temp.unlink(missing_ok=True)

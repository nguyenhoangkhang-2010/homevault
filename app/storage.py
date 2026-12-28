"""Đổi thư mục kho: kiểm tra nơi mới, chuyển hoặc chép dữ liệu, chọn thư mục bằng hộp thoại Windows."""
import hashlib
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

FOLDERS = ("library", "thumbs", "parts")
PICKER = """
import sys, tkinter
from tkinter import filedialog
w = tkinter.Tk(); w.withdraw(); w.attributes("-topmost", True)
p = filedialog.askdirectory(parent=w, title="Chọn nơi lưu Kho Nhà", initialdir=sys.argv[1])
sys.stdout.buffer.write(p.encode("utf-8"))
"""


class StorageError(Exception):
    """Lỗi có thông báo dành cho người dùng."""


def pick_folder(start: Path) -> str:
    """Mở hộp thoại chọn thư mục trên màn hình máy tính. Trả về chuỗi rỗng nếu bấm Hủy."""
    try:
        r = subprocess.run([sys.executable, "-c", PICKER, str(start)], capture_output=True, timeout=300, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (subprocess.SubprocessError, OSError):
        raise StorageError("Không mở được hộp thoại chọn thư mục. Hãy gõ đường dẫn")
    return r.stdout.decode("utf-8").strip()


def is_free(folder: Path) -> bool:
    try:
        return not folder.exists() or (folder.is_dir() and not any(folder.iterdir()))
    except OSError:
        return False


def suggest(folder: Path) -> Path:
    """Thư mục đã có file thì đề nghị một thư mục con riêng, để không lẫn với file khác."""
    if is_free(folder):
        return folder
    n, out = 2, folder / "KhoNha"
    while not is_free(out):
        out, n = folder / f"KhoNha {n}", n + 1
    return out


def check_target(text: str, root: Path) -> Path:
    text = text.strip().strip('"')
    target = Path(text)
    if not text or not target.is_absolute() or text.startswith(("\\\\", "//")):
        raise StorageError("Nhập đường dẫn đầy đủ, ví dụ D:\\AnhIphone")
    target, current = target.resolve(), root.resolve()
    if target == current:
        raise StorageError("Kho đang nằm ở thư mục này rồi")
    if current in target.parents or target in current.parents:
        raise StorageError("Thư mục mới không được nằm trong hoặc bao ngoài thư mục hiện tại")
    if not Path(target.anchor).exists():
        raise StorageError(f"Không tìm thấy ổ đĩa {target.anchor}")
    if (target / "kho.db").exists():
        raise StorageError("Thư mục này đã có một kho khác. Chọn thư mục trống")
    if not is_free(target):
        raise StorageError("Thư mục này đã có file khác. Chọn thư mục trống hoặc gõ tên thư mục mới")
    return target


def _copy_checked(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256()
    with src.open("rb") as a, dest.open("wb") as b:
        while block := a.read(1024 * 1024):
            sha.update(block)
            b.write(block)
        b.flush()
        os.fsync(b.fileno())
    shutil.copystat(src, dest)
    again = hashlib.sha256()
    with dest.open("rb") as f:
        while block := f.read(1024 * 1024):
            again.update(block)
    if again.digest() != sha.digest():
        raise StorageError(f"Bản chép của {src.name} không khớp bản gốc")


def _rename(src: Path, dest: Path) -> None:
    for attempt in range(10):  # file có thể đang được mở để xem
        try:
            return os.rename(src, dest)
        except PermissionError:
            if attempt == 9:
                raise StorageError("Có file trong kho đang được mở. Đóng lại rồi thử lại")
            time.sleep(0.3)


def move_vault(root: Path, target: Path, reserve: int, save, state: dict, same_drive: bool | None = None) -> bool:
    """Đưa kho sang target rồi gọi save(target). Trả về True nếu bản cũ vẫn còn.

    Mọi lỗi trước khi save xong đều để kho cũ nguyên vẹn và dọn phần đã tạo ở nơi mới.
    """
    missing = [p for p in (target, *target.parents) if not p.exists()]
    moved: list[str] = []
    try:
        target.mkdir(parents=True, exist_ok=True)
        if same_drive is None:
            same_drive = root.stat().st_dev == target.stat().st_dev
        if not same_drive:
            files = [p for name in FOLDERS for p in (root / name).rglob("*") if p.is_file()]
            state["total"] = sum(p.stat().st_size for p in files)
            if shutil.disk_usage(target).free < state["total"] + reserve:
                raise StorageError("Ổ đĩa mới không đủ chỗ cho kho")
            for name in FOLDERS:
                (target / name).mkdir()
            for p in files:
                _copy_checked(p, target / p.relative_to(root))
                state["done"] += p.stat().st_size
        with closing(sqlite3.connect(root / "kho.db", timeout=15)) as a, closing(sqlite3.connect(target / "kho.db")) as b:
            a.backup(b)
        if same_drive:
            for name in FOLDERS:
                _rename(root / name, target / name)
                moved.append(name)
        save(target)
    except BaseException as e:
        for name in reversed(moved):
            os.rename(target / name, root / name)
        if not same_drive:
            for name in FOLDERS:
                shutil.rmtree(target / name, ignore_errors=True)
        for name in ("kho.db", "kho.db-wal", "kho.db-shm"):
            (target / name).unlink(missing_ok=True)
        for p in missing:  # chỉ gỡ các thư mục trống do chính lần này tạo
            try:
                p.rmdir()
            except OSError:
                break
        if isinstance(e, OSError):
            raise StorageError("Không ghi được vào thư mục này. Chọn thư mục khác") from e
        raise
    return not same_drive


def remove_old_database(root: Path) -> None:
    """Sau khi chuyển cùng ổ, thư mục cũ chỉ còn database đã được chép sang nơi mới."""
    for name in ("kho.db-wal", "kho.db-shm", "kho.db"):
        for _ in range(10):
            try:
                (root / name).unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(0.2)
    try:
        root.rmdir()  # chỉ xóa được khi trống
    except OSError:
        pass

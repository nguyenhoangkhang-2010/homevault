"""Chạy Kho Nhà. Lần đầu sẽ hỏi nơi lưu và mật khẩu. Đổi mật khẩu: python run.py --password"""
import getpass
import json
import os
import socket
import sys
from pathlib import Path

import uvicorn

from app.main import create_app

CONFIG = Path(__file__).with_name("config.json")
PORT = 8765


def save_folder(folder: Path) -> None:
    temp = CONFIG.with_suffix(".tmp")
    temp.write_text(json.dumps({"folder": str(folder)}, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, CONFIG)


def storage_folder() -> Path:
    if CONFIG.exists():
        return Path(json.loads(CONFIG.read_text(encoding="utf-8"))["folder"])
    default = Path("D:/KhoNha") if Path("D:/").exists() else Path.home() / "KhoNha"
    while True:
        folder = Path(input(f"Lưu ảnh và file ở đâu? [Enter = {default}]: ").strip().strip('"') or default)
        if folder.is_absolute():
            break
        print("Hãy nhập đường dẫn đầy đủ, ví dụ D:\\KhoNha")
    folder.mkdir(parents=True, exist_ok=True)
    save_folder(folder)
    return folder


def ask_password() -> str:
    while True:
        first = getpass.getpass("Đặt mật khẩu cho kho, ít nhất 8 ký tự (khi gõ sẽ không hiện): ")
        if len(first) < 8:
            print("Mật khẩu cần ít nhất 8 ký tự.")
        elif first != getpass.getpass("Nhập lại mật khẩu: "):
            print("Hai lần nhập không giống nhau.")
        else:
            return first


def lan_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # UDP: chỉ chọn card mạng, không gửi gì
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    app = create_app(storage_folder(), save_folder)
    if "--password" in sys.argv or not app.state.db.has_password():
        app.state.db.set_password(ask_password())
    print(f"\n  Kho Nhà đang chạy.\n  Trên iPhone, mở Safari và vào:  http://{lan_ip()}:{PORT}\n"
          f"  Trên máy tính này:              http://localhost:{PORT}\n  Nhấn Ctrl+C để dừng.\n")
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning")

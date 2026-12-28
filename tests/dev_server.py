"""Máy chủ thử chỉ nghe trên localhost, dữ liệu giả trong thư mục tạm. Không dùng cho file thật."""
import colorsys
import io
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import uvicorn
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.main import create_app

PASSWORD = "mat-khau-thu-nghiem"


def seed(c, tmp):
    batch = c.post("/api/batches").json()["id"]

    def add(name, data):
        up = c.post("/api/uploads", json={"name": name, "size": len(data), "modified_ms": 1788000000000}).json()
        c.put(f"/api/uploads/{up['id']}?offset=0", content=data)
        c.post(f"/api/uploads/{up['id']}/finish", json={"crc32": zlib.crc32(data), "batch_id": batch}).raise_for_status()

    for i in range(16):
        sky, land = (tuple(int(v * 255) for v in colorsys.hsv_to_rgb(h, .45, b)) for h, b in ((.5 + i * .03, .9), (.2 + i * .02, .5)))
        im = Image.new("RGB", (1200, 900), sky)
        d = ImageDraw.Draw(im)
        d.ellipse((200 + i * 40, 120, 340 + i * 40, 260), fill="#fff3c4")
        d.polygon([(0, 900), (0, 600), (400, 380 + i * 12), (800, 650), (1200, 450), (1200, 900)], fill=land)
        exif, buf = Image.Exif(), io.BytesIO()
        exif[0x0132] = f"2026:{12 - i // 7:02}:{20 - i % 7:02} 09:00:00"
        im.save(buf, "JPEG", exif=exif)
        add(f"IMG_{1200 + i}.JPG", buf.getvalue())
    clip = Path(tmp) / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=3", "-pix_fmt", "yuv420p",
                    "-metadata", "creation_time=2026-12-19T03:00:00Z", str(clip)], check=True)
    add("Video sinh nhật.mp4", clip.read_bytes())
    add("Hợp đồng thuê nhà.pdf", b"%PDF-1.4 mau" * 900)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app = create_app(Path(tmp) / "kho")
        app.state.db.set_password(PASSWORD)
        with TestClient(app) as c:
            c.post("/api/login", json={"password": PASSWORD})
            seed(c, tmp)
        uvicorn.run(app, host="127.0.0.1", port=8766, log_level="warning")

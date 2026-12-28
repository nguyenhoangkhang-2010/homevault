"""Nhận dạng loại file, ngày chụp và ảnh thu nhỏ."""
import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:  # vẫn lưu được HEIC, chỉ thiếu ảnh thu nhỏ
    pass

# Chỉ các loại này được mở thẳng trong trình duyệt. SVG/HTML luôn là file tải về.
TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
    ".webp": "image/webp", ".heic": "image/heic", ".heif": "image/heif",
    ".mov": "video/quicktime", ".mp4": "video/mp4", ".m4v": "video/mp4",
}
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10))}


def classify(name: str) -> tuple[str, str]:
    mime = TYPES.get(Path(name).suffix.lower(), "application/octet-stream")
    kind = {"image": "photo", "video": "video"}.get(mime.split("/")[0], "file")
    return kind, mime


def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "khong-ten"
    stem, suffix = Path(name).stem[:120].rstrip(" ."), Path(name).suffix[:20]
    if stem.split(".")[0].upper() in RESERVED:
        stem = "_" + stem
    return stem + suffix


def taken_at(path: Path, kind: str, fallback: datetime) -> datetime:
    try:
        if kind == "photo":
            with Image.open(path) as im:
                exif = im.getexif()
                raw = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132)
            if raw:
                return datetime.strptime(str(raw)[:19], "%Y:%m:%d %H:%M:%S")
        elif kind == "video" and shutil.which("ffprobe"):
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format_tags=creation_time",
                 "-of", "json", str(path)], capture_output=True, timeout=30, check=True).stdout
            raw = json.loads(out)["format"]["tags"]["creation_time"]
            return datetime.fromisoformat(raw[:19] + "+00:00").astimezone().replace(tzinfo=None)
    except Exception:
        pass  # metadata thiếu hoặc hỏng: dùng ngày của file
    return fallback


def make_thumb(src: Path, kind: str, dest: Path) -> bool:
    frame = dest.with_suffix(".frame.jpg")
    try:
        if kind == "video":
            if not shutil.which("ffmpeg"):
                return False
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-frames:v", "1", str(frame)],
                           capture_output=True, timeout=60, check=True)
            src = frame
        elif kind != "photo":
            return False
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im)
            im.thumbnail((720, 720))
            im.convert("RGB").save(dest, "JPEG", quality=80)
        return True
    except Exception:
        dest.unlink(missing_ok=True)
        return False
    finally:
        frame.unlink(missing_ok=True)

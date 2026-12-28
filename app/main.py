"""API và máy chủ web của Kho Nhà."""
import hashlib
import os
import secrets
import shutil
import threading
import time
import zlib
from datetime import datetime
from pathlib import Path
from typing import Callable, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import media, storage
from .db import Database

STATIC = Path(__file__).parent / "static"
CHUNK = 8 * 1024 * 1024
RESERVE = 2 * 1024**3  # luôn chừa 2 GB cho ổ đĩa
SESSION_DAYS = 30
COOKIE = "kho_session"
INT64 = 2**63 - 1


class Login(BaseModel):
    password: str = Field(max_length=200)


class PasswordChange(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(min_length=8, max_length=200)


class UploadStart(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    size: int = Field(ge=0, le=INT64)
    modified_ms: int = Field(ge=0, le=32503680000000)


class UploadFinish(BaseModel):
    crc32: int = Field(ge=0, le=0xFFFFFFFF)
    batch_id: int = Field(ge=1, le=INT64)


class NewFolder(BaseModel):
    folder: str = Field(max_length=400)


class Ids(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def sha256_of(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1024 * 1024):
            sha.update(block)
    return sha.hexdigest()


def create_app(root: Path, save_root: Callable[[Path], None] = lambda folder: None) -> FastAPI:
    library, thumbs, parts = root / "library", root / "thumbs", root / "parts"
    for d in (library, thumbs, parts):
        d.mkdir(parents=True, exist_ok=True)
    db = Database(root / "kho.db")
    finish_lock = threading.Lock()
    failures: dict[str, list[float]] = {}
    check = {"running": False, "done": 0, "total": 0, "bad": [], "finished_at": None}
    check_lock = threading.Lock()
    moving = {"running": False, "done": 0, "total": 0, "error": None, "old_folder": None}
    pick_lock = threading.Lock()

    # Dọn các lượt tải dở quá 7 ngày.
    with db.connect() as c:
        old = c.execute("SELECT id FROM uploads WHERE created_at < ?", (int(time.time()) - 7 * 86400,)).fetchall()
        for row in old:
            (parts / row["id"]).unlink(missing_ok=True)
            c.execute("DELETE FROM uploads WHERE id=?", (row["id"],))

    app = FastAPI(title="Kho Nhà", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db = db

    @app.middleware("http")
    async def headers(request: Request, call_next):
        path = request.url.path
        if moving["running"] and path.startswith("/api/") and path != "/api/storage":
            r = JSONResponse({"detail": "Đang chuyển kho sang thư mục mới. Chờ xong rồi thử lại"}, 503)
        else:
            r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Content-Security-Policy"] = "default-src 'self'; object-src 'none'; base-uri 'none'"
        if not request.url.path.endswith(("/thumb", "/raw")):
            r.headers["Cache-Control"] = "no-cache"
        return r

    def token_hash(request: Request) -> str:
        return hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()

    def auth(request: Request) -> None:
        with db.connect() as c:
            ok = c.execute("SELECT 1 FROM sessions WHERE token_hash=? AND expires_at>?",
                           (token_hash(request), int(time.time()))).fetchone()
        if not ok:
            raise HTTPException(401, "Bạn cần đăng nhập")

    secured = [Depends(auth)]

    def get_file(c, file_id: int):
        row = c.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy file")
        return row

    # ---- Đăng nhập ----
    def verify_password(password: str, request: Request, wrong_status: int) -> None:
        ip = request.client.host if request.client else "?"
        recent = [t for t in failures.get(ip, []) if t > time.time() - 60]
        if len(recent) >= 5:
            raise HTTPException(429, "Sai quá nhiều lần. Chờ 1 phút rồi thử lại")
        if not db.check_password(password):
            failures[ip] = recent + [time.time()]
            raise HTTPException(wrong_status, "Mật khẩu không đúng")
        failures.pop(ip, None)

    def open_session(response: Response) -> None:
        token, expires = secrets.token_urlsafe(32), int(time.time()) + SESSION_DAYS * 86400
        with db.connect() as c:
            c.execute("DELETE FROM sessions WHERE expires_at<?", (int(time.time()),))
            c.execute("INSERT INTO sessions VALUES (?,?)", (hashlib.sha256(token.encode()).hexdigest(), expires))
        response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="strict")

    @app.post("/api/login")
    def login(body: Login, request: Request, response: Response):
        verify_password(body.password, request, 401)
        open_session(response)
        return {"ok": True}

    @app.post("/api/password", dependencies=secured)
    def change_password(body: PasswordChange, request: Request, response: Response):
        verify_password(body.current, request, 403)
        db.set_password(body.new)  # đồng thời đăng xuất mọi thiết bị
        open_session(response)
        return {"ok": True}

    @app.post("/api/logout-others", dependencies=secured)
    def logout_others(request: Request):
        with db.connect() as c:
            return {"count": c.execute("DELETE FROM sessions WHERE token_hash<>?", (token_hash(request),)).rowcount}

    @app.post("/api/logout", dependencies=secured)
    def logout(request: Request, response: Response):
        with db.connect() as c:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(request),))
        response.delete_cookie(COOKIE)
        return {"ok": True}

    # ---- Tải lên theo từng khúc, tiếp tục được khi mất mạng ----
    @app.post("/api/batches", dependencies=secured)
    def new_batch():
        with db.connect() as c:
            return {"id": c.execute("INSERT INTO batches (created_at) VALUES (?)", (now(),)).lastrowid}

    @app.get("/api/batches", dependencies=secured)
    def list_batches():
        with db.connect() as c:
            rows = c.execute("""SELECT b.id, b.created_at, COUNT(*) AS count, SUM(f.size) AS size,
                SUM(i.duplicate) AS duplicates FROM batches b JOIN batch_items i ON i.batch_id=b.id
                JOIN files f ON f.id=i.file_id GROUP BY b.id ORDER BY b.id DESC LIMIT 30""").fetchall()
        return [dict(r) for r in rows]

    @app.post("/api/uploads", dependencies=secured)
    def start_upload(body: UploadStart):
        key = (body.name, body.size, body.modified_ms)
        with db.connect() as c:
            c.execute("INSERT OR IGNORE INTO uploads VALUES (?,?,?,?,?)",
                      (secrets.token_hex(16), *key, int(time.time())))
            uid = c.execute("SELECT id FROM uploads WHERE name=? AND size=? AND modified_ms=?", key).fetchone()["id"]
        part = parts / uid
        part.touch()
        offset = part.stat().st_size
        if shutil.disk_usage(root).free < body.size - offset + RESERVE:
            raise HTTPException(507, "Ổ đĩa máy tính không đủ chỗ cho file này")
        return {"id": uid, "offset": offset, "chunk": CHUNK}

    @app.put("/api/uploads/{uid}", dependencies=secured)
    async def put_chunk(uid: str, offset: int, request: Request):
        with db.connect() as c:
            row = c.execute("SELECT * FROM uploads WHERE id=?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, "Lượt tải này không còn. Chọn lại file")
        data = bytearray()
        async for piece in request.stream():
            data += piece
            if len(data) > CHUNK:
                raise HTTPException(413, "Khúc dữ liệu quá lớn")
        # Không có await từ đây: kiểm tra và ghi là một bước.
        part = parts / row["id"]
        current = part.stat().st_size if part.exists() else -1
        if current != offset:
            raise HTTPException(409, "Vị trí tải không khớp. Thử lại")
        if offset + len(data) > row["size"]:
            raise HTTPException(400, "Dữ liệu dài hơn kích thước file")
        with part.open("ab") as f:
            f.write(data)
        return {"offset": offset + len(data)}

    @app.delete("/api/uploads/{uid}", dependencies=secured)
    def cancel_upload(uid: str):
        with finish_lock, db.connect() as c:
            row = c.execute("SELECT id FROM uploads WHERE id=?", (uid,)).fetchone()
            if row:
                (parts / row["id"]).unlink(missing_ok=True)
                c.execute("DELETE FROM uploads WHERE id=?", (uid,))
        return {"ok": True}

    def free_path(name: str, when: datetime) -> Path:
        folder = library / when.strftime("%Y-%m")
        folder.mkdir(exist_ok=True)
        safe = Path(media.safe_name(name))
        target, n = folder / safe, 2
        while target.exists():
            target, n = folder / f"{safe.stem} ({n}){safe.suffix}", n + 1
        return target

    @app.post("/api/uploads/{uid}/finish", dependencies=secured)
    def finish_upload(uid: str, body: UploadFinish):
        with finish_lock, db.connect() as c:
            up = c.execute("SELECT * FROM uploads WHERE id=?", (uid,)).fetchone()
            if not up:
                raise HTTPException(404, "Lượt tải này không còn. Chọn lại file")
            if not c.execute("SELECT 1 FROM batches WHERE id=?", (body.batch_id,)).fetchone():
                raise HTTPException(404, "Không tìm thấy đợt tải")
            part = parts / up["id"]
            if not part.exists() or part.stat().st_size != up["size"]:
                raise HTTPException(409, "File chưa tải lên đủ")
            # Đọc lại từ ổ đĩa rồi so với mã iPhone tính từ file gốc.
            sha, crc = hashlib.sha256(), 0
            with part.open("r+b") as f:
                os.fsync(f.fileno())
                while block := f.read(1024 * 1024):
                    sha.update(block)
                    crc = zlib.crc32(block, crc)
            if crc != body.crc32:
                part.unlink()
                c.execute("DELETE FROM uploads WHERE id=?", (uid,))
                c.commit()
                raise HTTPException(422, "Bản lưu không khớp file gốc. Tải lại file này")

            digest = sha.hexdigest()
            row = c.execute("SELECT * FROM files WHERE sha256=?", (digest,)).fetchone()
            if row:
                stored = library / row["path"]
                duplicate = stored.exists() and sha256_of(stored) == digest
                if duplicate:
                    part.unlink()
                else:  # bản cũ đã mất hoặc hỏng: thay bằng bản vừa tải
                    stored.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(part, stored)
                c.execute("UPDATE files SET deleted_at=NULL WHERE id=?", (row["id"],))
                file_id = row["id"]
            else:
                duplicate = False
                kind, mime = media.classify(up["name"])
                fallback = datetime.fromtimestamp(up["modified_ms"] / 1000) if up["modified_ms"] else datetime.now()
                when = media.taken_at(part, kind, fallback)
                target = free_path(up["name"], when)
                os.replace(part, target)
                try:
                    file_id = c.execute(
                        "INSERT INTO files (sha256,name,path,size,kind,mime,taken_at,added_at) VALUES (?,?,?,?,?,?,?,?)",
                        (digest, up["name"], target.relative_to(library).as_posix(), up["size"], kind, mime,
                         when.isoformat(timespec="seconds"), now())).lastrowid
                except Exception:
                    os.replace(target, part)
                    raise
                if media.make_thumb(target, kind, thumbs / f"{file_id}.jpg"):
                    c.execute("UPDATE files SET has_thumb=1 WHERE id=?", (file_id,))
            c.execute("INSERT OR IGNORE INTO batch_items VALUES (?,?,?)", (body.batch_id, file_id, int(duplicate)))
            c.execute("DELETE FROM uploads WHERE id=?", (uid,))
        return {"id": file_id, "duplicate": duplicate, "size": up["size"]}

    # ---- Thư viện ----
    @app.get("/api/files", dependencies=secured)
    def list_files(kind: Literal["all", "photo", "video", "file", "favorite"] = "all", sort: Literal["date", "oldest", "size", "small", "name", "added"] = "date",
                   q: str = "", trash: bool = False, offset: int = 0, limit: int = 120):
        where, args = ["deleted_at IS " + ("NOT NULL" if trash else "NULL")], []
        if kind == "favorite":
            where.append("favorite=1")
        elif kind != "all":
            where.append("kind=?")
            args.append(kind)
        if q.strip():
            where.append("instr(lower(name), lower(?)) > 0")
            args.append(q.strip()[:200])
        order = {"date": "taken_at DESC, id DESC", "oldest": "taken_at, id", "size": "size DESC, id DESC",
                 "small": "size, id", "name": "name COLLATE NOCASE, id", "added": "added_at DESC, id DESC"}[sort]
        limit = max(1, min(limit, 200))
        with db.connect() as c:
            rows = c.execute(f"""SELECT id,name,size,kind,taken_at,has_thumb,favorite FROM files
                WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ? OFFSET ?""",
                             (*args, limit + 1, max(0, min(offset, INT64)))).fetchall()
        return {"items": [dict(r) for r in rows[:limit]], "more": len(rows) > limit}

    @app.get("/api/collections", dependencies=secured)
    def collections():
        """Các thẻ ở đầu Thư viện: số file và ảnh bìa."""
        sets = {"added": ("1", "added_at DESC, id DESC"), "favorite": ("favorite=1", "taken_at DESC"),
                "video": ("kind='video'", "size DESC"), "file": ("kind='file'", "added_at DESC")}
        out = {}
        with db.connect() as c:
            for key, (cond, order) in sets.items():
                live = f"deleted_at IS NULL AND {cond}"
                n = c.execute(f"SELECT COUNT(*) AS n, COALESCE(SUM(size),0) AS s FROM files WHERE {live}").fetchone()
                cover = c.execute(f"SELECT id FROM files WHERE {live} AND has_thumb=1 ORDER BY {order} LIMIT 1").fetchone()
                out[key] = {"count": n["n"], "size": n["s"], "cover": cover and cover["id"]}
        return out

    @app.get("/api/files/{file_id}/thumb", dependencies=secured)
    def thumb(file_id: int):
        path = thumbs / f"{file_id}.jpg"
        if not path.exists():
            raise HTTPException(404, "Không có ảnh thu nhỏ")
        return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/files/{file_id}/raw", dependencies=secured)
    def raw(file_id: int, download: bool = False):
        with db.connect() as c:
            row = get_file(c, file_id)
        path = library / row["path"]
        if not path.exists():
            raise HTTPException(410, "File không còn trên ổ đĩa máy tính")
        inline = row["kind"] != "file" and not download
        return FileResponse(path, media_type=row["mime"], filename=row["name"],
                            content_disposition_type="inline" if inline else "attachment",
                            headers={"Cache-Control": "private, no-cache"})

    def purge(c, rows) -> int:
        for r in rows:
            try:
                (library / r["path"]).unlink(missing_ok=True)
            except PermissionError:
                raise HTTPException(409, "File đang được mở. Đóng lại rồi thử lại")
            (thumbs / f"{r['id']}.jpg").unlink(missing_ok=True)
            c.execute("DELETE FROM files WHERE id=?", (r["id"],))
            c.commit()
        return len(rows)

    @app.post("/api/trash/empty", dependencies=secured)
    def empty_trash():
        with finish_lock, db.connect() as c:
            return {"count": purge(c, c.execute("SELECT id,path FROM files WHERE deleted_at IS NOT NULL").fetchall())}

    @app.post("/api/files/{action}", dependencies=secured)
    def change_files(action: Literal["trash", "restore", "purge", "favorite", "unfavorite"], body: Ids):
        marks = ",".join("?" * len(body.ids))
        with finish_lock, db.connect() as c:
            if action == "purge":  # chỉ xóa hẳn những gì đã nằm trong thùng rác
                rows = c.execute(f"SELECT id,path FROM files WHERE deleted_at IS NOT NULL AND id IN ({marks})",
                                 body.ids).fetchall()
                return {"count": purge(c, rows)}
            if action in ("favorite", "unfavorite"):
                cur = c.execute(f"UPDATE files SET favorite=? WHERE id IN ({marks})", (int(action == "favorite"), *body.ids))
            elif action == "trash":
                cur = c.execute(f"UPDATE files SET deleted_at=? WHERE deleted_at IS NULL AND id IN ({marks})",
                                (now(), *body.ids))
            else:
                cur = c.execute(f"UPDATE files SET deleted_at=NULL WHERE deleted_at IS NOT NULL AND id IN ({marks})",
                                body.ids)
            return {"count": cur.rowcount}

    # ---- Kiểm tra kho: đọc lại từng file và so với mã đã lưu ----
    def run_check() -> None:
        try:
            with db.connect() as c:
                rows = c.execute("SELECT id,name,path,sha256 FROM files WHERE deleted_at IS NULL").fetchall()
            check["total"] = len(rows)
            for r in rows:
                try:
                    ok = sha256_of(library / r["path"]) == r["sha256"]
                except OSError:
                    ok = False
                if not ok:
                    with db.connect() as c:  # có thể vừa bị xóa trong lúc kiểm tra
                        if c.execute("SELECT 1 FROM files WHERE id=?", (r["id"],)).fetchone():
                            check["bad"].append(r["name"])
                check["done"] += 1
            check["finished_at"] = now()
        finally:
            check["running"] = False

    @app.post("/api/check", dependencies=secured)
    def start_check():
        with check_lock:
            if not check["running"]:
                check.update(running=True, done=0, total=0, bad=[], finished_at=None)
                threading.Thread(target=run_check, daemon=True).start()
        return check

    @app.get("/api/check", dependencies=secured)
    def check_status():
        return check

    # ---- Đổi nơi lưu. Chỉ trình duyệt trên chính máy tính này được đổi ----
    def on_this_computer(request: Request) -> bool:
        client, server = request.client, request.scope.get("server")
        return bool(client) and (client.host in ("127.0.0.1", "::1") or bool(server) and client.host == server[0])

    def local_only(request: Request) -> None:
        if not on_this_computer(request):
            raise HTTPException(403, "Chỉ đổi được nơi lưu trên máy tính đang chạy Kho Nhà")

    @app.get("/api/storage", dependencies=secured)
    def storage_status(request: Request):
        return {**moving, "folder": str(root), "local": on_this_computer(request)}

    @app.post("/api/storage/pick", dependencies=[*secured, Depends(local_only)])
    def pick_storage():
        if not pick_lock.acquire(blocking=False):
            raise HTTPException(409, "Hộp thoại chọn thư mục đang mở sẵn. Tìm nó trên thanh tác vụ")
        try:
            chosen = storage.pick_folder(root.parent)
        except storage.StorageError as e:
            raise HTTPException(500, str(e))
        finally:
            pick_lock.release()
        return {"folder": str(storage.suggest(Path(chosen))) if chosen else ""}

    def run_move(target: Path) -> None:
        nonlocal root, library, thumbs, parts, db
        try:
            with finish_lock:
                old = root
                kept = storage.move_vault(old, target, RESERVE, save_root, moving)
                root, library, thumbs, parts = target, target / "library", target / "thumbs", target / "parts"
                db = app.state.db = Database(target / "kho.db")
                if kept:
                    moving["old_folder"] = str(old)
                else:
                    storage.remove_old_database(old)
        except storage.StorageError as e:
            moving["error"] = str(e)
        except Exception:
            moving["error"] = "Chuyển kho không thành công. Kho cũ vẫn được giữ nguyên"
        finally:
            moving["running"] = False

    @app.post("/api/storage", dependencies=[*secured, Depends(local_only)])
    def change_storage(body: NewFolder):
        with check_lock:
            if moving["running"]:
                raise HTTPException(409, "Kho đang được chuyển")
            if check["running"]:
                raise HTTPException(409, "Đang kiểm tra kho. Chờ xong rồi thử lại")
            try:
                target = storage.check_target(body.folder, root)
            except (storage.StorageError, OSError, ValueError) as e:
                raise HTTPException(400, str(e) if isinstance(e, storage.StorageError) else "Đường dẫn không hợp lệ")
            moving.update(running=True, done=0, total=0, error=None, old_folder=None)
        threading.Thread(target=run_move, args=(target,)).start()
        return {"folder": str(target)}

    @app.get("/api/stats", dependencies=secured)
    def stats():
        with db.connect() as c:
            rows = c.execute("""SELECT CASE WHEN deleted_at IS NULL THEN kind ELSE 'trash' END AS k,
                COUNT(*) AS count, SUM(size) AS size FROM files GROUP BY k""").fetchall()
            devices = c.execute("SELECT COUNT(*) AS n FROM sessions WHERE expires_at>?", (int(time.time()),)).fetchone()["n"]
        kinds = {k: {"count": 0, "size": 0} for k in ("photo", "video", "file", "trash")}
        kinds.update({r["k"]: {"count": r["count"], "size": r["size"]} for r in rows})
        return {"kinds": kinds, "disk_free": shutil.disk_usage(root).free, "folder": str(library), "devices": devices}

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app

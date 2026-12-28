import io
import zlib

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import media
from app.main import create_app

PASSWORD = "mat-khau-thu-nghiem"


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path)
    app.state.db.set_password(PASSWORD)
    with TestClient(app) as c:
        c.root = tmp_path
        yield c


@pytest.fixture
def user(client):
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 200
    return client


def jpeg(color="red", date=None):
    im, buf, exif = Image.new("RGB", (900, 600), color), io.BytesIO(), Image.Exif()
    if date:
        exif[0x0132] = date
    im.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def start(c, name, data):
    return c.post("/api/uploads", json={"name": name, "size": len(data), "modified_ms": 1700000000000}).json()


def upload(c, name, data, crc=None):
    batch = c.post("/api/batches").json()["id"]
    up = start(c, name, data)
    if data:
        assert c.put(f"/api/uploads/{up['id']}?offset=0", content=data).status_code == 200
    return c.post(f"/api/uploads/{up['id']}/finish",
                  json={"crc32": zlib.crc32(data) if crc is None else crc, "batch_id": batch})


def test_everything_needs_login(client):
    for path in ("files", "stats", "batches", "files/1/raw", "files/1/thumb"):
        assert client.get(f"/api/{path}").status_code == 401
    assert client.post("/api/uploads", json={"name": "a", "size": 1, "modified_ms": 0}).status_code == 401
    assert client.put("/api/uploads/x?offset=0", content=b"a").status_code == 401
    assert client.post("/api/files/purge", json={"ids": [1]}).status_code == 401


def test_login_throttle_and_logout(client):
    for _ in range(5):
        assert client.post("/api/login", json={"password": "sai"}).status_code == 401
    assert client.post("/api/login", json={"password": PASSWORD}).status_code == 429


def test_logout(user):
    assert user.get("/api/stats").status_code == 200
    user.post("/api/logout")
    assert user.get("/api/stats").status_code == 401


def test_photo_roundtrip(user):
    data = jpeg(date="2023:05:06 07:08:09")
    r = upload(user, "Đà Lạt.jpg", data).json()
    assert r["duplicate"] is False
    item = user.get("/api/files").json()["items"][0]
    assert (item["taken_at"], item["kind"], item["has_thumb"]) == ("2023-05-06T07:08:09", "photo", 1)
    assert user.get(f"/api/files/{r['id']}/raw").content == data
    part = user.get(f"/api/files/{r['id']}/raw", headers={"Range": "bytes=0-9"})
    assert part.status_code == 206 and part.content == data[:10]
    assert (user.root / "library/2023-05/Đà Lạt.jpg").read_bytes() == data


def test_duplicate_is_kept_once_and_leaves_trash(user):
    data = jpeg()
    a = upload(user, "a.jpg", data).json()
    user.post("/api/files/trash", json={"ids": [a["id"]]})
    b = upload(user, "b.jpg", data).json()
    assert b == {"id": a["id"], "duplicate": True, "size": len(data)}
    assert len(user.get("/api/files").json()["items"]) == 1


def test_missing_original_is_replaced(user):
    data = jpeg()
    upload(user, "a.jpg", data)
    path = next((user.root / "library").rglob("a.jpg"))
    path.unlink()
    assert upload(user, "a.jpg", data).json()["duplicate"] is False
    assert path.read_bytes() == data


def test_corrupt_upload_is_rejected(user):
    assert upload(user, "a.jpg", jpeg(), crc=1).status_code == 422
    assert user.get("/api/files").json()["items"] == []
    assert list((user.root / "parts").iterdir()) == []


def test_resume_and_wrong_offset(user):
    data = b"x" * 1000
    up = start(user, "a.bin", data)
    user.put(f"/api/uploads/{up['id']}?offset=0", content=data[:400])
    assert start(user, "a.bin", data) == {**up, "offset": 400}
    assert user.put(f"/api/uploads/{up['id']}?offset=0", content=data).status_code == 409
    batch = user.post("/api/batches").json()["id"]
    finish = lambda: user.post(f"/api/uploads/{up['id']}/finish", json={"crc32": zlib.crc32(data), "batch_id": batch})
    assert finish().status_code == 409
    assert user.put(f"/api/uploads/{up['id']}?offset=400", content=data[400:] + b"!").status_code == 400
    user.put(f"/api/uploads/{up['id']}?offset=400", content=data[400:])
    assert finish().status_code == 200


def test_same_name_different_content(user):
    upload(user, "a.txt", b"1")
    upload(user, "a.txt", b"22")
    assert sorted(p.name for p in (user.root / "library").rglob("*.txt")) == ["a (2).txt", "a.txt"]


def test_purge_only_from_trash(user):
    fid = upload(user, "a.txt", b"1").json()["id"]
    assert user.post("/api/files/purge", json={"ids": [fid]}).json()["count"] == 0
    user.post("/api/files/trash", json={"ids": [fid]})
    assert user.post("/api/files/restore", json={"ids": [fid]}).json()["count"] == 1
    user.post("/api/files/trash", json={"ids": [fid]})
    assert user.post("/api/files/purge", json={"ids": [fid]}).json()["count"] == 1
    assert not list((user.root / "library").rglob("a.txt"))


def test_html_is_never_inline(user):
    fid = upload(user, "x.html", b"<script>1</script>").json()["id"]
    r = user.get(f"/api/files/{fid}/raw")
    assert r.headers["content-disposition"].startswith("attachment")
    assert r.headers["content-type"] == "application/octet-stream"


def test_path_escape_and_empty_file(user):
    assert upload(user, "../../evil.txt", b"").status_code == 200
    assert not (user.root.parent / "evil.txt").exists()
    assert len(list((user.root / "library").rglob("*evil.txt"))) == 1


@pytest.mark.parametrize("raw,safe", [("CON.txt", "_CON.txt"), ("a:b?.jpg", "a_b_.jpg"), ("...", "khong-ten")])
def test_safe_name(raw, safe):
    assert media.safe_name(raw) == safe


def test_filters(user):
    upload(user, "big.txt", b"x" * 50)
    upload(user, "p.jpg", jpeg())
    names = lambda **k: [i["name"] for i in user.get("/api/files", params=k).json()["items"]]
    assert names(kind="photo") == ["p.jpg"]
    assert names(sort="size") == ["p.jpg", "big.txt"]
    assert names(q="BIG") == ["big.txt"]
    assert user.get("/api/files", params={"limit": 1}).json()["more"] is True

import sqlite3
import time

from fastapi.testclient import TestClient

from app.main import create_app
from tests.test_api import PASSWORD, client, start, upload, user  # noqa: F401


def test_change_password_signs_out_other_devices(user):
    other = TestClient(user.app)
    other.post("/api/login", json={"password": PASSWORD})
    assert user.get("/api/stats").json()["devices"] == 2
    assert user.post("/api/password", json={"current": "sai", "new": "mat-khau-moi"}).status_code == 403
    assert user.post("/api/password", json={"current": PASSWORD, "new": "ngan"}).status_code == 422
    assert user.post("/api/password", json={"current": PASSWORD, "new": "mat-khau-moi"}).status_code == 200
    assert user.get("/api/stats").status_code == 200
    assert other.get("/api/stats").status_code == 401
    assert other.post("/api/login", json={"password": PASSWORD}).status_code == 401
    assert other.post("/api/login", json={"password": "mat-khau-moi"}).status_code == 200


def test_logout_others_keeps_this_device(user):
    other = TestClient(user.app)
    other.post("/api/login", json={"password": PASSWORD})
    assert user.post("/api/logout-others").json()["count"] == 1
    assert other.get("/api/stats").status_code == 401
    assert user.get("/api/stats").status_code == 200


def test_favorites(user):
    a = upload(user, "a.txt", b"1").json()["id"]
    upload(user, "b.txt", b"2")
    user.post("/api/files/favorite", json={"ids": [a]})
    fav = lambda: [i["name"] for i in user.get("/api/files?kind=favorite").json()["items"]]
    assert fav() == ["a.txt"]
    user.post("/api/files/unfavorite", json={"ids": [a]})
    assert fav() == []


def test_empty_trash_only_removes_trash(user):
    a = upload(user, "a.txt", b"1").json()["id"]
    upload(user, "b.txt", b"2")
    user.post("/api/files/trash", json={"ids": [a]})
    assert user.post("/api/trash/empty").json()["count"] == 1
    assert [p.name for p in (user.root / "library").rglob("*.txt")] == ["b.txt"]


def test_cancel_upload_removes_partial(user):
    up = start(user, "a.bin", b"x" * 100)
    user.put(f"/api/uploads/{up['id']}?offset=0", content=b"x" * 40)
    assert user.delete(f"/api/uploads/{up['id']}").status_code == 200
    assert list((user.root / "parts").iterdir()) == []
    assert start(user, "a.bin", b"x" * 100)["offset"] == 0


def run_check(c):
    c.post("/api/check")
    for _ in range(200):
        s = c.get("/api/check").json()
        if not s["running"]:
            return s
        time.sleep(0.02)
    raise AssertionError("check did not finish")


def test_check_finds_damage_and_upload_repairs_it(user):
    upload(user, "tot.txt", b"tot")
    upload(user, "hong.txt", b"12345")
    path = next((user.root / "library").rglob("hong.txt"))
    path.write_bytes(b"1234X")  # cùng kích thước, khác nội dung
    s = run_check(user)
    assert (s["done"], s["bad"]) == (2, ["hong.txt"])
    assert upload(user, "hong.txt", b"12345").json()["duplicate"] is False
    assert path.read_bytes() == b"12345"
    assert run_check(user)["bad"] == []


def test_old_database_is_upgraded(user):
    upload(user, "a.txt", b"1")
    db = sqlite3.connect(user.root / "kho.db")
    db.execute("ALTER TABLE files DROP COLUMN favorite")
    db.commit()
    db.close()
    c = TestClient(create_app(user.root))
    c.post("/api/login", json={"password": PASSWORD})
    assert c.get("/api/files").json()["items"][0]["favorite"] == 0


def test_sorts_and_collections(user):
    for name, data in (("b.txt", b"22"), ("A.txt", b"1"), ("c.txt", b"333")):
        upload(user, name, data)
    names = lambda s: [i["name"] for i in user.get(f"/api/files?sort={s}").json()["items"]]
    assert names("name") == ["A.txt", "b.txt", "c.txt"]
    assert names("size") == ["c.txt", "b.txt", "A.txt"]
    assert names("small") == ["A.txt", "b.txt", "c.txt"]
    assert names("added") == ["c.txt", "A.txt", "b.txt"]
    c = user.get("/api/collections").json()
    assert (c["file"]["count"], c["file"]["size"], c["video"]["count"], c["added"]["cover"]) == (3, 6, 0, None)

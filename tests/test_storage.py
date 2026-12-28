import time

import pytest
from fastapi.testclient import TestClient

from app import storage
from app.main import create_app
from tests.test_api import PASSWORD, jpeg, upload


@pytest.fixture
def vault(tmp_path):
    saved = []
    root = tmp_path / "cu"
    app = create_app(root, saved.append)
    app.state.db.set_password(PASSWORD)
    with TestClient(app, client=("127.0.0.1", 5000)) as c:
        c.post("/api/login", json={"password": PASSWORD})
        c.root, c.saved, c.tmp = root, saved, tmp_path
        yield c


def move(c, folder):
    r = c.post("/api/storage", json={"folder": str(folder)})
    assert r.status_code == 200, r.text
    for _ in range(400):
        s = c.get("/api/storage")
        if s.status_code == 200 and not s.json()["running"]:
            return s.json()
        time.sleep(0.02)
    raise AssertionError("move did not finish")


def assert_works_at(c, folder, data):
    assert c.get("/api/files/1/raw").content == data
    assert c.get("/api/files/1/thumb").status_code == 200
    assert upload(c, "moi.txt", b"moi").status_code == 200
    assert len(list((folder / "library").rglob("moi.txt"))) == 1


def test_same_drive_moves_everything(vault):
    data = jpeg()
    upload(vault, "a.jpg", data)
    new = vault.tmp / "Ảnh mới" / "kho"
    s = move(vault, new)
    assert (s["error"], s["folder"], s["old_folder"]) == (None, str(new), None)
    assert vault.saved == [new]
    assert not vault.root.exists()
    assert_works_at(vault, new, data)
    again = TestClient(create_app(new))
    assert again.post("/api/login", json={"password": PASSWORD}).status_code == 200


def test_other_drive_copies_and_keeps_old(vault, monkeypatch):
    real = storage.move_vault
    monkeypatch.setattr(storage, "move_vault", lambda *a: real(*a, same_drive=False))
    data = jpeg()
    upload(vault, "a.jpg", data)
    new = vault.tmp / "moi"
    s = move(vault, new)
    assert (s["error"], s["old_folder"]) == (None, str(vault.root))
    assert s["done"] == s["total"] > len(data)
    assert next((vault.root / "library").rglob("a.jpg")).read_bytes() == data
    assert_works_at(vault, new, data)


@pytest.mark.parametrize("same_drive", [True, False])
def test_failure_leaves_old_vault_working(vault, monkeypatch, same_drive):
    real = storage.move_vault

    def failing(root, target, reserve, save, state):
        def bad_save(_):
            raise OSError("disk")
        return real(root, target, reserve, bad_save, state, same_drive=same_drive)

    monkeypatch.setattr(storage, "move_vault", failing)
    data = jpeg()
    upload(vault, "a.jpg", data)
    s = move(vault, vault.tmp / "x" / "y")
    assert s["error"] and s["folder"] == str(vault.root)
    assert not (vault.tmp / "x").exists()
    assert_works_at(vault, vault.root, data)


def test_no_space_is_refused(vault, monkeypatch):
    real = storage.move_vault
    monkeypatch.setattr(storage, "move_vault", lambda r, t, _, *a: real(r, t, 2**62, *a, same_drive=False))
    s = move(vault, vault.tmp / "moi")
    assert "không đủ chỗ" in s["error"]


def test_bad_targets_are_refused(vault):
    busy = vault.tmp / "co-file"
    busy.mkdir()
    (busy / "x.txt").write_text("x")
    other = vault.tmp / "kho-khac"
    create_app(other)
    for bad in ("", "tuong-doi", r"\\may\chia-se", vault.root, vault.root / "con", vault.tmp, busy, other):
        assert vault.post("/api/storage", json={"folder": str(bad)}).status_code == 400, bad
    assert (busy / "x.txt").read_text() == "x"


def test_only_this_computer_may_change(vault):
    phone = TestClient(vault.app, client=("192.168.1.20", 5000))
    assert phone.get("/api/storage").status_code == 401
    phone.post("/api/login", json={"password": PASSWORD})
    assert phone.get("/api/storage").json()["local"] is False
    assert phone.post("/api/storage", json={"folder": str(vault.tmp / "moi")}).status_code == 403
    assert phone.post("/api/storage/pick").status_code == 403


def test_picker_suggests_subfolder_when_not_empty(vault, monkeypatch):
    (vault.tmp / "co-file").mkdir()
    (vault.tmp / "co-file" / "x.txt").write_text("x")
    monkeypatch.setattr(storage, "pick_folder", lambda start: str(vault.tmp / "co-file"))
    assert vault.post("/api/storage/pick").json()["folder"] == str(vault.tmp / "co-file" / "KhoNha")
    monkeypatch.setattr(storage, "pick_folder", lambda start: "")
    assert vault.post("/api/storage/pick").json()["folder"] == ""

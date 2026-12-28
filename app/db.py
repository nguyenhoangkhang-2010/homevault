"""SQLite: lược đồ, kết nối, mật khẩu."""
import hashlib
import hmac
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS files (
  id INTEGER PRIMARY KEY,
  sha256 TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  path TEXT NOT NULL UNIQUE,
  size INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('photo','video','file')),
  mime TEXT NOT NULL,
  taken_at TEXT NOT NULL,
  added_at TEXT NOT NULL,
  has_thumb INTEGER NOT NULL DEFAULT 0,
  deleted_at TEXT
);
CREATE INDEX IF NOT EXISTS files_taken ON files (deleted_at, taken_at DESC);
CREATE INDEX IF NOT EXISTS files_size ON files (deleted_at, size DESC);
CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS batch_items (
  batch_id INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
  file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  duplicate INTEGER NOT NULL,
  PRIMARY KEY (batch_id, file_id)
);
CREATE TABLE IF NOT EXISTS uploads (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  size INTEGER NOT NULL,
  modified_ms INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE (name, size, modified_ms)
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            # Kho tạo từ bản cũ chưa có cột này.
            if "favorite" not in {r["name"] for r in c.execute("PRAGMA table_info(files)")}:
                c.execute("ALTER TABLE files ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0")

    @contextmanager
    def connect(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        try:
            with c:
                yield c
        finally:
            c.close()

    def has_password(self) -> bool:
        with self.connect() as c:
            return c.execute("SELECT 1 FROM settings WHERE key='password'").fetchone() is not None

    def set_password(self, password: str) -> None:
        salt = secrets.token_bytes(16)
        value = salt.hex() + ":" + _scrypt(password, salt).hex()
        with self.connect() as c:
            c.execute("INSERT OR REPLACE INTO settings VALUES ('password', ?)", (value,))
            c.execute("DELETE FROM sessions")

    def check_password(self, password: str) -> bool:
        with self.connect() as c:
            row = c.execute("SELECT value FROM settings WHERE key='password'").fetchone()
        if not row:
            return False
        salt, expected = (bytes.fromhex(p) for p in row["value"].split(":"))
        return hmac.compare_digest(_scrypt(password, salt), expected)


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)

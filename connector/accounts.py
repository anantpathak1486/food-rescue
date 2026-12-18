"""The connector's own user table (SQLite). Passwords are hashed with werkzeug (scrypt)."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  role TEXT NOT NULL CHECK (role IN ('BUSINESS','NGO')),
  full_name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  phone TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  account_status TEXT NOT NULL DEFAULT 'ACTIVE',
  profile_json TEXT NOT NULL,
  business_id INTEGER,
  created_at TEXT NOT NULL
);
"""


def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def init(path):
    with connect(path) as con:
        con.executescript(SCHEMA)


def _row(r):
    if r is None:
        return None
    u = dict(r)
    u["profile"] = json.loads(u.pop("profile_json"))
    return u


def by_email(path, email):
    with connect(path) as con:
        return _row(con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone())


def by_id(path, uid):
    with connect(path) as con:
        return _row(con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())


def create(path, d, password_hash, profile, business_id):
    """Insert a user. Raises sqlite3.IntegrityError if the email already exists."""
    with connect(path) as con:
        cur = con.execute(
            "INSERT INTO users (role, full_name, email, phone, password_hash, profile_json, business_id, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (d["role"], d["full_name"], d["email"], d["phone"], password_hash, json.dumps(profile),
             business_id, datetime.now(timezone.utc).isoformat()))
        return cur.lastrowid


def public(u):
    """What the browser may see about a user."""
    return {"role": u["role"], "full_name": u["full_name"], "email": u["email"], "phone": u["phone"],
            "profile": u["profile"], "business_id": u["business_id"]}

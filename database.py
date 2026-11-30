"""SQLite storage for the local demo."""

import sqlite3

from flask import current_app, g
from werkzeug.security import generate_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    nic_enc BLOB,
    tin_enc BLOB,
    role TEXT NOT NULL CHECK (role IN ('user', 'admin'))
);
CREATE TABLE IF NOT EXISTS assessments (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    label TEXT NOT NULL,
    result TEXT NOT NULL,
    explanation TEXT NOT NULL DEFAULT '',
    answer TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS assessments_owner ON assessments(user_id, id);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL,
    object_id INTEGER
);
CREATE INDEX IF NOT EXISTS audit_owner ON audit_log(user_id, id);
CREATE TABLE IF NOT EXISTS ai_trace (
    user_id INTEGER PRIMARY KEY REFERENCES users(id),
    audit_id INTEGER NOT NULL REFERENCES audit_log(id),
    original_enc BLOB,
    payload TEXT NOT NULL,
    delivery TEXT NOT NULL
);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def initialize(app):
    app.teardown_appcontext(close_db)
    with app.app_context():
        get_db().executescript(SCHEMA)


def create_user(db, email, password, full_name, nic="", tin="", role="user"):
    cipher = current_app.extensions["fernet"]
    return db.execute(
        """INSERT INTO users (email, password_hash, full_name, nic_enc, tin_enc, role)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (email, generate_password_hash(password, method="scrypt"), full_name,
         cipher.encrypt(nic.encode()) if nic else None,
         cipher.encrypt(tin.encode()) if tin else None, role),
    ).lastrowid


def audit(db, action, user_id, object_id=None):
    return db.execute(
        "INSERT INTO audit_log (user_id, action, object_id) VALUES (?, ?, ?)",
        (user_id, action, object_id),
    ).lastrowid

import os
import secrets
import sqlite3
from datetime import datetime

DB_PATH = os.environ.get(
    "MAT_DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db"),
)


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            email TEXT DEFAULT '',
            role TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS meetings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            meeting_date TEXT NOT NULL,
            organizer TEXT DEFAULT '',
            participants TEXT DEFAULT '',
            audio_filename TEXT DEFAULT '',
            duration_seconds INTEGER DEFAULT 0,
            transcript TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS action_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            owner_name TEXT NOT NULL DEFAULT 'Unassigned',
            owner_email TEXT DEFAULT '',
            due_date TEXT DEFAULT '',
            priority TEXT NOT NULL DEFAULT 'medium',
            source_quote TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending_confirmation',
            confirm_token TEXT NOT NULL UNIQUE,
            owner_response TEXT DEFAULT '',
            proposed_due_date TEXT DEFAULT '',
            confirmed_at TEXT DEFAULT '',
            completed_at TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action_item_id INTEGER NOT NULL,
            actor TEXT NOT NULL,
            event TEXT NOT NULL,
            message TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (action_item_id) REFERENCES action_items(id) ON DELETE CASCADE
        );
        """
    )
    conn.commit()
    conn.close()


def new_token():
    return secrets.token_urlsafe(12)


def add_log(conn, action_item_id, actor, event, message=""):
    conn.execute(
        """
        INSERT INTO activity_logs (action_item_id, actor, event, message, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (action_item_id, actor, event, message, now_text()),
    )


def find_member_email(conn, owner_name):
    if not owner_name:
        return ""
    row = conn.execute(
        "SELECT email FROM members WHERE LOWER(name) = LOWER(?)",
        (owner_name.strip(),),
    ).fetchone()
    return row["email"] if row else ""

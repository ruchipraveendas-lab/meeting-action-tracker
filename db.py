import os
import secrets
import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash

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
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'host',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            aliases TEXT DEFAULT '',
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
            language TEXT DEFAULT 'auto',
            audio_filename TEXT DEFAULT '',
            transcript_filename TEXT DEFAULT '',
            duration_seconds INTEGER DEFAULT 0,
            transcript TEXT DEFAULT '',
            summary TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            processing_status TEXT NOT NULL DEFAULT 'completed',
            processing_error TEXT DEFAULT '',
            extraction_engine TEXT DEFAULT 'rule-based',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS meeting_steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id INTEGER NOT NULL,
            step_name TEXT NOT NULL,
            status TEXT NOT NULL,
            detail TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id INTEGER NOT NULL,
            decision_text TEXT NOT NULL,
            source_timestamp TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS action_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            owner_name TEXT NOT NULL DEFAULT 'Unassigned',
            owner_email TEXT DEFAULT '',
            ambiguous_owner INTEGER NOT NULL DEFAULT 0,
            ambiguous_reason TEXT DEFAULT '',
            due_date TEXT DEFAULT '',
            priority TEXT NOT NULL DEFAULT 'medium',
            source_quote TEXT DEFAULT '',
            source_timestamp TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending_confirmation',
            confirm_token TEXT NOT NULL UNIQUE,
            owner_response TEXT DEFAULT '',
            proposed_due_date TEXT DEFAULT '',
            reminder_count INTEGER NOT NULL DEFAULT 0,
            last_reminded_at TEXT DEFAULT '',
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

        CREATE TABLE IF NOT EXISTS email_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action_item_id INTEGER,
            recipient TEXT NOT NULL,
            subject TEXT NOT NULL,
            email_type TEXT NOT NULL,
            status TEXT NOT NULL,
            detail TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (action_item_id) REFERENCES action_items(id) ON DELETE SET NULL
        );
        """
    )

    ensure_column(conn, "members", "aliases", "TEXT DEFAULT ''")
    ensure_column(conn, "meetings", "language", "TEXT DEFAULT 'auto'")
    ensure_column(conn, "meetings", "transcript_filename", "TEXT DEFAULT ''")
    ensure_column(conn, "meetings", "summary", "TEXT DEFAULT ''")
    ensure_column(conn, "meetings", "processing_status", "TEXT NOT NULL DEFAULT 'completed'")
    ensure_column(conn, "meetings", "processing_error", "TEXT DEFAULT ''")
    ensure_column(conn, "meetings", "extraction_engine", "TEXT DEFAULT 'rule-based'")
    ensure_column(conn, "action_items", "ambiguous_owner", "INTEGER NOT NULL DEFAULT 0")
    ensure_column(conn, "action_items", "ambiguous_reason", "TEXT DEFAULT ''")
    ensure_column(conn, "action_items", "source_timestamp", "TEXT DEFAULT ''")
    ensure_column(conn, "action_items", "reminder_count", "INTEGER NOT NULL DEFAULT 0")
    ensure_column(conn, "action_items", "last_reminded_at", "TEXT DEFAULT ''")

    user_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    env_password = os.environ.get("DEFAULT_ADMIN_PASSWORD", "").strip()
    if user_count == 0 and env_password:
        default_email = os.environ.get("DEFAULT_ADMIN_EMAIL", "admin@cehpoint.local").strip().lower()
        conn.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, 'admin', ?)",
            ("Admin Host", default_email, generate_password_hash(env_password, method="pbkdf2:sha256"), now_text()),
        )

    conn.commit()
    conn.close()


def ensure_column(conn, table, column, definition):
    cols = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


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


def add_step(conn, meeting_id, step_name, status, detail=""):
    conn.execute(
        """
        INSERT INTO meeting_steps (meeting_id, step_name, status, detail, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (meeting_id, step_name, status, detail, now_text()),
    )


def find_member_email(conn, owner_name):
    if not owner_name:
        return ""
    target = owner_name.strip().lower()
    rows = conn.execute("SELECT name, aliases, email FROM members").fetchall()
    for row in rows:
        if row["name"].lower() == target:
            return row["email"]
        aliases = [a.strip().lower() for a in (row["aliases"] or "").split(",") if a.strip()]
        if target in aliases:
            return row["email"]
    return ""

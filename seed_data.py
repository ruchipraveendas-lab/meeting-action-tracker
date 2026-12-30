import json
import os

from db import add_log, add_step, get_db, new_token, now_text
from extractor import extract_meeting_data

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLE_DIR = os.path.join(BASE_DIR, "sample_meetings")

DEFAULT_MEMBERS = [
    ("Ananya Gupta", "Ananya", "ananya@cehpoint.local", "Project Manager"),
    ("Priya Nair", "Priya", "priya@cehpoint.local", "QA Lead"),
    ("Aman Verma", "Aman", "aman@cehpoint.local", "DevOps Engineer"),
    ("Sneha Rao", "Sneha", "sneha@cehpoint.local", "UI/UX Designer"),
    ("Vikram Joshi", "Vikram", "vikram@cehpoint.local", "Security Engineer"),
    ("Rahul Sharma", "Rahul S", "rahul.sharma@cehpoint.local", "Backend Developer"),
    ("Rahul Patel", "Rahul P", "rahul.patel@cehpoint.local", "Frontend Developer"),
]


def load_sample_data():
    conn = get_db()
    for name, aliases, email, role in DEFAULT_MEMBERS:
        conn.execute(
            """
            INSERT OR IGNORE INTO members (name, aliases, email, role, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, aliases, email, role, now_text()),
        )

    members = conn.execute("SELECT name, aliases, email FROM members ORDER BY name").fetchall()
    expected_path = os.path.join(SAMPLE_DIR, "expected_items.json")
    with open(expected_path, "r", encoding="utf-8") as f:
        spec = json.load(f)

    inserted_meetings = 0
    for entry in spec["meetings"]:
        exists = conn.execute(
            "SELECT id FROM meetings WHERE title = ?",
            (entry["title"],),
        ).fetchone()
        if exists:
            continue

        transcript_path = os.path.join(SAMPLE_DIR, entry["file"])
        with open(transcript_path, "r", encoding="utf-8") as tf:
            transcript = tf.read().strip()

        result = extract_meeting_data(transcript, entry["meeting_date"], members)
        ts = now_text()
        cur = conn.execute(
            """
            INSERT INTO meetings (
                title, meeting_date, organizer, participants, language,
                transcript_filename, duration_seconds, transcript, summary,
                notes, processing_status, extraction_engine, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?)
            """,
            (
                entry["title"],
                entry["meeting_date"],
                entry["organizer"],
                entry["participants"],
                entry.get("language", "auto"),
                entry["file"],
                310,
                transcript,
                result["summary"],
                "Seeded sample meeting for evaluation and walkthrough.",
                result["engine"],
                ts,
            ),
        )
        meeting_id = cur.lastrowid
        add_step(conn, meeting_id, "Input loaded", "completed", f"Loaded transcript {entry['file']}.")
        add_step(conn, meeting_id, "Extraction", "completed", f"Engine: {result['engine']}.")

        for dec in result["decisions"]:
            conn.execute(
                "INSERT INTO decisions (meeting_id, decision_text, source_timestamp, created_at) VALUES (?, ?, ?, ?)",
                (meeting_id, dec["text"], dec["timestamp"], ts),
            )

        for item in result["action_items"]:
            acur = conn.execute(
                """
                INSERT INTO action_items (
                    meeting_id, title, owner_name, owner_email, ambiguous_owner,
                    ambiguous_reason, due_date, priority, source_quote, source_timestamp,
                    status, confirm_token, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_confirmation', ?, ?, ?)
                """,
                (
                    meeting_id,
                    item["title"],
                    item["owner_name"],
                    item["owner_email"],
                    1 if item["ambiguous_owner"] else 0,
                    item["ambiguous_reason"],
                    item["due_date"],
                    item["priority"],
                    item["source_quote"],
                    item["source_timestamp"],
                    new_token(),
                    ts,
                    ts,
                ),
            )
            add_log(
                conn,
                acur.lastrowid,
                entry["organizer"],
                "extracted",
                f"Extracted from sample transcript and assigned to {item['owner_name']}.",
            )

        add_step(
            conn,
            meeting_id,
            "Owner matching",
            "completed",
            f"Matched {len(result['action_items'])} item(s) against team directory.",
        )
        inserted_meetings += 1

    conn.commit()
    conn.close()
    return inserted_meetings

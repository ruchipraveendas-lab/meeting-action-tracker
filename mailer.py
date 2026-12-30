import os
import smtplib
from email.message import EmailMessage

from db import now_text


def get_smtp_config():
    return {
        "host": os.environ.get("SMTP_HOST", "127.0.0.1"),
        "port": int(os.environ.get("SMTP_PORT", "1025")),
        "sender": os.environ.get("SMTP_FROM", "meettrack@cehpoint.local"),
        "mailpit_url": os.environ.get("MAILPIT_URL", "http://localhost:8025"),
    }


def send_email(conn, action_item_id, recipient, subject, body, email_type):
    cfg = get_smtp_config()
    if not recipient:
        conn.execute(
            """
            INSERT INTO email_logs (action_item_id, recipient, subject, email_type, status, detail, created_at)
            VALUES (?, ?, ?, ?, 'skipped', 'Owner email address is missing.', ?)
            """,
            (action_item_id, "(missing)", subject, email_type, now_text()),
        )
        return False, "Owner email address is missing."

    msg = EmailMessage()
    msg["From"] = cfg["sender"]
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=5) as server:
            server.send_message(msg)
        conn.execute(
            """
            INSERT INTO email_logs (action_item_id, recipient, subject, email_type, status, detail, created_at)
            VALUES (?, ?, ?, ?, 'sent', ?, ?)
            """,
            (action_item_id, recipient, subject, email_type, f"Sent via {cfg['host']}:{cfg['port']}", now_text()),
        )
        return True, "Sent"
    except Exception as exc:
        detail = f"SMTP unreachable ({cfg['host']}:{cfg['port']}): {exc}"
        conn.execute(
            """
            INSERT INTO email_logs (action_item_id, recipient, subject, email_type, status, detail, created_at)
            VALUES (?, ?, ?, ?, 'failed', ?, ?)
            """,
            (action_item_id, recipient, subject, email_type, detail, now_text()),
        )
        return False, detail


def send_confirmation_email(conn, item, meeting_title, confirm_url):
    subject = f"[MeetTrack] Please confirm your action item: {item['title']}"
    body = (
        f"Hi {item['owner_name']},\n\n"
        f"An action item was assigned to you from the meeting '{meeting_title}':\n\n"
        f"Task: {item['title']}\n"
        f"Due Date: {item['due_date'] or 'Not set'}\n"
        f"Priority: {item['priority']}\n"
    )
    if item["source_quote"]:
        ts = f" [{item['source_timestamp']}]" if item["source_timestamp"] else ""
        body += f"Transcript Quote{ts}: \"{item['source_quote']}\"\n"
    body += (
        f"\nPlease accept, edit, or reject this task here:\n{confirm_url}\n\n"
        f"Thanks,\nMeetTrack"
    )
    return send_email(conn, item["id"], item["owner_email"], subject, body, "confirmation")


def send_overdue_reminder(conn, item, meeting_title, confirm_url):
    subject = f"[MeetTrack Reminder] Overdue action item: {item['title']}"
    body = (
        f"Hi {item['owner_name']},\n\n"
        f"This is a reminder that your action item from '{meeting_title}' is overdue:\n\n"
        f"Task: {item['title']}\n"
        f"Due Date: {item['due_date']}\n"
        f"Current Status: {item['status'].replace('_', ' ')}\n\n"
        f"Please update or confirm it here:\n{confirm_url}\n\n"
        f"Thanks,\nMeetTrack"
    )
    return send_email(conn, item["id"], item["owner_email"], subject, body, "reminder")

import io
import os
import tempfile
import unittest
from unittest.mock import patch

import db
import evaluate_accuracy
import extractor
import mailer
import seed_data
import transcriber


class MeetTrackV1Tests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        db.DB_PATH = self.db_path
        os.environ["MAT_DB_PATH"] = self.db_path
        os.environ["SEED_SAMPLES"] = "false"
        os.environ.pop("DEFAULT_ADMIN_PASSWORD", None)

        import app as app_module

        self.app_module = app_module
        self.app_module.app.config["TESTING"] = True
        self.app_module.app.config["UPLOAD_FOLDER"] = self.tmpdir.name
        db.init_db()
        self.client = self.app_module.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def login(self):
        self.client.post(
            "/setup",
            data={
                "name": "Test Admin",
                "email": "admin@cehpoint.local",
                "password": "StrongTestPassword123",
            },
            follow_redirects=True,
        )
        return self.client.post(
            "/login",
            data={"email": "admin@cehpoint.local", "password": "StrongTestPassword123"},
            follow_redirects=True,
        )

    def test_hinglish_and_english_date_parsing(self):
        base = extractor.parse_base_date("2026-12-21")
        self.assertEqual(extractor.detect_due_date("Please send today", base), "2026-12-21")
        self.assertEqual(extractor.detect_due_date("Aaj hi complete karna", base), "2026-12-21")
        self.assertEqual(extractor.detect_due_date("Send tomorrow morning", base), "2026-12-22")
        self.assertEqual(extractor.detect_due_date("Kal tak bhej dena", base), "2026-12-22")
        self.assertEqual(extractor.detect_due_date("Parso review karenge", base), "2026-12-23")
        self.assertEqual(extractor.detect_due_date("Shukrawar tak finish karo", base), "2026-12-25")
        self.assertEqual(extractor.detect_due_date("By Dec 30", base), "2026-12-30")
        self.assertEqual(extractor.detect_due_date("Deadline 2027-01-05", base), "2027-01-05")

    def test_extraction_format_and_ambiguity_flag(self):
        members = [
            {"name": "Rahul Sharma", "aliases": "Rahul S", "email": "rs@example.com"},
            {"name": "Rahul Patel", "aliases": "Rahul P", "email": "rp@example.com"},
            {"name": "Priya Nair", "aliases": "Priya", "email": "p@example.com"},
        ]
        transcript = (
            "[00:12] Priya: We decided to launch v2 on Friday.\n"
            "[01:05] Rahul will fix the export bug by 2026-12-28.\n"
            "[01:40] Priya ko QA checklist finalize karni hai by 2026-12-29."
        )
        data = extractor.extract_meeting_data(transcript, "2026-12-21", members)
        self.assertTrue(data["summary"])
        self.assertEqual(len(data["decisions"]), 1)
        self.assertEqual(data["decisions"][0]["timestamp"], "00:12")
        self.assertEqual(len(data["action_items"]), 2)

        rahul_item = data["action_items"][0]
        self.assertTrue(rahul_item["ambiguous_owner"])
        self.assertEqual(rahul_item["source_timestamp"], "01:05")
        self.assertIn("Rahul will fix", rahul_item["source_quote"])

        priya_item = data["action_items"][1]
        self.assertFalse(priya_item["ambiguous_owner"])
        self.assertEqual(priya_item["owner_name"], "Priya Nair")
        self.assertEqual(priya_item["due_date"], "2026-12-29")

    def test_five_sample_meetings_meet_80_percent_accuracy(self):
        self.assertTrue(evaluate_accuracy.evaluate())

    def test_auth_required_but_confirm_link_works(self):
        first = self.client.get("/")
        self.assertEqual(first.status_code, 302)
        self.assertIn("/setup", first.headers["Location"])

        self.login()
        after_setup = self.client.get("/setup")
        self.assertEqual(after_setup.status_code, 302)
        self.assertIn("/login", after_setup.headers["Location"])

        self.client.post("/logout")
        res = self.client.get("/")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/login", res.headers["Location"])

        seed_data.load_sample_data()
        conn = db.get_db()
        token = conn.execute("SELECT confirm_token FROM action_items LIMIT 1").fetchone()["confirm_token"]
        conn.close()

        confirm_res = self.client.get(f"/confirm/{token}")
        self.assertEqual(confirm_res.status_code, 200)

    def test_messy_transcript_regression(self):
        members = [
            {"name": "Priya Nair", "aliases": "Priya", "email": "priya@example.com"},
            {"name": "Rahul Sharma", "aliases": "Rahul S", "email": "rs@example.com"},
            {"name": "Rahul Patel", "aliases": "Rahul P", "email": "rp@example.com"},
        ]
        transcript = (
            "Priya, send the revised timeline to the client by Friday.\n"
            "Priya: Sure, will do.\n"
            "Someone will update the FAQ page later.\n"
            "Rahul, can you review the API docs tomorrow?\n"
            "Hey Priya, ok thanks!\n"
        )
        items = extractor.extract_meeting_data(transcript, "2026-12-21", members)["action_items"]
        titles = [i["title"].lower() for i in items]
        owners = [i["owner_name"] for i in items]

        self.assertNotIn("Someone", owners)
        self.assertFalse(any("sure, will do" in t for t in titles))
        self.assertTrue(any("revised timeline" in i["title"].lower() and i["owner_name"] == "Priya Nair" and i["due_date"] == "2026-12-25" for i in items))
        self.assertTrue(any("faq page" in i["title"].lower() and i["owner_name"] == "Unassigned" and i["ambiguous_owner"] for i in items))
        self.assertTrue(any("api docs" in i["title"].lower() and i["owner_name"] == "Rahul" and i["ambiguous_owner"] for i in items))

    def test_owner_edit_keeps_history_and_overdue_reminder_sends_email(self):
        self.login()
        seed_data.load_sample_data()

        conn = db.get_db()
        overdue = conn.execute(
            "SELECT * FROM action_items WHERE due_date < '2026-12-25' AND owner_email != '' LIMIT 1"
        ).fetchone()
        conn.close()
        self.assertIsNotNone(overdue)
        self.assertEqual(overdue["status"], "pending_confirmation")

        token = overdue["confirm_token"]
        old_title = overdue["title"]
        new_title = old_title + " (with unit tests)"
        res = self.client.post(
            f"/confirm/{token}",
            data={
                "decision": "confirm",
                "edited_title": new_title,
                "proposed_due_date": "2026-12-22",
                "owner_response": "Accepted and updated scope",
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Confirmed", res.data)

        conn = db.get_db()
        logs = conn.execute(
            "SELECT message FROM activity_logs WHERE action_item_id = ? ORDER BY id DESC",
            (overdue["id"],),
        ).fetchall()
        conn.close()
        self.assertTrue(any(old_title in row["message"] and new_title in row["message"] for row in logs))

        sent_messages = []

        class FakeSMTP:
            def __init__(self, host, port, timeout=5):
                self.host = host
                self.port = port

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def send_message(self, msg):
                sent_messages.append(msg)

        with patch.object(mailer.smtplib, "SMTP", FakeSMTP):
            rem_res = self.client.post("/reminders/send-overdue")
            self.assertEqual(rem_res.status_code, 200)
            payload = rem_res.get_json()
            self.assertGreater(payload["sent"], 0)
            self.assertGreater(len(sent_messages), 0)
            self.assertIn("Overdue action item", sent_messages[0]["Subject"])

        overdue_page = self.client.get("/actions?view=overdue")
        self.assertEqual(overdue_page.status_code, 200)
        self.assertIn(b"Overdue", overdue_page.data)

        minutes_page = self.client.get(f"/meetings/{overdue['meeting_id']}/minutes")
        self.assertEqual(minutes_page.status_code, 200)
        self.assertIn(b"Meeting Minutes", minutes_page.data)

        csv_res = self.client.get("/actions/export.csv")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn(b"Ambiguous Owner", csv_res.data)

        search_res = self.client.get("/?q=Hinglish")
        self.assertEqual(search_res.status_code, 200)
        self.assertIn(b"Sprint Review", search_res.data)

    def test_transcript_upload_and_corrupt_audio_error(self):
        self.login()
        vtt = b"WEBVTT\n\n00:01:10.000 --> 00:01:15.000\nPriya will send the report by 2026-12-30.\n"
        res = self.client.post(
            "/meetings",
            data={
                "title": "VTT Upload Test",
                "meeting_date": "2026-12-25",
                "transcript_file": (io.BytesIO(vtt), "call.vtt"),
                "send_emails": "false",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["extracted_count"], 1)

        corrupt_path = os.path.join(self.tmpdir.name, "bad.wav")
        with open(corrupt_path, "wb") as f:
            f.write(b"not-a-real-wav-file")
        with self.assertRaises(ValueError):
            transcriber.check_audio_file(corrupt_path)

        bad_ext = self.client.post(
            "/meetings",
            data={"title": "Bad File", "audio": (io.BytesIO(b"abc"), "virus.exe")},
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_ext.status_code, 400)

    def test_migrates_old_v0_database_and_login_works(self):
        old_db = os.path.join(self.tmpdir.name, "old_v0.db")
        db.DB_PATH = old_db
        conn = db.get_db()
        conn.executescript(
            """
            CREATE TABLE members (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, email TEXT DEFAULT '', role TEXT DEFAULT '', created_at TEXT NOT NULL);
            CREATE TABLE meetings (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, meeting_date TEXT NOT NULL, organizer TEXT DEFAULT '', participants TEXT DEFAULT '', audio_filename TEXT DEFAULT '', duration_seconds INTEGER DEFAULT 0, transcript TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT NOT NULL);
            CREATE TABLE action_items (id INTEGER PRIMARY KEY AUTOINCREMENT, meeting_id INTEGER NOT NULL, title TEXT NOT NULL, owner_name TEXT NOT NULL DEFAULT 'Unassigned', owner_email TEXT DEFAULT '', due_date TEXT DEFAULT '', priority TEXT NOT NULL DEFAULT 'medium', source_quote TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'pending_confirmation', confirm_token TEXT NOT NULL UNIQUE, owner_response TEXT DEFAULT '', proposed_due_date TEXT DEFAULT '', confirmed_at TEXT DEFAULT '', completed_at TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            """
        )
        conn.commit()
        conn.close()

        db.init_db()
        res = self.client.post(
            "/setup",
            data={
                "name": "Admin Host",
                "email": "admin@cehpoint.local",
                "password": "StrongTestPassword123",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Meetings", res.data)


if __name__ == "__main__":
    unittest.main()

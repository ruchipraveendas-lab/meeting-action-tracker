import io
import os
import tempfile
import unittest
from datetime import date

import db
import extractor


class MeetTrackTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        db.DB_PATH = self.db_path
        os.environ["MAT_DB_PATH"] = self.db_path

        import app as app_module

        self.app_module = app_module
        self.app_module.app.config["TESTING"] = True
        self.app_module.app.config["UPLOAD_FOLDER"] = self.tmpdir.name
        db.init_db()
        self.client = self.app_module.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_extractor_finds_owners_dates_and_priority(self):
        transcript = (
            "Rahul will fix the login bug by Friday.\n"
            "Priya needs to prepare the test checklist by tomorrow.\n"
            "Action: Aman to deploy staging build today because it is urgent.\n"
            "Can we move the call to next week?"
        )
        items = extractor.extract_action_items(transcript, "2026-12-24", ["Rahul", "Priya", "Aman"])
        self.assertEqual(len(items), 3)

        by_owner = {item["owner_name"]: item for item in items}
        self.assertIn("Rahul", by_owner)
        self.assertEqual(by_owner["Rahul"]["due_date"], "2026-12-25")

        self.assertIn("Priya", by_owner)
        self.assertEqual(by_owner["Priya"]["due_date"], "2026-12-25")

        self.assertIn("Aman", by_owner)
        self.assertEqual(by_owner["Aman"]["due_date"], "2026-12-24")
        self.assertEqual(by_owner["Aman"]["priority"], "high")
        self.assertTrue(by_owner["Aman"]["title"].lower().startswith("deploy"))

    def test_full_meeting_to_owner_confirmation_flow(self):
        res = self.client.post(
            "/members",
            data={"name": "Rahul", "email": "rahul@example.com", "role": "Developer"},
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Rahul", res.data)

        fake_audio = (io.BytesIO(b"RIFF0000WAVE"), "sample.wav")
        res = self.client.post(
            "/meetings",
            data={
                "title": "Sprint Review",
                "meeting_date": date.today().isoformat(),
                "organizer": "Ananya",
                "participants": "Rahul, Priya",
                "transcript": "Rahul will update the docs by tomorrow.",
                "notes": "Quick sync",
                "duration_seconds": "45",
                "auto_extract": "true",
                "audio": fake_audio,
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 200)
        payload = res.get_json()
        self.assertEqual(payload["extracted_count"], 1)

        conn = db.get_db()
        item = conn.execute("SELECT * FROM action_items").fetchone()
        conn.close()
        self.assertIsNotNone(item)
        self.assertEqual(item["owner_name"], "Rahul")
        self.assertEqual(item["owner_email"], "rahul@example.com")
        self.assertEqual(item["status"], "pending_confirmation")

        token = item["confirm_token"]
        confirm_page = self.client.get(f"/confirm/{token}")
        self.assertEqual(confirm_page.status_code, 200)
        self.assertIn(b"Update the docs", confirm_page.data)

        change_res = self.client.post(
            f"/confirm/{token}",
            data={
                "decision": "request_change",
                "owner_response": "Need one extra day",
                "proposed_due_date": "2026-12-30",
            },
        )
        self.assertEqual(change_res.status_code, 200)
        self.assertIn(b"Change Requested", change_res.data)

        confirm_res = self.client.post(
            f"/confirm/{token}",
            data={"decision": "confirm", "owner_response": "Confirmed now"},
        )
        self.assertEqual(confirm_res.status_code, 200)
        self.assertIn(b"Confirmed", confirm_res.data)

        csv_res = self.client.get("/actions/export.csv")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn(b"Sprint Review", csv_res.data)
        self.assertIn(b"confirmed", csv_res.data)

        update_res = self.client.put(
            f"/actions/{item['id']}",
            json={"status": "completed"},
        )
        self.assertEqual(update_res.status_code, 200)

        tracker_page = self.client.get("/actions?status=completed")
        self.assertEqual(tracker_page.status_code, 200)
        self.assertIn(b"Update the docs", tracker_page.data)

    def test_manual_action_and_invalid_token(self):
        res = self.client.post(
            "/meetings",
            data={
                "title": "Design Sync",
                "meeting_date": "2026-12-24",
                "auto_extract": "false",
            },
        )
        meeting_id = res.get_json()["id"]

        add_res = self.client.post(
            f"/meetings/{meeting_id}/actions",
            json={
                "title": "Share final wireframes",
                "owner_name": "Priya",
                "due_date": "2026-12-28",
                "priority": "high",
            },
        )
        self.assertEqual(add_res.status_code, 200)

        missing = self.client.get("/confirm/does-not-exist")
        self.assertEqual(missing.status_code, 404)

    def test_rejects_bad_audio_extension(self):
        bad_file = (io.BytesIO(b"not audio"), "script.exe")
        res = self.client.post(
            "/meetings",
            data={
                "title": "Bad Upload",
                "meeting_date": "2026-12-24",
                "audio": bad_file,
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 400)


if __name__ == "__main__":
    unittest.main()

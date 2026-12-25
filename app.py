import csv
import io
import os
import uuid
from datetime import date
from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from werkzeug.utils import secure_filename

from db import add_log, find_member_email, get_db, init_db, new_token, now_text
from extractor import extract_action_items

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
ALLOWED_AUDIO = {"webm", "wav", "mp3", "m4a", "ogg", "mp4"}
VALID_STATUSES = {
    "pending_confirmation",
    "confirmed",
    "change_requested",
    "declined",
    "completed",
}
VALID_PRIORITIES = {"low", "medium", "high"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
init_db()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_AUDIO


def safe_csv_cell(value):
    text = str(value or "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def get_participants_list(conn, raw_participants):
    names = [p.strip() for p in (raw_participants or "").split(",") if p.strip()]
    members = conn.execute("SELECT name FROM members ORDER BY name").fetchall()
    for m in members:
        if m["name"] not in names:
            names.append(m["name"])
    return names


def count_statuses(items):
    counts = {
        "total": len(items),
        "pending_confirmation": 0,
        "confirmed": 0,
        "change_requested": 0,
        "declined": 0,
        "completed": 0,
    }
    for item in items:
        status = item["status"]
        if status in counts:
            counts[status] += 1
    return counts


@app.route("/")
def index():
    conn = get_db()
    meetings = conn.execute(
        """
        SELECT
            m.*,
            COUNT(a.id) AS total_actions,
            SUM(CASE WHEN a.status = 'confirmed' THEN 1 ELSE 0 END) AS confirmed_count,
            SUM(CASE WHEN a.status = 'pending_confirmation' THEN 1 ELSE 0 END) AS pending_count,
            SUM(CASE WHEN a.status = 'change_requested' THEN 1 ELSE 0 END) AS change_count,
            SUM(CASE WHEN a.status = 'completed' THEN 1 ELSE 0 END) AS completed_count
        FROM meetings m
        LEFT JOIN action_items a ON a.meeting_id = m.id
        GROUP BY m.id
        ORDER BY m.meeting_date DESC, m.id DESC
        """
    ).fetchall()

    all_actions = conn.execute("SELECT status FROM action_items").fetchall()
    stats = count_statuses(all_actions)
    member_count = conn.execute("SELECT COUNT(*) AS c FROM members").fetchone()["c"]
    conn.close()
    return render_template(
        "index.html",
        meetings=meetings,
        stats=stats,
        meeting_count=len(meetings),
        member_count=member_count,
    )


@app.route("/record")
def record_page():
    conn = get_db()
    members = conn.execute("SELECT * FROM members ORDER BY name").fetchall()
    conn.close()
    return render_template(
        "record.html",
        members=members,
        today=date.today().isoformat(),
    )


@app.route("/meetings", methods=["POST"])
def create_meeting():
    title = (request.form.get("title") or "").strip()
    if not title:
        return jsonify({"error": "Meeting title is required."}), 400

    meeting_date = (request.form.get("meeting_date") or date.today().isoformat()).strip()
    organizer = (request.form.get("organizer") or "").strip()
    participants = (request.form.get("participants") or "").strip()
    transcript = (request.form.get("transcript") or "").strip()
    notes = (request.form.get("notes") or "").strip()
    auto_extract = request.form.get("auto_extract", "true") == "true"

    try:
        duration_seconds = max(0, int(request.form.get("duration_seconds") or 0))
    except ValueError:
        duration_seconds = 0

    audio_filename = ""
    audio_file = request.files.get("audio")
    if audio_file and audio_file.filename:
        if not allowed_file(audio_file.filename):
            return jsonify({"error": "Unsupported audio file format."}), 400
        ext = secure_filename(audio_file.filename).rsplit(".", 1)[1].lower()
        audio_filename = f"{uuid.uuid4().hex}.{ext}"
        audio_file.save(os.path.join(app.config["UPLOAD_FOLDER"], audio_filename))

    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO meetings (
            title, meeting_date, organizer, participants,
            audio_filename, duration_seconds, transcript, notes, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            title,
            meeting_date,
            organizer,
            participants,
            audio_filename,
            duration_seconds,
            transcript,
            notes,
            now_text(),
        ),
    )
    meeting_id = cursor.lastrowid

    extracted_count = 0
    if auto_extract and transcript:
        names = get_participants_list(conn, participants)
        extracted = extract_action_items(transcript, meeting_date, names)
        for item in extracted:
            email = find_member_email(conn, item["owner_name"])
            ts = now_text()
            cur = conn.execute(
                """
                INSERT INTO action_items (
                    meeting_id, title, owner_name, owner_email, due_date,
                    priority, source_quote, status, confirm_token, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_confirmation', ?, ?, ?)
                """,
                (
                    meeting_id,
                    item["title"],
                    item["owner_name"],
                    email,
                    item["due_date"],
                    item["priority"],
                    item["source_quote"],
                    new_token(),
                    ts,
                    ts,
                ),
            )
            add_log(
                conn,
                cur.lastrowid,
                organizer or "Host",
                "extracted",
                f"Auto-extracted from transcript and assigned to {item['owner_name']}.",
            )
            extracted_count += 1

    conn.commit()
    conn.close()
    return jsonify(
        {
            "id": meeting_id,
            "extracted_count": extracted_count,
            "redirect_url": url_for("meeting_detail", meeting_id=meeting_id),
        }
    )


@app.route("/meetings/<int:meeting_id>")
def meeting_detail(meeting_id):
    conn = get_db()
    meeting = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        abort(404)

    items = conn.execute(
        "SELECT * FROM action_items WHERE meeting_id = ? ORDER BY id ASC",
        (meeting_id,),
    ).fetchall()
    logs = conn.execute(
        """
        SELECT l.*, a.title AS action_title
        FROM activity_logs l
        JOIN action_items a ON a.id = l.action_item_id
        WHERE a.meeting_id = ?
        ORDER BY l.id DESC
        LIMIT 40
        """,
        (meeting_id,),
    ).fetchall()
    members = conn.execute("SELECT * FROM members ORDER BY name").fetchall()
    conn.close()

    return render_template(
        "meeting.html",
        meeting=meeting,
        items=items,
        stats=count_statuses(items),
        logs=logs,
        members=members,
        base_url=request.host_url.rstrip("/"),
    )


@app.route("/meetings/<int:meeting_id>/transcript", methods=["POST"])
def update_transcript(meeting_id):
    data = request.get_json(silent=True) or {}
    transcript = (data.get("transcript") or "").strip()
    notes = (data.get("notes") or "").strip()

    conn = get_db()
    meeting = conn.execute("SELECT id FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        return jsonify({"error": "Meeting not found."}), 404

    conn.execute(
        "UPDATE meetings SET transcript = ?, notes = ? WHERE id = ?",
        (transcript, notes, meeting_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/meetings/<int:meeting_id>/extract", methods=["POST"])
def re_extract_actions(meeting_id):
    data = request.get_json(silent=True) or {}
    conn = get_db()
    meeting = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        return jsonify({"error": "Meeting not found."}), 404

    transcript = (data.get("transcript") if "transcript" in data else meeting["transcript"]) or ""
    transcript = transcript.strip()
    if not transcript:
        conn.close()
        return jsonify({"error": "Transcript is empty."}), 400

    conn.execute("UPDATE meetings SET transcript = ? WHERE id = ?", (transcript, meeting_id))
    existing = conn.execute(
        "SELECT LOWER(title) AS t FROM action_items WHERE meeting_id = ?",
        (meeting_id,),
    ).fetchall()
    existing_titles = {row["t"] for row in existing}

    names = get_participants_list(conn, meeting["participants"])
    extracted = extract_action_items(transcript, meeting["meeting_date"], names)
    added = 0
    for item in extracted:
        if item["title"].lower() in existing_titles:
            continue
        email = find_member_email(conn, item["owner_name"])
        ts = now_text()
        cur = conn.execute(
            """
            INSERT INTO action_items (
                meeting_id, title, owner_name, owner_email, due_date,
                priority, source_quote, status, confirm_token, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_confirmation', ?, ?, ?)
            """,
            (
                meeting_id,
                item["title"],
                item["owner_name"],
                email,
                item["due_date"],
                item["priority"],
                item["source_quote"],
                new_token(),
                ts,
                ts,
            ),
        )
        add_log(
            conn,
            cur.lastrowid,
            meeting["organizer"] or "Host",
            "extracted",
            f"Extracted from transcript and assigned to {item['owner_name']}.",
        )
        added += 1

    conn.commit()
    conn.close()
    return jsonify({"ok": True, "added": added})


@app.route("/meetings/<int:meeting_id>/delete", methods=["POST"])
def delete_meeting(meeting_id):
    conn = get_db()
    meeting = conn.execute("SELECT audio_filename FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        abort(404)

    audio_filename = meeting["audio_filename"]
    conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
    conn.commit()
    conn.close()

    if audio_filename:
        path = os.path.join(app.config["UPLOAD_FOLDER"], os.path.basename(audio_filename))
        if os.path.exists(path):
            os.remove(path)

    return redirect(url_for("index"))


@app.route("/meetings/<int:meeting_id>/actions", methods=["POST"])
def add_action_item(meeting_id):
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify({"error": "Action item title is required."}), 400

    owner_name = (data.get("owner_name") or "Unassigned").strip() or "Unassigned"
    due_date = (data.get("due_date") or "").strip()
    priority = (data.get("priority") or "medium").strip().lower()
    if priority not in VALID_PRIORITIES:
        priority = "medium"
    source_quote = (data.get("source_quote") or "").strip()

    conn = get_db()
    meeting = conn.execute("SELECT id, organizer FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        return jsonify({"error": "Meeting not found."}), 404

    owner_email = (data.get("owner_email") or find_member_email(conn, owner_name)).strip()
    ts = now_text()
    cur = conn.execute(
        """
        INSERT INTO action_items (
            meeting_id, title, owner_name, owner_email, due_date,
            priority, source_quote, status, confirm_token, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_confirmation', ?, ?, ?)
        """,
        (
            meeting_id,
            title,
            owner_name,
            owner_email,
            due_date,
            priority,
            source_quote,
            new_token(),
            ts,
            ts,
        ),
    )
    add_log(
        conn,
        cur.lastrowid,
        meeting["organizer"] or "Host",
        "created",
        f"Added manually and assigned to {owner_name}.",
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": cur.lastrowid})


@app.route("/actions/<int:action_id>", methods=["PUT"])
def update_action_item(action_id):
    data = request.get_json(silent=True) or {}
    conn = get_db()
    item = conn.execute("SELECT * FROM action_items WHERE id = ?", (action_id,)).fetchone()
    if not item:
        conn.close()
        return jsonify({"error": "Action item not found."}), 404

    title = (data.get("title", item["title"]) or "").strip()
    if not title:
        conn.close()
        return jsonify({"error": "Title cannot be empty."}), 400

    owner_name = (data.get("owner_name", item["owner_name"]) or "Unassigned").strip() or "Unassigned"
    due_date = (data.get("due_date", item["due_date"]) or "").strip()
    priority = (data.get("priority", item["priority"]) or "medium").strip().lower()
    if priority not in VALID_PRIORITIES:
        priority = item["priority"]

    owner_email = data.get("owner_email")
    if owner_email is None:
        owner_email = find_member_email(conn, owner_name) if owner_name != item["owner_name"] else item["owner_email"]
    owner_email = (owner_email or "").strip()

    status = (data.get("status", item["status"]) or item["status"]).strip()
    if status not in VALID_STATUSES:
        conn.close()
        return jsonify({"error": "Invalid status."}), 400

    reset_confirmation = bool(data.get("reset_confirmation"))
    if reset_confirmation:
        status = "pending_confirmation"

    ts = now_text()
    completed_at = item["completed_at"]
    confirmed_at = item["confirmed_at"]
    owner_response = item["owner_response"]
    proposed_due_date = item["proposed_due_date"]

    if status == "completed" and not completed_at:
        completed_at = ts
    elif status != "completed":
        completed_at = ""

    if reset_confirmation:
        confirmed_at = ""
        owner_response = ""
        proposed_due_date = ""

    conn.execute(
        """
        UPDATE action_items
        SET title = ?, owner_name = ?, owner_email = ?, due_date = ?,
            priority = ?, status = ?, owner_response = ?, proposed_due_date = ?,
            confirmed_at = ?, completed_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            title,
            owner_name,
            owner_email,
            due_date,
            priority,
            status,
            owner_response,
            proposed_due_date,
            confirmed_at,
            completed_at,
            ts,
            action_id,
        ),
    )

    if reset_confirmation:
        add_log(conn, action_id, "Host", "reopened", "Updated task and requested owner confirmation again.")
    elif status != item["status"]:
        add_log(conn, action_id, "Host", f"status:{status}", f"Marked as {status.replace('_', ' ')}.")
    else:
        add_log(conn, action_id, "Host", "updated", "Updated task details.")

    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/actions/<int:action_id>", methods=["DELETE"])
def delete_action_item(action_id):
    conn = get_db()
    conn.execute("DELETE FROM action_items WHERE id = ?", (action_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/actions")
def all_actions_page():
    status_filter = (request.args.get("status") or "").strip()
    owner_filter = (request.args.get("owner") or "").strip()

    conn = get_db()
    all_rows = conn.execute("SELECT status, owner_name FROM action_items").fetchall()
    stats = count_statuses(all_rows)
    owners = sorted({row["owner_name"] for row in all_rows if row["owner_name"]})

    query = """
        SELECT a.*, m.title AS meeting_title, m.meeting_date
        FROM action_items a
        JOIN meetings m ON m.id = a.meeting_id
        WHERE 1=1
    """
    params = []
    if status_filter in VALID_STATUSES:
        query += " AND a.status = ?"
        params.append(status_filter)
    if owner_filter:
        query += " AND a.owner_name = ?"
        params.append(owner_filter)
    query += " ORDER BY CASE WHEN a.due_date = '' THEN 1 ELSE 0 END, a.due_date ASC, a.id DESC"

    items = conn.execute(query, params).fetchall()
    conn.close()

    return render_template(
        "actions.html",
        items=items,
        stats=stats,
        owners=owners,
        status_filter=status_filter,
        owner_filter=owner_filter,
        base_url=request.host_url.rstrip("/"),
    )


@app.route("/actions/export.csv")
def export_actions_csv():
    conn = get_db()
    meeting_id = request.args.get("meeting_id")
    if meeting_id:
        rows = conn.execute(
            """
            SELECT a.*, m.title AS meeting_title, m.meeting_date
            FROM action_items a
            JOIN meetings m ON m.id = a.meeting_id
            WHERE a.meeting_id = ?
            ORDER BY a.id ASC
            """,
            (meeting_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT a.*, m.title AS meeting_title, m.meeting_date
            FROM action_items a
            JOIN meetings m ON m.id = a.meeting_id
            ORDER BY m.meeting_date DESC, a.id ASC
            """
        ).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Meeting",
            "Meeting Date",
            "Action Item",
            "Owner",
            "Owner Email",
            "Due Date",
            "Priority",
            "Status",
            "Owner Response",
            "Proposed Due Date",
            "Confirmed At",
            "Confirmation Link",
        ]
    )
    base_url = request.host_url.rstrip("/")
    for r in rows:
        writer.writerow(
            [
                safe_csv_cell(r["meeting_title"]),
                safe_csv_cell(r["meeting_date"]),
                safe_csv_cell(r["title"]),
                safe_csv_cell(r["owner_name"]),
                safe_csv_cell(r["owner_email"]),
                safe_csv_cell(r["due_date"]),
                safe_csv_cell(r["priority"]),
                safe_csv_cell(r["status"]),
                safe_csv_cell(r["owner_response"]),
                safe_csv_cell(r["proposed_due_date"]),
                safe_csv_cell(r["confirmed_at"]),
                f"{base_url}/confirm/{r['confirm_token']}",
            ]
        )

    filename = f"meeting-actions-{meeting_id}.csv" if meeting_id else "all-meeting-actions.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.route("/members")
def members_page():
    conn = get_db()
    members = conn.execute(
        """
        SELECT
            mb.*,
            COUNT(a.id) AS total_tasks,
            SUM(CASE WHEN a.status = 'pending_confirmation' THEN 1 ELSE 0 END) AS pending_tasks,
            SUM(CASE WHEN a.status = 'confirmed' THEN 1 ELSE 0 END) AS confirmed_tasks
        FROM members mb
        LEFT JOIN action_items a ON LOWER(a.owner_name) = LOWER(mb.name)
        GROUP BY mb.id
        ORDER BY mb.name ASC
        """
    ).fetchall()
    conn.close()
    return render_template("members.html", members=members)


@app.route("/members", methods=["POST"])
def add_member():
    name = (request.form.get("name") or "").strip()
    email = (request.form.get("email") or "").strip()
    role = (request.form.get("role") or "").strip()

    if not name:
        return redirect(url_for("members_page", error="Name is required"))

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO members (name, email, role, created_at) VALUES (?, ?, ?, ?)",
            (name, email, role, now_text()),
        )
        conn.commit()
    except Exception:
        conn.close()
        return redirect(url_for("members_page", error="Member already exists"))

    conn.execute(
        "UPDATE action_items SET owner_email = ? WHERE LOWER(owner_name) = LOWER(?) AND owner_email = ''",
        (email, name),
    )
    conn.commit()
    conn.close()
    return redirect(url_for("members_page"))


@app.route("/members/<int:member_id>/delete", methods=["POST"])
def delete_member(member_id):
    conn = get_db()
    conn.execute("DELETE FROM members WHERE id = ?", (member_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("members_page"))


@app.route("/confirm/<token>", methods=["GET", "POST"])
def confirm_action(token):
    conn = get_db()
    item = conn.execute(
        """
        SELECT a.*, m.title AS meeting_title, m.meeting_date, m.organizer, m.audio_filename
        FROM action_items a
        JOIN meetings m ON m.id = a.meeting_id
        WHERE a.confirm_token = ?
        """,
        (token,),
    ).fetchone()
    if not item:
        conn.close()
        abort(404)

    message = ""
    if request.method == "POST":
        decision = (request.form.get("decision") or "").strip()
        note = (request.form.get("owner_response") or "").strip()
        proposed_due_date = (request.form.get("proposed_due_date") or "").strip()
        ts = now_text()

        if decision == "confirm":
            conn.execute(
                """
                UPDATE action_items
                SET status = 'confirmed', owner_response = ?, confirmed_at = ?,
                    proposed_due_date = '', updated_at = ?
                WHERE id = ?
                """,
                (note, ts, ts, item["id"]),
            )
            add_log(conn, item["id"], item["owner_name"], "confirmed", note or "Confirmed task ownership.")
            message = "confirmed"
        elif decision == "request_change":
            conn.execute(
                """
                UPDATE action_items
                SET status = 'change_requested', owner_response = ?,
                    proposed_due_date = ?, confirmed_at = '', updated_at = ?
                WHERE id = ?
                """,
                (note, proposed_due_date, ts, item["id"]),
            )
            detail = note or "Requested a change."
            if proposed_due_date:
                detail += f" Proposed due date: {proposed_due_date}."
            add_log(conn, item["id"], item["owner_name"], "change_requested", detail)
            message = "change_requested"
        elif decision == "decline":
            conn.execute(
                """
                UPDATE action_items
                SET status = 'declined', owner_response = ?,
                    proposed_due_date = '', confirmed_at = '', updated_at = ?
                WHERE id = ?
                """,
                (note, ts, item["id"]),
            )
            add_log(conn, item["id"], item["owner_name"], "declined", note or "Declined task ownership.")
            message = "declined"

        conn.commit()
        item = conn.execute(
            """
            SELECT a.*, m.title AS meeting_title, m.meeting_date, m.organizer, m.audio_filename
            FROM action_items a
            JOIN meetings m ON m.id = a.meeting_id
            WHERE a.confirm_token = ?
            """,
            (token,),
        ).fetchone()

    logs = conn.execute(
        "SELECT * FROM activity_logs WHERE action_item_id = ? ORDER BY id DESC LIMIT 10",
        (item["id"],),
    ).fetchall()
    conn.close()

    return render_template("confirm.html", item=item, logs=logs, submitted=message)


@app.route("/uploads/<filename>")
def uploaded_audio(filename):
    safe_name = os.path.basename(filename)
    return send_from_directory(app.config["UPLOAD_FOLDER"], safe_name)


@app.errorhandler(404)
def not_found(_err):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=8000)

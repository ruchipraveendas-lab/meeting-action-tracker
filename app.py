import csv
import io
import os
import secrets
import uuid
from datetime import date
from functools import wraps

from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from db import add_log, add_step, find_member_email, get_db, init_db, new_token, now_text
from extractor import extract_meeting_data
from mailer import get_smtp_config, send_confirmation_email, send_overdue_reminder
from seed_data import load_sample_data
from transcriber import WHISPER_MODEL, parse_transcript_file, transcribe_audio_local

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
ALLOWED_AUDIO = {"webm", "wav", "mp3", "m4a", "ogg", "mp4", "flac"}
ALLOWED_TRANSCRIPT = {"txt", "md", "srt", "vtt"}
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
if os.environ.get("SEED_SAMPLES", "false").lower() == "true":
    load_sample_data()

def get_secret_key():
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key
    key_dir = os.path.dirname(os.path.abspath(os.environ.get("MAT_DB_PATH", os.path.join(BASE_DIR, "data.db"))))
    os.makedirs(key_dir, exist_ok=True)
    key_path = os.path.join(key_dir, ".secret_key")
    if os.path.exists(key_path):
        with open(key_path, "r", encoding="utf-8") as f:
            existing = f.read().strip()
            if existing:
                return existing
    generated = secrets.token_hex(32)
    with open(key_path, "w", encoding="utf-8") as f:
        f.write(generated)
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    return generated


def has_users():
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    conn.close()
    return count > 0


app = Flask(__name__)
app.secret_key = get_secret_key()
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            if not has_users():
                return redirect(url_for("setup_page"))
            if request.accept_mimetypes.best == "application/json" and request.method != "GET":
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("login_page", next=request.path))
        return fn(*args, **kwargs)

    return wrapper


def allowed_ext(filename, allowed):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed


def safe_csv_cell(value):
    text = str(value or "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def get_members_for_matching(conn, raw_participants=""):
    rows = conn.execute("SELECT name, aliases, email FROM members ORDER BY name").fetchall()
    result = [{"name": r["name"], "aliases": r["aliases"], "email": r["email"]} for r in rows]
    existing_lower = {r["name"].lower() for r in rows}
    for part in (raw_participants or "").split(","):
        name = part.strip()
        if name and name.lower() not in existing_lower:
            result.append({"name": name, "aliases": "", "email": ""})
            existing_lower.add(name.lower())
    return result


def count_statuses(items):
    today_iso = date.today().isoformat()
    counts = {
        "total": len(items),
        "pending_confirmation": 0,
        "confirmed": 0,
        "change_requested": 0,
        "declined": 0,
        "completed": 0,
        "overdue": 0,
    }
    for item in items:
        status = item["status"]
        if status in counts:
            counts[status] += 1
        due = item["due_date"] if "due_date" in item.keys() else ""
        if due and due < today_iso and status in ("pending_confirmation", "confirmed", "change_requested"):
            counts["overdue"] += 1
    return counts


def save_extracted_data(conn, meeting_id, extracted, organizer, send_emails=False, meeting_title="", base_url=""):
    ts = now_text()
    conn.execute("DELETE FROM decisions WHERE meeting_id = ?", (meeting_id,))
    for dec in extracted["decisions"]:
        conn.execute(
            "INSERT INTO decisions (meeting_id, decision_text, source_timestamp, created_at) VALUES (?, ?, ?, ?)",
            (meeting_id, dec["text"], dec["timestamp"], ts),
        )

    existing = {
        row["t"]
        for row in conn.execute("SELECT LOWER(title) AS t FROM action_items WHERE meeting_id = ?", (meeting_id,)).fetchall()
    }
    added = 0
    sent_count = 0
    for item in extracted["action_items"]:
        if item["title"].lower() in existing:
            continue
        email = item["owner_email"] or find_member_email(conn, item["owner_name"])
        token = new_token()
        cur = conn.execute(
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
                email,
                1 if item["ambiguous_owner"] else 0,
                item["ambiguous_reason"],
                item["due_date"],
                item["priority"],
                item["source_quote"],
                item["source_timestamp"],
                token,
                ts,
                ts,
            ),
        )
        action_id = cur.lastrowid
        msg = f"Extracted and assigned to {item['owner_name']}."
        if item["ambiguous_owner"]:
            msg += f" Flagged ambiguous: {item['ambiguous_reason']}."
        add_log(conn, action_id, organizer or "Host", "extracted", msg)
        added += 1

        if send_emails and email and not item["ambiguous_owner"]:
            row = conn.execute("SELECT * FROM action_items WHERE id = ?", (action_id,)).fetchone()
            ok, _detail = send_confirmation_email(conn, row, meeting_title, f"{base_url}/confirm/{token}")
            if ok:
                sent_count += 1

    conn.execute(
        "UPDATE meetings SET summary = ?, extraction_engine = ? WHERE id = ?",
        (extracted["summary"], extracted["engine"], meeting_id),
    )
    return added, sent_count


@app.route("/health")
def health():
    return jsonify({"status": "ok", "version": "1.1.0"})


@app.route("/setup", methods=["GET", "POST"])
def setup_page():
    if has_users():
        return redirect(url_for("login_page"))

    error = ""
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        if not name or not email or len(password) < 8:
            error = "Enter your name, email, and a password (at least 8 characters)."
        else:
            conn = get_db()
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, 'admin', ?)",
                (name, email, generate_password_hash(password, method="pbkdf2:sha256"), now_text()),
            )
            conn.commit()
            conn.close()
            session["user_id"] = cur.lastrowid
            session["user_name"] = name
            session["user_email"] = email
            return redirect(url_for("index"))

    return render_template("setup.html", error=error)


@app.route("/login", methods=["GET", "POST"])
def login_page():
    if not has_users():
        return redirect(url_for("setup_page"))

    error = ""
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]
            next_url = request.args.get("next") or url_for("index")
            if not next_url.startswith("/"):
                next_url = url_for("index")
            return redirect(next_url)
        error = "Invalid email or password."

    return render_template("login.html", error=error)


@app.route("/register", methods=["POST"])
def register_user():
    name = (request.form.get("name") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    if not name or not email or len(password) < 6:
        return render_template("login.html", error="Provide name, email, and password (min 6 chars).", mode="register")

    conn = get_db()
    existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        conn.close()
        return render_template("login.html", error="An account with that email already exists.", mode="register")

    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, 'host', ?)",
        (name, email, generate_password_hash(password, method="pbkdf2:sha256"), now_text()),
    )
    conn.commit()
    conn.close()
    session["user_id"] = cur.lastrowid
    session["user_name"] = name
    session["user_email"] = email
    return redirect(url_for("index"))


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login_page"))


@app.route("/")
@login_required
def index():
    q = (request.args.get("q") or "").strip()
    conn = get_db()

    base_sql = """
        SELECT
            m.*,
            COUNT(a.id) AS total_actions,
            SUM(CASE WHEN a.status = 'confirmed' THEN 1 ELSE 0 END) AS confirmed_count,
            SUM(CASE WHEN a.status = 'pending_confirmation' THEN 1 ELSE 0 END) AS pending_count,
            SUM(CASE WHEN a.status = 'change_requested' THEN 1 ELSE 0 END) AS change_count,
            SUM(CASE WHEN a.ambiguous_owner = 1 THEN 1 ELSE 0 END) AS ambiguous_count
        FROM meetings m
        LEFT JOIN action_items a ON a.meeting_id = m.id
    """
    params = []
    if q:
        like = f"%{q}%"
        base_sql += """
            WHERE m.title LIKE ? OR m.organizer LIKE ? OR m.participants LIKE ?
               OR m.summary LIKE ? OR m.transcript LIKE ?
        """
        params.extend([like, like, like, like, like])
    base_sql += " GROUP BY m.id ORDER BY m.meeting_date DESC, m.id DESC"

    meetings = conn.execute(base_sql, params).fetchall()
    all_actions = conn.execute("SELECT status, due_date FROM action_items").fetchall()
    stats = count_statuses(all_actions)
    conn.close()
    return render_template(
        "index.html",
        meetings=meetings,
        stats=stats,
        meeting_count=len(meetings),
        query=q,
    )


@app.route("/samples/load", methods=["POST"])
@login_required
def load_samples_route():
    load_sample_data()
    return redirect(url_for("index"))


@app.route("/record")
@login_required
def record_page():
    conn = get_db()
    members = conn.execute("SELECT * FROM members ORDER BY name").fetchall()
    conn.close()
    return render_template(
        "record.html",
        members=members,
        today=date.today().isoformat(),
        whisper_model=WHISPER_MODEL,
    )


@app.route("/meetings", methods=["POST"])
@login_required
def create_meeting():
    title = (request.form.get("title") or "").strip()
    if not title:
        return jsonify({"error": "Meeting title is required."}), 400

    meeting_date = (request.form.get("meeting_date") or date.today().isoformat()).strip()
    organizer = (request.form.get("organizer") or session.get("user_name") or "").strip()
    participants = (request.form.get("participants") or "").strip()
    language = (request.form.get("language") or "auto").strip()
    transcript = (request.form.get("transcript") or "").strip()
    notes = (request.form.get("notes") or "").strip()
    auto_extract = request.form.get("auto_extract", "true") == "true"
    send_emails = request.form.get("send_emails", "true") == "true"

    try:
        duration_seconds = max(0, int(request.form.get("duration_seconds") or 0))
    except ValueError:
        duration_seconds = 0

    audio_filename = ""
    transcript_filename = ""
    audio_path = ""
    processing_status = "completed"
    processing_error = ""

    transcript_file = request.files.get("transcript_file")
    if transcript_file and transcript_file.filename:
        if not allowed_ext(transcript_file.filename, ALLOWED_TRANSCRIPT):
            return jsonify({"error": "Unsupported transcript file. Use .txt, .md, .srt, or .vtt."}), 400
        ext = secure_filename(transcript_file.filename).rsplit(".", 1)[1].lower()
        transcript_filename = f"{uuid.uuid4().hex}.{ext}"
        t_path = os.path.join(app.config["UPLOAD_FOLDER"], transcript_filename)
        transcript_file.save(t_path)
        try:
            transcript = parse_transcript_file(t_path)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    audio_file = request.files.get("audio")
    if audio_file and audio_file.filename:
        if not allowed_ext(audio_file.filename, ALLOWED_AUDIO):
            return jsonify({"error": "Unsupported audio format. Use webm, wav, mp3, m4a, ogg, mp4, or flac."}), 400
        ext = secure_filename(audio_file.filename).rsplit(".", 1)[1].lower()
        audio_filename = f"{uuid.uuid4().hex}.{ext}"
        audio_path = os.path.join(app.config["UPLOAD_FOLDER"], audio_filename)
        audio_file.save(audio_path)

    conn = get_db()
    cur = conn.execute(
        """
        INSERT INTO meetings (
            title, meeting_date, organizer, participants, language,
            audio_filename, transcript_filename, duration_seconds, transcript,
            summary, notes, processing_status, processing_error, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, 'processing', '', ?)
        """,
        (
            title,
            meeting_date,
            organizer,
            participants,
            language,
            audio_filename,
            transcript_filename,
            duration_seconds,
            transcript,
            notes,
            now_text(),
        ),
    )
    meeting_id = cur.lastrowid

    add_step(
        conn,
        meeting_id,
        "1. Input saved",
        "completed",
        f"Audio: {audio_filename or 'none'}, Transcript file: {transcript_filename or 'none'}, Length: {len(transcript)} chars.",
    )

    if audio_path and not transcript:
        stt = transcribe_audio_local(audio_path, language=language)
        if stt["duration"]:
            duration_seconds = stt["duration"]
            conn.execute("UPDATE meetings SET duration_seconds = ? WHERE id = ?", (duration_seconds, meeting_id))
        if stt["ok"]:
            transcript = stt["transcript"]
            conn.execute("UPDATE meetings SET transcript = ? WHERE id = ?", (transcript, meeting_id))
            add_step(
                conn,
                meeting_id,
                "2. Speech-to-text",
                "completed",
                f"Transcribed with local Whisper ({WHISPER_MODEL}, lang={stt.get('detected_language', language)}).",
            )
        else:
            processing_status = "failed"
            processing_error = stt["error"]
            add_step(conn, meeting_id, "2. Speech-to-text", "failed", stt["error"])
    elif audio_path and transcript:
        add_step(conn, meeting_id, "2. Speech-to-text", "completed", "Used provided transcript alongside saved audio.")
    else:
        add_step(conn, meeting_id, "2. Speech-to-text", "skipped", "Transcript provided directly.")

    extracted_count = 0
    emails_sent = 0
    if auto_extract and transcript:
        members = get_members_for_matching(conn, participants)
        extracted = extract_meeting_data(transcript, meeting_date, members)
        base_url = request.host_url.rstrip("/")
        extracted_count, emails_sent = save_extracted_data(
            conn,
            meeting_id,
            extracted,
            organizer,
            send_emails=send_emails,
            meeting_title=title,
            base_url=base_url,
        )
        add_step(
            conn,
            meeting_id,
            "3. Extract summary, decisions & actions",
            "completed",
            f"Engine: {extracted['engine']}. Found {len(extracted['decisions'])} decision(s) and {extracted_count} action item(s).",
        )
        if send_emails:
            add_step(
                conn,
                meeting_id,
                "4. Confirmation emails",
                "completed" if emails_sent else "warning",
                f"Sent {emails_sent} email(s) via SMTP ({get_smtp_config()['host']}:{get_smtp_config()['port']}).",
            )
    elif not transcript and processing_status != "failed":
        add_step(conn, meeting_id, "3. Extraction", "skipped", "No transcript available yet.")

    conn.execute(
        "UPDATE meetings SET processing_status = ?, processing_error = ? WHERE id = ?",
        (processing_status, processing_error, meeting_id),
    )
    conn.commit()
    conn.close()

    return jsonify(
        {
            "id": meeting_id,
            "extracted_count": extracted_count,
            "processing_status": processing_status,
            "processing_error": processing_error,
            "redirect_url": url_for("meeting_detail", meeting_id=meeting_id),
        }
    )


@app.route("/meetings/<int:meeting_id>")
@login_required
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
    decisions = conn.execute(
        "SELECT * FROM decisions WHERE meeting_id = ? ORDER BY id ASC",
        (meeting_id,),
    ).fetchall()
    steps = conn.execute(
        "SELECT * FROM meeting_steps WHERE meeting_id = ? ORDER BY id ASC",
        (meeting_id,),
    ).fetchall()
    logs = conn.execute(
        """
        SELECT l.*, a.title AS action_title
        FROM activity_logs l
        JOIN action_items a ON a.id = l.action_item_id
        WHERE a.meeting_id = ?
        ORDER BY l.id DESC
        LIMIT 50
        """,
        (meeting_id,),
    ).fetchall()
    email_logs = conn.execute(
        """
        SELECT e.*
        FROM email_logs e
        LEFT JOIN action_items a ON a.id = e.action_item_id
        WHERE a.meeting_id = ?
        ORDER BY e.id DESC
        LIMIT 25
        """,
        (meeting_id,),
    ).fetchall()
    members = conn.execute("SELECT * FROM members ORDER BY name").fetchall()
    conn.close()

    return render_template(
        "meeting.html",
        meeting=meeting,
        items=items,
        decisions=decisions,
        steps=steps,
        stats=count_statuses(items),
        logs=logs,
        email_logs=email_logs,
        members=members,
        today=date.today().isoformat(),
        smtp=get_smtp_config(),
        base_url=request.host_url.rstrip("/"),
    )


@app.route("/meetings/<int:meeting_id>/minutes")
@login_required
def meeting_minutes(meeting_id):
    conn = get_db()
    meeting = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        abort(404)
    decisions = conn.execute(
        "SELECT * FROM decisions WHERE meeting_id = ? ORDER BY id ASC",
        (meeting_id,),
    ).fetchall()
    items = conn.execute(
        "SELECT * FROM action_items WHERE meeting_id = ? ORDER BY id ASC",
        (meeting_id,),
    ).fetchall()
    conn.close()
    return render_template("minutes.html", meeting=meeting, decisions=decisions, items=items)


@app.route("/meetings/<int:meeting_id>/send-confirmations", methods=["POST"])
@login_required
def send_meeting_confirmations(meeting_id):
    conn = get_db()
    meeting = conn.execute("SELECT id, title FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        return jsonify({"error": "Meeting not found."}), 404

    items = conn.execute(
        "SELECT * FROM action_items WHERE meeting_id = ? AND status = 'pending_confirmation'",
        (meeting_id,),
    ).fetchall()
    base_url = request.host_url.rstrip("/")
    sent = 0
    failed = 0
    for item in items:
        ok, _detail = send_confirmation_email(conn, item, meeting["title"], f"{base_url}/confirm/{item['confirm_token']}")
        if ok:
            sent += 1
        else:
            failed += 1
    add_step(conn, meeting_id, "Send confirmation emails", "completed" if failed == 0 else "warning", f"Sent {sent}, failed/skipped {failed}.")
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "sent": sent, "failed": failed})


@app.route("/meetings/<int:meeting_id>/transcript", methods=["POST"])
@login_required
def update_transcript(meeting_id):
    data = request.get_json(silent=True) or {}
    transcript = (data.get("transcript") or "").strip()
    notes = (data.get("notes") or "").strip()

    conn = get_db()
    meeting = conn.execute("SELECT id FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        return jsonify({"error": "Meeting not found."}), 404

    conn.execute("UPDATE meetings SET transcript = ?, notes = ? WHERE id = ?", (transcript, notes, meeting_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/meetings/<int:meeting_id>/extract", methods=["POST"])
@login_required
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
    members = get_members_for_matching(conn, meeting["participants"])
    extracted = extract_meeting_data(transcript, meeting["meeting_date"], members)
    added, _sent = save_extracted_data(conn, meeting_id, extracted, meeting["organizer"])
    add_step(conn, meeting_id, "Re-extract actions", "completed", f"Added {added} new item(s) via {extracted['engine']}.")
    conn.execute("UPDATE meetings SET processing_status = 'completed', processing_error = '' WHERE id = ?", (meeting_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "added": added})


@app.route("/meetings/<int:meeting_id>/delete", methods=["POST"])
@login_required
def delete_meeting(meeting_id):
    conn = get_db()
    meeting = conn.execute("SELECT audio_filename, transcript_filename FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not meeting:
        conn.close()
        abort(404)

    conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
    conn.commit()
    conn.close()

    for fname in (meeting["audio_filename"], meeting["transcript_filename"]):
        if fname:
            path = os.path.join(app.config["UPLOAD_FOLDER"], os.path.basename(fname))
            if os.path.exists(path):
                os.remove(path)

    return redirect(url_for("index"))


@app.route("/meetings/<int:meeting_id>/actions", methods=["POST"])
@login_required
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
    source_timestamp = (data.get("source_timestamp") or "").strip()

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
            priority, source_quote, source_timestamp, status, confirm_token, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending_confirmation', ?, ?, ?)
        """,
        (meeting_id, title, owner_name, owner_email, due_date, priority, source_quote, source_timestamp, new_token(), ts, ts),
    )
    add_log(conn, cur.lastrowid, meeting["organizer"] or "Host", "created", f"Added manually and assigned to {owner_name}.")
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": cur.lastrowid})


@app.route("/actions/<int:action_id>", methods=["PUT"])
@login_required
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

    ambiguous_owner = item["ambiguous_owner"]
    ambiguous_reason = item["ambiguous_reason"]
    if owner_name != item["owner_name"]:
        ambiguous_owner = 0
        ambiguous_reason = ""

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
        SET title = ?, owner_name = ?, owner_email = ?, ambiguous_owner = ?, ambiguous_reason = ?,
            due_date = ?, priority = ?, status = ?, owner_response = ?, proposed_due_date = ?,
            confirmed_at = ?, completed_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            title,
            owner_name,
            owner_email,
            ambiguous_owner,
            ambiguous_reason,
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

    changes = []
    if title != item["title"]:
        changes.append(f"title '{item['title']}' -> '{title}'")
    if owner_name != item["owner_name"]:
        changes.append(f"owner '{item['owner_name']}' -> '{owner_name}'")
    if due_date != item["due_date"]:
        changes.append(f"due '{item['due_date'] or 'none'}' -> '{due_date or 'none'}'")
    if status != item["status"]:
        changes.append(f"status '{item['status']}' -> '{status}'")

    actor = session.get("user_name") or "Host"
    if reset_confirmation:
        add_log(conn, action_id, actor, "reopened", "Requested owner confirmation again. " + "; ".join(changes))
    elif changes:
        add_log(conn, action_id, actor, "updated", "Updated: " + "; ".join(changes))

    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/actions/<int:action_id>", methods=["DELETE"])
@login_required
def delete_action_item(action_id):
    conn = get_db()
    conn.execute("DELETE FROM action_items WHERE id = ?", (action_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/actions")
@login_required
def all_actions_page():
    status_filter = (request.args.get("status") or "").strip()
    owner_filter = (request.args.get("owner") or "").strip()
    view = (request.args.get("view") or "").strip()
    today_iso = date.today().isoformat()

    conn = get_db()
    all_rows = conn.execute("SELECT status, owner_name, due_date FROM action_items").fetchall()
    stats = count_statuses(all_rows)
    owners = sorted({row["owner_name"] for row in all_rows if row["owner_name"]})

    query = """
        SELECT a.*, m.title AS meeting_title, m.meeting_date
        FROM action_items a
        JOIN meetings m ON m.id = a.meeting_id
        WHERE 1=1
    """
    params = []
    if view == "overdue":
        query += " AND a.due_date != '' AND a.due_date < ? AND a.status IN ('pending_confirmation', 'confirmed', 'change_requested')"
        params.append(today_iso)
    elif status_filter in VALID_STATUSES:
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
        view=view,
        today=today_iso,
        smtp=get_smtp_config(),
        base_url=request.host_url.rstrip("/"),
    )


@app.route("/reminders/send-overdue", methods=["POST"])
@login_required
def send_overdue_reminders():
    today_iso = date.today().isoformat()
    conn = get_db()
    overdue_items = conn.execute(
        """
        SELECT a.*, m.title AS meeting_title
        FROM action_items a
        JOIN meetings m ON m.id = a.meeting_id
        WHERE a.due_date != '' AND a.due_date < ?
          AND a.status IN ('pending_confirmation', 'confirmed', 'change_requested')
        """,
        (today_iso,),
    ).fetchall()

    base_url = request.host_url.rstrip("/")
    sent = 0
    failed = 0
    ts = now_text()
    for item in overdue_items:
        ok, _detail = send_overdue_reminder(conn, item, item["meeting_title"], f"{base_url}/confirm/{item['confirm_token']}")
        if ok:
            sent += 1
            conn.execute(
                "UPDATE action_items SET reminder_count = reminder_count + 1, last_reminded_at = ? WHERE id = ?",
                (ts, item["id"]),
            )
            add_log(conn, item["id"], session.get("user_name") or "Host", "reminder_sent", f"Sent overdue reminder to {item['owner_email']}.")
        else:
            failed += 1

    conn.commit()
    conn.close()
    return jsonify({"ok": True, "total_overdue": len(overdue_items), "sent": sent, "failed": failed})


@app.route("/actions/export.csv")
@login_required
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
            "Ambiguous Owner",
            "Due Date",
            "Priority",
            "Status",
            "Timestamp",
            "Source Quote",
            "Owner Response",
            "Proposed Due Date",
            "Confirmed At",
            "Reminder Count",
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
                "Yes" if r["ambiguous_owner"] else "No",
                safe_csv_cell(r["due_date"]),
                safe_csv_cell(r["priority"]),
                safe_csv_cell(r["status"]),
                safe_csv_cell(r["source_timestamp"]),
                safe_csv_cell(r["source_quote"]),
                safe_csv_cell(r["owner_response"]),
                safe_csv_cell(r["proposed_due_date"]),
                safe_csv_cell(r["confirmed_at"]),
                r["reminder_count"],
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
@login_required
def members_redirect():
    return redirect(url_for("settings_page"))


@app.route("/settings")
@login_required
def settings_page():
    conn = get_db()
    members = conn.execute(
        """
        SELECT
            mb.*,
            COUNT(a.id) AS total_tasks,
            SUM(CASE WHEN a.status = 'pending_confirmation' THEN 1 ELSE 0 END) AS pending_tasks
        FROM members mb
        LEFT JOIN action_items a ON LOWER(a.owner_name) = LOWER(mb.name)
        GROUP BY mb.id
        ORDER BY mb.name ASC
        """
    ).fetchall()
    email_logs = conn.execute("SELECT * FROM email_logs ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    return render_template(
        "settings.html",
        members=members,
        email_logs=email_logs,
        smtp=get_smtp_config(),
        whisper_model=WHISPER_MODEL,
        ollama_model=os.environ.get("OLLAMA_MODEL", ""),
    )


@app.route("/members", methods=["POST"])
@login_required
def add_member():
    name = (request.form.get("name") or "").strip()
    aliases = (request.form.get("aliases") or "").strip()
    email = (request.form.get("email") or "").strip()
    role = (request.form.get("role") or "").strip()

    if not name:
        return redirect(url_for("settings_page", error="Name is required"))

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO members (name, aliases, email, role, created_at) VALUES (?, ?, ?, ?, ?)",
            (name, aliases, email, role, now_text()),
        )
        conn.commit()
    except Exception:
        conn.close()
        return redirect(url_for("settings_page", error="Member already exists"))

    conn.execute(
        "UPDATE action_items SET owner_email = ? WHERE LOWER(owner_name) = LOWER(?) AND owner_email = ''",
        (email, name),
    )
    conn.commit()
    conn.close()
    return redirect(url_for("settings_page", msg="Team member added"))


@app.route("/members/<int:member_id>/delete", methods=["POST"])
@login_required
def delete_member(member_id):
    conn = get_db()
    conn.execute("DELETE FROM members WHERE id = ?", (member_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("settings_page"))


@app.route("/settings/password", methods=["POST"])
@login_required
def change_password():
    current = request.form.get("current_password") or ""
    new_pw = request.form.get("new_password") or ""
    if len(new_pw) < 6:
        return redirect(url_for("settings_page", error="New password must be at least 6 characters."))

    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    if not user or not check_password_hash(user["password_hash"], current):
        conn.close()
        return redirect(url_for("settings_page", error="Current password is incorrect."))

    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new_pw, method="pbkdf2:sha256"), session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("settings_page", msg="Password updated successfully."))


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
        edited_title = (request.form.get("edited_title") or item["title"]).strip() or item["title"]
        edited_due = (request.form.get("proposed_due_date") or "").strip()
        ts = now_text()

        edit_diffs = []
        if edited_title != item["title"]:
            edit_diffs.append(f"title '{item['title']}' -> '{edited_title}'")
        if edited_due and edited_due != item["due_date"]:
            edit_diffs.append(f"due '{item['due_date'] or 'none'}' -> '{edited_due}'")

        if decision == "confirm":
            final_due = edited_due or item["due_date"]
            conn.execute(
                """
                UPDATE action_items
                SET title = ?, due_date = ?, status = 'confirmed', owner_response = ?,
                    confirmed_at = ?, proposed_due_date = '', updated_at = ?
                WHERE id = ?
                """,
                (edited_title, final_due, note, ts, ts, item["id"]),
            )
            detail = note or "Accepted ownership."
            if edit_diffs:
                detail += " Owner edits: " + "; ".join(edit_diffs)
            add_log(conn, item["id"], item["owner_name"], "confirmed", detail)
            message = "confirmed"
        elif decision == "request_change":
            conn.execute(
                """
                UPDATE action_items
                SET title = ?, status = 'change_requested', owner_response = ?,
                    proposed_due_date = ?, confirmed_at = '', updated_at = ?
                WHERE id = ?
                """,
                (edited_title, note, edited_due, ts, item["id"]),
            )
            detail = note or "Requested changes before confirming."
            if edit_diffs:
                detail += " Owner edits: " + "; ".join(edit_diffs)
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
            add_log(conn, item["id"], item["owner_name"], "declined", note or "Rejected task ownership.")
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
        "SELECT * FROM activity_logs WHERE action_item_id = ? ORDER BY id DESC LIMIT 15",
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
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    app.run(debug=False, host=host, port=port)

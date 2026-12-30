# MeetTrack v1.0.0 — Meeting Recorder to Action Tracker with Owner Confirmation

MeetTrack turns meeting recordings or transcripts (English and Hinglish) into a summary, key decisions, and tracked action items with owners, due dates, timestamps, and source quotes. Each owner receives a unique confirmation link (via local Mailpit email catcher or copy link) to accept, edit, or reject their items, while the tracker flags ambiguous owners, highlights overdue items, sends reminder emails, and exports printable minutes and CSV.

## Default Login

- **Email:** `admin@cehpoint.local`
- **Password:** `admin123`

Change this password anytime in **Settings**. Owner confirmation links (`/confirm/<token>`) do not require login so assignees can respond directly.

## What Is Included

- **Audio & Transcript Input:** Live browser recording (`MediaRecorder`), audio file upload (`.webm`, `.wav`, `.mp3`, `.m4a`, `.ogg`, `.mp4`, `.flac`), or transcript file upload (`.txt`, `.md`, `.srt`, `.vtt`).
- **Local Speech-to-Text:** Uses `faster-whisper` (CPU `int8`, `WHISPER_MODEL=base`) inside Docker Compose with English and Hinglish support, timestamps, turn-based speaker labels, and clear errors for corrupted, empty, or overly long audio.
- **Extraction (Summary, Decisions & Actions):** Rule-based English + Hinglish extractor with optional local **Ollama** LLM support (`OLLAMA_URL` + `OLLAMA_MODEL`). Extracts owner, due date, priority, source quote, timestamp, and flags ambiguous owners (for example, `"Rahul"` when both `Rahul Sharma` and `Rahul Patel` are on the team).
- **Owner Confirmation & Audit History:** Unique `/confirm/<token>` links let owners **Accept Ownership**, **Edit title / due date**, **Request Change**, or **Reject Task**. Items are never marked confirmed until the owner accepts, and every edit is logged with old -> new values.
- **Tracker, Overdue View & Reminders:** Filter by owner, status, or **Overdue**; send confirmation and overdue reminder emails to **Mailpit** (`http://localhost:8025`).
- **Exports & Logs:** Meeting history search, per-meeting **Processing Step Logs**, **Email Delivery Logs**, printable **Meeting Minutes**, and CSV export.
- **Five Sample Meetings:** Pre-loaded in Docker (or via **Load 5 Sample Meetings** button) with ground-truth expectations in `sample_meetings/expected_items.json`. See `ACCURACY.md` (currently **20/20 = 100%** right owner and source quote).

## Install (Clean Computer — under 15 minutes)

### Option A: Docker Compose (Recommended — includes Whisper STT, Mailpit & 5 samples)

1. Install **Docker Desktop** (or Docker Engine + Compose).
2. Extract `meettrack-v1.0.0.zip` (or clone the repo) and open a terminal inside `meeting-action-tracker`:
   ```bash
   docker compose up --build
   ```
3. Open:
   - **MeetTrack:** `http://localhost:8000`
   - **Mailpit (local email catcher):** `http://localhost:8025`
4. Sign in with `admin@cehpoint.local` / `admin123`. Five English & Hinglish sample meetings are already loaded.

### Option B: Local Python (Quick Start)

1. Install **Python 3.10+**.
2. Open a terminal inside `meeting-action-tracker`:
   ```bash
   python -m venv .venv
   # macOS / Linux:
   source .venv/bin/activate
   # Windows (CMD):
   .venv\Scripts\activate

   pip install -r requirements.txt
   python app.py
   ```
3. *(Optional)* For local Whisper audio transcription outside Docker, also install:
   ```bash
   pip install -r requirements-stt.txt
   ```
4. Open `http://127.0.0.1:8000`, sign in with `admin@cehpoint.local` / `admin123`, and click **Load 5 Sample Meetings**.

## Configure (Environment Variables)

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8000` | Web server port |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Bind address |
| `SECRET_KEY` | Random per start | Flask session secret |
| `MAT_DB_PATH` | `./data.db` (`/app/data/data.db` in Docker) | SQLite database file |
| `WHISPER_MODEL` | `base` | Local `faster-whisper` model (`tiny`, `base`, `small`) |
| `MAX_AUDIO_SECONDS` | `3600` | Maximum allowed audio length (seconds) |
| `SEED_SAMPLES` | `false` (`true` in Docker) | Auto-load 5 sample meetings on first run |
| `SMTP_HOST` | `127.0.0.1` (`mailpit` in Docker) | SMTP server host |
| `SMTP_PORT` | `1025` | SMTP server port |
| `SMTP_FROM` | `meettrack@cehpoint.local` | Sender email address |
| `MAILPIT_URL` | `http://localhost:8025` | Link to local mail catcher UI |
| `OLLAMA_URL` | *(unset)* | Optional local Ollama base URL (e.g. `http://localhost:11434`) |
| `OLLAMA_MODEL` | *(unset)* | Optional Ollama model name (e.g. `llama3.2`) |

## How to Use

1. **Review Team & Settings:** Open **Settings** to manage members and aliases (aliases help match short or Hinglish names).
2. **Record or Upload:** Click **Record / Upload**. Record audio, upload an audio file (`.mp3`/`.wav`/`.webm`/`.m4a`/`.ogg`), or upload a transcript file (`.txt`/`.srt`/`.vtt`). Choose `Auto-detect (English / Hinglish)`, `English`, or `Hindi / Hinglish`, and click **Process Meeting & Extract Actions**.
3. **Check Results:** On the meeting page, review the **Summary**, **Decisions**, **Processing Step Logs**, and **Action Items**. Fix any item marked **Ambiguous Owner** before sending its confirmation email.
4. **Confirm Ownership:** Click **Email Owners** (view delivered emails in Mailpit at `http://localhost:8025`) or copy `/confirm/<token>`. Owners can **Accept Ownership**, edit the title/due date, **Request Change**, or **Reject Task**.
5. **Follow Up & Overdue Reminders:** Open **Overdue** to see items past their due date and click **Send Overdue Reminders** to send emails to Mailpit.
6. **Export Minutes:** Click **Printable Minutes** to print or save as PDF, or **Export CSV** for spreadsheets.

## Tests & Extraction Accuracy

Run automated tests (covers date parsing, Hinglish extraction, ambiguity flag, 5-sample accuracy, auth, owner edit history, SMTP reminders, VTT upload, and corrupt audio checks):

```bash
python -m unittest discover -s tests -v
```

Re-run the 5-sample accuracy evaluation and regenerate `ACCURACY.md`:

```bash
python evaluate_accuracy.py
```

## Troubleshooting

- **Audio says `faster-whisper is not installed`:** Run with `docker compose up --build` or run `pip install -r requirements-stt.txt`.
- **Emails show `failed` in Email Delivery Log:** Make sure Mailpit is running (Docker starts it automatically on port `1025`, UI on `http://localhost:8025`). Confirmation links still work via **Copy Link** even without Mailpit.
- **First Whisper transcription is slow:** The first run downloads the selected `WHISPER_MODEL` (`base` ~145 MB). Set `WHISPER_MODEL=tiny` for faster CPU transcription.
- **Port 8000 or 8025 already in use:** Stop the conflicting process or change the port mapping in `docker-compose.yml` / `PORT` env var.
- **Corrupted or too-long audio:** MeetTrack rejects empty files, unreadable `.wav` headers, unsupported extensions, files over 50 MB, and recordings longer than `MAX_AUDIO_SECONDS` (60 min default) and records the exact reason in **Processing Step Logs**.

## Uninstall

**Docker Compose:**
```bash
docker compose down -v
docker rmi meeting-action-tracker-app axllent/mailpit:latest
```
Then delete the `meeting-action-tracker` folder.

**Local Python:**
Stop the server (`Ctrl + C`) and delete the `meeting-action-tracker` folder (including `.venv`, `data.db`, and `uploads`).

## Out of Scope

- Live meeting bots that join external calls
- Calendar integrations
- Recording real people without consent

# Changelog

## v1.1.0 — 2027-01-01

### Fixed
- **Messy Transcript Extraction (`extractor.py`):**
  - Expanded generic/pronoun exclusion list (`Someone`, `Somebody`, `Anyone`, `Guys`, etc.) so generic words are never assigned as owners; they now map to `Unassigned` with `ambiguous_owner = True`.
  - Filtered short conversational acknowledgments (`Priya: Sure, will do`, `Got it`, `Noted`, `Okay, sounds good`) so replies are not turned into fake action items.
  - Added comma-vocative request recognition (`Priya, send the revised timeline to the client by Friday`, `Hey Sneha, please share ...`, `Rahul, can you review ... tomorrow?`).
  - Stripped speaker prefixes (`Ananya: `) before checking vocative owners and cleaning titles.
- **Security & First-Run Setup:**
  - Removed hardcoded `admin123` default password and replaced it with a locked one-time `/setup` admin account creation flow (`templates/setup.html`).
  - Removed the placeholder `SECRET_KEY` from `docker-compose.yml`; when unset, MeetTrack now auto-generates and persists a random 32-byte key in `.secret_key` (`0600`).
  - Switched password hashing to `pbkdf2:sha256` and added automatic SQLite schema migrations (`ensure_column()`) for upgrades from older `data.db` files.

### Added
- **Messy Natural Transcripts Evaluation (`sample_meetings/messy/`):** Added 3 natural-speech transcripts without timestamps or ISO dates plus negative false-positive assertions (`expected_messy.json`).
- **Updated `ACCURACY.md`:** Reports both clean timestamped samples (**20/20 = 100%**) and messy natural transcripts (**8/8 = 100%**, **0** false positives), with honest disclosure of audio STT limitations.
- **Expanded Tests:** Added regression tests for `/setup` lock, old DB migration, and the messy transcript edge cases (**8/8** tests passing).
- **End-to-End Sample Verification:** Added `SAMPLE_TEST_REPORT.md` proving all 5 sample transcripts upload and render cleanly through `POST /meetings`.

## v1.0.0 — 2026-12-25

Initial complete release of **MeetTrack** (Meeting Recorder to Action Tracker with Owner Confirmation).

### Added
- **Authentication & Settings:** Session-based login and registration with default local admin (`admin@cehpoint.local` / `admin123`), password change form, team members directory with aliases, config overview, and email delivery log.
- **Audio & Transcript Processing:** Live browser recording (`MediaRecorder`), audio uploads (`.webm`, `.wav`, `.mp3`, `.m4a`, `.ogg`, `.mp4`, `.flac`), transcript uploads (`.txt`, `.md`, `.srt`, `.vtt`), local `faster-whisper` speech-to-text module with timestamps and turn-based speaker labels, and clear validation errors for empty, corrupted, unsupported, or overly long audio.
- **English & Hinglish Extraction:** Extracts summary, decisions with timestamps, action items with owner matching, ambiguity flags (e.g. duplicate first names), English + Hinglish due dates (`aaj`, `kal`, `parso`, `shukrawar`, ISO dates), priority, source quote, and timestamp. Optional local Ollama LLM support via `OLLAMA_URL` / `OLLAMA_MODEL`.
- **Owner Confirmation & Audit History:** Unique token-based `/confirm/<token>` pages where owners accept, edit (title / due date), request changes, or reject tasks without logging in. Items are never auto-confirmed and all edits keep old -> new history.
- **Tracker, Overdue View & Reminders:** Filter by owner, status, and **Overdue**; send confirmation and overdue reminder emails via SMTP / **Mailpit** local mail catcher.
- **Exports & Search:** Meeting history search, per-meeting processing step logs, printable Meeting Minutes view, and CSV export.
- **Sample Data & Accuracy Evaluation:** Five sample English & Hinglish meetings with ground-truth expectations (`sample_meetings/expected_items.json`) and `evaluate_accuracy.py` generating `ACCURACY.md` (20/20 = 100% right owner and source quote).
- **Packaging & Tests:** `Dockerfile`, `docker-compose.yml` (MeetTrack + Mailpit), `requirements-stt.txt`, and 6 automated unit tests covering dates, extraction format, accuracy threshold, auth, owner edits history, SMTP reminders, VTT uploads, and corrupt audio handling.

# Changelog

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

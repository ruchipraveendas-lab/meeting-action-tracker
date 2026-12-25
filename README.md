# MeetTrack — Meeting Recorder to Action Tracker with Owner Confirmation

MeetTrack is a lightweight web app that records meetings, turns transcripts into tracked action items, and lets each task owner confirm, request a change, or decline through a unique shareable link.

It runs locally using Python, Flask, and SQLite with zero external API keys required.

## Features

- **Meeting Recorder**: Record live audio directly in the browser using `MediaRecorder` with optional live speech-to-text (Chrome/Edge), or upload an existing audio file (`.webm`, `.wav`, `.mp3`, `.m4a`, `.ogg`).
- **Transcript & Action Extraction**: Paste or edit a meeting transcript and automatically extract tasks with detected owners, deadlines (`today`, `tomorrow`, `by Friday`, `Dec 30`, `YYYY-MM-DD`), priority, and the exact source quote.
- **Owner Confirmation Workflow**: Every action item gets a unique `/confirm/<token>` link. Hosts copy the link or message and share it with the owner. Owners can **Confirm Ownership**, **Request Change** (with a note and proposed due date), or **Decline Task**.
- **Action Tracker & History**: View all action items across meetings, filter by status or owner, edit tasks, mark items completed, review the activity log, print a summary, or export everything to CSV.
- **Team Directory**: Save team members with optional email and role so names match automatically during extraction.

## Requirements

- Python 3.9 or higher
- A modern web browser (Google Chrome or Microsoft Edge recommended for live speech-to-text; audio upload and manual transcript editing work in all browsers)

## Installation (Clean Computer)

1. Extract the project folder (or clone the repository) and open a terminal inside `meeting-action-tracker`.

2. Create a virtual environment:

   **macOS / Linux:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

   **Windows (Command Prompt):**
   ```cmd
   python -m venv .venv
   .venv\Scripts\activate
   ```

   **Windows (PowerShell):**
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

3. Install the dependency:
   ```bash
   pip install -r requirements.txt
   ```

4. Start the app:
   ```bash
   python app.py
   ```

5. Open your browser and go to:
   ```
   http://127.0.0.1:8000
   ```

The SQLite database (`data.db`) and `uploads/` folder are created automatically on the first run.

## How to Use

1. **Add your team (optional):** Open **Team** and add names (for example: `Rahul`, `Priya`, `Aman`).
2. **Record or add a meeting:** Click **+ Record Meeting**.
   - Click **Start Recording** to record audio from your microphone (and capture live transcript in Chrome/Edge), or upload an audio file, or paste a transcript.
   - To try it immediately without a microphone, click **Load Example Transcript**.
   - Click **Save Meeting & Extract Actions**.
3. **Share owner confirmation links:** On the meeting page, click **Copy Confirm Link** or **Copy Message** and send it to the owner.
4. **Owner confirmation:** Open the copied link (`/confirm/<token>`). The owner can listen to the recording, read the transcript quote, and click **Confirm Ownership**, **Request Change**, or **Decline Task**.
5. **Track & resolve:** Return to the meeting page or **Action Tracker** to see live confirmation statuses, edit due dates (with an option to ask the owner to re-confirm), mark tasks as done, print the summary, or download a CSV export.

## Running Automated Tests

```bash
python -m unittest discover -s tests -v
```

## Project Structure

```text
meeting-action-tracker/
├── app.py              Flask routes and JSON APIs
├── db.py               SQLite schema and helper functions
├── extractor.py        Rule-based transcript to action item extractor
├── requirements.txt    Python dependency (Flask)
├── templates/          HTML pages (Jinja2)
├── static/             CSS styles and browser JavaScript
├── uploads/            Saved audio recordings (created locally)
└── tests/              Automated unit tests
```

## Troubleshooting

- **Microphone permission blocked:** Allow microphone access for `127.0.0.1` in browser site settings, or upload an audio file instead.
- **Live speech-to-text not typing text:** Live transcription uses the browser Web Speech API, which is supported in Chrome and Edge. Audio recording still works in Firefox and Safari, and you can paste or type the transcript below.
- **Port 8000 already in use:** Stop the other process using port 8000 or change `port=8000` at the bottom of `app.py`.
- **Sharing confirmation links on a local network:** To let teammates on the same Wi-Fi open `/confirm/<token>` directly, run Flask with your local IP (`host="0.0.0.0"`) and replace `127.0.0.1` with your computer's IP address.

## Notes on Scope

- Audio transcription runs locally through the browser's built-in Speech Recognition API so no paid API keys are needed.
- Action extraction is rule-based (clear, predictable, offline-friendly). You can always edit extracted tasks or add new ones manually.
- Built for local team or small-project use with SQLite storage and simple confirmation links (no login system required).

import os
import re
import wave

MAX_AUDIO_SECONDS = int(os.environ.get("MAX_AUDIO_SECONDS", "3600"))
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "base")


def format_seconds(seconds):
    total = max(0, int(seconds))
    mins = total // 60
    secs = total % 60
    return f"{mins:02d}:{secs:02d}"


def parse_transcript_file(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        raw = f.read().replace("\r\n", "\n").strip()

    if not raw:
        raise ValueError("Uploaded transcript file is empty.")

    if ext == ".vtt":
        raw = re.sub(r"^WEBVTT.*?\n", "", raw, flags=re.IGNORECASE)

    if ext in (".srt", ".vtt"):
        lines = []
        current_ts = ""
        for block in re.split(r"\n\s*\n", raw):
            block_lines = [line.strip() for line in block.split("\n") if line.strip()]
            if not block_lines:
                continue
            text_parts = []
            for bl in block_lines:
                if re.match(r"^\d+$", bl):
                    continue
                ts_match = re.match(r"(\d{2}:)?(\d{2}:\d{2})[.,]\d+\s*-->", bl)
                if ts_match:
                    current_ts = ts_match.group(2)
                    continue
                text_parts.append(bl)
            if text_parts:
                joined = " ".join(text_parts)
                if current_ts:
                    lines.append(f"[{current_ts}] {joined}")
                else:
                    lines.append(joined)
        return "\n".join(lines).strip()

    return raw


def check_audio_file(file_path):
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        raise ValueError("Uploaded audio file is empty.")

    if os.path.getsize(file_path) < 128:
        raise ValueError("Audio file looks corrupted or too small to transcribe.")

    duration = 0
    if file_path.lower().endswith(".wav"):
        try:
            with wave.open(file_path, "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate <= 0:
                    raise ValueError("Invalid WAV sample rate.")
                duration = int(frames / float(rate))
        except Exception as exc:
            raise ValueError(f"Could not read WAV audio file: {exc}")

        if duration > MAX_AUDIO_SECONDS:
            raise ValueError(
                f"Audio is too long ({duration // 60} min). Maximum allowed length is {MAX_AUDIO_SECONDS // 60} min."
            )

    return duration


def transcribe_audio_local(file_path, language="auto"):
    duration = check_audio_file(file_path)

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {
            "ok": False,
            "duration": duration,
            "transcript": "",
            "error": (
                "Local speech-to-text model (faster-whisper) is not installed in this environment. "
                "Run via Docker Compose or install 'pip install -r requirements-stt.txt', "
                "or paste/upload a transcript file instead."
            ),
        }

    lang_arg = None if not language or language in ("auto", "hi-en") else language
    prompt = "Meeting discussion in English and Hinglish with action items, owners, and due dates."

    try:
        model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        segments, info = model.transcribe(
            file_path,
            language=lang_arg,
            vad_filter=True,
            initial_prompt=prompt,
        )
        detected_duration = int(getattr(info, "duration", 0) or duration)
        if detected_duration > MAX_AUDIO_SECONDS:
            return {
                "ok": False,
                "duration": detected_duration,
                "transcript": "",
                "error": (
                    f"Audio is too long ({detected_duration // 60} min). "
                    f"Maximum allowed length is {MAX_AUDIO_SECONDS // 60} min."
                ),
            }

        lines = []
        speaker_num = 1
        last_end = 0.0
        for seg in segments:
            text = (seg.text or "").strip()
            if not text:
                continue
            if last_end > 0 and (seg.start - last_end) > 2.0:
                speaker_num = 2 if speaker_num == 1 else 1
            stamp = format_seconds(seg.start)
            if ":" in text.split(" ", 1)[0]:
                lines.append(f"[{stamp}] {text}")
            else:
                lines.append(f"[{stamp}] Speaker {speaker_num}: {text}")
            last_end = seg.end

        if not lines:
            return {
                "ok": False,
                "duration": detected_duration,
                "transcript": "",
                "error": "No clear speech was detected in the audio file.",
            }

        return {
            "ok": True,
            "duration": detected_duration,
            "transcript": "\n".join(lines),
            "detected_language": getattr(info, "language", language),
            "error": "",
        }
    except Exception as exc:
        return {
            "ok": False,
            "duration": duration,
            "transcript": "",
            "error": f"Audio transcription failed: {exc}",
        }

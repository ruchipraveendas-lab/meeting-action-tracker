# Extraction Accuracy Table

Measured using `python evaluate_accuracy.py` across **two** evaluation sets:
1. 5 clean timestamped sample transcripts (`sample_meetings/expected_items.json`)
2. 3 messy natural-speech transcripts without timestamps or ISO dates (`sample_meetings/messy/expected_messy.json`), including conversational replies (`Sure, will do`, `Got it`), generic pronouns (`Someone`, `Anyone`, `Somebody`), and comma-vocative requests (`Priya, send ... by Friday`).

## 1. Clean Timestamped Sample Meetings (5 transcripts)

| Meeting | Expected | Extracted | Right Owner | Right Due Date | Source Quote | Ambiguity Flagged |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Client Website Redesign Feedback | 4 | 4 | 4 | 4 | 4 | — |
| Sprint Review & Webhook Rollout (Hinglish) | 4 | 4 | 4 | 4 | 4 | — |
| Mobile App v2.4 Release Readiness | 4 | 4 | 4 | 4 | 4 | — |
| Client Onboarding Ops Sync (Hinglish) | 4 | 4 | 4 | 4 | 4 | — |
| Q1 Internal Security Audit Review | 4 | 4 | 4 | 4 | 4 | Yes |
| **Total** | **20** | **20** | **20 (100%)** | **20 (100%)** | **20 (100%)** | **Pass** |

## 2. Messy Natural Transcripts (3 transcripts, no timestamps / ISO dates)

| Meeting | Expected | Extracted | Right Owner | Right Due Date | Source Quote | Ambiguity Flagged |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Quick Follow-up Call (Messy) | 3 | 3 | 3 | 3 | 3 | Yes |
| Pricing & Security Chat (Messy) | 2 | 2 | 2 | 2 | 2 | — |
| Hinglish Team Chat (Messy) | 3 | 3 | 3 | 3 | 3 | Yes |
| **Total** | **8** | **8** | **8 (100%)** | **8 (100%)** | **8 (100%)** | **Pass** |

- **False-positive replies / generic owners (`Someone`, `Anyone`, `Sure, will do`, etc.):** **0**

## Limitations (Honest Disclosure)

- Both suites evaluate text-transcript extraction only. Real-world audio transcription accuracy depends on microphone quality, background noise, accents, and the selected `faster-whisper` model (`tiny` vs `base` vs `small`).
- No automated audio Word Error Rate (WER) benchmark is bundled in this repository yet.
- Target threshold from project brief: **at least 80%** of known action items extracted with the right owner and a source quote.

# Extraction Accuracy Table (5 Sample Meetings)

Measured using `python evaluate_accuracy.py` against `sample_meetings/expected_items.json`.

| Meeting | Expected | Extracted | Right Owner | Right Due Date | Source Quote | Ambiguity Flagged |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Client Website Redesign Feedback | 4 | 4 | 4 | 4 | 4 | — |
| Sprint Review & Webhook Rollout (Hinglish) | 4 | 4 | 4 | 4 | 4 | — |
| Mobile App v2.4 Release Readiness | 4 | 4 | 4 | 4 | 4 | — |
| Client Onboarding Ops Sync (Hinglish) | 4 | 4 | 4 | 4 | 4 | — |
| Q1 Internal Security Audit Review | 4 | 4 | 4 | 4 | 4 | Yes |
| **Total** | **20** | **20** | **20 (100%)** | **20 (100%)** | **20 (100%)** | **Pass** |

Target threshold from project brief: **at least 80%** of known action items extracted with the right owner and a source quote.

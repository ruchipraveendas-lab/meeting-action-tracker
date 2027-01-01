# End-to-End Sample Meetings Test Report

All 5 sample transcripts were uploaded through the real `POST /meetings` endpoint and verified against `sample_meetings/expected_items.json`. Every meeting page (`GET /meetings/<id>`) and printable minutes page (`GET /meetings/<id>/minutes`) returned HTTP 200.

## 1. Client Website Redesign Feedback (`01_client_website_redesign.txt`)
- **Meeting Date:** 2026-12-20 | **Language:** `en` | **Decisions:** 2 | **Processing Steps:** 3 | **Printable Minutes:** HTTP 200

| Action Item | Owner | Due Date | Timestamp | Ambiguous | Status | Result |
| --- | --- | --- | :---: | :---: | --- | :---: |
| Update the hero section mockups | Sneha Rao | 2026-12-22 | `01:58` | No | `pending_confirmation` | **PASS** |
| Fix the responsive header bug on iPhone Safari | Rahul Patel | 2026-12-28 | `02:34` | No | `pending_confirmation` | **PASS** |
| Run the Lighthouse performance audit | Priya Nair | 2026-12-29 | `03:45` | No | `pending_confirmation` | **PASS** |
| Configure the staging CDN cache headers | Aman Verma | 2026-12-30 | `04:55` | No | `pending_confirmation` | **PASS** |

## 2. Sprint Review & Webhook Rollout (Hinglish) (`02_sprint_review_hinglish.txt`)
- **Meeting Date:** 2026-12-21 | **Language:** `hi-en` | **Decisions:** 2 | **Processing Steps:** 3 | **Printable Minutes:** HTTP 200

| Action Item | Owner | Due Date | Timestamp | Ambiguous | Status | Result |
| --- | --- | --- | :---: | :---: | --- | :---: |
| Payment webhook ke edge-case tests likhne hain | Rahul Sharma | 2026-12-23 | `02:04` | No | `pending_confirmation` | **PASS** |
| Invoice PDF ka updated font spec bhejna hai | Sneha Rao | 2026-12-27 | `03:18` | No | `pending_confirmation` | **PASS** |
| Update the staging environment variables | Aman Verma | 2026-12-28 | `03:56` | No | `pending_confirmation` | **PASS** |
| API rate limit config check karna hai | Vikram Joshi | 2026-12-30 | `05:12` | No | `pending_confirmation` | **PASS** |

## 3. Mobile App v2.4 Release Readiness (`03_mobile_app_release.txt`)
- **Meeting Date:** 2026-12-19 | **Language:** `en` | **Decisions:** 2 | **Processing Steps:** 3 | **Printable Minutes:** HTTP 200

| Action Item | Owner | Due Date | Timestamp | Ambiguous | Status | Result |
| --- | --- | --- | :---: | :---: | --- | :---: |
| Fix the push notification fallback for Android 11 | Rahul Patel | 2026-12-21 | `02:11` | No | `pending_confirmation` | **PASS** |
| Generate the signed release bundle and checksum | Aman Verma | 2026-12-27 | `02:58` | No | `pending_confirmation` | **PASS** |
| Prepare the Play Store screenshots and release banner | Sneha Rao | 2026-12-28 | `03:40` | No | `pending_confirmation` | **PASS** |
| Share the release notes with the support team | Ananya Gupta | 2026-12-29 | `04:48` | No | `pending_confirmation` | **PASS** |

## 4. Client Onboarding Ops Sync (Hinglish) (`04_onboarding_ops_hinglish.txt`)
- **Meeting Date:** 2026-12-20 | **Language:** `hi-en` | **Decisions:** 1 | **Processing Steps:** 3 | **Printable Minutes:** HTTP 200

| Action Item | Owner | Due Date | Timestamp | Ambiguous | Status | Result |
| --- | --- | --- | :---: | :---: | --- | :---: |
| Create the client workspace setup script | Rahul Sharma | 2026-12-29 | `02:02` | No | `pending_confirmation` | **PASS** |
| Onboarding UAT checklist final karni hai | Priya Nair | 2026-12-26 | `02:45` | No | `pending_confirmation` | **PASS** |
| Set up automated daily database backups | Aman Verma | 2026-12-22 | `03:27` | No | `pending_confirmation` | **PASS** |
| Client security questionnaire complete karna hai | Vikram Joshi | 2026-12-30 | `04:39` | No | `pending_confirmation` | **PASS** |

## 5. Q1 Internal Security Audit Review (`05_q1_security_audit.txt`)
- **Meeting Date:** 2026-12-21 | **Language:** `en` | **Decisions:** 2 | **Processing Steps:** 3 | **Printable Minutes:** HTTP 200

| Action Item | Owner | Due Date | Timestamp | Ambiguous | Status | Result |
| --- | --- | --- | :---: | :---: | --- | :---: |
| Revoke the unused staging API key | Vikram Joshi | 2026-12-23 | `01:55` | No | `pending_confirmation` | **PASS** |
| Add strict request validation on the export endpoint | Rahul | 2026-12-29 | `02:32` | Yes | `pending_confirmation` | **PASS** |
| Enable access log retention for 180 days | Aman Verma | 2026-12-31 | `03:18` | No | `pending_confirmation` | **PASS** |
| Verify role-based access rules across settings pages | Priya Nair | 2026-12-28 | `04:28` | No | `pending_confirmation` | **PASS** |

## Summary
- **Expected Action Items:** 20
- **Extracted:** 20/20 (100%)
- **Right Owner:** 20/20 (100%)
- **Right Due Date:** 20/20 (100%)
- **With Source Quote:** 20/20 (100%)
- **Ambiguity Flag Verified:** Yes (`Rahul` flagged in Meeting 5)

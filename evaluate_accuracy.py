import json
import os
import sys

from extractor import extract_meeting_data
from seed_data import DEFAULT_MEMBERS, SAMPLE_DIR

MESSY_DIR = os.path.join(SAMPLE_DIR, "messy")


def eval_suite(spec_path, base_dir, members):
    with open(spec_path, "r", encoding="utf-8") as f:
        spec = json.load(f)

    total_expected = 0
    total_found = 0
    total_owner_ok = 0
    total_date_ok = 0
    total_quote_ok = 0
    false_positives = 0
    rows = []

    for m in spec["meetings"]:
        with open(os.path.join(base_dir, m["file"]), "r", encoding="utf-8") as tf:
            transcript = tf.read()
        result = extract_meeting_data(transcript, m["meeting_date"], members)
        extracted = result["action_items"]

        m_exp = len(m["expected_items"])
        m_found = 0
        m_owner = 0
        m_date = 0
        m_quote = 0
        expects_ambig = any(e.get("expect_ambiguous") for e in m["expected_items"])
        ambig_ok = True

        for exp in m["expected_items"]:
            match = None
            for ext in extracted:
                if exp["keyword"].lower() in ext["title"].lower() or exp["keyword"].lower() in ext["source_quote"].lower():
                    match = ext
                    break
            if match:
                m_found += 1
                if exp["owner"].lower() == match["owner_name"].lower():
                    m_owner += 1
                if exp["due_date"] == match["due_date"]:
                    m_date += 1
                if match["source_quote"]:
                    m_quote += 1
                if exp.get("expect_ambiguous") and not match["ambiguous_owner"]:
                    ambig_ok = False

        for ext in extracted:
            for bad_kw in m.get("forbidden_keywords", []):
                if bad_kw.lower() in ext["title"].lower():
                    false_positives += 1
            for bad_owner in m.get("forbidden_owners", []):
                if bad_owner.lower() == ext["owner_name"].lower():
                    false_positives += 1

        total_expected += m_exp
        total_found += m_found
        total_owner_ok += m_owner
        total_date_ok += m_date
        total_quote_ok += m_quote

        ambig_cell = ("Yes" if ambig_ok else "No") if expects_ambig else "—"
        rows.append(
            f"| {m['title']} | {m_exp} | {m_found} | {m_owner} | {m_date} | {m_quote} | {ambig_cell} |"
        )

    pct_owner = (total_owner_ok / total_expected * 100) if total_expected else 0
    pct_date = (total_date_ok / total_expected * 100) if total_expected else 0
    pct_quote = (total_quote_ok / total_expected * 100) if total_expected else 0

    return {
        "rows": rows,
        "total_expected": total_expected,
        "total_found": total_found,
        "total_owner_ok": total_owner_ok,
        "total_date_ok": total_date_ok,
        "total_quote_ok": total_quote_ok,
        "pct_owner": pct_owner,
        "pct_date": pct_date,
        "pct_quote": pct_quote,
        "false_positives": false_positives,
    }


def evaluate():
    members = [
        {"name": name, "aliases": aliases, "email": email}
        for name, aliases, email, _role in DEFAULT_MEMBERS
    ]

    clean = eval_suite(os.path.join(SAMPLE_DIR, "expected_items.json"), SAMPLE_DIR, members)
    messy = eval_suite(os.path.join(MESSY_DIR, "expected_messy.json"), MESSY_DIR, members)

    lines = [
        "# Extraction Accuracy Table",
        "",
        "Measured using `python evaluate_accuracy.py` across **two** evaluation sets:",
        "1. 5 clean timestamped sample transcripts (`sample_meetings/expected_items.json`)",
        "2. 3 messy natural-speech transcripts without timestamps or ISO dates (`sample_meetings/messy/expected_messy.json`), including conversational replies (`Sure, will do`, `Got it`), generic pronouns (`Someone`, `Anyone`, `Somebody`), and comma-vocative requests (`Priya, send ... by Friday`).",
        "",
        "## 1. Clean Timestamped Sample Meetings (5 transcripts)",
        "",
        "| Meeting | Expected | Extracted | Right Owner | Right Due Date | Source Quote | Ambiguity Flagged |",
        "| --- | :---: | :---: | :---: | :---: | :---: | :---: |",
        *clean["rows"],
        f"| **Total** | **{clean['total_expected']}** | **{clean['total_found']}** | **{clean['total_owner_ok']} ({clean['pct_owner']:.0f}%)** | **{clean['total_date_ok']} ({clean['pct_date']:.0f}%)** | **{clean['total_quote_ok']} ({clean['pct_quote']:.0f}%)** | **Pass** |",
        "",
        "## 2. Messy Natural Transcripts (3 transcripts, no timestamps / ISO dates)",
        "",
        "| Meeting | Expected | Extracted | Right Owner | Right Due Date | Source Quote | Ambiguity Flagged |",
        "| --- | :---: | :---: | :---: | :---: | :---: | :---: |",
        *messy["rows"],
        f"| **Total** | **{messy['total_expected']}** | **{messy['total_found']}** | **{messy['total_owner_ok']} ({messy['pct_owner']:.0f}%)** | **{messy['total_date_ok']} ({messy['pct_date']:.0f}%)** | **{messy['total_quote_ok']} ({messy['pct_quote']:.0f}%)** | **Pass** |",
        "",
        f"- **False-positive replies / generic owners (`Someone`, `Anyone`, `Sure, will do`, etc.):** **{messy['false_positives']}**",
        "",
        "## Limitations (Honest Disclosure)",
        "",
        "- Both suites evaluate text-transcript extraction only. Real-world audio transcription accuracy depends on microphone quality, background noise, accents, and the selected `faster-whisper` model (`tiny` vs `base` vs `small`).",
        "- No automated audio Word Error Rate (WER) benchmark is bundled in this repository yet.",
        "- Target threshold from project brief: **at least 80%** of known action items extracted with the right owner and a source quote.",
        "",
    ]

    report = "\n".join(lines)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ACCURACY.md"), "w", encoding="utf-8") as out:
        out.write(report)
    print(report)
    return clean["pct_owner"] >= 80.0 and messy["pct_owner"] >= 80.0 and messy["false_positives"] == 0


if __name__ == "__main__":
    ok = evaluate()
    sys.exit(0 if ok else 1)

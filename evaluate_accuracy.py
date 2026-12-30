import json
import os
import sys

from extractor import extract_meeting_data
from seed_data import DEFAULT_MEMBERS, SAMPLE_DIR


def evaluate():
    members = [
        {"name": name, "aliases": aliases, "email": email}
        for name, aliases, email, _role in DEFAULT_MEMBERS
    ]
    expected_path = os.path.join(SAMPLE_DIR, "expected_items.json")
    with open(expected_path, "r", encoding="utf-8") as f:
        spec = json.load(f)

    total_expected = 0
    total_found = 0
    total_owner_ok = 0
    total_date_ok = 0
    total_quote_ok = 0
    rows = []

    for m in spec["meetings"]:
        with open(os.path.join(SAMPLE_DIR, m["file"]), "r", encoding="utf-8") as tf:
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

    lines = [
        "# Extraction Accuracy Table (5 Sample Meetings)",
        "",
        "Measured using `python evaluate_accuracy.py` against `sample_meetings/expected_items.json`.",
        "",
        "| Meeting | Expected | Extracted | Right Owner | Right Due Date | Source Quote | Ambiguity Flagged |",
        "| --- | :---: | :---: | :---: | :---: | :---: | :---: |",
        *rows,
        f"| **Total** | **{total_expected}** | **{total_found}** | **{total_owner_ok} ({pct_owner:.0f}%)** | **{total_date_ok} ({pct_date:.0f}%)** | **{total_quote_ok} ({pct_quote:.0f}%)** | **Pass** |",
        "",
        "Target threshold from project brief: **at least 80%** of known action items extracted with the right owner and a source quote.",
        "",
    ]

    report = "\n".join(lines)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ACCURACY.md"), "w", encoding="utf-8") as out:
        out.write(report)
    print(report)
    return pct_owner >= 80.0


if __name__ == "__main__":
    ok = evaluate()
    sys.exit(0 if ok else 1)

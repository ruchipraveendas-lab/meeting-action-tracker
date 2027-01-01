import json
import os
import re
import urllib.request
from datetime import date, timedelta

WEEKDAYS = {
    "monday": 0,
    "mon": 0,
    "somwar": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "mangalwar": 1,
    "wednesday": 2,
    "wed": 2,
    "budhwar": 2,
    "thursday": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "guruwar": 3,
    "friday": 4,
    "fri": 4,
    "shukrawar": 4,
    "saturday": 5,
    "sat": 5,
    "shaniwar": 5,
    "sunday": 6,
    "sun": 6,
    "raviwar": 6,
}

MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

ACTION_KEYWORDS = [
    "action:",
    "action item:",
    "todo:",
    "to do:",
    "task:",
    "will ",
    "needs to ",
    "need to ",
    "should ",
    "has to ",
    "must ",
    "assigned to ",
    "please ",
    "responsible for ",
    "take care of ",
    "follow up ",
    "ko ",
    "karega",
    "karegi",
    "karenge",
    "karna hai",
    "karni hai",
    "karne hain",
    "likhne hain",
    "bhejna hai",
    "bhejni hai",
    "check karna",
    "update karna",
    "complete karna",
    "final karni",
]

DECISION_KEYWORDS = [
    "decided to",
    "we decided",
    "decision:",
    "agreed to",
    "agreed that",
    "we agreed",
    "finalized",
    "approved",
    "humne decide kiya",
    "decide hua",
    "tay hua",
    "faisla hua",
]

REQUEST_VERBS = (
    "send",
    "share",
    "prepare",
    "update",
    "fix",
    "create",
    "review",
    "check",
    "schedule",
    "complete",
    "finish",
    "finalize",
    "deploy",
    "upload",
    "submit",
    "write",
    "add",
    "verify",
    "revoke",
    "configure",
    "enable",
    "run",
    "draft",
    "email",
    "call",
    "ping",
    "move",
    "test",
    "document",
    "merge",
    "push",
    "build",
    "clean",
    "remove",
    "delete",
    "book",
    "coordinate",
    "handle",
    "set up",
    "follow up",
    "take care of",
    "look into",
    "bhejo",
    "bhej",
    "karo",
    "dekh",
)

REQUEST_VERB_PATTERN = "|".join(sorted((re.escape(v) for v in REQUEST_VERBS), key=len, reverse=True))

REPLY_ONLY_RE = re.compile(
    r"^(?:sure|yes|yeah|yep|yup|ok|okay|alright|got it|sounds good|will do|i will do|i'll do|"
    r"on it|noted|thanks|thank you|great|good|fine|done|roger|cool|no problem|np|makes sense|true|same|agreed|perfect)"
    r"(?:[\s,\.!]+(?:sure|yes|yeah|ok|okay|will do|i will|i'll do it|got it|thanks|thank you|boss|bro|team|all|everyone|too|that|it|now|soon|later))*[\s,\.!]*$",
    re.IGNORECASE,
)

NON_NAME_WORDS = {
    "action",
    "action item",
    "todo",
    "to do",
    "task",
    "note",
    "notes",
    "decision",
    "summary",
    "we",
    "team",
    "everyone",
    "everybody",
    "someone",
    "somebody",
    "anyone",
    "anybody",
    "nobody",
    "no one",
    "all",
    "folks",
    "guys",
    "guy",
    "person",
    "people",
    "client",
    "customer",
    "manager",
    "lead",
    "boss",
    "sir",
    "madam",
    "i",
    "you",
    "he",
    "she",
    "they",
    "it",
    "this",
    "that",
    "please",
    "host",
    "speaker",
    "humne",
    "aaj",
    "chalo",
    "hey",
    "hi",
    "hello",
    "sure",
    "ok",
    "okay",
    "yes",
    "yeah",
    "yep",
    "no",
    "thanks",
    "thank",
    "great",
    "good",
    "fine",
    "done",
    "noted",
    "maybe",
    "also",
    "actually",
    "basically",
    "let",
    "lets",
    "let's",
    "next",
    "then",
    "after",
    "before",
}


def parse_line(raw_line):
    line = raw_line.strip()
    if not line:
        return "", ""
    line = re.sub(r"^[\-\*\u2022]+\s*", "", line).strip()
    timestamp = ""
    ts_match = re.match(r"^[\[\(]?(\d{1,2}:\d{2}(?::\d{2})?)[\]\)]?\s*[-:]?\s*(.*)$", line)
    if ts_match:
        timestamp = ts_match.group(1)
        line = ts_match.group(2).strip()
    return timestamp, line


def split_entries(text):
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    entries = []
    for raw_line in cleaned.split("\n"):
        timestamp, line = parse_line(raw_line)
        if not line:
            continue
        sub_parts = re.split(r"(?<=[.!?])\s+", line)
        for item in sub_parts:
            item = item.strip()
            if len(item) >= 8:
                entries.append((timestamp, item))
    return entries


def parse_base_date(base_date_str):
    if base_date_str:
        try:
            return date.fromisoformat(base_date_str[:10])
        except ValueError:
            pass
    return date.today()


def detect_due_date(sentence, base_date):
    low = sentence.lower()

    iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", low)
    if iso_match:
        try:
            return date.fromisoformat(iso_match.group(1)).isoformat()
        except ValueError:
            pass

    if any(w in low for w in ["today", "eod", "end of day", "aaj"]):
        return base_date.isoformat()

    if any(w in low for w in ["tomorrow", "kal tak", "kal subah", "kal shaam", " kal "]):
        return (base_date + timedelta(days=1)).isoformat()

    if "parso" in low or "day after tomorrow" in low:
        return (base_date + timedelta(days=2)).isoformat()

    if "next week" in low or "agle hafte" in low:
        return (base_date + timedelta(days=7)).isoformat()

    month_names = "|".join(sorted(MONTHS.keys(), key=len, reverse=True))
    m1 = re.search(rf"\b({month_names})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", low)
    if m1:
        month = MONTHS[m1.group(1)]
        day = int(m1.group(2))
        try:
            target = date(base_date.year, month, day)
            if target < base_date - timedelta(days=1):
                target = date(base_date.year + 1, month, day)
            return target.isoformat()
        except ValueError:
            pass

    m2 = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({month_names})\b", low)
    if m2:
        day = int(m2.group(1))
        month = MONTHS[m2.group(2)]
        try:
            target = date(base_date.year, month, day)
            if target < base_date - timedelta(days=1):
                target = date(base_date.year + 1, month, day)
            return target.isoformat()
        except ValueError:
            pass

    day_names = "|".join(sorted(WEEKDAYS.keys(), key=len, reverse=True))
    day_match = re.search(rf"\b(?:by|on|before|next|this)?\s*({day_names})\b", low)
    if day_match:
        target_weekday = WEEKDAYS[day_match.group(1)]
        days_ahead = (target_weekday - base_date.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7
        if "next " in day_match.group(0) and days_ahead < 7:
            days_ahead += 7
        return (base_date + timedelta(days=days_ahead)).isoformat()

    return ""


def detect_priority(sentence):
    low = sentence.lower()
    if any(w in low for w in ["urgent", "asap", "critical", "immediately", "high priority", "today", "aaj", "zaroori"]):
        return "high"
    if any(w in low for w in ["low priority", "whenever", "no rush", "later", "optional", "baad me"]):
        return "low"
    return "medium"


def normalize_members(members):
    normalized = []
    if not members:
        return normalized
    for m in members:
        if isinstance(m, str):
            name = m.strip()
            if name:
                normalized.append({"name": name, "email": "", "aliases": ""})
        else:
            name = (m["name"] if "name" in m.keys() else "").strip()
            if name:
                normalized.append(
                    {
                        "name": name,
                        "email": (m["email"] if "email" in m.keys() else "") or "",
                        "aliases": (m["aliases"] if "aliases" in m.keys() else "") or "",
                    }
                )
    return normalized


def strip_speaker_prefix(sentence):
    m = re.match(r"^([A-Za-z][A-Za-z ]{1,30}):\s+(.*)$", sentence.strip())
    if m:
        label = m.group(1).strip()
        if label.lower() not in {"action", "action item", "todo", "to do", "task", "decision", "note", "notes", "summary", "owner"}:
            return label, m.group(2).strip()
    return "", sentence.strip()


def is_conversational_reply(body):
    cleaned = body.strip()
    if not cleaned:
        return True
    if REPLY_ONLY_RE.match(cleaned):
        return True
    words = re.findall(r"[A-Za-z]+", cleaned)
    if len(words) < 3:
        return True
    return False


def match_member_name(raw_name, member_list):
    token = raw_name.strip(" .,:;@-")
    if not token or token.lower() in NON_NAME_WORDS:
        return "Unassigned", "", True, "No clear owner detected"

    low = token.lower()
    exact = []
    first_matches = []
    for m in member_list:
        m_low = m["name"].lower()
        aliases = [a.strip().lower() for a in m["aliases"].split(",") if a.strip()]
        if low == m_low or low in aliases:
            exact.append(m)
        elif m_low.split()[0] == low:
            first_matches.append(m)

    if len(exact) == 1:
        return exact[0]["name"], exact[0]["email"], False, ""
    if len(exact) > 1:
        names = ", ".join(m["name"] for m in exact)
        return token.title(), "", True, f"Multiple members matched: {names}"
    if len(first_matches) == 1:
        return first_matches[0]["name"], first_matches[0]["email"], False, ""
    if len(first_matches) > 1:
        names = ", ".join(m["name"] for m in first_matches)
        return token.title(), "", True, f"Ambiguous first name matches: {names}"

    if len(token.split()) <= 2 and token[0].isalpha():
        return token.title(), "", False, ""
    return "Unassigned", "", True, "Owner could not be matched to a team member"


def detect_owner(sentence, member_list):
    speaker_label, body = strip_speaker_prefix(sentence)

    at_match = re.search(r"@([A-Za-z][A-Za-z0-9_]*)", body)
    if at_match:
        return match_member_name(at_match.group(1), member_list)

    assign_match = re.search(
        r"(?:assigned to|owner[:\s]+)\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
        body,
        re.IGNORECASE,
    )
    if assign_match:
        return match_member_name(assign_match.group(1), member_list)

    vocative_match = re.match(
        r"^(?:[Hh]ey\s+|[Hh]i\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?),\s+(?:please\s+|can you\s+|could you\s+|kindly\s+)?",
        body,
    )
    if vocative_match and vocative_match.group(1).lower() not in NON_NAME_WORDS:
        return match_member_name(vocative_match.group(1), member_list)

    full_matches = []
    for m in sorted(member_list, key=lambda x: len(x["name"]), reverse=True):
        if re.search(rf"\b{re.escape(m['name'])}\b", body, re.IGNORECASE):
            full_matches.append(m)
    if len(full_matches) == 1:
        return full_matches[0]["name"], full_matches[0]["email"], False, ""

    first_token_match = re.match(
        r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:will|needs? to|should|has to|must|to|ko)\b",
        body,
    )
    if first_token_match:
        return match_member_name(first_token_match.group(1), member_list)

    for m in sorted(member_list, key=lambda x: len(x["name"].split()[0]), reverse=True):
        first = m["name"].split()[0]
        if re.match(rf"^{re.escape(first)}\b", body, re.IGNORECASE):
            return match_member_name(first, member_list)

    if speaker_label and speaker_label.lower() not in NON_NAME_WORDS:
        return match_member_name(speaker_label, member_list)

    return "Unassigned", "", True, "No owner mentioned in this sentence"


def is_decision_sentence(sentence):
    _speaker, body = strip_speaker_prefix(sentence)
    low = body.lower()
    if low.endswith("?"):
        return False
    return any(kw in low for kw in DECISION_KEYWORDS)


def is_vocative_request(body):
    pattern = (
        rf"^(?:[Hh]ey\s+|[Hh]i\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?),\s+"
        rf"(?:please\s+|can you\s+|could you\s+|kindly\s+)?(?:{REQUEST_VERB_PATTERN})\b"
    )
    m = re.match(pattern, body)
    if m and m.group(1).lower() not in NON_NAME_WORDS:
        return True
    return False


def is_action_sentence(sentence):
    _speaker, body = strip_speaker_prefix(sentence)
    low = body.lower()

    if is_decision_sentence(sentence):
        return False
    if is_conversational_reply(body):
        return False

    if re.match(r"^(?:action item|action|todo|to do|task)\s*:", low):
        return True

    if is_vocative_request(body):
        return True

    if low.endswith("?"):
        return False

    if re.search(r"\b(?:i'll|i will|we will)\s+(?:see|check later|think about it|let you know)\b", low):
        return False

    if any(re.search(rf"\b{re.escape(kw.strip())}\b", low) if kw.strip().isalpha() else kw in low for kw in ACTION_KEYWORDS):
        if re.search(r"\b(?:is|was|are|were)\b", low) and "will " not in low and "needs to " not in low and "ko " not in low and "by " not in low:
            return False
        if re.search(r"\bwill do\b", low) and len(re.findall(r"[A-Za-z]+", low)) <= 4:
            return False
        return True

    if re.search(r"@[A-Za-z]+", body):
        return True
    return False


def clean_task_title(sentence, owner_name):
    _speaker, body = strip_speaker_prefix(sentence)
    title = body.strip()
    title = re.sub(r"^(?:action item|action|todo|to do|task)\s*:\s*", "", title, flags=re.IGNORECASE)

    if owner_name and owner_name != "Unassigned":
        first = owner_name.split()[0]
        title = re.sub(rf"^(?:hey\s+|hi\s+)?{re.escape(owner_name)}\s*,\s*(?:please\s+|can you\s+|could you\s+|kindly\s+)?", "", title, flags=re.IGNORECASE)
        title = re.sub(rf"^(?:hey\s+|hi\s+)?{re.escape(first)}\s*,\s*(?:please\s+|can you\s+|could you\s+|kindly\s+)?", "", title, flags=re.IGNORECASE)
        title = re.sub(
            rf"^{re.escape(owner_name)}\s+(?:will|needs? to|should|has to|must|to|ko)\s+",
            "",
            title,
            flags=re.IGNORECASE,
        )
        title = re.sub(
            rf"^{re.escape(first)}\s+(?:will|needs? to|should|has to|must|to|ko)\s+",
            "",
            title,
            flags=re.IGNORECASE,
        )

    title = re.sub(r"^(?:someone|somebody|anyone|please)\s+(?:will|needs? to|should|has to|must)?\s*", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s*[\(\[]?\bassigned to\s+[A-Za-z ]+[\)\]]?\s*$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s*\bowner\s*:\s*[A-Za-z ]+\s*$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s+@[A-Za-z][A-Za-z0-9_]*", "", title)
    title = re.sub(r"\s+by\s+\d{4}-\d{2}-\d{2}\b", "", title, flags=re.IGNORECASE)
    title = title.strip(" .,-;:?")

    if not title:
        title = body.strip()

    return title[0].upper() + title[1:]


def clean_decision_text(sentence):
    text = re.sub(r"^[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s*:\s*", "", sentence).strip()
    text = re.sub(r"^decision\s*:\s*", "", text, flags=re.IGNORECASE).strip()
    return text[0].upper() + text[1:] if text else sentence


def build_summary(entries, decisions, actions):
    parts = []
    if entries:
        first_line = re.sub(r"^[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s*:\s*", "", entries[0][1]).strip()
        if first_line:
            parts.append(first_line)
    if decisions:
        parts.append(f"{len(decisions)} key decision(s) recorded.")
    if actions:
        owners = sorted({a["owner_name"] for a in actions if a["owner_name"] != "Unassigned"})
        owner_text = f" across {', '.join(owners)}" if owners else ""
        parts.append(f"{len(actions)} action item(s) identified{owner_text}.")
    return " ".join(parts)


def try_ollama_extract(transcript, meeting_date, member_list):
    ollama_url = os.environ.get("OLLAMA_URL", "").strip().rstrip("/")
    ollama_model = os.environ.get("OLLAMA_MODEL", "").strip()
    if not ollama_url or not ollama_model:
        return None

    member_names = ", ".join(m["name"] for m in member_list)
    prompt = (
        f"Extract meeting data as strict JSON with keys: summary (string), "
        f"decisions (list of strings), action_items (list of objects with title, owner_name, due_date YYYY-MM-DD or empty, "
        f"priority low/medium/high, source_quote, source_timestamp). "
        f"Meeting date: {meeting_date}. Team members: {member_names}.\n\nTranscript:\n{transcript}"
    )

    body = json.dumps({"model": ollama_model, "prompt": prompt, "stream": False, "format": "json"}).encode("utf-8")
    req = urllib.request.Request(
        f"{ollama_url}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            parsed = json.loads(payload.get("response", "{}"))
            if isinstance(parsed.get("action_items"), list):
                return parsed
    except Exception:
        return None
    return None


def extract_meeting_data(transcript, meeting_date="", members=None):
    if not transcript or not transcript.strip():
        return {"summary": "", "decisions": [], "action_items": [], "engine": "rule-based"}

    base_date = parse_base_date(meeting_date)
    member_list = normalize_members(members)

    llm_data = try_ollama_extract(transcript, meeting_date, member_list)
    if llm_data:
        items = []
        for raw in llm_data.get("action_items", []):
            title = (raw.get("title") or "").strip()
            if not title:
                continue
            raw_owner = (raw.get("owner_name") or "Unassigned").strip()
            owner_name, owner_email, ambiguous, reason = match_member_name(raw_owner, member_list)
            items.append(
                {
                    "title": title,
                    "owner_name": owner_name,
                    "owner_email": owner_email,
                    "ambiguous_owner": ambiguous,
                    "ambiguous_reason": reason,
                    "due_date": (raw.get("due_date") or "").strip(),
                    "priority": raw.get("priority", "medium") if raw.get("priority") in ("low", "medium", "high") else "medium",
                    "source_quote": (raw.get("source_quote") or title).strip(),
                    "source_timestamp": (raw.get("source_timestamp") or "").strip(),
                }
            )
        decisions = [{"text": str(d).strip(), "timestamp": ""} for d in llm_data.get("decisions", []) if str(d).strip()]
        return {
            "summary": (llm_data.get("summary") or "").strip(),
            "decisions": decisions,
            "action_items": items,
            "engine": f"ollama:{os.environ.get('OLLAMA_MODEL')}",
        }

    entries = split_entries(transcript)
    decisions = []
    seen_decisions = set()
    actions = []
    seen_titles = set()

    for timestamp, sentence in entries:
        if is_decision_sentence(sentence):
            d_text = clean_decision_text(sentence)
            if d_text.lower() not in seen_decisions:
                seen_decisions.add(d_text.lower())
                decisions.append({"text": d_text, "timestamp": timestamp})
            continue

        if not is_action_sentence(sentence):
            continue

        owner_name, owner_email, ambiguous, reason = detect_owner(sentence, member_list)
        title = clean_task_title(sentence, owner_name)
        key = title.lower()
        if len(title) < 5 or key in seen_titles:
            continue
        seen_titles.add(key)

        actions.append(
            {
                "title": title,
                "owner_name": owner_name,
                "owner_email": owner_email,
                "ambiguous_owner": ambiguous,
                "ambiguous_reason": reason,
                "due_date": detect_due_date(sentence, base_date),
                "priority": detect_priority(sentence),
                "source_quote": sentence,
                "source_timestamp": timestamp,
            }
        )

    return {
        "summary": build_summary(entries, decisions, actions),
        "decisions": decisions,
        "action_items": actions,
        "engine": "rule-based (EN + Hinglish)",
    }


def extract_action_items(transcript, meeting_date="", participants=None):
    return extract_meeting_data(transcript, meeting_date, participants)["action_items"]

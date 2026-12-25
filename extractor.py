import re
from datetime import date, timedelta

WEEKDAYS = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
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
    "send ",
    "prepare ",
    "share ",
    "submit ",
    "fix ",
    "update ",
    "create ",
    "review ",
    "schedule ",
    "complete ",
    "finish ",
    "finalize ",
    "check ",
    "deploy ",
]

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
    "all",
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
}


def split_sentences(text):
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    parts = []
    for line in cleaned.split("\n"):
        line = re.sub(r"^[\-\*\u2022\d\.\)\s]+", "", line).strip()
        if not line:
            continue
        sub_parts = re.split(r"(?<=[.!?])\s+", line)
        for item in sub_parts:
            item = item.strip()
            if len(item) >= 8:
                parts.append(item)
    return parts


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

    if "today" in low or "eod" in low or "end of day" in low:
        return base_date.isoformat()

    if "tomorrow" in low:
        return (base_date + timedelta(days=1)).isoformat()

    if "next week" in low:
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
    if any(word in low for word in ["urgent", "asap", "critical", "immediately", "high priority", "today", "eod"]):
        return "high"
    if any(word in low for word in ["low priority", "whenever", "no rush", "later", "optional"]):
        return "low"
    return "medium"


def clean_owner(raw_name, known_names):
    name = raw_name.strip(" .,:;@-")
    if not name:
        return ""
    low = name.lower()
    if low in NON_NAME_WORDS:
        return ""
    for known in known_names:
        if known.lower() == low:
            return known
    if len(name.split()) <= 2 and name[0].isalpha():
        return name.title()
    return ""


def detect_owner(sentence, known_names):
    at_match = re.search(r"@([A-Za-z][A-Za-z0-9_]*)", sentence)
    if at_match:
        owner = clean_owner(at_match.group(1), known_names)
        if owner:
            return owner

    assign_match = re.search(
        r"(?:assigned to|owner[:\s]+)\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
        sentence,
        re.IGNORECASE,
    )
    if assign_match:
        owner = clean_owner(assign_match.group(1), known_names)
        if owner:
            return owner

    for known in sorted(known_names, key=len, reverse=True):
        pattern = rf"\b{re.escape(known)}\b"
        if re.search(pattern, sentence, re.IGNORECASE):
            return known

    prefix_match = re.match(
        r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:will|needs? to|should|has to|must|to)\b",
        sentence,
    )
    if prefix_match:
        owner = clean_owner(prefix_match.group(1), known_names)
        if owner:
            return owner

    colon_match = re.match(r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*:\s*", sentence)
    if colon_match:
        owner = clean_owner(colon_match.group(1), known_names)
        if owner:
            return owner

    return "Unassigned"


def clean_task_title(sentence, owner_name):
    title = sentence.strip()
    title = re.sub(r"^(?:action item|action|todo|to do|task)\s*:\s*", "", title, flags=re.IGNORECASE)

    if owner_name and owner_name != "Unassigned":
        title = re.sub(rf"^{re.escape(owner_name)}\s*:\s*", "", title, flags=re.IGNORECASE)
        title = re.sub(
            rf"^{re.escape(owner_name)}\s+(?:will|needs? to|should|has to|must|to)\s+",
            "",
            title,
            flags=re.IGNORECASE,
        )

    title = re.sub(r"\s*[\(\[]?\bassigned to\s+[A-Za-z ]+[\)\]]?\s*$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s*\bowner\s*:\s*[A-Za-z ]+\s*$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s+@[A-Za-z][A-Za-z0-9_]*", "", title)
    title = title.strip(" .,-;:")

    if not title:
        title = sentence.strip()

    return title[0].upper() + title[1:]


def is_action_sentence(sentence, known_names):
    low = sentence.lower()
    if re.match(r"^(?:action item|action|todo|to do|task)\s*:", low):
        return True
    if low.endswith("?"):
        return False
    for kw in ACTION_KEYWORDS:
        if kw in low:
            return True
    if re.search(r"@[A-Za-z]+", sentence):
        return True
    for known in known_names:
        if re.search(rf"\b{re.escape(known)}\b", sentence, re.IGNORECASE) and any(
            w in low for w in ["by ", "tomorrow", "today", "friday", "monday", "tuesday", "wednesday", "thursday"]
        ):
            return True
    return False


def extract_action_items(transcript, meeting_date="", participants=None):
    if not transcript or not transcript.strip():
        return []

    base_date = parse_base_date(meeting_date)
    known_names = []
    if participants:
        for name in participants:
            name = name.strip()
            if name and name not in known_names:
                known_names.append(name)

    results = []
    seen_titles = set()

    for sentence in split_sentences(transcript):
        if not is_action_sentence(sentence, known_names):
            continue

        owner = detect_owner(sentence, known_names)
        title = clean_task_title(sentence, owner)
        key = title.lower()
        if len(title) < 5 or key in seen_titles:
            continue
        seen_titles.add(key)

        results.append(
            {
                "title": title,
                "owner_name": owner,
                "due_date": detect_due_date(sentence, base_date),
                "priority": detect_priority(sentence),
                "source_quote": sentence,
            }
        )

    return results

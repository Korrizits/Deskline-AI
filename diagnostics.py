"""Opt-in rolling record of the last 30 recognized requests. No audio or replies."""

from datetime import datetime
import json
from pathlib import Path
import re
import time

ENABLE = Path(".local/log-questions")
RECENT = Path(".local/questions.jsonl")
LIMIT = 30
MAX_AGE = 24 * 60 * 60


def recent(now):
    if not RECENT.exists():
        return []
    rows = []
    for line in RECENT.read_text("utf8").splitlines()[-LIMIT:]:
        try:
            row = json.loads(line)
            if 0 <= now - row["timestamp"] < MAX_AGE:
                rows.append(row)
        except (ValueError, TypeError, KeyError):
            continue
    return rows


def save(rows):
    if not rows:
        RECENT.unlink(missing_ok=True)
        return
    tmp = RECENT.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(row) + "\n" for row in rows[-LIMIT:]), encoding="utf8")
    tmp.replace(RECENT)


def record(text, route, elapsed):
    if not ENABLE.is_file():
        return
    if route in ("memory", "background", "document", "t3"):
        text = "[private assistant request]"
    elif route == "files":
        text = "[local file request]"
    elif route == "terminal":
        text = "[terminal request]"
    elif re.search(
        r"\b(?:password|pin|passcode|secret|credit card|social security|access code|api key)\b",
        text,
    ):
        text = "[sensitive request]"
    elif re.search(
        r"\b(?:note|notes|remember that|write down|task|tasks|remind me|call me|timer|alarm|wake me up)\b",
        text,
    ):
        text = "[private task or reminder]"
    now = time.time()
    rows = recent(now)
    rows.append(
        dict(
            timestamp=now,
            time=datetime.now().isoformat(timespec="seconds"),
            heard=text[:350],
            route=route,
            recognition_ms=round(elapsed * 1000),
        )
    )
    save(rows)


def expire():
    if RECENT.exists():
        save(recent(time.time()) if ENABLE.is_file() else [])

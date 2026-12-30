"""Read-only, bounded Windows file metadata queries. Never open files or follow links."""

from collections import deque
from dataclasses import dataclass
from pathlib import Path
import os
import re
import stat
import time

from spoken import is_code

FOLDERS = ("Downloads", "Documents", "Desktop", "Videos", "Pictures", "Music")
ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
COUNTS = "zero one two three four five six seven eight nine ten".split()
SCOPE = re.compile(r"\b(downloads?|documents?|desktop|videos?|pictures?|photos?|music)\b")
SORT = re.compile(
    r"\b(largest|biggest|heaviest|newest|latest|most recent|oldest|smallest|recently modified|recent)\b"
)
NUMBER = re.compile(r"\b([0-9]+|one|two|three|four|five|six|seven|eight|nine|ten)\b")
FIND = re.compile(
    r"^(?:get|show|find|list|what|which|give|tell|check|name|read|search|look|how|where|biggest|largest|newest|oldest|latest|top|my)\b"
)
EXTENSIONS = {
    "videos": {".mp4", ".mkv", ".avi", ".wmv", ".mov", ".webm"},
    "photos": {".jpg", ".jpeg", ".png", ".heic", ".webp", ".gif"},
    "pdfs": {".pdf"},
    "images": {".jpg", ".jpeg", ".png", ".heic", ".webp", ".gif"},
}


@dataclass(frozen=True)
class Entry:
    path: Path
    size: int
    modified: float

    def label(self):
        name = self.path.name
        if is_code(name) or re.fullmatch(r"[\da-f-]{22,}\.\w+", name, re.I):
            return (
                "a file in " + self.path.parent.name
                if not is_code(self.path.parent.name)
                else "a file"
            )
        return re.sub(r"[_-]+", " ", name)[:50]


@dataclass
class Selection:
    scope: str
    order: str
    count: int
    files: list
    incomplete: bool
    kind: str = "files"


class CallHistory(list):
    """Only conversation messages enter model context. Paths stay on the PC."""

    selection = None
    last_answer = ""
    last_topic = ""


def roots(scope):
    return [Path.home() / name for name in FOLDERS if not scope or name.lower() == scope]


def scan(folders, order, count, cancelled, kind="files", limit=40000, seconds=4):
    remaining = deque(folders)
    files = []
    visited = 0
    incomplete = False
    deadline = time.monotonic() + seconds
    extensions = EXTENSIONS.get(kind)
    while remaining:
        folder = remaining.popleft()
        if cancelled and cancelled():
            raise InterruptedError
        try:
            if (
                getattr(folder.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or folder.is_symlink()
            ):
                incomplete = True
                continue
            with os.scandir(folder) as children:
                for item in children:
                    visited += 1
                    if visited > limit or time.monotonic() > deadline:
                        incomplete = True
                        remaining.clear()
                        break
                    if visited % 128 == 0 and cancelled and cancelled():
                        raise InterruptedError
                    if item.name.startswith(".") or item.name.lower() in (
                        "desktop.ini",
                        "thumbs.db",
                        "node_modules",
                        "__pycache__",
                    ):
                        continue
                    try:
                        meta = item.stat(follow_symlinks=False)
                    except OSError:
                        incomplete = True
                        continue
                    flags = getattr(meta, "st_file_attributes", 0)
                    if flags & (
                        stat.FILE_ATTRIBUTE_REPARSE_POINT
                        | stat.FILE_ATTRIBUTE_HIDDEN
                        | stat.FILE_ATTRIBUTE_SYSTEM
                    ):
                        continue
                    if stat.S_ISDIR(meta.st_mode):
                        remaining.append(Path(item.path))
                    elif stat.S_ISREG(meta.st_mode) and (
                        not extensions or Path(item.path).suffix.lower() in extensions
                    ):
                        files.append(Entry(Path(item.path), meta.st_size, meta.st_mtime))
        except InterruptedError:
            raise
        except FileNotFoundError:
            continue
        except OSError:
            incomplete = True
    by_date = order in ("newest", "oldest")
    files.sort(
        key=lambda f: (f.modified if by_date else f.size, f.path.name.casefold()),
        reverse=order not in ("smallest", "oldest"),
    )
    return files[:count], incomplete


def size(value):
    for unit, scale in (("gigabytes", 2**30), ("megabytes", 2**20), ("kilobytes", 1024)):
        if value >= scale:
            return f"{value / scale:.1f}".replace(".0", "") + " " + unit
    return f"{value} bytes"


def scope_for(text):
    m = SCOPE.search(text)
    if not m:
        return ""
    key = m[1]
    if key.startswith("photo"):
        return "pictures"
    return next(
        (folder.lower() for folder in FOLDERS if folder.lower().rstrip("s") == key.rstrip("s")), ""
    )


def respond(text, history, cancelled=None, emit=None):
    """Return None when the user is asking for something other than file metadata."""
    text = re.sub(
        r"^(?:(?:can you|could you|would you|please|i want you to|go ahead and) )+", "", text
    )
    if re.search(
        r"\b(?:the command|a script|file extension|how do i|how to|what is a file)\b", text
    ):
        return None
    if re.search(
        r"\b(?:taking up|eating|using)\b.*\b(?:storage|disk space|space on my (?:computer|laptop|drive))\b",
        text,
    ) and text.startswith(("what", "which", "show", "find")):
        text = "show me the three largest files"
    if re.search(r"\b(?:largest|biggest|newest|most recent|latest)\b", text):
        text = re.sub(r"\b(?:things?|items?)\b", "files", text)
        text = re.sub(r"\bdocument on\b", "file on", text)
    prior = getattr(history, "selection", None)
    if prior and getattr(history, "last_topic", "") != "files":
        prior = None
    scope = scope_for(text)
    order = SORT.search(text)
    follow = prior and re.match(
        r"^(?:and |how about |what about |just |only |now |in |do |check |how big|where |where's |which |what is |what's |tell me about |read |the |number |how much)",
        text,
    )
    if follow and not re.search(
        r"\b(?:time|weather|timer|reminder|task|battery|ram|cpu|memory|news)\b", text
    ):
        ordinal = next((n for n, w in enumerate(ORDINALS, 1) if re.search(rf"\b{w}\b", text)), None)
        n = NUMBER.search(text)
        if not ordinal and n and "number" in text:
            ordinal = int(n[1]) if n[1].isdigit() else COUNTS.index(n[1])
        if not ordinal and text in (
            "where\x27s it",
            "which folder",
            "where is that",
            "where is it",
            "where's that",
            "how big is it",
            "what is its size",
            "what folder is it in",
        ):
            ordinal = 1
        if ordinal and not order and not scope:
            if not 1 <= ordinal <= len(prior.files):
                return f"I only found {len(prior.files)} files."
            f = prior.files[ordinal - 1]
            folder = f.path.parent.name
            parent = "a local folder" if is_code(folder) else folder
            return f"Number {ordinal} is {f.label()}, in {parent}, at {size(f.size)}."
        if text in (
            "how much space do they take up",
            "how big are they together",
            "what's the total",
            "what is the total",
            "how much space is that",
            "how big are they",
        ):
            return "Together they take up " + size(sum(f.size for f in prior.files)) + "."
    if (
        follow
        and scope
        and not order
        and not re.fullmatch(
            r"(?:what about |how about |just |only |now |in |do |check |and |what about in |now in |only in )+(?:my |the )?(?:downloads?|desktop|documents?|videos?|pictures?|music)(?: folder)?",
            text,
        )
    ):
        follow = False
    if not (follow and (order or scope)) and not (
        FIND.search(text)
        and re.search(r"\b(files?|downloads|pdfs?|images|videos|photos)\b", text)
        and (order or scope or "taking up" in text or "most space" in text)
    ):
        return None
    if re.search(
        r"\b(delete|remove|erase|open|execute|send|email|move|rename|copy|upload|install|download and)\b",
        text,
    ):
        return None
    if (
        not order
        and not follow
        and re.search(r"(?:\bfor\b|\bnamed\b|\bcalled\b|\bmatching\b)", text)
        and not re.search(r"\b(?:latest|newest|recent|largest|biggest|last)\b", text)
    ):
        # Named searches must not be mistaken for a request for recent files.
        return None
    if not order and not scope and not prior and "space" not in text:
        return None
    if not scope and prior and follow:
        scope = prior.scope
    sort = (
        order[1]
        if order
        else (prior.order if prior else "largest" if "space" in text else "newest")
    )
    sort = {
        "biggest": "largest",
        "heaviest": "largest",
        "latest": "newest",
        "most recent": "newest",
        "recent": "newest",
        "recently modified": "newest",
    }.get(sort, sort)
    n = NUMBER.search(text)
    count = (
        int(n[1])
        if n and n[1].isdigit()
        else COUNTS.index(n[1])
        if n
        else prior.count
        if prior and follow
        else 1
        if re.search(r"\bfile\b", text)
        else 5
    )
    count = max(1, min(count, 10))
    kind = next((k for k in EXTENSIONS if re.search(rf"\b{k.rstrip('s')}s?\b", text)), "files")
    if prior and follow and kind == "files" and not re.search(r"\bfiles?\b", text):
        kind = prior.kind
    if "pdf" in text:
        kind = "pdfs"
    if emit:
        emit("Getting that.")
    files, partial = scan(roots(scope), sort, count, cancelled, kind)
    if isinstance(history, CallHistory):
        history.selection = Selection(scope, sort, count, files, partial, kind)
        history.last_topic = "files"
    where = scope.title() if scope else "your personal folders"
    if not scope and re.search(r"\b(?:entire|whole|c drive|all drives|computer|laptop|pc)\b", text):
        where = "your personal folders only"
    if not files and partial:
        return "I could only check part of that location and found no matches."
    if not files:
        return f"I couldn't find any {kind} in {where}."
    lead = f"{sort.title()} in {where}" if not partial else f"From a partial scan of {where}"
    lines = [f"{i}. {f.label()}, {size(f.size)}." for i, f in enumerate(files, 1)]
    return f"{lead}. " + " ".join(lines)

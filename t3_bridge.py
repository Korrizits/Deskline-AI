"""Use T3's installed desktop CLI. Speech goes to stdin, never the command line."""

import json
from pathlib import Path
import re
import subprocess
from uuid import uuid4

import agent

CLI = Path.home() / ".t3" / "bin" / "t3.cmd"
LAST = agent.ROOT / ".local" / "t3-last.txt"
NAME = r"(?:t ?(?:3|three)(?: code)?|tee three(?: code)?)"
PREFIX = re.compile(
    r"^(?:(?:please|can you|could you|would you) )*(?:(?:ask|tell|use|have|send to|open|check) )?"
    + NAME
    + r"(?: (?:to )?(.+))?$"
)


def run(*args, message=None):
    if not CLI.is_file():
        raise OSError("T3 CLI is not installed")
    if not all(re.fullmatch(r"[a-zA-Z0-9_. -]+", arg) for arg in args):
        raise ValueError("Unexpected CLI argument")
    command = [str(CLI), "app", "."] if args == ("app",) else [str(CLI), "thread", *args]
    reply = subprocess.run(
        command,
        input=message,
        encoding="utf8",
        capture_output=True,
        timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
        cwd=agent.ROOT,
    )
    if reply.returncode:
        raise OSError("T3 CLI unavailable")
    return reply.stdout.strip()


def threads():
    data = json.loads(run("list", "--project", ".", "--json"))
    if not isinstance(data, list):
        raise ValueError
    return data


def latest(rows):
    if not LAST.is_file():
        return None
    title = LAST.read_text("ascii").strip()
    return next((t for t in rows if t.get("title") == title), None)


def status(rows):
    last = latest(rows)
    if not last:
        running = sum(t.get("status") == "running" for t in rows)
        return f"T3 Code is connected. This project has {running} running tasks. No phone task is selected."
    if last.get("waitingForInput"):
        return "Your last T3 task needs an answer on the laptop."
    state = last.get("status")
    return {
        "running": "Your T3 task is running.",
        "idle": "Your T3 task is idle. Check the result on the laptop.",
        "failed": "T3 reported an error.",
    }.get(state, "Your last phone task is in T3 Code. Check the laptop for details.")


def respond(text, cancelled=None, emit=None):
    match = PREFIX.fullmatch(text)
    if not match and not re.fullmatch(
        r"(?:is |what's (?:the )?status of |what is (?:the )?status of )"
        + NAME
        + r"(?: running| connected| done)?",
        text,
    ):
        return None
    request = (match[1] if match else None) or "status"
    cancelled = cancelled or (lambda: False)
    try:
        if emit:
            emit("Getting that.")
        if re.fullmatch(r"(?:(?:please|can you|could you|would you) )?open " + NAME, text):
            run("app")
            return "Opened this project in T3 Code."
        rows = threads()
        if request in (
            "status",
            "task status",
            "running",
            "connected",
            "done",
            "check status",
            "how is it going",
        ):
            return status(rows)
        if Path(".local/offline").exists():
            return "T3 task submission is disabled in offline mode."
        previous = latest(rows)
        follow = re.fullmatch(r"(?:follow up|followup|continue|reply)(?: with)? (.+)", request)
        if follow and not previous:
            return "There's no previous phone task in this project."
        if follow:
            request = follow[1]
        if cancelled():
            raise InterruptedError
        action = "Continue the last phone task" if follow else "Start a new coding task"
        if emit:
            emit("Please review the T3 request on your laptop.")
        if not agent.approve(action, "T3 Code", request, cancelled):
            return "I skipped that T3 request."
        if cancelled():
            raise InterruptedError
        if follow:
            run("send", previous["threadId"], "-", message=request)
        else:
            title = "Deskline " + uuid4().hex[:10]
            run("start", "--title", title, ".", "-", message=request)
            LAST.write_text(title, encoding="ascii")
        return "Sent to T3 Code. Ask for T3 status whenever you like."
    except InterruptedError:
        raise
    except subprocess.TimeoutExpired:
        return "T3 took too long. Check the laptop before retrying."
    except (KeyError, ValueError, OSError):
        return "I couldn't confirm that request. Check T3 Code on the laptop."

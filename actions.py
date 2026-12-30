"""Explicit, local voice actions. Generated model text never reaches this module."""

import ctypes
import datetime
import psutil
import platform
from zoneinfo import ZoneInfo
import operator
import json
from pathlib import Path
import re
import shutil
import subprocess
from reminders import Reminders, Alarm

NOTES = Path(".local/notes.txt")
TASKS = Path(".local/tasks.json")
APPS = {
    "calculator": "System32/calc.exe",
    "notepad": "System32/notepad.exe",
    "note pad": "System32/notepad.exe",
    "paint": "System32/mspaint.exe",
    "file explorer": "explorer.exe",
    "task manager": "System32/Taskmgr.exe",
}
NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()


def number(word):
    tens = {
        "twenty": 20,
        "thirty": 30,
        "forty": 40,
        "fifty": 50,
        "sixty": 60,
        "seventy": 70,
        "eighty": 80,
        "ninety": 90,
    }
    parts = word.replace("-", " ").split()
    if parts and parts[0] in tens:
        if len(parts) == 1:
            return tens[parts[0]]
        if len(parts) == 2 and parts[1] in NUMBERS[1:10]:
            return tens[parts[0]] + NUMBERS.index(parts[1])
    if word in ("a", "an"):
        return 1
    if word in NUMBERS:
        return NUMBERS.index(word)
    if re.fullmatch("[0-9]{1,9}", word):
        return int(word)


def compute(text):
    text = re.sub(r"^(?:what is|what's|calculate|how much is) ", "", text)
    text = re.sub(r"(?<=\d)([x+*/-])(?=\d)", r" \1 ", text)
    match = re.fullmatch(r"(\w+) (.+?) (\w+)", text)
    if not match:
        return
    left, op, right = match.groups()
    a, b = number(left), number(right)
    operations = {
        "plus": operator.add,
        "+": operator.add,
        "minus": operator.sub,
        "-": operator.sub,
        "times": operator.mul,
        "multiplied by": operator.mul,
        "x": operator.mul,
        "*": operator.mul,
        "divided by": operator.truediv,
        "over": operator.truediv,
        "/": operator.truediv,
    }
    if a is not None and b is not None and op in operations:
        try:
            value = operations[op](a, b)
            return str(round(value, 6)) + "."
        except ZeroDivisionError:
            return "You cannot divide by zero."


def local_now():
    path = Path(".local/timezone.txt")
    if path.exists():
        return datetime.datetime.now(ZoneInfo(path.read_text("utf8").strip()))
    return datetime.datetime.now().astimezone()


def battery():
    status = (ctypes.c_ubyte * 12)()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(status) or status[2] > 100:
        return "Windows did not report a battery level."
    power = "plugged in" if status[0] == 1 else "on battery"
    return f"Battery is at {status[2]} percent, {power}."


def tasks(text):
    text = text.replace("to-do list", "task list").replace("to do list", "task list")
    add = re.fullmatch(r"add (.+) to (?:my |the )?task list", text)
    add = add or re.fullmatch(r"(?:add a task|create a task|new task)(?: to)? (.+)", text)
    read = text in (
        "what are my tasks",
        "list my tasks",
        "read my tasks",
        "read my task list",
        "what's on my task list",
        "what is on my task list",
        "show my tasks",
    )
    done = re.fullmatch(
        r"(?:mark|complete|finish) task (?:number )?(\w+)(?: as)?(?: done| complete| completed)?",
        text,
    )
    if not (add or read or done):
        return None
    entries = json.loads(TASKS.read_text("utf8")) if TASKS.exists() else []
    if read:
        if not entries:
            return "Your task list is empty."
        return " ".join(f"Task {i}. {item}." for i, item in enumerate(entries[:5], 1))
    if add:
        entries.append(add[1])
        response = f"Added task {len(entries)}. {add[1]}."
    else:
        index = number(done[1])
        if not index or index > len(entries):
            return "I could not find that task number."
        response = "Completed. " + entries.pop(index - 1)
    tmp = TASKS.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries), encoding="utf8")
    tmp.replace(TASKS)
    return response


def quick_status(text):
    if re.fullmatch(
        r"(?:what's|what is|which apps are|what programs are) (?:using|taking up) (?:my |the |the most )?(?:memory|ram)",
        text,
    ):
        totals = {}
        for proc in psutil.process_iter(["name", "memory_info"]):
            name = proc.info["name"]
            info = proc.info["memory_info"]
            if name and info and proc.pid:
                totals[name] = totals.get(name, 0) + info.rss
        top = sorted(totals, key=totals.get, reverse=True)[:3]
        if top:
            return (
                "The biggest memory users are "
                + ", ".join(
                    f"{name.removesuffix('.exe')} at {round(totals[name] / 2**20)} megabytes"
                    for name in top
                )
                + "."
            )
    if text in (
        "show my windows version",
        "windows version",
        "what version of windows am i running",
        "check my windows version",
        "ver",
    ):
        return (
            "Windows " + platform.release() + ", build " + platform.version().split(".")[-1] + "."
        )
    if text in ("check battery", "battery", "battery level", "show my battery"):
        return battery()
    if text in ("cpu", "check cpu", "show cpu", "cpu usage"):
        return f"CPU usage is {round(psutil.cpu_percent(interval=0.2))} percent."
    if text in ("memory", "ram", "check ram", "check memory"):
        return f"Memory is {round(psutil.virtual_memory().percent)} percent used."
    return None


def act(text, schedule):
    if text in ("can you call me", "can you call me back", "can you make calls"):
        return "Yes, I can ring this desk phone. Say call me in ten seconds, then hang up."
    text = re.sub(
        r"^(?:(?:please|can you|could you|would you|hey deskline|deskline) )+| please$", "", text
    )
    text = re.sub(r"^(?:i need you to|i want you to|would you mind|go ahead and) ", "", text)
    text = re.sub(r"^(?:give me a call|call this phone|ring this phone)(?= in |$)", "call me", text)
    text = re.sub(r"^set (?:me )?(?:a )?reminder for (.+?) from now", r"remind me in \1", text)
    if text in (
        "tell me what time it is",
        "what's the current time",
        "what is the current time",
        "do you know what time it is",
    ):
        text = "what time is it"
    if text in (
        "what's my battery at",
        "how charged is my laptop",
        "what is my battery at",
        "check my battery",
    ):
        return battery()
    if text in ("thank you", "thanks", "thanks a lot", "thank you very much"):
        return "You're welcome."
    if text == "computer time" or re.fullmatch(
        r"what time is it on (?:the|my|this) (?:computer|laptop|pc)", text
    ):
        return datetime.datetime.now().strftime("The laptop clock says %#I:%M %p.")
    if (
        re.search(r"\b(cpu|c p u|processor|ram|memory)\b", text)
        and re.search(
            r"\b(usage|load|utilization|using|used|available|left|free|check|how much)\b", text
        )
        and not text.startswith(
            ("add ", "remind ", "take ", "search ", "look up ", "call ", "write ")
        )
    ):
        status = []
        if re.search(r"\b(cpu|c p u|processor)\b", text):
            status.append(f"CPU usage is {round(psutil.cpu_percent(interval=0.2))} percent.")
        if re.search(r"\b(memory|ram)\b", text):
            ram = psutil.virtual_memory()
            status.append(
                f"Memory is {round(ram.percent)} percent used, with {ram.available / 2**30:.1f} gigabytes available."
            )
        return " ".join(status)
    status = quick_status(text)
    if status:
        return status
    task = tasks(text)
    if task is not None:
        return task
    result = alarm(text, schedule)
    if result is not None:
        return result
    if isinstance(schedule, Reminders):
        managed = schedule.manage(text)
        if managed is not None:
            return managed
    if text in ("stop", "stop talking", "quiet", "never mind", "nevermind", "cancel that"):
        return ""
    if text in ("who are you", "what are you", "what's your name", "what is your name"):
        return "I'm Deskline, your local AI assistant. Dial one oh one to reach me, or ask me to call you back."
    if text in ("call me", "call me back", "ring me back"):
        schedule(10, "Hi, this is Deskline calling you back.")
        return "Hang up and I will call you in ten seconds."
    if text in (
        "can you call me",
        "can you call me back",
        "can you make calls",
        "how do i call you",
        "how can i call you",
    ):
        return "Dial one oh one to reach me. I can ring this phone back. Try saying, call me in ten seconds."
    if text in ("help", "what can you do", "what can i say"):
        return "Try web search, a briefing, or reminders. Say PowerShell followed by a computer task, then review it on your laptop."
    if text in (
        "what time is it",
        "tell me the time",
        "time",
        "what's the time",
        "what is the time",
        "what time is it right now",
    ):
        return local_now().strftime("It's %#I:%M %p.")
    if text in (
        "what's the date",
        "what is the date",
        "what day is it",
        "what day is it today",
        "what's today's date",
        "date",
    ):
        return local_now().strftime("Today is %A, %B %#d, %Y.")
    if "battery" in text and re.search(
        r"\b(level|left|much|percentage|status|percent|remaining)\b", text
    ):
        return battery()
    if re.search(r"\b(disk space|free space|storage)\b", text) and (
        "left" in text or "free" in text or "how much" in text
    ):
        return f"Your C drive has {shutil.disk_usage('C:/').free // 2**30} gigabytes free."
    if text in ("read my notes", "read my last note", "read my note", "what was my last note"):
        lines = NOTES.read_text("utf8").splitlines() if NOTES.exists() else []
        return " ".join(lines[-3:] if text == "read my notes" else lines[-1:]) or "No notes yet."
    note = re.fullmatch(
        r"(?:take a note|make a note|write down|remember that|save a note)(?: that)? (.+)", text
    )
    if note:
        with NOTES.open("a", encoding="utf8") as out:
            out.write(note[1] + "\n")
        return "Saved this note. " + note[1]
    launch = re.fullmatch(r"(?:open|launch|start|pull up) (?:the )?(.+?)(?: for me)?", text)
    if launch and launch[1] in APPS:
        subprocess.Popen(["C:/Windows/" + APPS[launch[1]]])
        return "Opening " + launch[1]
    return reminder(text, schedule)


def alarm(text, schedule):
    match = re.fullmatch(
        r"(?:set (?:me )?(?:an? |my )?alarm|alarm|wake me up|call me|remind me) (?:at |for |in )?(.+)",
        text,
    )
    if not match:
        return None
    if text.startswith(("call me ", "remind me ")) and not re.match(
        r"^(?:call|remind) me (?:at |tomorrow at )", text
    ):
        return None
    value = match[1]
    clock, _, label = value.partition(" to ")
    suffix = " to " + label if label else ""
    duration = re.fullmatch(r"(.+?) (seconds?|minutes?|hours?)(?: from now)?", clock)
    if duration:
        amount = number(duration[1])
        delay = (amount or 0) * {"s": 1, "m": 60, "h": 3600}[duration[2][0]]
        if not 1 <= delay <= 86400:
            return "Use an alarm duration between one second and 24 hours."
        schedule(delay, Alarm("Time to " + label + "." if label else "Your alarm is going off."))
        return (
            f"Alarm set for {clock} from now{suffix}."
            if not clock.endswith("from now")
            else f"Alarm set for {clock}{suffix}."
        )
    tomorrow = "tomorrow" in clock
    today = "today" in clock
    clock = re.sub(r"\b(?:tomorrow|today|at|for|o'clock)\b", "", clock).strip()
    clock = re.sub(r"(?:in the )?morning\b", "am", clock)
    clock = re.sub(r"(?:in the )?(?:afternoon|evening|tonight)\b", "pm", clock)
    clock = re.sub(r"^(am|pm)\s+(.+)$", r"\2 \1", clock)
    clock = clock.replace("noon", "12 pm").replace("midnight", "12 am")
    clock = re.sub(r"(\d+):(\d+)", r"\1 \2", clock)
    clock = re.sub(r"\s+", " ", clock.strip())
    stamp = re.fullmatch(r"(.+?)\s*([ap])\s*m", clock)
    if not stamp:
        return "Please give the hour and A M or P M, like seven thirty A M."
    parts = stamp[1].split()
    if len(parts) == 1 and re.fullmatch(r"\d{3,4}", parts[0]):
        parts = [parts[0][:-2], parts[0][-2:]]
    hour = number(parts[0])
    minute = number(" ".join(parts[1:]).removeprefix("oh ")) if len(parts) > 1 else 0
    if not hour or hour > 12 or minute is None or not 0 <= minute < 60:
        return "Please repeat the alarm time, including A M or P M."
    now = local_now()
    target = now.replace(
        hour=hour % 12 + 12 * (stamp[2] == "p"), minute=minute, second=0, microsecond=0, fold=0
    )
    if tomorrow or (target <= now and not today):
        target += datetime.timedelta(days=1)
    if target <= now:
        return "That time has passed today. Try tomorrow."
    if datetime.datetime.fromtimestamp(target.timestamp(), now.tzinfo) != target:
        return "That time is skipped by the daylight saving change. Please choose another."
    when = f"{hour}:{minute:02d} {stamp[2].upper()}M"
    schedule(
        target.timestamp() - now.timestamp(),
        Alarm(f"It's {when}. " + ("Time to " + label + "." if label else "This is your alarm.")),
    )
    day = "today" if target.date() == now.date() else "tomorrow"
    return f"Alarm set for {day} at {when}{suffix}."


def reminder(text, schedule):
    if re.match(
        r"^(?:call|called|remind) (?:the|me|my|a) (?:back )?(?:in|and) ", text
    ) and not text.startswith(("call me ", "remind me ")):
        return "Did you want a callback? Please say, call me back in ten seconds."
    text = re.sub(
        r"\b(\d+|a|an|one|two|five|ten)[- ](second|minute|hour) timer\b", r"timer for \1 \2", text
    )
    text = re.sub(
        r"^(?:call me (?:back )?(?:and |or )?remind me|set a reminder)", "remind me", text
    )
    text = re.sub(r"^remind me (?:in|for) ", "remind me in ", text)
    duration = r"([\w-]+(?: \w+)?) (seconds?|minutes?|hours?)"
    prefix = r"(?:call me (?:back )?(?:in|and)|ring me (?:back )?in|remind me in|(?:set |start )?(?:a )?timer for) "
    match = re.fullmatch(prefix + duration + r"(?: (?:to |about |for )?(.+))?", text)
    if not match:
        reverse = re.fullmatch(
            r"(?:remind me|call me(?: back)?) (?:to|about) (.+) in " + duration, text
        )
        if reverse:
            return reminder(f"remind me in {reverse[2]} {reverse[3]} to {reverse[1]}", schedule)
        if text.startswith(
            ("remind me", "set a timer", "call me in", "call me back in", "ring me in")
        ):
            return "Try saying, remind me in five minutes to check the oven."
        return compute(text)
    amount, unit, message = match.groups()
    count = number(amount)
    delay = (count or 0) * {"s": 1, "m": 60, "h": 3600}[unit[0]]
    if not 1 <= delay <= 86400:
        return "Use a duration between one second and 24 hours."
    if message and re.match(r"^(?:and )?\d+ (?:hour|minute|second)", message):
        return "Please give the duration in one unit, like ninety minutes."
    schedule(delay, message or "Your timer is up.")
    purpose = " to " + message if message else ""
    return f"I will call you in {amount} {unit}{purpose}."

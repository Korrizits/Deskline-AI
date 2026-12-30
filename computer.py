"""Fast Windows observations and explicit requests for reviewed computer work."""

from collections import defaultdict
from pathlib import Path
import platform
import winreg
import shutil
import agent
import re
import time

import psutil

from actions import battery, quick_status

PREFIX = re.compile(
    r"^(?:(?:can you|could you|would you|please|i need you to|i want you to|go ahead and) )+"
)
INSPECT = re.compile(
    r"^(?:show|find|look for|list|check|search for|tell me|give me|which|what|where|how much|how many|is there|do i have|are there|read|scan|sort|count|compare|inspect|analyze)\b"
)
COMPUTER = re.compile(
    r"\b(?:my (?:laptop|pc|computer|system|windows|drive)|this (?:laptop|computer|pc)|files?|folders?|directories|desktop|downloads|documents|running processes|installed (?:apps|applications|programs)|free space|services|disk usage|windows updates?|disk drives?|disk space|usb devices?)\b"
)
ACTION = re.compile(
    r"^(?:create|make|move|copy|rename|open|organize|close|compress|zip|unzip|extract|start|stop|launch|install|uninstall|update|delete|remove|empty|clean up|sort|save|run|write)\b"
)
TARGET = re.compile(
    r"\b(?:files?|folders?|directories|directory|desktop|downloads|documents|recycle bin|my (?:computer|pc|laptop)|process|program|application|app|browser|chrome|edge|firefox|spotify|discord|notepad|calculator|paint|task manager|file explorer|windows settings|windows update)\b"
)


def normalize(text):
    words = text.split()
    half = len(words) // 2
    if half >= 2 and words[:half] == words[half:]:
        text = " ".join(words[:half])
    text = PREFIX.sub("", text)
    text = re.sub(
        r"^(what's|what is|which apps are) fusing (?=(?:my |the )?(?:memory|ram|cpu)\b)",
        r"\1 using ",
        text,
    )
    return re.sub(
        r"\b(?:rem|r a m|our am|realm|harem) (?=usage|utilization|used|available|free)",
        "ram ",
        text,
    )


def requires_tools(text):
    """Chat should not guess at live machine state or narrate terminal recipes."""
    text = normalize(text)
    if re.search(r"\b(?:and|then) (?:run|execute|launch|open|start)\b", text):
        return False
    if text.startswith(
        (
            "describe ",
            "what is a ",
            "what are files",
            "what command ",
            "what is an ",
            "how does ",
            "teach me ",
            "how can i ",
            "explain ",
            "what does ",
            "how do i ",
            "how to ",
        )
    ):
        return False
    if re.search(
        r"\b(?:what command|what script|how do i|how can i|how to|tell me the (?:powershell |shell )?command)\b",
        text,
    ):
        return False
    return bool(
        (INSPECT.search(text) and COMPUTER.search(text))
        or (ACTION.search(text) and TARGET.search(text))
    )


def top_programs(cpu=False, cancelled=None):
    names = defaultdict(float)
    processes = list(psutil.process_iter(["name", "memory_info"]))
    if cpu:
        for proc in processes:
            try:
                proc.cpu_percent(None)
            except psutil.Error:
                continue
        time.sleep(0.3)
        if cancelled and cancelled():
            raise InterruptedError
    for proc in processes:
        if not proc.pid:
            continue
        try:
            name = proc.info["name"]
            if not name:
                continue
            name = re.sub(r"(?i)\.exe$", "", name)
            if cpu:
                names[name] += proc.cpu_percent(None) / (psutil.cpu_count() or 1)
            elif proc.info["memory_info"]:
                names[name] += proc.info["memory_info"].rss / 2**20
        except psutil.Error:
            continue
    top = sorted(names, key=names.get, reverse=True)[:3]
    if not top or not names[top[0]]:
        return (
            "Nothing was using much CPU during that sample."
            if cpu
            else "I couldn't read app memory right now."
        )
    units = "percent" if cpu else "megabytes"
    readings = [
        f"{name} at {round(names[name], 1) if cpu else round(names[name])} {units}"
        for name in top
        if names[name] > 0
    ]
    resource = "CPU" if cpu else "memory"
    return f"Top {resource} users right now. " + ", ".join(readings) + "."


def inspect(text, cancelled=None):
    text = normalize(text)
    if text.startswith(
        (
            "explain ",
            "compare ",
            "what is the difference",
            "what's the difference",
            "what are the differences",
            "how does ",
            "what is a ",
            "what is an ",
            "take a note",
            "remind me",
            "add ",
            "remember ",
            "write ",
            "open ",
            "call me",
            "search the web",
            "look up ",
        )
    ):
        return None
    if re.fullmatch(
        r"(?:how fast is|tell me about|what hardware is in) (?:my|this) (?:pc|laptop|computer|machine)",
        text,
    ):
        text = "show system specs"
    if re.fullmatch(
        r"(?:what's|what is|show|tell me|check) (?:my |the )?(?:current |local )?ip address", text
    ):
        import socket

        interfaces = psutil.net_if_addrs()
        hosts = [
            a.address
            for name, items in interfaces.items()
            for a in items
            if a.family == socket.AF_INET
            and not a.address.startswith(("127.", "169.254."))
            and a.address != "192.168.247.1"
        ]
        if not hosts:
            return "I couldn't find a local network address besides the phone link."
        return "The laptop's local address is " + " dot ".join(hosts[0].split(".")) + "."
    if re.fullmatch(
        r"(?:check |tell me )?(?:is my internet working|am i online|am i connected to the internet|my internet connection)",
        text,
    ):
        if Path(".local/offline").exists():
            return "Internet checks are turned off."
        try:
            response = agent.requests.get(
                "https://www.msftconnecttest.com/connecttest.txt", timeout=3, allow_redirects=False
            )
            if response.status_code == 200 and response.text.strip() == "Microsoft Connect Test":
                return "Yes, the laptop reached Microsoft's connectivity test."
        except agent.requests.RequestException:
            pass
        return "I couldn't verify internet access."
    if re.fullmatch(
        r"(?:what(?:'s| is)|check|show|tell me|how long is) (?:my |the )?(?:laptop |computer |system |pc )?uptime",
        text,
    ):
        text = "uptime"
    if re.search(r"\b(cpu|processor)\b", text) and re.search(
        r"\b(?:temperature|temp|hot|overheating)\b", text
    ):
        return "I don't have a reliable CPU temperature sensor. I can check processor load instead."
    if re.fullmatch(
        r"(?:what(?:'s| is)|show|tell me|which|what|check) (?:my |the )?(?:cpu|processor)(?: do i have| model| name| am i using)?",
        text,
    ):
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as key:
                name = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
            return "Your processor is " + name.replace("(R)", "").replace("(TM)", "") + "."
        except OSError:
            return f"I see {psutil.cpu_count()} logical processors."
    if re.fullmatch(
        r"(?:what(?:'s| is)|show|tell me) (?:my (?:computer|laptop|pc) name|the name of my (?:computer|laptop|pc)|my host ?name)",
        text,
    ):
        return "This computer is named " + platform.node() + "."
    if (
        re.search(r"\b(?:how much|check|show|what's|what is)\b", text)
        and re.search(r"\b(?:space|storage|disk|hard drive|c drive)\b", text)
        and not re.search(
            r"\b(files?|which|taking up|reclaim|clean|remove|biggest|largest|use the most)\b", text
        )
    ):
        disk = shutil.disk_usage("C:/")
        return f"Your C drive has {round(disk.free / 2**30)} gigabytes free and {round(disk.used / 2**30)} used."
    if (
        re.search(
            r"\b(?:using|eating|consuming|taking up|use|uses|hogs?|top|biggest|most active|heaviest)\b",
            text,
        )
        and re.search(r"\b(?:what's|what|whats|which|processes|programs|apps|top|who)\b", text)
        and not text.startswith(
            (
                "what is my",
                "what's my",
                "what percent",
                "what percentage",
                "what amount",
                "what is the difference",
            )
        )
    ):
        if re.search(r"\b(?:cpu|processor|c p u)\b", text):
            return top_programs(True, cancelled)
        if re.search(r"\b(?:ram|memory)\b", text):
            return top_programs(False, cancelled)
    if text in (
        "uptime",
        "check uptime",
        "system uptime",
        "what's my uptime",
        "how long has my computer been on",
        "how long has my laptop been on",
        "how long has my pc been running",
        "when did i last restart",
    ):
        minutes = max(0, int((time.time() - psutil.boot_time()) / 60))
        return f"Windows has been running for {minutes // 60} hours and {minutes % 60} minutes."
    if re.fullmatch(
        r"(?:how much|what amount of) (?:ram|memory) (?:do i have|is installed|does (?:my|this) (?:pc|laptop|computer) have)",
        text,
    ):
        return f"Windows can use {psutil.virtual_memory().total / 2**30:.1f} gigabytes of memory."
    if re.fullmatch(
        r"(?:show|tell|check|give|what are|what's|list)(?: me)? (?:my |the |this )?(?:(?:laptop|computer|pc|system|hardware) )?(?:specs|specifications|system info|system information)",
        text,
    ):
        return (
            f"Windows {platform.release()}, {psutil.cpu_count(logical=False)} physical CPU cores, "
            f"and {round(psutil.virtual_memory().total / 2**30)} gigabytes of memory."
        )
    if re.fullmatch(
        r"(?:what|which) (?:version of windows|windows version)(?: is this| am i (?:on|using|running)| do i have| is installed| is my computer running)",
        text,
    ):
        return quick_status("windows version")
    if text in (
        "how is my computer doing",
        "how is my laptop doing",
        "what is my computer doing right now",
        "what's my computer doing right now",
        "system status",
        "computer status",
        "check my computer",
        "give me a system report",
    ):
        return (
            f"CPU is at {round(psutil.cpu_percent(0.2))} percent, memory is {round(psutil.virtual_memory().percent)} percent full. "
            + battery()
        )
    return None


# Qwen may select observations, but it cannot supply shell text, paths or tool arguments.
CHECKS = (
    "cpu_load",
    "ram_usage",
    "disk_free",
    "battery",
    "top_cpu_apps",
    "top_memory_apps",
    "uptime",
    "specs",
    "windows_version",
)
CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "checks": {
            "type": "array",
            "items": {"type": "string", "enum": list(CHECKS)},
            "maxItems": 3,
        }
    },
    "required": ["checks"],
    "additionalProperties": False,
}


def plan_status(text, cancelled=None):
    """Choose live observations for questions that span multiple system resources."""
    try:
        result = agent.complete(
            "Select up to three live checks for this Windows question. "
            "Use only the listed names: " + ", ".join(CHECKS) + ". "
            "Slowness: cpu_load, ram_usage, top_cpu_apps. "
            "Disk space: disk_free. Battery and memory: battery, ram_usage. "
            "Return a checks array, empty when unrelated. Do not answer the question.",
            text,
            CHECK_SCHEMA,
            cancelled,
        )
        checks = result.get("checks", [])
        if isinstance(checks, list) and len(checks) <= 3 and all(c in CHECKS for c in checks):
            return list(dict.fromkeys(checks))
    except (agent.requests.RequestException, ValueError, TypeError, AttributeError):
        pass
    return []


def needs_plan(text):
    if re.match(
        r"^(?:compare|what is the difference|what's the difference|explain|define|how does|what are the differences|what is a |how do i|how to|teach me|what does)",
        text,
    ):
        return False
    if re.match(
        r"^(?:take|add|write|save|remind|call|make|open|run|launch|move|rename|delete|close|install|remove|search|look up|power ?shell|agent|terminal)\b",
        text,
    ):
        return False
    if re.search(
        r"\b(?:disk|cpu|ram|storage|battery|memory|processor|uptime|specs|windows version)\b", text
    ) and re.search(r"\b(?:and|plus|also|as well as)\b", text):
        return True
    return bool(
        re.search(
            r"\b(?:my (?:pc|computer|laptop|machine|system)|this (?:computer|pc|laptop))\b", text
        )
        and re.search(
            r"\b(?:performance|slowing down|slow|sluggish|lagging|laggy|busy|overloaded|resources|health|bottleneck|handle|speed|struggling|running (?:well|okay|ok|fine))\b",
            text,
        )
    )


def observe(check, cancelled=None):
    if check == "disk_free":
        disk = shutil.disk_usage("C:/")
        return f"The C drive has {round(disk.free / 2**30)} of {round(disk.total / 2**30)} gigabytes free."
    if check == "top_cpu_apps":
        return top_programs(True, cancelled)
    if check == "top_memory_apps":
        return top_programs(False, cancelled)
    if check == "battery":
        return battery()
    if check == "uptime":
        return inspect("uptime", cancelled)
    if check == "specs":
        return inspect("show system specs", cancelled)
    return quick_status(
        {"cpu_load": "cpu", "ram_usage": "ram", "windows_version": "windows version"}[check]
    )


def run_status(text, cancelled, emit):
    if emit:
        emit("Getting that.")
    # Directly resolve unambiguous compound requests instead of waiting on the LLM.
    names = {
        "ram_usage": r"\b(?:ram|memory)\b",
        "cpu_load": r"\b(?:cpu|processor)\b",
        "battery": r"\bbattery\b",
        "disk_free": r"\b(?:storage|disk space|disk usage)\b",
        "uptime": r"\buptime\b",
        "windows_version": r"\bwindows version\b",
    }
    checks = [name for name, pattern in names.items() if re.search(pattern, text)]
    if len(checks) < 2 or re.search(
        r"\b(?:apps|programs|processes|hogging|using the most)\b", text
    ):
        checks = plan_status(text, cancelled)
    checks = checks[:3]
    if not checks:
        return "Which should I check? I can read CPU, memory, storage or battery."
    replies = []
    for check in checks:
        if cancelled and cancelled():
            raise InterruptedError
        answer = observe(check, cancelled)
        if answer:
            replies.append(answer)
    return " ".join(replies) or "I couldn't get the system readings."

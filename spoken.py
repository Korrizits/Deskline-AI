"""Speech boundary shared by streamed chat, tools and the handset."""

import re
import unicodedata

# Neither model output nor data from a web page should become a spoken script.
# Check a whole phrase before synthesizing any part of it.
CODE = re.compile(
    r"[\x60|{}]|(?:^|\s)(?:PS\s+[A-Z]:|[A-Z]:\\|\\\\|\$[\w{]|--?[a-z]\w*\s+\S)"
    r"|\b(?:get|set|new|remove|start|stop|invoke|select|sort|where|foreach|copy|move|out|"
    r"test|add|write|read|clear|export|import|format|measure|resolve|push|pop|convertto|"
    r"convertfrom|expand|rename|join|split|compare|find|install|update|restart|enable|disable)"
    r"[-\u2010-\u2015][a-z]\w*"
    r"|\b(?:powershell|pwsh|cmd)(?:\.exe)?\s+(?:[-/]|get\b|dir\b|set\b)"
    r"|\b(?:this|the following|your|the) (?:powershell |terminal |shell |cmd )?(?:command|script|code)\s*(?:is|:|below|to run)"
    r"|\b(?:run|type|enter|paste|execute|use)\s+(?:(?:this|the|a|following)\s+){0,2}(?:powershell|cmd|shell|command|script|terminal)\b"
    r"|\b(?:get child ?item|select object|sort object|where object|invoke expression)\b"
    r"|(?:^|\s)(?:whoami\b|netstat\b|(?:ls|ps|df|du|grep|curl|wget)\s+-)"
    r"|(?:^|:\s*|\brun\s+)echo\s+[%$'\"a-z0-9]"
    r"|(?:^|\s)(?:dir /|cmd /|cd [./\\]|echo %|tasklist\b|ipconfig\b|systeminfo\b|"
    r"python(?:\.exe)? -|pip install |npm (?:install|run) |git (?:status|clone|pull|push|checkout)\b)"
    r"|\b(?:command|script|tool|function|arguments|tool_call)\s*[:=]"
    r"|(?:^|\s)(?:[^\s]+\.(?:ps1|bat|cmd|exe|sh))\b"
    r"|<\s*/?(?:tool_call|think|function|script|code)\b",
    re.IGNORECASE,
)


def is_code(text):
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return bool(CODE.search(text))


def plain(text):
    return " ".join(text.replace("**", "").replace("##", "").split())


class SpeechGate:
    """Once a script is detected, discard its remaining streamed fragments."""

    def __init__(self):
        self.blocked = False

    def filter(self, text):
        if self.blocked or not text:
            return ""
        text = plain(text)
        if is_code(text):
            self.blocked = True
            return "I couldn't get a clean answer for that."
        return text

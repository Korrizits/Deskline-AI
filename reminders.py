"""In-memory phone reminders. A restart or quiet mode clears every pending call."""

import heapq
import math
import re
import threading
import time


class Alarm(str):
    """A callback which can be snoozed or cancelled without touching reminders."""


class Reminders:
    def __init__(self):
        self.lock = threading.Lock()
        self.items = []

    def __call__(self, delay, message):
        with self.lock:
            heapq.heappush(self.items, (time.monotonic() + delay, message))

    def due(self):
        with self.lock:
            if self.items and self.items[0][0] <= time.monotonic():
                return heapq.heappop(self.items)[1]

    def alarms(self, text):
        cancel = re.fullmatch(
            r"(?:cancel|delete|stop|clear) (?:the |my )?(all |next |first )?(?:my )?alarms?", text
        )
        if not cancel and text not in (
            "what are my alarms",
            "list my alarms",
            "list alarms",
            "when is my alarm",
            "when's my alarm",
            "check my alarm",
            "what alarms do i have",
        ):
            return None
        with self.lock:
            alarms = sorted(item for item in self.items if isinstance(item[1], Alarm))
            if not alarms:
                return "You have no alarms set."
            if cancel:
                if len(alarms) > 1 and not cancel[1]:
                    return "Say cancel the next alarm or cancel all alarms."
                for item in alarms if cancel[1] == "all " else alarms[:1]:
                    self.items.remove(item)
                heapq.heapify(self.items)
                return "All alarms canceled." if cancel[1] == "all " else "Alarm canceled."
            replies = []
            for due, message in alarms[:3]:
                seconds = max(1, math.ceil(due - time.monotonic()))
                if seconds < 60:
                    duration = f"{seconds} second" + ("s" if seconds != 1 else "")
                else:
                    hours, minutes = divmod(math.ceil(seconds / 60), 60)
                    duration = " ".join(
                        f"{n} {unit}" + ("s" if n != 1 else "")
                        for n, unit in ((hours, "hour"), (minutes, "minute"))
                        if n
                    )
                replies.append(f"In {duration}. {message}")
            return " ".join(replies)

    def manage(self, text):
        alarm = self.alarms(text)
        if alarm:
            return alarm
        cancel = re.fullmatch(
            r"(?:cancel|stop|clear) (?:my |the )?(all |next |first )?(?:my )?(?:timer|reminder|callback)s?",
            text,
        )
        if not cancel and text not in (
            "list my timers",
            "list my reminders",
            "what are my reminders",
            "what timers do i have",
            "how much time is left",
            "how long is left",
            "how long until my reminder",
            "how much time is left on my timer",
            "check my timer",
            "read my reminders",
        ):
            return None
        with self.lock:
            if not self.items:
                return "There are no pending callbacks."
            if cancel:
                if cancel[1] == "all ":
                    self.items.clear()
                    return "All callbacks canceled."
                if len(self.items) > 1 and not cancel[1]:
                    return "You have several reminders. Say cancel the next reminder, or cancel all reminders."
                _, message = heapq.heappop(self.items)
                return "Canceled the next callback. " + message
            now = time.monotonic()
            replies = []
            for when, message in heapq.nsmallest(3, self.items):
                seconds = max(0, math.ceil(when - now))
                hours, remainder = divmod(seconds, 3600)
                minutes, seconds = divmod(remainder, 60)
                duration = " ".join(
                    f"{n} {unit}" + ("s" if n != 1 else "")
                    for n, unit in ((hours, "hour"), (minutes, "minute"), (seconds, "second"))
                    if n
                )
                replies.append(
                    (f"In {duration}. " if duration else "After you hang up. ") + message
                )
            return " ".join(replies)

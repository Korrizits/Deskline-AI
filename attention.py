"""Per-call conversation state. Speaker features never leave RAM."""

import audioop
from functools import lru_cache
import re
import time

import numpy as np

HANGUP = re.compile(
    r"(?:(?:hey |okay |ok )?desk ?line )?(?:(?:can you|could you|would you|please|go ahead and|thanks|thank you|okay|ok) )*(?:hang ?up(?: (?:the phone|the call|on me|now))?|(?:end|disconnect|finish) (?:the |this |our )?call|good ?bye|bye bye)(?: for me)?(?: please)?"
)
GREETING = "Hello, Leon. Are you there?"
RETRY = "Leon, are you there?"
HELLO = re.compile(
    r"(?:(?:hey|hi|hello|yes|yeah|yep|yo|hi there|i'm here|i am here|i'm listening|go ahead|this is leon|speaking|it's me|what's up|i can hear you|good morning)(?: |$)){1,4}(?:desk ?line|there)?"
)
NAME = re.compile(r"^(?:(?:hey|hi|hello|okay|ok) )?desk ?line\b *")
SHORT = {
    "stop",
    "stop talking",
    "hold on",
    "quiet",
    "repeat",
    "repeat that",
    "say that again",
    "never mind",
    "nevermind",
    "snooze",
    "cancel alarm",
    "go on",
    "tell me more",
    "continue",
    "yes",
    "no",
    "why",
    "how",
    "thanks",
    "thank you",
    "okay",
    "ok",
    "hello",
    "hi",
    "hey",
    "goodbye",
    "bye",
    "go ahead",
    "weather",
    "news",
    "cpu usage",
    "i am here",
    "ram usage",
    "what else",
    "what about tomorrow",
}


@lru_cache(maxsize=1)
def extractor():
    import sherpa_onnx as s

    return s.SpeakerEmbeddingExtractor(
        s.SpeakerEmbeddingExtractorConfig(model=".local/speaker.onnx", num_threads=2)
    )


def embedding(data):
    pcm = audioop.ratecv(audioop.ulaw2lin(data, 2), 2, 1, 8000, 16000, None)[0]
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
    model = extractor()
    stream = model.create_stream()
    stream.accept_waveform(16000, samples)
    stream.input_finished()
    if not model.is_ready(stream):
        return None
    v = np.array(model.compute(stream))
    return v / max(np.linalg.norm(v), 1e-8)


def deduplicate(text):
    """Whisper may decode a short phrase several times from one utterance."""
    words = text.split()
    if not re.match(r"^(?:write|remember|take|add|remind|call|note)\b", text):
        for width in range(1, len(words) // 2 + 1):
            if len(words) % width == 0 and words == words[:width] * (len(words) // width):
                return " ".join(words[:width])
    return text


class Attention:
    def __init__(self, message=None):
        self.hangup = False
        self.waiting = message
        self.profile = None
        self.strict = False
        self.deadline = time.monotonic() + 30
        self.held = b""
        self.prompted = False
        self.last_reply = None
        self.check_in = False

    def accept(self, text, audio):
        if not text or text in {
            "in",
            "on",
            "at",
            "and",
            "the",
            "so",
            "um",
            "uh",
            "you",
            "i",
            "a",
            "oh",
            "erm",
            "well",
        }:
            return False
        if self.waiting is not None:
            return bool(HELLO.fullmatch(deduplicate(text)))
        named = bool(NAME.match(text))
        if self.strict and not named and text not in ("stop", "stop talking"):
            return False
        if named:
            self.profile = None
        elif text not in SHORT and re.match(
            r"^(?:he |she |they |we were |i was |and then |for me |you guys |you know |like i said |thank you for watching|subscribe |the following )",
            text,
        ):
            return False
        # Short acknowledgments are too brief for a useful speaker comparison.
        if len(audio) >= 15000 and len(text.split()) >= 3:
            try:
                v = embedding(audio)
            except Exception:
                print("Speaker comparison unavailable")
                v = None
            if v is not None:
                if self.profile is None:
                    self.profile = v
                elif not named and text not in SHORT and self.profile @ v < 0.21:
                    return False
        return True

    def control(self, text):
        if text in (
            "only answer when i say deskline",
            "only answer when i say desk line",
            "turn on focus mode",
            "focus mode",
        ):
            self.strict = True
            return "Say Deskline before each request. Say Deskline, turn off focus mode to go back."
        if text in ("turn off focus mode", "keep talking", "talk normally", "conversation mode"):
            self.strict = False
            return "I'm listening."
        if text in ("focus on my voice", "listen to my voice", "reset my voice"):
            self.profile = None
            return "Ask me a full question so I can focus on your voice."
        return None

    def idle(self, now):
        if self.waiting is not None:
            if not self.prompted and now - self.last_reply >= 8:
                self.prompted = True
                return RETRY
        elif not self.strict and self.check_in and now - self.last_reply >= 15:
            self.check_in = False
            return "Anything else on your mind, Leon?"

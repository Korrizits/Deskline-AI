"""Optional, local Kokoro voice for the phone line."""

from pathlib import Path
from functools import lru_cache
import audioop
import numpy as np
import re

ROOT = Path(".local/kokoro-int8-multi-lang-v1_0")


@lru_cache(maxsize=1)
def engine():
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(
        str(ROOT / "model.int8.onnx"), options, providers=["CPUExecutionProvider"]
    )
    vocab = {
        k: int(v)
        for k, v in (
            line.rsplit(" ", 1) for line in (ROOT / "tokens.txt").read_text("utf8").splitlines()
        )
    }
    styles = np.memmap(ROOT / "voices.bin", dtype=np.float32, mode="r").reshape(-1, 510, 256)
    return session, vocab, styles


@lru_cache(maxsize=12)
def render(text):
    from voice import speaker

    session, vocab, styles = engine()
    phones = " ".join("".join(sentence) for sentence in speaker.phonemize(text))
    phones = phones.replace("\u02b2", "").replace(
        "l\u02c8i\u02d0\u0251\u02d0n", "l\u02c8i\u02d0\u02cc\u0251n"
    )
    phones = phones.replace("t\u0283", "\u02a7").replace("d\u0292", "\u02a4")
    ids = [vocab[c] for c in phones if c in vocab]
    if not 0 < len(ids) < 510:
        raise ValueError("Unsupported phrase")
    wave = session.run(
        None,
        {
            "tokens": np.array([[0, *ids, 0]], np.int64),
            "style": styles[3, len(ids) : len(ids) + 1],
            "speed": np.array([1.17], np.float32),
        },
    )[0]
    samples = np.clip(wave.flatten() * 32767, -32768, 32767).astype(np.int16)
    if not len(samples):
        raise ValueError("No voice samples")
    pcm = audioop.ratecv(samples.tobytes(), 2, 1, 24000, 8000, None)[0]
    # Kokoro can leave several hundred milliseconds of padding on both ends.
    start, end = 0, len(pcm)
    while start + 320 < end and audioop.rms(pcm[start : start + 320], 2) < 50:
        start += 320
    while end - 320 > start and audioop.rms(pcm[end - 320 : end], 2) < 50:
        end -= 320
    return audioop.lin2ulaw(pcm[max(0, start - 640) : end + 960], 2) + bytes([255]) * 400


def chunks(text):
    for part in re.split(r"(?<=[.!?])\s+", text):
        while len(part) > 150:
            split = part.rfind(" ", 0, 150)
            if split <= 0:
                split = 150
            yield render(part[:split])
            part = part[split:].lstrip()
        if part.strip():
            yield render(part)

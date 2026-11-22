"""Which transcripts are Whisper noise (architecture.md 4.2)."""

import re

PHANTOMS = {
    "thank you",
    "thank you very much",
    "thank you so much",
    "thanks for watching",
    "thank you for watching",
    "we ll be right back",
    "bye",
    "bye bye",
    "you",
    "subtitles by the amara org community",
}
MIN_CHARS = 2
MIN_LOOPS = 4  # a word or phrase repeated this many times in a row...
LOOP_SHARE = 0.5  # ...and making up more than this share of the words is a loop
FOREIGN_SHARE = 0.3  # more than this share of letters outside Latin-1

_NOT_WORD = re.compile(r"[\W_]+")


def normalise(text: str) -> str:
    """Lower case, every run of non-alphanumerics to one space, trimmed."""
    return _NOT_WORD.sub(" ", text.lower()).strip()


def _loops(words: list[str]) -> bool:
    """Whether one word or a 2-3 word phrase repeats MIN_LOOPS or more times in a row, most of the text."""
    for size in (1, 2, 3):
        for start in range(len(words) - size + 1):
            unit = words[start : start + size]
            run = 1
            while words[start + run * size : start + (run + 1) * size] == unit:
                run += 1
            if run >= MIN_LOOPS and run * size / len(words) > LOOP_SHARE:
                return True
    return False


def _foreign(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(ord(c) > 255 for c in letters) / len(letters) > FOREIGN_SHARE


def is_noise(text: str, duration_s: float | None = None) -> bool:
    """True for Whisper phantoms: too short, a known phantom, a repetition loop or mostly non-Latin letters. Short
    radio acknowledgements ("Roger.", "Copy.") and fragments ("AMTK,") are real speech and are kept.
    `duration_s` is accepted for the frozen signature; no rule uses it."""
    normal = normalise(text)
    if len(normal) < MIN_CHARS or normal in PHANTOMS:
        return True
    return _loops(normal.split()) or _foreign(text)

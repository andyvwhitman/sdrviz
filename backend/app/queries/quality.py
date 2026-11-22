"""Which transcripts are Whisper noise (architecture.md 4.2). Lane Q."""


def normalise(text: str) -> str:
    raise NotImplementedError("lane Q")


def is_noise(text: str, duration_s: float | None = None) -> bool:
    raise NotImplementedError("lane Q")

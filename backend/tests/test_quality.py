"""is_noise: Whisper phantoms go, short real radio speech stays."""

import pytest

from app.queries.quality import is_noise, normalise

NOISE = [
    "Thank you.",
    "Thank you very much.",
    "We'll be right back.",
    "you",
    "...",
    "",
    "the the the the the",
    "on the track on the track on the track on the track",
    "Спасибо за просмотр, до свидания",
    "Subtitles by the Amara.org community",
]
KEPT = [
    "Roger.",
    "Copy.",
    "copy",
    "Roger that.",
    "Copy that.",
    "AMTK,",
    "Station,",
    "Over.",
    "10-4",
    "Amtrak 2216, flag to heading in position for the brake set, over.",
    "Thank you, dispatcher, holding at the signal.",
    "Track 2, track 2, we are clear.",
]


@pytest.mark.parametrize("text", NOISE)
def test_noise(text):
    assert is_noise(text)


@pytest.mark.parametrize("text", KEPT)
def test_kept(text):
    assert not is_noise(text, 5.0)


def test_normalise():
    assert normalise("  We'll be RIGHT back! ") == "we ll be right back"
    assert normalise("10-4") == "10 4"

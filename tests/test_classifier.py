"""대사 화면 판별 시험 (BR-U1-13)."""

import pytest

from screen_translator.recognition.classifier import DIALOGUE, UNKNOWN, ScreenClassifier
from screen_translator.recognition.evidence import ScreenEvidence


@pytest.mark.parametrize(
    "icon, auto, text, kind",
    [
        (True, False, True, DIALOGUE),
        (False, True, True, DIALOGUE),
        (True, True, True, DIALOGUE),
        (False, False, True, UNKNOWN),
        (True, True, False, UNKNOWN),
    ],
)
def test_needs_a_mark_and_text(icon, auto, text, kind):
    assert ScreenClassifier().classify(ScreenEvidence(icon, auto, text, None)) == kind

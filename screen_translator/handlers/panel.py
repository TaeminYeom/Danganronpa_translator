"""C05 PanelHandler · UnknownHandler: 대사가 아닌 화면의 요청 구성 · 결과 해석 (U4, BR-U4-23 ~ 33).

앞부분 (지시문 · 용어집 · 응답 형식) 은 대사 처리기의 것을 그대로 쓰고, 이 화면에서 할 일을 끝에 붙인다.
서버가 읽어 둔 앞부분을 다시 쓰므로 대사와 번갈아 번역해도 느려지지 않는다 (PU4-P2).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Sequence

from PIL import Image

from screen_translator.config.models import PANEL_TYPES, PanelSpec
from screen_translator.glossary.glossary import Glossary
from screen_translator.handlers.dialogue import DialogueHandler
from screen_translator.handlers.image_ops import FULL_REGION, PreparedImage, Region, prepare
from screen_translator.handlers.parsing import TranslationResult, extract_json_object, parse_translation
from screen_translator.translation.context import ContextEntry
from screen_translator.translation.model_client import ChatMessage, ModelResponse

UNKNOWN = "unknown"
DIALOGUE = "dialogue"

_OTHER_LAYOUT = "The description above of the image layout and the JSON format do not apply to this image."
_NAME_FIRST = "Write the name on the first line and its description on the lines below it."
_WHAT = {
    "menu": "This image is a screenshot of a menu or information screen of the game, not a dialogue.",
    "item": f"This image is a screenshot of a screen of the game that shows an item or present, not a dialogue. {_NAME_FIRST}",
    "evidence": "This image is a screenshot of a screen of the game that shows a piece of evidence (truth bullet, "
    f"コトダマ), not a dialogue. {_NAME_FIRST}",
}
_RULES = (
    'For a row of a label and a value, write "label: value". Skip text that is only English letters, numbers, key names '
    "or ???, and anything faded behind the panel."
)
_JSON = "Return only one JSON object on a single line, with no code block and no other text:\n"
_SOURCE = "the Japanese text, one line per item, lines separated by \\n"
_TRANSLATION = "natural Korean translation, the same number of lines in the same order"
_PANEL_FORMAT = f'{_JSON}{{"source": "{_SOURCE}", "translation": "{_TRANSLATION}"}}'

_UNKNOWN_TASK = f"""\
{_OTHER_LAYOUT} This image is a full screenshot of the game. First decide what kind of screen it is:
- "dialogue": a character's line or narration in the dialogue area at the bottom, with or without a speaker name
- "menu": a menu, help, profile or other information screen
- "item": an item or present with its description
- "evidence": a piece of evidence (truth bullet, コトダマ) with its description
- "none": no Japanese text to read
Then translate its text into Korean, from top to bottom. For a dialogue, only the dialogue text. For an item or a piece of \
evidence, write the name on the first line and its description below it. {_RULES}
{_JSON}{{"screen_type": "dialogue, menu, item, evidence or none", \
"speaker_source": "for a dialogue, the speaker name exactly as written in Japanese, otherwise \\"\\"", \
"speaker_translation": "speaker name in Korean, or \\"\\"", "source": "{_SOURCE}", "translation": "{_TRANSLATION}"}}"""


class _TaskHandler:
    """대사 요청의 앞부분 + 이 화면에서 할 일."""

    screen_type: str

    def __init__(self, dialogue: DialogueHandler, region: Region, scale: float, task: str) -> None:
        self._dialogue = dialogue
        self.region = region
        self.scale = scale
        self.task = task

    def prefix(self, glossary: Glossary | None = None) -> str:
        return f"{self._dialogue.prefix(glossary)}\n{self.task}"

    def crop(self, image: Image.Image) -> PreparedImage:
        return prepare(image, self.region, self.scale, self._dialogue.png_level)

    def build_messages(
        self,
        prepared: PreparedImage,
        glossary: Glossary | None = None,
        context: Sequence[ContextEntry] = (),
        *,
        task: str = "",
    ) -> list[ChatMessage]:
        """task: 이 화면에서 할 일 뒤에 붙일 것 (평가 · 재번역). 직전 대사는 넣지 않는다 (BR-U4-35)."""
        return self._dialogue.build_messages(prepared, glossary, task=f"{self.task}\n{task}" if task else self.task)

    @staticmethod
    def _text(response: ModelResponse | str) -> str:
        return response if isinstance(response, str) else response.text


class PanelHandler(_TaskHandler):
    """프로필에 등록한 정보 화면 1개."""

    def __init__(self, dialogue: DialogueHandler, spec: PanelSpec) -> None:
        note = f"About this screen: {spec.note}" if spec.note else ""
        parts = [_OTHER_LAYOUT, _WHAT[spec.type], "Translate the text on it into Korean, from top to bottom.", _RULES, note]
        task = " ".join(p for p in parts if p) + f"\n{_PANEL_FORMAT}"
        super().__init__(dialogue, spec.region, dialogue.scale if spec.scale is None else spec.scale, task)
        self.screen_type = spec.type

    def parse(self, response: ModelResponse | str, *, allow_empty: bool = False) -> TranslationResult:
        result = parse_translation(self._text(response), allow_empty=allow_empty)
        return replace(result, speaker_source="", speaker_translation="")  # BR-U4-33


class UnknownHandler(_TaskHandler):
    """알아보지 못한 화면: 종류를 가리는 것과 번역을 요청 한 번으로 한다 (BR-U4-23)."""

    screen_type = UNKNOWN

    def __init__(self, dialogue: DialogueHandler) -> None:
        super().__init__(dialogue, FULL_REGION, dialogue.scale, _UNKNOWN_TASK)

    def parse(self, response: ModelResponse | str, *, allow_empty: bool = False) -> TranslationResult:
        text = self._text(response)
        result = parse_translation(text, allow_empty=allow_empty)
        kind = extract_json_object(text).get("screen_type")
        if kind == DIALOGUE:
            return replace(result, screen_type=DIALOGUE)
        kind = kind if kind in PANEL_TYPES else "menu"  # 모르는 값이어도 번역은 버리지 않는다 (BR-U4-26)
        return replace(result, speaker_source="", speaker_translation="", screen_type=kind)

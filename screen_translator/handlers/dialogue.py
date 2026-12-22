"""C05 DialogueHandler: 대사 화면의 영역 자르기 · 요청 구성 · 결과 해석.

설계 근거: AC-04-1, BR-U0-07 ~ 13, CQ1 A (화자 원문 · 한국어, 대사 원문 · 한국어 4개 항목).
앱은 프로필의 지시문을 넘긴다 (BR-U1-05). 넘기지 않으면 U0 측정 때의 문구를 쓴다 (측정 도구).
용어집 · 직전 대사를 넣은 글은 PromptBuilder 가 만든다 (U2).
"""

from __future__ import annotations

from typing import Sequence

from PIL import Image

from screen_translator.glossary.glossary import Glossary
from screen_translator.handlers.image_ops import PreparedImage, Region, StackedRegion, prepare, validate_scale
from screen_translator.handlers.parsing import TranslationResult, parse_translation
from screen_translator.handlers.prompt import PromptBuilder
from screen_translator.translation.context import ContextEntry
from screen_translator.translation.model_client import ChatMessage, ImagePart, ModelResponse

_JSON_FORMAT = """\
Return only one JSON object on a single line, with no code block, no line breaks between keys, and no other text:
{"speaker_source": "speaker name exactly as written in Japanese, or \\"\\" if there is none", \
"speaker_translation": "speaker name in Korean (Hangul), or \\"\\" if there is none", \
"source": "dialogue text exactly as written in Japanese", \
"translation": "natural Korean translation of the dialogue"}"""

# 한 영역 (RegionSpec) 용. 첫 측정 · 재측정에 쓴 문구 그대로 (기록 재현용)
DIALOGUE_INSTRUCTION = f"""\
This image is a screenshot from the Japanese game Super Danganronpa 2. Translate it into Korean.
- The speaker's name, if any, is written vertically on the left side of the dialogue area.
- The dialogue text is in the dialogue box at the bottom.
{_JSON_FORMAT}"""

# 이어 붙인 영역 (StackedRegion: 회전한 이름 띠 + 아래 띠) 용. Step 14 비교 측정의 변형 C 문구
DIALOGUE_STACKED_INSTRUCTION = f"""\
This image is made from a screenshot of the Japanese game Super Danganronpa 2. Translate it into Korean.
The image has two parts:
- Top strip: the speaker name strip from the left edge of the screen, rotated so that the name reads horizontally. \
In some screens it shows only background or text fragments; then ignore it.
- Bottom: the dialogue area. In some screens the speaker's name is written horizontally just above the dialogue text instead.
Copy the speaker's name character by character exactly as shown. "???" is a valid speaker name; copy it as is.
Do not guess or complete a name you cannot read clearly. Ignore the character artwork: the character shown is often not the speaker.
{_JSON_FORMAT}"""


class DialogueHandler:
    screen_type = "dialogue"

    def __init__(
        self, region: Region, scale: float = 1.0, png_level: int = 1, *, instruction: str | None = None
    ) -> None:
        """instruction: 게임별 설명. 응답 형식 (JSON) 은 여기서 뒤에 붙인다."""
        region.validate()
        validate_scale(scale)
        self.region = region
        self.scale = scale
        self.png_level = png_level
        if instruction is None:
            measured = DIALOGUE_STACKED_INSTRUCTION if isinstance(region, StackedRegion) else DIALOGUE_INSTRUCTION
            instruction = measured.removesuffix(_JSON_FORMAT)
        self.prompt = PromptBuilder(instruction, _JSON_FORMAT)

    @property
    def instruction(self) -> str:
        """용어집이 없을 때의 요청 글."""
        return self.prompt.prefix()

    def prefix(self, glossary: Glossary | None = None) -> str:
        """이미지마다 달라지는 것 앞까지의 글."""
        return self.prompt.prefix(glossary)

    def crop(self, image: Image.Image) -> PreparedImage:
        """영역 자르기 → 축소 → PNG."""
        return prepare(image, self.region, self.scale, self.png_level)

    def build_messages(
        self,
        prepared: PreparedImage,
        glossary: Glossary | None = None,
        context: Sequence[ContextEntry] = (),
        *,
        task: str = "",
        request_tag: str | None = None,
    ) -> list[ChatMessage]:
        """task: 번역 대신 할 일 (평가 · 재번역, U3).

        request_tag: 측정 전용. 요청마다 다른 값을 붙여 서버의 프롬프트 캐시 재사용을 막는다 (NFR-U0-05)."""
        text = self.prompt.build(glossary, context, task)
        if request_tag is not None:
            text = f"{text}\n(request id: {request_tag})"
        return [
            ChatMessage(
                role="user",
                text=text,
                images=(ImagePart(prepared.png, "image/png"),),
            )
        ]

    def parse(self, response: ModelResponse | str, *, allow_empty: bool = False) -> TranslationResult:
        text = response if isinstance(response, str) else response.text
        return parse_translation(text, allow_empty=allow_empty)

"""평가 규칙 · 모델 평가 · 재번역 요청 시험 (AC-17-1, 2, BR-U3-61 ~ 63, 66, 102, 103, 109, PU3-R6, P3, C2, A3)."""

from __future__ import annotations

import pytest

from screen_translator.glossary.glossary import Glossary, GlossaryEntry
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.handlers.prompt import TOKEN_LIMIT, PromptBuilder, estimate_tokens
from screen_translator.review.prompts import fit_reword_task, fix_task, improve_task, review_task
from screen_translator.review.reviewer import MODEL, RULE, check_rules, review
from screen_translator.translation.context import ContextEntry
from screen_translator.translation.model_client import ModelGenerationError, ModelTimeout

GLOSSARY = Glossary([GlossaryEntry("term", "超高校級", "초고교급")])


def result(source, translation):
    return TranslationResult("", "", source, translation)


@pytest.mark.parametrize(
    "source, translation, found",
    [
        ("超高校級の幸運", "초고교급의 행운", None),
        ("超高校級の幸運", "슈퍼 고교생의 행운", "용어집 표기와 다름: 超高校級 = 초고교급"),
        ("何だって？", "뭐라고? 何", "일본어가 남음: 何"),
        ("何だって？", "뭐라고ナ?", "일본어가 남음: ナ"),
        ("ソニア・ネヴァーマインド", "소니아・네버마인드ー", None),  # 가운뎃점 · 장음 부호는 괜찮음
        ("OK！", "OK!", "원문과 같음"),
        ("12345678", "가나다", "절반보다 짧음"),
        ("12345678", "가 나 다 라", None),  # 공백을 빼고 정확히 절반
        ("1234567", "가", None),  # 짧은 원문은 길이를 보지 않음
        ("………………", "………………", None),  # 기호만 있는 대사
        ("……！？", "…何", None),
    ],
)
def test_rules(source, translation, found):
    reasons = check_rules(result(source, translation), GLOSSARY)
    assert len(reasons) == 1 and found in reasons[0] if found else reasons == ()


def asked(answer, value=result("何だって？", "뭐라고?")):
    calls = []

    def ask(task):
        calls.append(task)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return review(value, GLOSSARY, ask), calls


def test_model_is_asked_only_when_rules_pass():
    verdict, calls = asked('{"ok": true, "reason": ""}')
    assert verdict.passed and verdict.checked_by == MODEL and calls == [review_task(result("何だって？", "뭐라고?"))]
    verdict, calls = asked('{"ok": true}', result("超高校級", "최고"))
    assert not verdict.passed and verdict.checked_by == RULE and calls == []
    verdict, calls = asked('{"ok": false}', result("……", "……"))
    assert verdict.passed and calls == []


def test_model_reasons_are_kept():
    assert asked('```json\n{"ok": false, "reason": " 뜻이 반대 "}\n```')[0].reasons == ("뜻이 반대",)
    verdict, _ = asked('{"ok": false}')
    assert not verdict.passed and verdict.reasons


@pytest.mark.parametrize(
    "answer, server",
    [("모르겠어요", False), ('{"ok": "yes"}', False), (ModelGenerationError("x"), False), (ModelTimeout("x"), True)],
)
def test_unreadable_or_failed_review_passes(answer, server):
    verdict, _ = asked(answer)
    assert verdict.passed and verdict.server_failed is server


def test_task_follows_the_same_prefix_as_translation():
    prompt = PromptBuilder("Translate.", "FORMAT")
    context = [ContextEntry("우사미", "はい", "네")]
    plain, task = prompt.build(GLOSSARY, context), prompt.build(GLOSSARY, context, "TASK")
    assert task == f"{plain}\nTASK" and plain.startswith(prompt.prefix(GLOSSARY))
    assert prompt.build(GLOSSARY, (), "TASK") == f"{prompt.prefix(GLOSSARY)}\nTASK"


def test_every_retranslation_forbids_additions_and_names_problems():
    tasks = [fix_task("번역", ["이유"]), improve_task("번역", ["이유"]), fit_reword_task(["번역"], ["이유"], "")]
    for task in tasks:
        assert "번역" in task and "- 이유" in task and "Never add anything" in task
    assert "Problems" not in improve_task("번역", []) and "already correct" in improve_task("번역", [])


def test_reword_shows_all_earlier_translations_once():
    task = fit_reword_task(["하나", "둘", "하나"], [], "")
    assert "1. 둘\n2. 하나\n" in task and "must differ from all" in task


def test_long_requests_drop_the_oldest_translations_first():
    prefix = "가" * 5000
    task = fit_reword_task(["가" * 900, "나" * 500, "다" * 500], [], prefix)
    assert "가" * 900 not in task and "나" * 500 in task and "다" * 500 in task
    assert estimate_tokens(f"{prefix}\n{task}") <= TOKEN_LIMIT
    huge = fit_reword_task(["가" * 100, "나" * 7000], [], prefix)
    assert "나" * 7000 in huge and "가" * 100 not in huge  # 가장 최근 번역은 남김


def test_context_is_dropped_before_the_task():
    prompt = PromptBuilder("가" * 6000, "F")
    text = prompt.build(None, [ContextEntry("", "あ" * 300, "나" * 300)], "할 일")
    assert "あ" not in text and text.endswith("할 일")

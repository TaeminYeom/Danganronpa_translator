"""용어집 확인 도구 시험 (NFR-U2-20, 52, PU2-T3, T4). 모델 대신 정해 둔 응답을 쓴다."""

from __future__ import annotations

import json

import pytest
import yaml
from PIL import Image

from screen_translator.translation.model_client import ModelGenerationError, ModelUnavailable
from tests.fakes import FakeModelClient, ok_response
from tests.test_config_store import profile_data
from tools.check_glossary import NOT_CHECKED, OK, PROBLEM, main

GLOSSARY = """\
sources: {wiki: https://example.com}
entries:
  - {category: person, source: 日向 創, target: 히나타 하지메, speaker: ヒナタ ハジメ, evidence: [wiki]}
  - {category: term, source: 超高校級, target: 초고교급, evidence: [], note: 한국어 표기 미확인}
"""


def reply(source="超高校級の…幸運？", translation="초고교급의… 행운?", speaker="ヒナタ ハジメ", korean="히나타"):
    keys = ("speaker_source", "speaker_translation", "source", "translation")
    return ok_response(json.dumps(dict(zip(keys, (speaker, korean, source, translation))), ensure_ascii=False))


GOOD = reply()
WRONG_TERM = reply(translation="초고교 레벨의… 행운?")
WRONG_SPEAKER = reply(speaker="ヒナ夕")
MISREAD = reply(source="起高校級の…幸運？", translation="기고교급의… 행운?")


@pytest.fixture
def check(tmp_path, capsys):
    def run(*script, glossary: str | None = GLOSSARY, truth: str | None = None, images=True, translate=True):
        folder = tmp_path / "profiles" / "game"
        folder.mkdir(parents=True)
        data = profile_data(glossary_path="glossary.yaml", instruction="Translate this image. " * 80)
        (folder / "profile.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
        if glossary is not None:
            (folder / "glossary.yaml").write_text(glossary, encoding="utf-8")
        shots = tmp_path / "test" / "data"
        shots.mkdir(parents=True)
        item = {"file": "a.png", "screen_type": "dialogue", "speaker": "ヒナタ ハジメ"}
        if truth is not None:
            item["source"] = truth
        menu = {"file": "menu.png", "screen_type": "unknown"}
        (shots / "manifest.yaml").write_text(yaml.safe_dump({"images": [menu, item]}), encoding="utf-8")
        if images:
            Image.new("RGB", (64, 36)).save(shots / "a.png")
        client = FakeModelClient([GOOD, *script])  # 첫 요청은 모델 준비
        argv = ["--profile", "game", *(["--translate"] if translate else [])]
        code = main(argv, root=tmp_path, make_client=lambda _endpoint: client)
        out, err = capsys.readouterr()
        return code, out, err, client

    return run


def test_format_only_does_not_use_the_server(check):
    code, out, _, client = check(translate=False)
    assert code == OK and client.calls == []
    assert "항목 2개, 원어 3개" in out and "한도 6,500" in out
    assert "超高校級 = 초고교급  (한국어 표기 미확인)" in out


def test_all_correct(check):
    code, out, _, client = check(GOOD)
    assert code == OK and "✅ 합격" in out
    assert "히나타 하지메: 초고교급의… 행운?" in out and "용어 1번" in out  # 용어집의 화자 이름
    assert len(client.calls) == 2
    assert "日向 創 = 히나타 하지메" in client.calls[1][0][0].text  # 앱과 같은 요청


def test_one_mistake_is_checked_three_more_times(check):
    code, out, _, client = check(WRONG_TERM, GOOD, WRONG_TERM, GOOD)
    assert code == OK and "1번 틀림" in out and "✅ 합격" in out
    assert len(client.calls) == 5


@pytest.mark.parametrize(
    "wrong, text", [(WRONG_TERM, "'超高校級' 이(가) '초고교급' 로"), (WRONG_SPEAKER, "읽은 것 'ヒナ夕'")]
)
def test_repeated_mistake_fails(check, wrong, text):
    code, out, _, _ = check(wrong, wrong, GOOD, wrong)
    assert code == PROBLEM and "❌ 미달: 화면 1장" in out and text in out


def test_true_text_finds_a_misread_word(check):
    """모델이 용어를 잘못 읽으면 읽은 원문만으로는 알 수 없다."""
    code, out, _, _ = check(*[MISREAD] * 4, truth="超高校級の…\n幸運？")
    assert code == PROBLEM and "'超高校級'" in out


def test_without_true_text_the_read_text_is_used(check):
    code, out, _, _ = check(MISREAD)
    assert code == OK and "용어 0번" in out


def test_failed_translation_is_retried_like_the_app(check):
    code, out, _, _ = check(ModelGenerationError("repeat"), GOOD)
    assert code == OK and "번역 실패" not in out


def test_repeated_failure_counts_as_wrong(check):
    code, out, _, _ = check(*[ok_response("sorry")] * 8)
    assert code == PROBLEM and "(번역 실패)" in out


def test_server_down(check):
    code, _, err, _ = check(ModelUnavailable("연결 거부"))
    assert code == NOT_CHECKED and "연결 거부" in err


def test_server_that_ignores_the_text(check):
    dropped = ok_response()
    object.__setattr__(dropped, "input_tokens", 204)
    code, _, err, _ = check(dropped)
    assert code == NOT_CHECKED and "문맥 한도" in err


def test_no_images(check):
    code, _, err, client = check(images=False)
    assert code == NOT_CHECKED and "대사 화면이 없어" in err and client.calls == []


def test_glossary_errors_and_missing_file(check, tmp_path):
    code, _, err, _ = check(glossary=GLOSSARY.replace("target: 초고교급, ", ""))
    assert code == PROBLEM and "2번째 항목 (超高校級, 4번째 줄): 빠진 항목: target" in err
    (tmp_path / "profiles" / "game" / "glossary.yaml").unlink()
    assert main(["--profile", "game"], root=tmp_path) == NOT_CHECKED


def test_too_long_glossary(check):
    lines = "".join(
        f"  - {{category: term, source: 架空用語{i}番, target: 가공용어{i}번, evidence: [wiki]}}\n" for i in range(700)
    )
    code, _, err, client = check(glossary=GLOSSARY + lines)
    assert code == PROBLEM and "줄여 주세요" in err and client.calls == []


def test_unknown_profile(tmp_path):
    assert main(["--profile", "nope"], root=tmp_path) == NOT_CHECKED

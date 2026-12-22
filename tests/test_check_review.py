"""번역 품질 확인 도구 시험 (NFR-U3-20 ~ 23, 51, PU3-T4). 모델 대신 요청 글을 보고 답하는 가짜를 쓴다."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml
from PIL import Image

from screen_translator.translation.model_client import ModelTimeout, ModelUnavailable
from tests.fakes import ok_response
from tests.test_config_store import profile_data
from tools.check_glossary import Sample
from tools.check_review import BAD_FILE, NOT_CHECKED, OK, PROBLEM, load_bad, main

DATA = Path(__file__).resolve().parent.parent / "test" / "data_4k"
SOURCE = "今日はいい天気ですね"


class FakeModel:
    """번역은 항상 맞게 한다. 평가는 '오역' 이 든 번역을 틀렸다고 하고, 재번역은 '고침' 으로 고친다."""

    def __init__(self, *, alarms=0, missed=0, unfixed=0, error=None):
        self.alarms, self.missed, self.unfixed, self.error = alarms, missed, unfixed, error
        self.tasks: list[str] = []

    def chat(self, messages, options, *, timeout_s=None):
        text = messages[0].text
        if "review this Korean" in text:
            self.tasks.append("평가")
            bad = "오역" in text
            name = "missed" if bad else "alarms"
            left = getattr(self, name)
            setattr(self, name, max(left - 1, 0))
            answer = {"ok": (not bad) != (left > 0), "reason": "이유"}
        elif "previous Korean translation" in text:
            self.tasks.append("재번역")
            korean = "오늘은 좋은 날씨네요, 정말로"
            if "오역" in text:
                korean, self.unfixed = ("고침" if self.unfixed <= 0 else "그대로 틀림"), self.unfixed - 1
            answer = {"speaker_source": "", "speaker_translation": "", "source": SOURCE, "translation": korean}
        else:
            self.tasks.append("번역")
            if self.error and self.tasks.count("번역") > 1:
                raise self.error
            answer = {"speaker_source": "", "speaker_translation": "", "source": SOURCE, "translation": "오늘은 좋은 날씨네요"}
        return ok_response(json.dumps(answer, ensure_ascii=False))


@pytest.fixture
def check(tmp_path, capsys):
    folder = tmp_path / "profiles" / "game"
    folder.mkdir(parents=True)
    (folder / "profile.yaml").write_text(yaml.safe_dump(profile_data()), encoding="utf-8")
    shots = tmp_path / "test" / "data_4k"
    shots.mkdir(parents=True)
    names = [f"{n}.png" for n in range(10)]
    for name in names:
        Image.new("RGB", (64, 36)).save(shots / name)
    images = [{"file": n, "screen_type": "dialogue", "speaker": "", "source": SOURCE} for n in names]
    (shots / "manifest.yaml").write_text(yaml.safe_dump({"images": images}), encoding="utf-8")
    bad = [{"file": n, "translation": "오역 오역 오역", "mistake": "뜻이 다름", "fixed": "고침"} for n in names]
    (shots / BAD_FILE).write_text(yaml.safe_dump({"items": bad}), encoding="utf-8")

    def run(model):
        code = main(["--profile", "game"], root=tmp_path, make_client=lambda _endpoint: model)
        return code, *capsys.readouterr()

    run.folder = shots
    return run


def test_pass_at_the_limits(check):
    model = FakeModel(alarms=1, missed=2, unfixed=1)
    code, out, _ = check(model)
    assert code == OK, out
    assert "틀렸다고 함 1/10" in out and "찾음 8/10" in out and "고침 9/10" in out
    assert "읽고 판단할 것" in out and "후: 오늘은 좋은 날씨네요, 정말로" in out  # 사람이 볼 것 (NFR-U3-23)
    assert re.search(r"평가를 통과하면 중앙값 \d", out) and model.tasks.count("평가") == 20
    assert not (check.folder.parent.parent / "data").exists()  # 기록을 남기지 않음


@pytest.mark.parametrize("values", [{"alarms": 2}, {"missed": 3}, {"unfixed": 2}])
def test_each_standard_can_fail(check, values):
    code, out, _ = check(FakeModel(**values))
    assert code == PROBLEM and out.count("❌ ") >= 1


@pytest.mark.parametrize("error", [ModelUnavailable("연결 거부"), ModelTimeout("시간")])
def test_server_down_is_not_a_failure(check, error):
    code, _, err = check(FakeModel(error=error))
    assert code == NOT_CHECKED and "모델 서버" in err


def test_missing_images(check):
    (check.folder / "3.png").unlink()
    model = FakeModel()
    code, _, err = check(model)
    assert code == NOT_CHECKED and "1장" in err and model.tasks == []


def test_stored_bad_translations_are_usable():
    """실제 파일: 10개, 목록에 있는 화면, 고친 것을 찾는 글이 틀린 번역에는 맞지 않음."""
    images = yaml.safe_load((DATA / "manifest.yaml").read_text(encoding="utf-8"))["images"]
    samples = [Sample(DATA / i["file"], i.get("speaker", ""), i.get("source")) for i in images]
    items = load_bad(DATA / BAD_FILE, samples)
    assert len(items) == 10 and all(i.sample.source for i in items)
    assert not any(i.is_fixed(i.translation) for i in items)

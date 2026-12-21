# 코드 요약 (Code Summary) - U0 latency-spike

기준: `construction/plans/latency-spike-code-generation-plan.md`. 코드 위치: workspace 루트 `d:\repo\translate_danganronpa`.

## 파일

| 구분 | 경로 | 내용 |
| --- | --- | --- |
| 생성 | `.gitignore` | 비밀 설정 · `.venv` · `data/` · 캐시 제외 (PT-SE4) |
| 생성 | `requirements.txt` | `openai==3.74.1`, `httpx2==2.18.1`, `pillow==13.0.0`, `PyYAML==6.0.5`, `pytest==9.2.0` |
| 생성 | `pytest.ini` | 시험 경로 `tests` |
| 생성 | `README.md` | 설치, Ollama 설정, 측정 · VRAM 기록 사용법, 결정한 조합 |
| 생성 | `screen_translator/translation/model_client.py` | `ModelClient` Protocol, `OpenAICompatibleClient`, 자료형, 예외 |
| 생성 | `screen_translator/config/secrets.py` | `SecretResolver`, `is_local_url`, `mask` |
| 생성 | `screen_translator/handlers/image_ops.py` | `RegionSpec` · `StackedRegion` (회전 · 이어 붙이기), 자르기 · LANCZOS 축소 · PNG |
| 생성 | `screen_translator/handlers/parsing.py` | `parse_translation`, `TranslationResult`, `ParseError` |
| 생성 | `screen_translator/handlers/dialogue.py` | `DialogueHandler` 첫 버전, 4개 항목 JSON 지시문 |
| 생성 | `tools/benchmark.py` | 진입점: `run`, `vram` |
| 생성 | `tools/bench/config.py` · `manifest.py` · `ollama_info.py` · `records.py` · `stats.py` · `report.py` · `runner.py` · `vram.py` | 측정 도구 |
| 생성 | `config/benchmark-openai-luna-low.yaml` · `config/benchmark-openai-luna-medium.yaml` | gpt-6-luna 사고 단계 비교 설정 (`temperature: null`, `max_completion_tokens` 2048) |
| 생성 | `config/benchmark-openai.yaml` | OpenAI 외부 모델 비교 측정 설정 (`server.type: openai`, `gpt-6.1-terra` · `gpt-6-luna`, `dialogue_stacked` 0.5, `max_completion_tokens`) |
| 생성 | `config/benchmark.yaml` | 측정 설정 (영역 `full`, `dialogue_box` = y 0.38 ~ 1.0, `dialogue_stacked` = 이름 띠 회전 + 아래 띠) |
| 생성 | `test/data/manifest.yaml` | 25장 분류: dialogue 21 (측정 20), menu 2, unknown 2 |
| 생성 | `tests/` (시험 11개 파일 + `fakes.py`) | 156개 시험 |
| 삭제 | `translate.py` | `tools/benchmark.py` 로 대체 (계획 승인) |

## 스토리 · AC 대응

| AC | 구현 | 시험 |
| --- | --- | --- |
| AC-04-1 (첫 버전) | `DialogueHandler`, `parse_translation` | `test_dialogue.py`, `test_parsing.py` |
| AC-04-4 (첫 버전) | 가짜 응답으로 해석 시험 | `test_parsing.py` (확인 측정 응답 그대로 포함) |
| AC-06-1 · AC-06-2 | `OpenAICompatibleClient` (Ollama `/v1`, 이미지 data URL) | `test_model_client.py` |
| AC-06-3 규칙 (NFR-U0-18) | `SecretResolver`, `EndpointConfig` 키 가림 | `test_secrets.py`, `test_model_client.py` |
| AC-07-4 측정 준비 | `tools/bench/runner.py` · `stats.py` · `report.py` | `test_runner.py`, `test_stats.py`, `test_bench_config.py` |
| AC-07-5 측정 준비 | `tools/bench/vram.py` | `test_vram.py` |

## 시험 결과

- 명령: `.venv\Scripts\python -m pytest -q`
- 결과: 116 passed (첫 생성), 측정 방식 보완 뒤 121 passed, 이어 붙인 영역 추가 뒤 134 passed, 서버 오류 변환 뒤 136 passed, VRAM 비우기 추가 뒤 145 passed, OpenAI 서버 지원 뒤 151 passed, temperature 생략 지원 뒤 156 passed, 0 failed (2026-12-21)
- 명령줄 확인: `python tools/benchmark.py run` → 목록 미확인으로 시작 거부 (종료 코드 2, BR-U0-02)

## 계획과 달라진 점 (CG-7)

| 항목 | 내용 | 사유 |
| --- | --- | --- |
| `httpx` → `httpx2` | 설치 · 고정 · 가짜 전송 · Ollama 조회 모두 `httpx2` | `openai` 3.74.1 이 `httpx2` 를 씀. 별도 `httpx` 를 두면 의존성만 늘어남 |
| `tools/bench/records.py` 추가 | `Combination`, `Run` 자료형 분리 | `stats` · `report` · `runner` 의 순환 참조 방지 |
| `OllamaInfo.model_digest` | `/api/show` 대신 `/api/tags` 에서 digest 조회 | 목록 조회 한 번으로 얻음 |
| 중단된 조합은 불통과 | `passes_3s` 에 "조합 중단 아님" 조건 추가 | 연속 실패로 측정이 끝나지 않은 조합은 판정 불가 |
| 측정 방식 보완 (Step 14 첫 측정 후) | 요청마다 `request id` 표시 (`DialogueHandler.build_messages(request_tag=)`, 측정 도구만 사용), 캐시 적중 측정 수 경고, 한 줄 JSON 지시 (코드 블록 · 줄바꿈 없음), 축소 0.33 추가 | 첫 측정에서 서버 캐시가 2 · 3회차를 부풀림, 통과 조합 없음 (BR-U0-24). 사용자 승인 |
| 이어 붙인 영역 추가 (Step 14 재측정 후) | `StackedRegion` · `RegionPart` (`image_ops`), 설정 `parts` · `rotate`, `DialogueHandler` 가 영역 종류에 따라 지시문 선택 (`DIALOGUE_STACKED_INSTRUCTION`, 한 영역 지시문은 기록 재현을 위해 그대로), 영역 `dialogue_stacked` | 재측정에서 대사창형 세로 화자 오독 (50% 21/30). 비교 측정 (scratchpad probe) 에서 이름 띠 회전 + 아래 띠가 화자 10/10 · 더 빠름. 사용자 승인 (공식 측정으로 기록) |
| 스트림 중 서버 오류 변환 (Step 14) | `ModelGenerationError(ModelError)` 추가: 스트림 도중 서버가 보낸 오류 (`openai.APIError`, 예: Ollama `token repeat limit reached`) 를 변환. 러너는 `server_error` 로 기록 (전과 같은 결과, 오류 문구만 바뀜) | 비교 측정 probe 에서 ModelClient 가 openai 예외를 그대로 올리는 것을 발견 (인터페이스: ModelError 만 올림). 사용자 승인 |
| 측정 전 VRAM 비우기 (Step 14) | `OllamaInfo.unload` (`/api/generate` `keep_alive: 0`, 목록에서 사라질 때까지 대기, 안 내려가면 한 번 더 요청). 러너가 모델을 바꿀 때 대상 말고 올라가 있는 모델 확인: 이번 측정이 올린 모델은 바로 내림, 사용자가 올려 둔 모델은 y 확인 뒤에만 내림 (아니면 요약 경고), 못 내리면 요약 경고 | TranslateGemma 측정에서 OLLAMA_KEEP_ALIVE=-1 로 앞 모델이 남아 12B 가 4.89초 (단독 1.85초) 로 오염. 사용자 승인 |
| 측정 후보 모델 추가 (Step 14) | `config/benchmark.yaml` `models` 에 사용자가 받은 후보 7개 (TranslateGemma 4종, Index-Translate-9B, qwen4:35b-a3b, gemma4:26b) 추가 | 계획은 모델 1개 (tech-stack-decisions Q1 A). 사용자가 후보 비교를 요청 |
| 결과 문서 추가 (Step 14) | `latency-spike/model-comparison.md` (모든 측정 정리) 를 `model-decision.md` 옆에 추가 | 사용자 요청 (다른 세션이 이해할 수 있게) |
| OpenAI 외부 서버 측정 (Step 14 뒤, 승인 대기 중 추가) | 설정 `server.type` (`ollama` 기본 · `openai`): `openai` 면 Ollama 전용 조회 대신 `ExternalServerInfo` (버전 · VRAM · 모델 내리기 생략), 보고서 서버 표기 구분. 생성 옵션 `max_tokens_param` (`max_tokens` 기본 · `max_completion_tokens`) 을 `GenerationOptions` · 설정에 추가. `temperature: null` 이면 보내지 않음 (사고를 켠 gpt-6 계열은 기본값만 받음). 콘솔 확인 (PT-SE1) 은 그대로 | 사용자가 OpenAI 모델 (gpt-6.1-terra, gpt-6-luna) 비교를 요청 (NFR-08 외부 엔드포인트). 시험 요청에서 두 모델 모두 `max_tokens` 를 거부 (`max_completion_tokens` 요구) |
| 화면 종류 이름 | 목록의 종류를 Application Design 의 `ScreenType` 으로 맞춤 (인물 소개 · 시스템 도움말 = `unknown`, 전자생도수첩 = `menu`) | 사용자 제안 (분류되지 않는 드문 화면을 한 종류로) |

## 측정 결과 · 결정 (Step 14)

- 결정: `gemma4:26b` + `dialogue_stacked` + 0.5 (소요 p90 0.94초, 화자 정답 60/60), 대안 Qwen3.8-27B → `../model-decision.md`
- 모든 측정 (모델 9개, 영역 · 축소 탐색, VRAM, 게임 실행 중 확인) 정리 → `../model-comparison.md`
- OpenAI 외부 모델 비교 (gpt-6.1-terra p90 3.24초 불통과, gpt-6-luna p90 1.75초 통과 · 형식 오류 2): luna 사고 low · medium 은 p90 5.29 · 8.10초로 불통과. 결정 변경 없음 → `../model-comparison.md` 8-2장
- 측정 파일: `data/benchmarks/` (git 추적 대상 아님)

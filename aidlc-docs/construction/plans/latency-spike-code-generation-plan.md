# Code Generation 계획 - U0 latency-spike

> **이 계획이 U0 Code Generation 의 유일한 기준 (single source of truth) 이다.** Part 2 는 아래 Step 을 순서대로 실행하고, 마칠 때마다 체크박스를 `[x]` 로 바꾼다. 계획에 없는 코드는 만들지 않는다.

## Unit 맥락

| 항목 | 내용 |
| --- | --- |
| 프로젝트 유형 | Brownfield (기존 `translate.py` 1개), workspace 루트 `d:\repo\translate_danganronpa` |
| 구현 스토리 · AC | US-04 (AC-04-1, AC-04-4 첫 버전), US-06 (AC-06-1, AC-06-2: OpenAI 호환 호출), US-07 (AC-07-4 · AC-07-5 의 측정 준비) |
| 따르는 설계 | functional-design/ (BR-U0-01 ~ 28), nfr-requirements/ (NFR-U0-01 ~ 25, tech-stack-decisions.md), nfr-design/ (PT-xx, logical-components.md) |
| 다른 unit 의존 | 없음 (첫 unit). U1 이 `ModelClient` 인터페이스 · `DialogueHandler` · `ImageOps` · `ResponseParser` 를 이어 씀 |
| 제공 인터페이스 | `ModelClient.chat(messages, options) -> ModelResponse`, `DialogueHandler.crop / build_messages / parse`, 예외 `ModelUnavailable` · `ModelTimeout` · `ModelHTTPError` · `ParseError` |
| 소유 데이터 | DB 없음. 파일: `config/benchmark.yaml`, `test/data/manifest.yaml`, `data/benchmarks/*.csv · *.md`, `aidlc-docs/construction/latency-spike/model-decision.md` |
| 경계 | 화면 캡처 · 변화 감지 · 번역 창 · 용어집 · 문맥 · 앱 설정 (`config/settings.yaml`) 은 만들지 않음 (U1 ~ U3) |
| AC-06-1 해석 | "Ollama API 로 요청" = Ollama 의 OpenAI 호환 `/v1` 로 요청 (Application Design Q9 B: 클라이언트 하나) |

## 기존 파일 처리 (brownfield)

| 파일 | 처리 |
| --- | --- |
| `translate.py` | 기능 (요청 · 시간 측정) 을 `tools/benchmark.py` 가 대체 (Application Design Q10 A). **Step 10 에서 삭제** (사본 · `_old` 파일을 만들지 않음). 남기기를 원하면 계획 승인 때 알려 주면 삭제 대신 그대로 둠 |
| `requirements.md` (사용자 메모) | 건드리지 않음 (`requirements.txt` 와 별개) |
| `a.webp`, `제목 없음.webp` | 건드리지 않음 (2X2, 측정 제외 · 보관) |
| `test/data/*.jpg` | 건드리지 않음. 같은 폴더에 `manifest.yaml` 만 추가 |

## 생성 Step

### Step 1: 프로젝트 구조 · 실행 환경
- [x] `.gitignore` (PT-SE4)
- [x] `.venv` 생성 (Python 3.12), `openai`, `httpx2`, `Pillow`, `PyYAML`, `pytest` 설치 (PyPI 에서 내려받음. 실행 중 변경: `openai` 3.74.1 이 `httpx` 대신 `httpx2` 를 써서 `httpx2` 로 대체)
- [x] `requirements.txt`: 위 5개를 설치된 버전으로 `==` 고정 (NFR-U0-20)
- [x] 패키지 뼈대: `screen_translator/__init__.py`, `screen_translator/translation/__init__.py`, `screen_translator/handlers/__init__.py`, `screen_translator/config/__init__.py`, `tools/__init__.py`, `tools/bench/__init__.py`, `tests/__init__.py`, `pytest.ini` (시험 경로 `tests`)
- 대상: NFR-U0-20 (스토리 공통 기반)

### Step 2: 모델 호출 (비즈니스 로직)
- [x] `screen_translator/translation/model_client.py`: 자료형 (`ChatMessage`, `GenerationOptions`, `EndpointConfig`, `ModelResponse`), 예외, `ModelClient` Protocol, `OpenAICompatibleClient` (`max_retries=0`, 연결 3초 + 마감 시각, 스트리밍 + `include_usage`, `reasoning_effort: "none"`, 사고 글 길이 · `finish_reason` · `cached_tokens` 수집, 클라이언트 재사용)
- [x] `screen_translator/config/secrets.py`: `SecretResolver` (환경 변수 → `config/secrets.yaml` → 로컬만 자리 채움), 키 가림
- 대상: **AC-06-1, AC-06-2**, AC-06-3 규칙 (NFR-U0-18), NFR-U0-02 · 04 · 14, PT-R1 · R2 · P4 · P5 · P6 · P8 · SE2

### Step 3: 모델 호출 단위 시험
- [x] `tests/test_model_client.py`: `httpx.MockTransport` 로 SSE 스트림 정상 응답 (첫 토큰 · 전체 시간 · 사용량), 사고 글 조각 세기, 연결 실패 → `ModelUnavailable`, 마감 초과 → `ModelTimeout`, 5xx → `ModelHTTPError`, 요청 1회만 (재시도 없음), 요청 본문에 `reasoning_effort` · `max_tokens` · 이미지 data URL 포함
- [x] `tests/test_secrets.py`: 우선순위, 로컬 외 주소에서 키 없으면 오류, 문자열 표현에 키 없음
- 대상: AC-06-2, AC-06-3 규칙, NFR-U0-22

### Step 4: 대사 화면 처리 (비즈니스 로직)
- [x] `screen_translator/handlers/image_ops.py`: 비율 영역 검증 · 픽셀 변환 (BR-U0-05 · 06), 자르기, LANCZOS 축소 (1.0 은 그대로), PNG (`compress_level`) 변환 → 바이트 · 크기
- [x] `screen_translator/handlers/parsing.py`: `ResponseParser` (BR-U0-10 ~ 13), `ParseError`, `TranslationResult`
- [x] `screen_translator/handlers/dialogue.py`: `DialogueHandler(region, scale, png_level)` - `crop`, `build_messages` (4개 항목 JSON 요청 지시문, 화자 = SDR2 왼쪽 세로 이름, 한국어 화자 이름 요구, 용어집 · 문맥 인자는 빈 목록 허용), `parse`
- 대상: **AC-04-1** (U0 첫 버전), BR-U0-05 ~ 13, PT-P2 · P3, NFR-U0-07 · 08

### Step 5: 대사 화면 처리 단위 시험
- [x] `tests/test_parsing.py`: 코드 블록 감싼 JSON (확인 측정 응답 그대로), 앞뒤 설명 글, 화자 없음 · 빈 값, 필수 항목 없음 · 공백, JSON 아님, 문자열 아닌 값, 추가 항목 무시
- [x] `tests/test_image_ops.py`: 비율 → 픽셀 반올림, 범위 위반 오류, 축소 크기, PNG 왕복
- [x] `tests/test_dialogue.py`: 메시지 구성 (이미지 1개 · 지시문), `parse` 위임
- 대상: **AC-04-4**, NFR-U0-21 · 22

### Step 6: 측정 도구 (비즈니스 로직)
- [x] `tools/bench/config.py`: `config/benchmark.yaml` 읽기 · 검증 (주소, 모델, 영역 `full` · `dialogue_box`, 축소 1.0 · 0.5, 회차 3, 제한 시간 60 · 300 · 연결 3, PNG 수준 1, 목록 · 출력 경로)
- [x] `tools/bench/manifest.py`: 목록 읽기, 측정 대상 선택 (BR-U0-01 ~ 04), 미확인이면 시작 거부
- [x] `tools/bench/ollama_info.py`: `/api/version`, `/api/ps`, `/api/show` (httpx)
- [x] `tools/bench/stats.py`: 중앙값, nearest-rank p90, 최대, 결과별 개수, `passes_3s` (`total_s` 기준)
- [x] `tools/bench/report.py`: CSV 즉시 기록 (flush), 요약 MD (조합 표, 통과 조합 번역 결과, 서버 · 재현 정보, `size_vram` · 경고)
- [x] `tools/bench/runner.py`: 로컬 주소 확인 (경고 · `y` 확인), 서버 정보 기록 · `context_length` 경고, 전처리 미리 수행 · 시간 기록, 조합마다 예열 → 1 · 2 · 3회차, 연속 3회 실패 차단 + 상태 확인 → 세션 중단, 측정 1회 예외 격리, 진행 표시, Ctrl+C 처리
- 대상: **AC-07-4 측정 준비**, BR-U0-01 ~ 25, NFR-U0-01 · 05 · 06 · 10 · 15 · 16 · 17 · 19 · 23 · 24 · 25, PT-R3 · R4 · R5 · P1 · P7 · S2 · SE1 · SE3

### Step 7: 측정 도구 단위 시험
- [x] `tests/fakes.py`: `FakeModelClient` (정해 둔 응답 · 예외 · 지연), `FakeOllamaInfo`
- [x] `tests/test_stats.py`: 중앙값 · p90 (nearest-rank) · 3.0초 경계 · 시간 초과 있으면 불통과
- [x] `tests/test_runner.py`: 순서 (예열 → 회차별 전체 이미지), 연속 3회 실패 → 조합 중단 · 상태 확인 실패 → 세션 중단, 성공 시 연속 횟수 초기화, CSV 줄 수 = 측정 수, 예열 제외 집계
- [x] `tests/test_bench_config.py`: 설정 검증 오류, 목록 미확인 거부, 대상 선택
- 대상: AC-07-4 측정 준비, NFR-U0-22

### Step 8: VRAM 기록 (비즈니스 로직)
- [x] `tools/bench/vram.py`: 사용 조건 확인 (무거운 앱 종료), 모델 로드 경고 · 계속 여부, `nvidia-smi` 1초 실행 · 출력 해석 (함수 분리), 기본 10분 · 인자로 변경, 상한 = 24,576 − 최대 − 1,536 MB, `data/benchmarks/vram-<날짜시각>.md`
- 대상: **AC-07-5 측정 준비**, BR-U0-26 ~ 28, NFR-U0-11 · 12

### Step 9: VRAM 기록 단위 시험
- [x] `tests/test_vram.py`: `nvidia-smi` 출력 해석 (정상 · 이상 줄), 상한 계산, 모델 로드 시 경고 경로 (가짜 OllamaInfo)
- 대상: AC-07-5 측정 준비, NFR-U0-22

### Step 10: 진입점 · 측정 설정 · 기존 파일 정리
- [x] `tools/benchmark.py`: 하위 명령 `run` (설정 파일 경로, 일부 조합만 선택), `vram` (기록 시간 · 간격)
- [x] `config/benchmark.yaml`: 기본 측정 설정. `dialogue_box` 좌표는 Step 11 에서 스크린샷으로 정한 값
- [x] `translate.py` 삭제 (위 "기존 파일 처리")
- 대상: AC-07-4 · AC-07-5 측정 준비, Q14 B, Q15 B

### Step 11: 측정 이미지 목록 · 대사 영역 (사용자 확인 필요)
- [x] `test/data/*.jpg` 25장을 AI 가 보고 `test/data/manifest.yaml` 작성: 이미지마다 `game: sdr2`, `screen_type` (dialogue · menu · notebook 등), `use_in_benchmark`, 화자 · 메모, `confirmed_by_user: false`
- [x] 대사 화면들로 `dialogue_box` 비율 좌표 (왼쪽 세로 화자 이름 + 아래 대사창) 를 정해 `config/benchmark.yaml` 에 기록
- [x] **사용자 확인**: 목록과 영역을 사용자가 확인하고 `confirmed_by_user: true` 로 바꿈 (BR-U0-02) - 대화로 확인받아 AI 가 변경, 화면 종류는 사용자 제안으로 설계의 ScreenType (unknown 포함) 에 맞춤
- 대상: BR-U0-01 ~ 04 · 07, CQ2 A

### Step 12: 시험 · 검사 실행
- [x] `.venv` 에서 `pytest` 실행, 결과 (통과 · 실패 수) 기록. 실패는 고친 뒤 다시 실행
- 대상: CG-5, NFR-U0-21

### Step 13: 문서
- [x] `README.md` (workspace 루트, 새 파일): 설치 (`.venv`, `requirements.txt`), Ollama 사용자 작업 (환경 변수 2개 · 재시작), `python tools/benchmark.py run` · `vram` 사용법, 결과 위치
- [x] `aidlc-docs/construction/latency-spike/code/code-summary.md`: 만든 파일 · 수정 · 삭제 파일, 스토리 · AC 대응, 시험 결과
- 대상: 문서 생성

### Step 14: 측정 실행 · 결정 기록 (사용자 참여, U0 완료 기준)
- [x] 사용자 작업 확인: `OLLAMA_CONTEXT_LENGTH=8192`, `OLLAMA_KEEP_ALIVE=-1` 설정 · Ollama 재시작, 게임 꺼짐
- [x] `python tools/benchmark.py run` 실행 (AI 가 실행, 조합 4개), 결과 `data/benchmarks/<날짜시각>.csv · .md` - 첫 측정 4개 뒤 측정 방식 보완 · 영역 추가 · 후보 모델 비교로 측정 8회 (조합 14개), 결과 정리는 `latency-spike/model-comparison.md`
- [x] 사용자가 게임 (무거운 앱 종료 상태) 을 하며 `python tools/benchmark.py vram` 실행 (사용자 실행), 결과 `vram-<날짜시각>.md` - `vram-20261221-225153.md`, 상한 19,268 MB (학급재판 장면 미측정)
- [x] 사용자가 결과를 보고 결정 → `aidlc-docs/construction/latency-spike/model-decision.md` (BR-U0-23 ~ 25) - gemma4:26b + dialogue_stacked + 0.5, 대안 Qwen3.8-27B
- 대상: **AC-07-4 · AC-07-5 측정 준비 완료**, unit-of-work.md U0 완료 기준 (측정 표 · 결정 기록)

## 해당 없음 (code-generation.md 의 표준 Step 중)

| 표준 Step | 사유 |
| --- | --- |
| API 계층 생성 · 시험 · 요약 | 외부에 제공하는 API 없음 (명령줄 도구) |
| Repository 계층 생성 · 시험 · 요약 | DB 없음 (SQLite 는 U3) |
| 프런트엔드 컴포넌트 | UI 없음 (번역 창은 U1) |
| DB 마이그레이션 | 데이터 모델 저장소 없음 |
| 배포 산출물 | 패키징 · 배포 없음 (NFR-08: `python` 으로 직접 실행), `requirements.txt` · README 로 대신 |

## 스토리 · AC 추적

| AC | Step |
| --- | --- |
| AC-04-1 (첫 버전) | 4, 5 |
| AC-04-4 (첫 버전) | 5 |
| AC-06-1 | 2, 3 |
| AC-06-2 | 2, 3 |
| AC-07-4 측정 준비 | 6, 7, 10, 11, 14 |
| AC-07-5 측정 준비 | 8, 9, 10, 14 |

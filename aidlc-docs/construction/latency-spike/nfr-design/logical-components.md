# 논리 컴포넌트 (Logical Components) - U0 latency-spike

U0 에는 큐 · 캐시 · 메시지 브로커 같은 인프라 컴포넌트가 없다 (순차 측정 도구, PT-S1). 아래는 NFR 패턴을 담는 코드 단위 컴포넌트다. 파일 위치는 Application Design 의 패키지 구조를 따르며, 세부 파일 구성은 Code Generation 계획에서 확정한다.

## 컴포넌트

| 컴포넌트 | 위치 (제안) | 책임 | 패턴 |
| --- | --- | --- | --- |
| `ModelClient` (Protocol) | `screen_translator/translation/model_client.py` | `chat(messages, options) -> ModelResponse` 인터페이스. U1 이후 파이프라인도 이 인터페이스만 씀 | PT-R1 |
| `OpenAICompatibleClient` (C08 첫 버전) | 같은 파일 | `openai` SDK (`max_retries=0`, 연결 제한 3초), 스트리밍, 마감 시각 확인, `reasoning_effort`, 사용량 · 사고 글 길이 · `finish_reason` 수집, 예외 변환 | PT-R1 · R2, PT-P4 · P5 · P6 · P8, PT-SE2 |
| `EndpointConfig` · `GenerationOptions` · `ChatMessage` · `ModelResponse` | 같은 파일 (자료형) | 주소 · 모델 · 키 환경 변수 이름 · 제한 시간 / `max_tokens` · `temperature` · `reasoning_effort` / 메시지 / 응답 (`text`, `reasoning_chars`, `elapsed_s`, `first_token_s`, `input_tokens`, `cached_tokens`, `output_tokens`, `finish_reason`). 키는 문자열 표현에서 가림 | PT-SE2 |
| `SecretResolver` | `screen_translator/config/secrets.py` | 키 찾기: 환경 변수 → `config/secrets.yaml` → (로컬 주소만) 자리 채움 값 | PT-SE2 |
| `ImageOps` | `screen_translator/handlers/image_ops.py` | 비율 영역 → 픽셀 변환 · 검증 (BR-U0-05 · 06), 자르기, LANCZOS 축소, PNG (`compress_level`) 변환 | PT-P2 · P3 |
| `ResponseParser` | `screen_translator/handlers/parsing.py` | 너그러운 JSON 해석 (BR-U0-10 ~ 13), `ParseError` | NFR-U0-08 |
| `DialogueHandler` (C05 첫 버전) | `screen_translator/handlers/dialogue.py` | 영역 · 축소 설정으로 `crop`, 4개 항목 JSON 요청 `build_messages` (용어집 · 문맥 인자는 U2 전까지 빈 목록), `parse` (ResponseParser 사용) | BR-U0-07 ~ 13 |
| `OllamaInfo` | `tools/bench/ollama_info.py` | `/api/version`, `/api/ps` (`size_vram`, `context_length`, 모델 로드 여부), `/api/show` (digest) 조회, 모델 내리기 (`/api/generate` `keep_alive: 0`, 측정 전 VRAM 비우기). `httpx2` 사용. ModelClient 와 분리 | PT-S2, PT-R3 상태 확인, NFR-U0-10 |
| `BenchmarkConfig` | `tools/bench/config.py` + `config/benchmark.yaml` | 측정 설정 읽기 · 검증: 주소, 모델 후보, 영역 후보 (`full`, `dialogue_box`, `dialogue_stacked` 좌표를 이 파일에 정의, `parts` 가 있으면 이어 붙인 영역), 축소 비율, 회차, 제한 시간, PNG 압축 수준, 목록 · 출력 경로 | Q14 B, Q15 B, BR-U0-06 |
| `ManifestLoader` | `tools/bench/manifest.py` + `test/data/manifest.yaml` | 측정 대상 선택 (BR-U0-01 ~ 04), 사용자 확인 여부 검사 | BR-U0-02 |
| `BenchmarkRunner` | `tools/bench/runner.py` | 조합 생성, 전처리 분리 측정, 예열 → 회차 순서, 연속 실패 차단 · 상태 확인, 측정 1회 예외 격리, 진행 표시, 로컬 주소 확인 | PT-R3 · R5, PT-P1 · P7, PT-SE1, NFR-U0-24 |
| `StatsCalculator` | `tools/bench/stats.py` | 중앙값, nearest-rank p90, 최대값 (`total_s`, 요청 시간 각각), 결과별 개수, `passes_3s` | BR-U0-19 · 20 |
| `ReportWriter` | `tools/bench/report.py` | CSV 즉시 기록 (한 줄 쓰고 flush), 요약 MD (조합 표, 통과 조합 번역 결과, 서버 · 재현 정보, `size_vram` 과 VRAM 상한 비교) | PT-R4, PT-SE3, NFR-U0-13 · 23 |
| `VramRecorder` | `tools/bench/vram.py` | 기록 모드: 사용 조건 확인 (무거운 앱 종료), 모델 로드 경고 (OllamaInfo), `nvidia-smi` 1초 간격 실행 · 출력 해석 (해석 함수는 분리해 시험), 상한 계산 (BR-U0-28), `vram-<날짜시각>.md` | NFR-U0-11 · 12, BR-U0-26 ~ 28 |
| 진입점 | `tools/benchmark.py` | 하위 명령 `run` (측정), `vram` (VRAM 기록), 선택 인자 (설정 파일 경로, 조합 일부만 실행 등) | BR-U0-26 |

## 의존 방향

```
tools/benchmark.py
  -> tools/bench/{config, manifest, runner, stats, report, vram, ollama_info}
       runner -> screen_translator.handlers.DialogueHandler -> image_ops, parsing
       runner -> screen_translator.translation.ModelClient (Protocol) <- OpenAICompatibleClient -> config.secrets
       runner, vram -> ollama_info
```

- `screen_translator/` 는 `tools/` 를 참조하지 않는다 (측정 도구 전용 코드가 앱에 섞이지 않게)
- Ollama 전용 지식은 `tools/bench/ollama_info.py` 에만 있다 (ModelClient 는 OpenAI 호환만, Q12 A)

## 시험 구성 (NFR-U0-21 · 22)

| 대상 | 방법 |
| --- | --- |
| ResponseParser | 가짜 응답 문자열: 코드 블록 감싼 JSON (확인 측정 형식), 앞뒤 설명 글, 화자 빈 값 · 없음, 필수 항목 빈 값, JSON 아님 |
| ImageOps | 작은 합성 이미지로 비율 → 픽셀, 경계 검증, 축소 크기, PNG 왕복 |
| OpenAICompatibleClient | `httpx.MockTransport` 로 가짜 SSE 스트림 응답 · 연결 실패 · 느린 응답 (마감 초과) · 5xx 를 만들어 예외 · 시간 · 사용량 수집 확인. 재시도 없음 확인 (요청 횟수 1) |
| BenchmarkRunner | `FakeModelClient` (미리 정한 응답 · 예외 · 지연 반환) 와 가짜 OllamaInfo 로 측정 순서 (예열 → 회차), 연속 3회 실패 차단, 서버 상태 확인 후 세션 중단, CSV 즉시 기록 확인 |
| StatsCalculator | 고정 숫자 목록으로 중앙값 · nearest-rank p90 · `passes_3s` 경계 (3.0초 정확히) |
| VramRecorder | 저장해 둔 `nvidia-smi` 출력 문자열 해석, 상한 계산 |
| SecretResolver | 환경 변수 · 가짜 secrets 파일 우선순위, 키가 문자열 표현에 나오지 않음 |

- 시험 코드 위치: `tests/` (사용자 스크린샷 폴더 `test/data/` 와 별개). `FakeModelClient` 는 `tests/fakes.py`
- 서버 · GPU 가 필요한 실제 측정은 자동 시험에 넣지 않고 Build and Test 의 수동 절차로 둔다

## 기타 파일

| 파일 | 내용 |
| --- | --- |
| `requirements.txt` | `openai`, `httpx`, `Pillow`, `PyYAML`, `pytest` 를 `==` 로 고정 (버전은 Code Generation 설치 시점) |
| `.gitignore` | PT-SE4 |
| `config/benchmark.yaml` | 측정 설정 (위 BenchmarkConfig) |
| `test/data/manifest.yaml` | 측정 이미지 목록 (Code Generation 에서 AI 가 작성, 사용자 확인) |

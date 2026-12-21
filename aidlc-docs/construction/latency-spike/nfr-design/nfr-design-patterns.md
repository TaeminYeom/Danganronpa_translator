# NFR 설계 패턴 (NFR Design Patterns) - U0 latency-spike

근거: 계획 질문 Q1 ~ Q15 (`construction/plans/latency-spike-nfr-design-plan.md`), NFR-U0-01 ~ 25, BR-U0-xx.
답변 반영으로 바뀐 앞 산출물: Q6 B → BR-U0-17 · 19 · 20 (판정 = 전처리 + 요청 시간), domain-entities.md `Run` (`preprocess_s`, `total_s`), NFR-U0-01. Q10 B → NFR-U0-17 (로컬이 아니면 경고 후 확인).

## 1. 복원력 패턴 (Resilience)

| ID | 패턴 | 설계 | 근거 |
| --- | --- | --- | --- |
| PT-R1 | 단일 시도 클라이언트 (재시도는 호출자 책임) | ModelClient 는 `openai` SDK 를 `max_retries=0` 으로 만들어 요청을 한 번만 보낸다. 실패는 예외 (`ModelUnavailable`, `ModelTimeout`, `ModelHTTPError`) 로 올린다. 측정 도구는 재시도하지 않고 (BR-U0-14), U1 파이프라인은 AC-04-2 의 1회 재요청을 스스로 한다 | Q1 A |
| PT-R2 | 2단계 제한 시간 | 연결 제한 3초 (`httpx.Timeout(connect=3)`) + 요청 전체 마감 시각. 스트리밍에서는 `httpx` 의 읽기 제한이 조각 사이 간격만 재므로, 조각을 받을 때마다 마감 시각을 확인하고 넘으면 스트림을 닫고 `ModelTimeout`. 마감: 측정 60초, 예열 300초 (설정값) | Q2 A, NFR-U0-14 |
| PT-R3 | 조합 단위 차단 + 서버 상태 확인 | 서버 실패 (`ModelUnavailable`, `ModelHTTPError` 5xx) 가 연속 3회면 그 조합을 중단. 이어서 `/api/version` 으로 서버 상태를 확인해 응답이 없으면 세션 전체를 멈추고 결과를 저장, 응답하면 다음 조합 진행. 성공 1회면 연속 횟수를 0 으로 | Q3 A, BR-U0-21 |
| PT-R4 | 즉시 기록 (write-ahead) | 측정 1회가 끝날 때마다 CSV 에 한 줄을 쓰고 바로 flush. 요약 MD 는 정상 종료 · Ctrl+C · 세션 중단 때 그때까지의 결과로 만든다 (`try/finally`). 비정상 종료 시에도 CSV 는 남는다 | Q4 A, NFR-U0-16 |
| PT-R5 | 측정 1회 단위 예외 격리 | 측정 1회 안의 예외 (연결 · 시간 초과 · HTTP · 해석 실패) 는 그 Run 의 `outcome` 으로 바꾸고 다음 측정을 진행. 설정 오류 · 목록 미확인 같은 시작 전 오류만 도구를 끝낸다 | NFR-U0-15, BR-U0-02 · 06 |

## 2. 확장성 패턴 (Scalability)

| ID | 패턴 | 설계 | 근거 |
| --- | --- | --- | --- |
| PT-S1 | 순차 단일 요청 | 측정 도구는 요청을 하나씩 보낸다 (동시 요청 없음). U1 의 번역 작업자 1개 구조와 같음 | Q5 B, NFR-U0 해당 없음 사유 |
| PT-S2 | 서버 병렬 설정은 기본값 + 관측 | `OLLAMA_NUM_PARALLEL` 은 정하지 않는다. 대신 측정 시작 때 `/api/ps` 의 `size_vram` · `context_length` 를 기록해 실제 메모리 사용을 확인한다 (NFR-U0-10). 기록값이 예상 (파일 크기 + 문맥 8192 분) 보다 크게 나오면 병렬 설정을 다시 검토 | Q5 B |

## 3. 성능 패턴 (Performance)

| ID | 패턴 | 설계 | 근거 |
| --- | --- | --- | --- |
| PT-P1 | 전처리 분리 측정 | 측정 전에 이미지를 메모리에 읽어 둔다 (실제 흐름의 캡처는 파일 읽기 · JPEG 해제가 없으므로 제외). 이미지 · 영역 · 축소 조합마다 자르기 → 축소 → PNG 변환을 미리 하고 그 시간을 `preprocess_s` 로 기록 (Pillow 첫 호출 지연을 빼려고 시간 재기 전에 1회 미리 실행). 소요 시간 `total_s` = `preprocess_s` + 요청 시간, 판정은 `total_s` | Q6 B, BR-U0-17 · 20 |
| PT-P2 | 축소 방식 | 비율 1.0 은 축소하지 않음. 0.5 는 `Image.LANCZOS` | Q7 A |
| PT-P3 | 빠른 PNG | `compress_level=1` (설정값, 기본 1). 보낸 바이트 수를 기록 (NFR-U0-07) | Q8 A |
| PT-P4 | 스트리밍 시간 측정 | 항상 `stream: true`, `stream_options: {include_usage: true}`. 요청 보낸 시각 → 첫 조각 (내용 또는 사고 글) = `first_token_s`, 마지막 조각 = 요청 시간. 토큰 수 · 캐시 토큰 수는 마지막 조각의 사용량에서 읽고, 서버가 주지 않으면 빈 값 | Q9 A, BR-U0-17 |
| PT-P5 | 연결 재사용 | 주소 하나에 `openai` 클라이언트 1개를 만들어 세션 내내 재사용 (HTTP 연결 유지) | 측정 잡음 감소 |
| PT-P6 | think 끄기 고정 | 모든 요청에 `reasoning_effort: "none"`. 스트림의 사고 글 조각 길이를 세어 `reasoning_chars` 로 기록, 0 이 아니면 요약 표에 표시 | NFR-U0-02 |
| PT-P7 | 캐시 배제 순서 · 이미지 예열 | 조합 안에서 순서 = 예열 (첫 이미지, 집계 제외) → 1회차 (모든 이미지) → 2회차 → 3회차. 이미지가 1장뿐이면 같은 이미지가 연달아 오므로 경고. `cached_tokens` 기록 | NFR-U0-05 · 06 |
| PT-P8 | 출력 상한 · 잘림 표시 | `max_tokens` 512, `temperature` 0.1 (기존 `translate.py` 값). `finish_reason` 기록, `length` 는 형식 오류 원인으로 따로 셈 | NFR-U0-04 |

## 4. 보안 패턴 (Security)

| ID | 패턴 | 설계 | 근거 |
| --- | --- | --- | --- |
| PT-SE1 | 로컬 주소 확인 | 측정 도구 시작 때 주소의 호스트가 `127.0.0.1` · `localhost` · `::1` 이 아니면 "이미지 · 대사가 외부로 전송됨" 경고 후 `y` 입력을 받아야 진행. 입력을 받을 수 없는 실행 (콘솔 아님) 이면 진행하지 않음 | Q10 B, NFR-U0-17 |
| PT-SE2 | 키 분리 · 가림 | 주소 설정에는 키 값 대신 환경 변수 이름 (`api_key_env`) 만 적는다. 키는 환경 변수 → `config/secrets.yaml` 순으로 찾고, 없으면 로컬 주소에 한해 자리 채움 값 사용. 설정 객체의 문자열 표현 · 로그 · 결과 파일에 키를 쓰지 않음 (`****`) | NFR-U0-18, AC-06-3 |
| PT-SE3 | 결과 파일 최소 내용 | CSV · MD 에는 이미지 경로, 응답 글, 시간 · 토큰 수, 서버 정보, 설정 (키 제외) 만. base64 이미지 없음 | NFR-U0-19 |
| PT-SE4 | 버전 관리 제외 목록 | `.gitignore`: `config/secrets.yaml`, `.venv/`, `data/`, `__pycache__/`, `.pytest_cache/` | Q11 A |

## 5. NFR-U0 → 패턴 · 컴포넌트 대응 (ND-1)

| NFR | 대응 |
| --- | --- |
| NFR-U0-01 판정 | PT-P1, StatsCalculator (logical-components.md) |
| NFR-U0-02 think 끄기 | PT-P6 |
| NFR-U0-03 조건부 `/api/chat` 경로 | 보류 (조건 발생 시 ModelClient 구현 추가, 인터페이스는 그대로) |
| NFR-U0-04 max_tokens · 잘림 | PT-P8 |
| NFR-U0-05 캐시 배제 순서 | PT-P7 |
| NFR-U0-06 이미지 예열 | PT-P7 |
| NFR-U0-07 PNG · 토큰 · 크기 기록 | PT-P3, PT-P4 |
| NFR-U0-08 response_format 안 씀 | ResponseParser (logical-components.md) |
| NFR-U0-09 서버 설정 | 사용자 작업 (tech-stack-decisions.md), PT-S2 |
| NFR-U0-10 서버 정보 기록 · 경고 | OllamaInfo, PT-S2 |
| NFR-U0-11 VRAM 기록 사용 조건 | VramRecorder |
| NFR-U0-12 nvidia-smi | VramRecorder |
| NFR-U0-13 size_vram 과 상한 비교 | ReportWriter |
| NFR-U0-14 제한 시간 | PT-R2 |
| NFR-U0-15 예외 격리 | PT-R5, PT-R3 |
| NFR-U0-16 중단 시 보존 | PT-R4 |
| NFR-U0-17 로컬만 | PT-SE1 |
| NFR-U0-18 키 | PT-SE2 |
| NFR-U0-19 결과 내용 | PT-SE3 |
| NFR-U0-20 .venv · 고정 | requirements.txt (logical-components.md) |
| NFR-U0-21 pytest · 가짜 응답 | 시험 구성 (logical-components.md) |
| NFR-U0-22 서버 · GPU 없이 시험 | FakeModelClient, `httpx.MockTransport`, nvidia-smi 출력 해석 분리 |
| NFR-U0-23 재현 정보 | ReportWriter, OllamaInfo |
| NFR-U0-24 진행 표시 | BenchmarkRunner |
| NFR-U0-25 출력 형식 | ReportWriter |

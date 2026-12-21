# NFR Design 계획 - U0 latency-spike

**입력**: nfr-requirements/ (nfr-requirements.md NFR-U0-01 ~ 25, tech-stack-decisions.md), functional-design/ (BR-U0-01 ~ 28), application-design (C05 ScreenHandler · DialogueHandler, C08 ModelClient, 패키지 구조 `screen_translator/`, `tools/benchmark.py`)
**산출물 위치**: `aidlc-docs/construction/latency-spike/nfr-design/` (nfr-design-patterns.md, logical-components.md)

## NFR Requirements 분석 (Step 1)

| 범주 | U0 에서의 요구 | 설계로 정할 것 |
| --- | --- | --- |
| 복원력 | 요청 1회 실패를 기록하고 계속 (NFR-U0-15), 연속 3회 실패 시 조합 중단 (BR-U0-21), 제한 시간 60초 · 예열 300초 (NFR-U0-14), Ctrl+C 시 결과 보존 (NFR-U0-16) | 재시도 주체, 제한 시간 구성, 서버 다운 시 세션 처리, 결과 저장 시점 |
| 확장성 | 해당 없음 (단일 사용자 · 순차 측정) | 동시 요청 수, 서버 병렬 슬롯 |
| 성능 | think 끄기 (NFR-U0-02), 캐시 배제 순서 (NFR-U0-05), PNG (NFR-U0-07), 클라이언트 측정 시간 (BR-U0-17) | 전처리를 시간에 넣을지, 축소 방식, PNG 압축 수준, 스트리밍 |
| 보안 | 로컬만 (NFR-U0-17), 키 규칙 (NFR-U0-18), 결과에 base64 없음 (NFR-U0-19) | 원격 주소 차단 방식, 버전 관리 제외 목록 |
| 논리 컴포넌트 | ModelClient (OpenAI 호환만), DialogueHandler v1, 측정 도구, VRAM 기록, Ollama 정보 조회, 시험용 가짜 (NFR-U0-22) | 컴포넌트 경계 · 파일 위치, 가짜 구성 방식, 측정 설정 파일 위치 |

## 실행 체크리스트

- [x] 1. 아래 질문 답변 확인 · 모호함 검토 (필요하면 확인 질문 파일)
- [x] 2. 복원력 패턴 설계 (재시도 주체, 제한 시간, 연속 실패 처리, 결과 즉시 기록)
- [x] 3. 확장성 판단 기록 (순차 처리, 서버 병렬 슬롯)
- [x] 4. 성능 패턴 설계 (전처리 분리, 축소 · 인코딩, 연결 재사용, think 끄기, 측정 순서)
- [x] 5. 보안 패턴 설계 (로컬 주소 확인, 키 읽기, 결과 파일 내용, 제외 목록)
- [x] 6. nfr-design-patterns.md 작성 (NFR-U0-xx → 패턴 대응 표 포함)
- [x] 7. logical-components.md 작성 (컴포넌트 · 파일 위치 · 의존 · 시험용 가짜)
- [x] 8. NFR-U0-01 ~ 25 가 모두 패턴 또는 컴포넌트에 대응하는지 확인 (ND-1)

---

## 질문 (Questions)

각 질문의 `[Answer]:` 태그 뒤에 선택지 문자를 적어 주세요. 맞는 선택지가 없으면 마지막 선택지 (Other) 를 고르고 내용을 적어 주세요.

### 복원력 (Resilience)

## Question 1
`openai` SDK 는 기본으로 연결 오류 · 서버 오류 때 **스스로 2번까지 다시 요청**합니다. 그러면 측정 시간이 늘어나고 "측정에서는 다시 요청하지 않음" (BR-U0-14) 과 어긋납니다. 재시도는 누가 맡을까요?

A) ModelClient 는 SDK 재시도를 끄고 (`max_retries=0`) 한 번만 보냄. 재시도는 호출하는 쪽이 정함 (측정 도구: 안 함, U1 파이프라인: AC-04-2 대로 1회)

B) SDK 기본 재시도를 그대로 씀 (측정 기록에 재시도 여부는 남지 않음)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
제한 시간은 어떻게 나눌까요?

A) 연결 제한 시간 3초 (서버가 꺼졌으면 바로 알아챔) + 전체 제한 시간 60초 (예열 300초)

B) 전체 제한 시간 하나만 (60초, 예열 300초). 서버가 꺼졌을 때도 연결 거부라 대개 바로 실패함

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
한 조합이 연속 3회 서버 실패로 중단되면 (BR-U0-21) 다음은 어떻게 할까요?

A) 서버 상태 (`/api/version`) 를 확인해 응답이 없으면 세션 전체를 멈추고 그때까지 결과를 저장. 응답하면 다음 조합 진행

B) 상태 확인 없이 다음 조합으로 진행 (서버가 꺼졌으면 남은 조합도 각각 3회씩 실패하고 끝남)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
측정 결과는 언제 파일에 쓸까요? (측정이 길어 중간 중단 · 오류 대비)

A) 측정 1회마다 CSV 에 한 줄씩 바로 쓰고 저장 (프로그램이 비정상 종료돼도 남음). 요약 MD 는 끝날 때 (중단 시에는 그때까지 결과로) 생성

B) 메모리에 모았다가 끝날 때 한 번에 씀 (Ctrl+C 는 잡아서 저장)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### 확장성 (Scalability)

## Question 5
동시 요청과 서버 병렬 처리는 어떻게 둘까요? (Ollama 는 병렬 처리 슬롯 수만큼 문맥 메모리를 잡음)

A) 측정 도구는 요청을 하나씩 순서대로 보냄 (U1 의 번역 작업자 1개와 같음). 서버도 `OLLAMA_NUM_PARALLEL=1` 을 사용자 환경 변수로 고정해 VRAM 사용을 예측 가능하게 함

B) 순서대로 보내되 서버 병렬 설정은 기본값 그대로 둠 (지금 확인값: 문맥 32768 한 슬롯분으로 올라감)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

### 성능 (Performance)

## Question 6
영역 자르기 · 축소 · PNG 변환 시간은 측정 시간에 넣을까요? (BR-U0-17 은 "요청을 보낸 시각부터" 로 정함. 실제 번역 흐름에서는 이 전처리도 3초 안에 들어감)

A) 전처리는 측정 전에 이미지 · 조합별로 미리 해 두고, 전처리 시간은 따로 재서 별도 열로 기록. 요약 표에 "요청 시간" 과 "전처리 + 요청 시간" 을 함께 보여 줌 (판정은 BR-U0-20 대로 요청 시간)

B) A 와 같되 판정을 "전처리 + 요청 시간" 으로 함 (BR-U0-20 변경)

C) 전처리를 요청 직전에 하고 측정 시간에 포함

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 7
50% 축소에 쓸 방식 (resampling filter) 은 무엇으로 할까요? (작은 글자 · 세로 화자 이름의 선명도에 영향)

A) LANCZOS (가장 선명, 조금 느림)

B) BICUBIC (중간)

C) BILINEAR (빠름, 조금 흐림)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
PNG 압축 수준은 어떻게 할까요? (로컬 전송이라 파일 크기보다 변환 시간이 중요)

A) 압축 수준 1 (빠름, 파일 큼)

B) Pillow 기본값 6 (느림, 파일 작음)

C) 측정 도구 설정값으로 두고 기본 1

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
첫 토큰 시간 (BR-U0-17) 을 위한 스트리밍은 어떻게 할까요? (NFR Requirements 에서 Code Generation 으로 미룬 것을 여기서 정함)

A) 항상 스트리밍 (`stream: true`). 첫 조각을 받은 시각 = 첫 토큰 시간, 마지막 조각 시각 = 전체 시간. 서버의 토큰 수는 마지막 조각의 사용량 정보로 기록

B) 기본 스트리밍 끔. 측정 도구 옵션으로만 켬

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### 보안 (Security)

## Question 10
U0 는 로컬 서버만 쓴다 (NFR-U0-17) 를 어떻게 지킬까요?

A) 측정 도구는 주소가 `127.0.0.1` · `localhost` 가 아니면 시작하지 않음. 외부 측정이 필요해지면 그때 명시 옵션을 추가

B) 로컬이 아니면 경고만 하고 확인을 받아 진행

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 11
지금 폴더는 git 저장소가 아닙니다. 나중을 대비해 버전 관리 제외 목록 (`.gitignore`) 을 만들까요?

A) 만듦: `config/secrets.yaml`, `.venv/`, `data/` (측정 결과 · 기록 · 캐시), `__pycache__/`

B) 만들지 않음 (git 을 쓸 때 정함)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### 논리 컴포넌트 (Logical Components)

## Question 12
Ollama 전용 정보 조회 (`/api/version`, `/api/ps`, 모델 digest) 는 어디에 둘까요?

A) ModelClient 와 분리한 작은 도구 `OllamaInfo` (측정 도구 · VRAM 기록 모드가 씀). ModelClient 는 OpenAI 호환 호출만 유지

B) ModelClient 에 선택 메서드로 넣음 (서버가 Ollama 일 때만 동작)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 13
시험용 가짜 (NFR-U0-22) 는 어떻게 구성할까요?

A) ModelClient 의 인터페이스 (Protocol) 를 두고, 처리기 · 측정 도구 시험에는 미리 정한 응답을 돌려주는 `FakeModelClient` 를 씀. ModelClient 자체 시험은 `httpx` 의 가짜 전송 (`MockTransport`) 으로 HTTP 없이 함

B) 시험마다 `unittest.mock` 으로 메서드를 바꿔 끼움

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 14
측정 설정 파일 (모델 후보, 영역 후보, 축소 비율, 제한 시간 등) 은 어디에 둘까요?

A) `tools/benchmark.yaml` (측정 도구 옆, 앱 설정과 분리)

B) `config/benchmark.yaml` (앱 설정 `config/settings.yaml` 과 같은 폴더)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 15
대사 영역 좌표 (`dialogue_box`) 는 어디에 정의할까요? (U1 이후 실제 번역에서도 같은 값을 씀)

A) 게임 프로필 `profiles/sdr2/profile.yaml` 에 정의하고, 측정 설정은 프로필의 영역 이름만 가리킴 (`full` 은 기본 제공)

B) 측정 설정 파일에만 정의하고, 결정된 값을 U1 에서 프로필로 옮김

X) Other (please describe after [Answer]: tag below)

[Answer]: B

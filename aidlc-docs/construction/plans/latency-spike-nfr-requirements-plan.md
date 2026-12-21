# NFR Requirements 계획 - U0 latency-spike

**입력**: functional-design/ (domain-entities.md, business-rules.md BR-U0-01 ~ 28, business-logic-model.md), requirements.md (NFR-01 · 02 · 05 · 06 · 07 · 08), application-design (C08 ModelClient = OpenAI 호환 `/v1/chat/completions`, Q9 B)
**산출물 위치**: `aidlc-docs/construction/latency-spike/nfr-requirements/` (nfr-requirements.md, tech-stack-decisions.md)

## Functional Design 분석 (Step 1)

- **복잡도**: 낮음. 단일 사용자 · 단일 PC 의 측정 도구 1개 (`tools/benchmark.py`) 와 모델 호출 · 결과 해석 첫 버전. 동시성 · 서버 운영 없음
- **품질에 영향이 큰 곳**: ① 모델 응답 시간 (think 끄기, 이미지 토큰 수, 출력 토큰 수) ② VRAM 상한 산출 조건 ③ 형식 오류 비율 ④ 측정 재현성 (서버 설정 · 의존성 고정)
- **조합 수**: 모델 후보 수 × 영역 2 (`full`, `dialogue_box`) × 축소 2 (1.0, 0.5). 조합마다 요청 1 + 3 × 대사 이미지 수

## 현재 환경 확인 결과 (2026-12-21T11:41:45Z 확인)

| 항목 | 값 |
| --- | --- |
| GPU | RTX 3090, 24,576 MiB, 드라이버 610.88 |
| 모델 없이 지금 쓰는 VRAM | 7,320 MiB (Windows · 브라우저 · VS Code · Steam 등, 게임 꺼짐, Ollama 모델 안 올라감) |
| Ollama | 0.40.25, 포트 11501, 올라간 모델 없음 |
| 설치된 모델 | `orcarouter/Qwen3.8-27B-Uncensored:latest` (27.3B, Q4_K_M, 16.5 GiB), `first-novel:latest` (같은 크기 · 형식) |
| Python 라이브러리 | 있음: requests, PyYAML / 없음: openai, Pillow, httpx, numpy, pynvml, mss |

- 참고: 27B 모델 파일만 16.5 GiB 이고, 이미지 · 문맥용 메모리가 더 듭니다. 게임 중 VRAM 최대치가 지금 수준 (7.3 GiB) + 게임 사용량이면 NFR-02 상한 (24,576 − 최대치 − 1,536) 이 16.5 GiB 아래로 내려갈 수 있습니다 (Question 4 와 관련)

## 실행 체크리스트

- [x] 1. 아래 질문 답변 확인 · 모호함 검토 (필요하면 확인 질문 파일)
- [x] 2. 성능 요구사항 정리 (응답 시간 판정, 출력 토큰 상한, 이미지 토큰 · 문맥 길이, think 끄기)
- [x] 3. 자원 요구사항 정리 (VRAM 기록 조건, 상한 산출, 서버 설정)
- [x] 4. 신뢰성 · 오류 처리 요구사항 정리 (제한 시간, 서버 실패, 형식 오류)
- [x] 5. 보안 요구사항 정리 (로컬 기본, 외부 사용 시 키 · 전송 범위)
- [x] 6. 유지보수성 · 시험 · 재현성 요구사항 정리 (의존성 고정, 시험 도구, 실행 환경)
- [x] 7. 해당 없음 범주 근거 기록 (확장성 · 가용성: 단일 사용자 측정 도구)
- [x] 8. nfr-requirements.md 작성
- [x] 9. tech-stack-decisions.md 작성 (결정마다 선택 근거)

---

## 질문 (Questions)

각 질문의 `[Answer]:` 태그 뒤에 선택지 문자를 적어 주세요. 맞는 선택지가 없으면 마지막 선택지 (Other) 를 고르고 내용을 적어 주세요.

## Question 1
첫 측정에 넣을 모델 후보는 무엇으로 할까요? (NFR-01 조정 순서 = 영역 자르기 → 축소 → 더 작은 모델 → 외부 엔드포인트)

A) 지금 쓰는 `Qwen3.8-27B-Uncensored` 하나만 (조합 4개). 통과 조합이 없을 때만 더 작은 모델을 받아 다음 측정에 추가

B) 27B 와 함께 더 작은 VLM 1 ~ 2개도 처음부터 측정 (모델 이름은 사용자가 아래에 적음, 조합 8 ~ 12개)

C) A 와 같되 OpenAI 호환 외부 엔드포인트 1개도 처음부터 비교 (이미지 · 대사가 외부로 전송됨, 키는 환경 변수 또는 `config/secrets.yaml`)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
Qwen3 계열은 기본으로 사고 (thinking) 글을 먼저 써서 응답이 느려집니다. 기존 `translate.py` 는 Ollama 전용 `/api/chat` 의 `think: false` 로 껐지만, 설계는 OpenAI 호환 `/v1/chat/completions` 만 씁니다 (Application Design Q9 B). `/v1` 에서 끄는 방법이 실제로 먹히는지 언제 · 어떻게 확인할까요?

A) 지금 (NFR Requirements 안에서) 짧은 글자 요청으로 확인. 27B 모델이 1 ~ 2분 VRAM 에 올라갔다가, 확인 뒤 바로 내림 (게임은 꺼진 상태여야 함)

B) Code Generation 에서 benchmark 도구의 첫 기능으로 확인

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
`/v1` 에서 think 를 끄는 방법이 없을 때는 어떻게 할까요?

A) 순서대로 시도: ① 서버가 받는 요청 항목 (예: `reasoning_effort`) ② 프롬프트 지시 (예: `/no_think`) ③ 그래도 안 되면 사고 글을 포함한 채 측정 (시간에 그대로 반영, 응답 해석은 BR-U0-10 으로 걷어 냄). `/v1` 하나만 쓰는 설계 유지

B) A 의 ① ② 가 안 되면 ModelClient 에 Ollama 전용 `/api/chat` 경로를 추가 (Application Design Q9 B 결정 변경)

C) think 를 끌 수 없는 모델은 후보에서 뺌

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 4
VRAM 기록 모드 (BR-U0-26) 는 어떤 상태에서 잴까요? 지금 게임 · 모델 없이도 7.3 GiB 를 쓰고 있어, 이 값이 모델 상한을 크게 줄입니다.

A) 평소 게임할 때 그대로 (브라우저 · VS Code 등 켜 둔 채). 실제 조건 그대로 상한을 냄

B) 게임할 때 무거운 앱 (브라우저, VS Code, 다른 AI 앱 등) 을 끄는 것을 사용 조건으로 정하고, 그 상태로 잼

C) 두 상태 모두 재서 차이를 보고 정함

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 5
Ollama 서버 설정은 어떻게 둘까요? `/v1` 은 요청마다 문맥 길이를 정할 수 없어 서버 쪽 설정 (`OLLAMA_CONTEXT_LENGTH`) 으로 고정해야 합니다. Qwen 계열 VLM 은 대략 28x28 픽셀당 토큰 1개라, 2560x1440 전체 화면은 약 4,700 토큰으로 기존 4096 을 넘을 수 있습니다 (서버가 이미지를 자체 축소하면 더 적을 수 있음). 문맥이 길수록 VRAM 을 더 씁니다.

A) `OLLAMA_CONTEXT_LENGTH=8192`, `OLLAMA_KEEP_ALIVE=-1` 을 사용자 환경 변수로 두고 Ollama 재시작. 측정 기록에 서버 설정을 남김

B) 문맥 4096 유지. 넘치는 조합 (전체 화면 100%) 은 측정에서 형식 오류 · 서버 오류로 그대로 기록

C) 측정 전에 이미지 토큰 수를 먼저 확인하고 필요한 최소 값으로 정함 (Code Generation 에서 확인, 정한 값은 model-decision.md 에 남김)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
자른 이미지를 어떤 형식으로 보낼까요? (base64 크기 · 변환 시간 · 글자 선명도에 영향)

A) PNG (손실 없음, 크기 · 변환 시간 큼)

B) JPEG 품질 90 (작고 빠름, 글자 가장자리 손실 약간)

C) PNG 와 JPEG 둘 다 측정 (조합 수 2배)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
모델 호출 라이브러리는 무엇으로 할까요?

A) `requests` (이미 설치됨, 기존 코드와 같음). 스트리밍 (`stream: true`) 으로 첫 토큰 시간도 기록

B) `openai` 공식 SDK (외부 엔드포인트 호환성 · 스트리밍 처리 편함, 의존성 추가)

C) `httpx` (요청 취소 · 제한 시간 제어가 세밀함, 의존성 추가)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 8
형식 오류를 줄이기 위해 서버의 JSON 출력 강제 기능 (`response_format`) 을 쓸까요?

A) 쓰지 않음. 프롬프트로 JSON 을 요청하고 너그러운 해석 (BR-U0-10) 만 씀. 외부 엔드포인트 호환성이 가장 좋음

B) `response_format: {"type": "json_object"}` 를 씀 (서버가 지원하지 않으면 끄고 다시 시도)

C) 둘 다 측정해서 형식 오류 비율 · 시간 비교 (조합 수 2배)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
응답의 최대 출력 토큰 (`max_tokens`) 은 얼마로 할까요? 4개 항목 JSON 은 긴 대사도 보통 200 토큰 안쪽이지만, 사고 글이 섞이면 잘릴 수 있습니다.

A) 256 (기존 `translate.py` 값)

B) 512

C) 384

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 10
GPU 메모리는 어떻게 읽을까요? (VRAM 기록 모드, 1초 간격)

A) `nvidia-smi` 명령을 1초마다 실행 (설치 불필요, 지금 동작 확인됨)

B) `nvidia-ml-py` (pynvml) 라이브러리 (호출이 가볍고 정확, 의존성 추가)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
Python 실행 환경과 의존성 관리는 어떻게 할까요? (NFR-06, NFR-08)

A) 프로젝트 폴더의 가상 환경 `.venv` + `requirements.txt` 에 정확한 버전 고정 (`==`)

B) 가상 환경 + `requirements.txt` 에 최소 버전만 (`>=`)

C) 가상 환경 없이 시스템 Python 3.12 에 설치 + 정확한 버전 고정

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
자동 시험 도구는 무엇으로 할까요? (NFR-07, AC-04-4: 가짜 응답으로 결과 해석 시험)

A) `pytest`

B) 표준 라이브러리 `unittest` (의존성 없음)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

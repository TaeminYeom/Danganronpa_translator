# Application Design 계획 (Application Design Plan)

**입력**: `aidlc-docs/inception/requirements/requirements.md` (FR-01 ~ FR-16, NFR-01 ~ NFR-08), `aidlc-docs/inception/user-stories/stories.md` (E0 ~ E4, US-01 ~ US-22), `aidlc-docs/inception/plans/execution-plan.md`, reverse-engineering 산출물
**산출물 위치**: `aidlc-docs/inception/application-design/`

## 맥락 분석 요약

- **핵심 역량**: 화면 캡처 → 변화 감지 → 화면 종류 판별 → VLM 번역 (용어집 · 문맥 포함) → 결과 검증 → 표시 · 기록 · 캐시
- **바꿔 끼울 수 있어야 하는 부분**: 게임별 정보 (프로필, FR-01), 모델 호출 (Ollama · OpenAI 호환, FR-15), 표시 (번역 창 · 오버레이, FR-05 · FR-16), 화면 종류 (일반 대사 · 메뉴 · 아이템 · 학급재판, FR-07)
- **동시에 돌아가는 일**: 주기적 캡처 · 감지, 수 초 걸리는 번역 요청, 화면 표시, 전역 단축키 입력
- **복잡도**: 컴포넌트 10개 안팎의 단일 프로세스 애플리케이션. 외부 서비스는 모델 서버 1종

## 확정 사항 (질문 답변 반영)

| 항목 | 결정 | 근거 |
| --- | --- | --- |
| 실행 구조 | 단일 프로세스 + 스레드 · 큐 (캡처 · 감지 스레드, 번역 작업 스레드, UI 메인 스레드) | Q1 A |
| 번역 중 새 대사 | 최신 우선: 대기 중인 이전 화면은 버림, 진행 중 요청의 결과가 오래된 것이면 기록만 | Q2 A |
| UI 방식 | NFR Requirements 에서 결정. 설계는 표시 인터페이스로 UI 를 분리 | Q3 D |
| 화면 종류 처리 | 화면 종류별 처리기 (handler) 등록 구조 | Q4 A |
| 화면 종류 판별 | 화면 특징 비교 기본, 판별 실패 화면만 VLM 판별 | Q5 C |
| 사용자 편집 파일 형식 | YAML (설정 · 프로필 · 용어집) | Q6 A |
| 기록 · 캐시 · 후보 저장 | SQLite 파일 하나, 후보는 텍스트 파일로도 내보냄 | Q7 A |
| 설정 즉시 적용 | 가능한 모든 설정을 재시작 없이 적용 (모델 · 서버 · 캡처 영역 · 단축키 포함) | Q8 B |
| 모델 호출 | OpenAI 호환 API 구현 1개로 통일 (Ollama 도 `/v1` 사용). 상시 로드는 서버 설정 `OLLAMA_KEEP_ALIVE=-1`, 문맥 길이는 서버 설정 · Modelfile 로 고정. think 끄기 지원 여부는 NFR Requirements 에서 실측 | Q9 B |
| translate.py | 응답 시간 측정 도구 `tools/benchmark.py` 로 정리 (새 모델 호출 부분 사용) | Q10 A |

---

## 실행 체크리스트

- [x] 1. 아래 질문 답변을 반영해 설계 방향 확정
- [x] 2. components.md 작성
  - [x] 2.1 컴포넌트 식별 (이름 · 목적 · 책임)
  - [x] 2.2 컴포넌트 인터페이스 (외부에 드러나는 역할)
  - [x] 2.3 컴포넌트 ↔ 스토리 배정 (모든 스토리가 하나 이상의 컴포넌트에, 스토리 없는 컴포넌트 없음)
- [x] 3. component-methods.md 작성 (메서드 시그니처, 목적, 입출력 타입. 상세 규칙은 Functional Design 으로)
- [x] 4. services.md 작성 (서비스 정의, 책임, 오케스트레이션 흐름)
- [x] 5. component-dependency.md 작성 (의존성 매트릭스, 통신 패턴, 데이터 흐름 도식, 순환 의존 점검)
- [x] 6. application-design.md 작성 (위 문서 통합 요약)
- [x] 7. 설계 완전성 · 일관성 검증 (요구사항 · 스토리 대조, 메서드 ↔ 책임 일치)

---

## 질문 (Questions)

각 질문의 `[Answer]:` 태그 뒤에 선택지 문자를 적어 주세요. 맞는 선택지가 없으면 마지막 선택지 (Other) 를 고르고 내용을 적어 주세요.

## Question 1
캡처 · 번역 · 표시 · 단축키를 동시에 돌리는 실행 구조는 어떻게 할까요?

A) 단일 프로세스 + 스레드와 큐: 캡처 · 감지 스레드, 번역 작업 스레드, UI 메인 스레드가 큐로 데이터를 주고받음 (AI 권고: 구조가 단순하고 번역 대기 중에도 캡처 · 표시가 멈추지 않음)

B) 단일 프로세스 + asyncio 이벤트 루프 (UI 프레임워크와 루프 통합 필요)

C) 여러 프로세스 (캡처 · 번역 · 표시를 별도 프로세스로, 프로세스 간 통신)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
번역이 진행 중일 때 다음 대사가 나오면 어떻게 할까요? (대사를 빨리 넘기는 경우)

A) 최신 우선: 진행 중 요청은 끝까지 두되 결과가 오래된 것이면 기록만 하고, 대기 중인 이전 화면은 버리고 가장 최근 화면만 번역 (AI 권고: 표시가 밀리지 않음)

B) 순서대로 모두 번역 (모든 대사를 빠짐없이 번역하지만 표시가 점점 늦어질 수 있음)

C) 진행 중 요청을 취소하고 바로 최신 화면 번역

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
번역 창 · 오버레이를 만들 UI 방식에 선호가 있나요? (최종 선택은 NFR Requirements 에서 하지만, UI 구조가 컴포넌트 경계에 영향을 줌)

A) PySide6 (Qt): 투명 · 클릭 통과 오버레이와 전역 단축키 연동에 유리, 의존성이 큼 (AI 권고)

B) Tkinter: Python 기본 포함, 가벼움. 투명 오버레이 · 클릭 통과 구현이 까다로움

C) 로컬 웹 페이지 (브라우저에 번역 창 표시): 꾸미기 쉬움. 오버레이는 별도 구현 필요

D) 선호 없음 - NFR Requirements 에서 결정

X) Other (please describe after [Answer]: tag below)

[Answer]: D

## Question 4
화면 종류 (일반 대사 · 메뉴 · 아이템 · 증거품 · 이후 학급재판) 처리를 어떻게 구성할까요?

A) 화면 종류별 처리기 (handler) 구조: 프로필에 화면 종류마다 영역 · 프롬프트 · 결과 형식을 정의하고, 엔진은 종류별 처리기를 등록해 사용 (AI 권고: 2차 · 3차를 처리기 추가로 확장)

B) 하나의 범용 처리: 항상 같은 방식으로 캡처 영역 전체를 VLM 에 보내고, 화면 종류 구분은 VLM 출력에 맡김

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
지금 화면이 어떤 종류 (대사 · 메뉴 · 아이템 등) 인지 프로그램이 어떻게 알아낼까요? (2차부터 필요)

A) 화면 특징으로 판별: 프로필에 화면 종류별 표지 (대사창 테두리, 메뉴 제목 위치 등) 의 기준 이미지 · 색을 두고 비교 (빠르고 모델 호출 없음)

B) VLM 에게 판별을 맡김: 번역 요청 때 화면 종류도 함께 답하게 함 (설정 간단, 판별이 요청 시간에 포함)

C) A 를 기본으로 하고, A 로 판별이 안 되는 화면만 B 로 처리

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 6
설정 · 프로필 · 용어집 파일 형식은 무엇으로 할까요? (사용자가 직접 편집하는 파일)

A) YAML (주석 가능, 사람이 읽고 쓰기 편함)

B) TOML (주석 가능, Python 3.12 에 읽기 기능 내장, 깊은 중첩은 다소 불편)

C) JSON (주석 불가, 도구 지원 많음)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
번역 기록 · 캐시 · 고유명사 후보는 어디에 저장할까요?

A) SQLite 파일 하나 (검색 · 중복 확인 · 비율 계산이 쉬움, Python 기본 포함). 후보는 사용자가 보기 쉽게 별도 텍스트 파일로도 내보냄

B) 텍스트 파일 (기록 = 한 줄에 하나씩 쌓는 JSON Lines, 캐시 · 후보 = 파일). 편집기로 바로 열람 가능

C) 기록 · 후보는 텍스트 파일 (B), 캐시만 SQLite

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
실행 중 설정 파일을 바꾸면 어디까지 재시작 없이 적용할까요? (AC-11-3 은 STM 개수만 요구)

A) STM 개수 등 번역 요청에 쓰는 값 (문맥 줄 수, 생성 옵션, 재번역 루프 켜기) 만 즉시 적용. 모델 · 서버 · 캡처 · 단축키 · 화면 영역은 재시작 필요

B) 가능한 모든 설정을 즉시 적용 (모델 · 서버 전환, 캡처 영역 포함)

C) STM 개수만 즉시 적용

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 9
모델 호출 부분 (Ollama 와 OpenAI 호환 외부 엔드포인트) 을 어떻게 구성할까요?

A) 공통 인터페이스 + 연결 방식별 구현 2개 (Ollama 전용 API, OpenAI 호환 API). Ollama 전용 옵션 (keep_alive, think, num_ctx) 을 그대로 쓸 수 있음 (AI 권고)

B) OpenAI 호환 API 구현 1개로 통일 (Ollama 도 OpenAI 호환 주소를 제공). 구조는 단순하지만 Ollama 전용 옵션 일부를 쓰기 어려움

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 10
기존 `translate.py` 는 어떻게 할까요?

A) 응답 시간 측정 도구로 정리해 남김 (예: `tools/benchmark.py`, 새 모델 호출 부분을 사용하도록 변경). 모델 · 영역 · 축소 비교에 사용

B) 새 구조로 대체하고 삭제

C) 손대지 않고 그대로 둠

X) Other (please describe after [Answer]: tag below)

[Answer]: A

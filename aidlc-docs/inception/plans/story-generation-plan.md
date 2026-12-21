# 스토리 생성 계획 (Story Generation Plan)

**입력**: `aidlc-docs/inception/requirements/requirements.md` (FR-01 ~ FR-15, NFR-01 ~ NFR-08), `aidlc-docs/inception/plans/user-stories-assessment.md`
**산출물**: `aidlc-docs/inception/user-stories/stories.md`, `aidlc-docs/inception/user-stories/personas.md`

---

## 스토리 분할 방식 비교

| 방식 | 구성 | 장점 | 단점 |
| --- | --- | --- | --- |
| 사용자 여정 기반 | 준비 → 게임 시작 → 대사 번역 → 조작 → 종료 후 정리 순 | 실제 플레이 흐름과 같아 체감 확인이 쉬움 | 같은 기능 (예: 용어집) 이 여러 단계에 흩어짐 |
| 기능 기반 | 캡처, 번역, 표시, 용어집, 기록 · 캐시, 설정 | 컴포넌트 설계 · unit 분해와 바로 대응 | 사용자 관점의 "완료" 가 덜 드러남 |
| Persona 기반 | 플레이어 스토리 / 관리자 스토리 | 사용 상황별 요구가 분명 | 사용자가 1명이라 두 묶음이 겹치기 쉬움 |
| 도메인 기반 | 화면 인식, 번역 품질, 자원 관리 | 품질 · 자원 문제를 한곳에서 다룸 | 이 규모에선 기능 기반과 큰 차이 없음 |
| Epic 기반 | 1차 · 2차 · 3차 범위 (FR-07) 를 epic 으로, 그 아래 기능 스토리 | 요구사항의 단계 구분 · 진행 순서와 일치 | epic 간 공통 기능 (캡처 · 표시) 을 어디에 둘지 정해야 함 |

**AI 권고**: Epic 기반 + 기능 기반 혼합. 공통 기반 epic (프로필 · 캡처 · 번역 · 표시 · 설정) 을 먼저 두고, 1차 · 2차 · 3차 범위를 각각 epic 으로 둠. epic 안에서는 기능 단위 스토리.

---

## 확정 사항 (질문 답변 반영)

| 항목 | 결정 | 근거 |
| --- | --- | --- |
| persona | 1개: 플레이어 (용어집 · 프로필 관리, 모델 · 서빙 조정도 같은 persona 의 활동) | Q1 A |
| 구성 | Epic + 기능 혼합: Epic 0 공통 기반, Epic 1 일반 대사 (1차), Epic 2 메뉴 · 아이템 · 증거품 (2차), Epic 3 오버레이 (2차 뒤, 생성 후 변경 요청으로 추가), Epic 4 학급재판 미니게임 (3차) | Q2 A |
| 크기 | 대체로 FR 1개 = 스토리 1개, 큰 FR 만 나눔. 약 15 ~ 25개 | Q3 B |
| AC 형식 | Given / When / Then 기본. 전제 조건 없이 결과 하나만 확인하는 항목은 확인 항목 목록으로 씀 | Q4 C |
| NFR | 관련 기능 스토리의 AC 에 넣음 (별도 NFR 스토리 없음). 측정 (VRAM, 응답 시간) 도 해당 스토리 AC 로 표현 | Q5 A |
| 용어집 초안 (FR-10) | 스토리로 작성 | Q6 A |
| 3차 범위 | Epic 4 와 상위 스토리 1 ~ 2개만, 오버레이 완료 뒤 구체화 | Q7 B |
| 우선순위 | epic 안에서 Must / Should / Could 표기 | Q8 B |

---

## 실행 체크리스트 (PART 2 에서 순서대로 수행)

- [x] 1. 아래 질문 답변을 반영해 분할 방식 · 형식 확정
- [x] 2. personas.md 작성
  - [x] 2.1 persona 정의 (Question 1 기준)
  - [x] 2.2 persona 별 목표 · 사용 상황 · 불편 기록
- [x] 3. stories.md 작성
  - [x] 3.1 epic 구성 (Question 2 기준)
  - [x] 3.2 FR-01 ~ FR-15 를 스토리로 변환 (스토리 ID: US-xx)
  - [x] 3.3 NFR 처리 (Question 5 기준)
  - [x] 3.4 스토리마다 인수 조건 작성 (AC ID: AC-xx-n, 형식은 Question 4 기준)
  - [x] 3.5 스토리마다 관련 FR · NFR ID 표기
- [x] 4. INVEST 점검 (Independent, Negotiable, Valuable, Estimable, Small, Testable)
- [x] 5. persona ↔ 스토리 매핑 표 작성
- [x] 6. FR · NFR ↔ 스토리 추적 표 작성 (모든 FR 이 하나 이상 스토리에 연결, 연결 없는 스토리 없음)

---

## 질문 (Questions)

각 질문의 `[Answer]:` 태그 뒤에 선택지 문자를 적어 주세요. 맞는 선택지가 없으면 마지막 선택지 (Other) 를 고르고 내용을 적어 주세요.

## Question 1
persona 를 어떻게 나눌까요? (실제 사용자는 1명)

A) 1개: "플레이어" (용어집 · 프로필 관리도 같은 persona 의 활동으로 봄)

B) 2개: "플레이어" (게임 중 번역을 보는 상황) 와 "프로필 관리자" (용어집 · 후보 · 설정을 손보는 상황) 로 나눔

C) 3개: B + "개발자" (모델 교체 · 응답 시간 측정 · 서빙 전환을 하는 상황)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
스토리를 어떻게 구성할까요?

A) Epic + 기능 혼합 (AI 권고): 공통 기반 epic + 1차 · 2차 · 3차 범위 epic, epic 안은 기능 단위 스토리

B) 기능 기반만: 캡처, 번역, 표시, 용어집, 기록 · 캐시, 설정별 스토리

C) 사용자 여정 기반: 준비 → 플레이 → 조작 → 정리 순

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
스토리 크기는 어느 정도로 할까요?

A) 작게: FR 1개를 여러 스토리로 쪼갬 (예: FR-06 단축키를 기능별 3개 스토리로) - 스토리 약 30개 이상

B) 중간: 대체로 FR 1개 = 스토리 1개, 큰 FR 만 나눔 - 스토리 약 15 ~ 25개

C) 크게: 관련 FR 여러 개를 스토리 1개로 묶음 - 스토리 약 10개 이하

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 4
인수 조건 (AC) 은 어떤 형식으로 쓸까요?

A) Given / When / Then (예: "대사가 다 나타난 화면에서 / 자동 번역이 켜져 있으면 / 3초 안에 번역 창에 한국어 대사가 표시된다")

B) 확인 항목 목록 (예: "- 대사가 바뀌면 3초 안에 번역 창에 표시됨")

C) A 를 기본으로 하되, 단순한 항목은 B 로 씀

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 5
비기능 요구사항 (응답 시간, FPS, VRAM, 오류 처리 등) 은 어떻게 다룰까요?

A) 관련 기능 스토리의 인수 조건에 넣음 (예: 자동 번역 스토리 AC 에 "3초 이내")

B) 별도 스토리로 만듦 (예: "플레이어로서 게임이 끊기지 않기를 원한다")

C) A + 측정 · 조정 작업 (게임 VRAM 측정, 응답 시간 측정, 3초 초과 시 조정) 만 별도 스토리로 만듦

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
개발 시점 작업인 "용어집 초안 작성" (FR-10, AI 가 공개 자료로 작성 → 사용자 검토) 은 어떻게 다룰까요?

A) 스토리로 만듦 (인수 조건: 주요 인물 · 용어 수록, 사용자 검토 완료)

B) 스토리가 아닌 Construction 의 작업 항목으로 둠 (스토리에는 "용어집이 적용된다" 만 남김)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
3차 범위 (학급재판 미니게임) 스토리는 어느 정도로 자세히 쓸까요? (요구사항의 위험: 글자가 움직이거나 흩어져 있어 방식이 아직 불확실)

A) 지금 1차 · 2차와 같은 수준으로 작성

B) 지금은 epic 과 상위 스토리 1 ~ 2개만 쓰고, 2차 완료 뒤 구체화

C) 미니게임 종류별 (논스톱 의논, 반론 쇼다운 등) 로 나눠 작성

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 8
스토리에 우선순위 표기를 넣을까요?

A) 넣지 않음 - epic (1차 · 2차 · 3차) 순서로 충분

B) 각 epic 안에서 필수 (Must) / 선택 (Should · Could) 표기 (예: FR-14 재번역 루프 = Could)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

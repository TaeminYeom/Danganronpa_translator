# Unit of Work 계획 (Unit of Work Plan)

**입력**: stories.md (E0 ~ E4, US-01 ~ US-22), application-design 산출물 (C01 ~ C13, S1 ~ S4), execution-plan.md
**산출물 위치**: `aidlc-docs/inception/application-design/`

## 분해 전제

- **배포 형태**: 단일 프로세스 Python 프로그램 1개 (모놀리스). unit 은 독립 배포 서비스가 아니라 **개발 순서상의 논리적 묶음 (Module)** 이다
- **진행 방식**: Construction 에서 unit 하나마다 Functional Design → NFR Requirements → NFR Design → Code Generation 을 끝내고 다음 unit 으로 넘어감
- **진행 순서 제약**: E0 → E1 → E2 → E3 (오버레이) → E4 (학급재판). E3 · E4 는 앞 단계 뒤 구체화 (stories.md)

## 질문 범주 평가

| 범주 | 판단 | 근거 |
| --- | --- | --- |
| 스토리 그룹화 | 질문함 (Q1, Q3) | E1 이 스토리 12개로 커서 나누는 방식에 따라 unit 크기가 크게 달라짐 |
| 의존성 | 질문함 (Q2, Q5) | 응답 시간 미측정이 가장 큰 위험이라 측정 작업의 위치가 이후 unit 들의 전제가 됨 |
| 팀 정렬 | 질문 안 함 | 개발 · 검토 주체가 사용자 1명 + AI. 소유 경계 · 협업 모델이 생기지 않음 |
| 기술적 고려사항 | 질문 안 함 | 모든 unit 이 같은 프로세스 · 같은 PC 에서 실행되어 unit 별 확장 · 배포 차이가 없음 |
| 비즈니스 도메인 | 질문함 (Q3) | 도메인은 하나 (게임 화면 번역) 지만, 용어집 데이터 작성은 코드와 성격이 다른 작업 |
| 코드 구성 | 질문 안 함 | Brownfield 이며, 디렉터리 구조는 Application Design (components.md 패키지 배치) 에서 정함 |

## 확정 사항 (질문 답변 반영)

| 항목 | 결정 | 근거 |
| --- | --- | --- |
| 묶음 | E1 을 나눈 구성: U1 기본 번역 흐름, U2 번역 품질, U3 조작 · 저장, U4 메뉴 · 아이템, U5 오버레이, U6 학급재판. 2026-12-22 변경: US-13 중 "현재 화면 다시 번역" (AC-13-1) 은 U3 이 아니라 U1 에서 먼저 구현 | Q1 B, audit.md 2026-12-21T23:39:32Z |
| 위험 먼저 | 맨 앞에 측정 unit U0 (ModelClient · 영역 자르기 · `tools/benchmark.py`), 측정 결과로 모델 · 방식 결정 후 U1 시작 | Q2 A |
| 용어집 초안 (US-10) | 용어집 기능이 들어가는 unit (U2) 안의 작업 | Q3 A |
| 미뤄진 unit | U5 오버레이 · U6 학급재판을 지금 정의하고 "구체화 필요" 표시, 차례가 오면 스토리부터 구체화 | Q4 A |
| unit 완료 상태 | U1 이후 `python main.py` 실행 가능. 중간 unit 은 컴포넌트 완성 · 단독 시험까지만 하고 연결을 뒤로 미룰 수 있음. 단, **각 epic 의 마지막 unit (U3, U4, U5, U6) 끝에는 그 epic 기능이 모두 연결되어 실행 가능해야 함** (US-18 플레이 확인이 U3 끝에 있기 때문) | Q5 B |

---

## 실행 체크리스트 (PART 2 에서 순서대로 수행)

- [x] 1. 아래 질문 답변을 반영해 분해 방식 확정
- [x] 2. unit-of-work.md 작성
  - [x] 2.1 unit 정의 (이름, 목적, 포함 컴포넌트 · 서비스, 완료 시 할 수 있게 되는 것)
  - [x] 2.2 unit 진행 순서와 구체화가 미뤄진 unit 표시
- [x] 3. unit-of-work-dependency.md 작성 (의존성 매트릭스, 순환 없음 확인, 진행 순서와 일치 확인)
- [x] 4. unit-of-work-story-map.md 작성 (모든 스토리 US-01 ~ US-22 를 하나 이상의 unit 에 배정)
- [x] 5. unit 경계 · 의존성 검증, 모든 스토리 배정 확인

---

## 질문 (Questions)

각 질문의 `[Answer]:` 태그 뒤에 선택지 문자를 적어 주세요. 맞는 선택지가 없으면 마지막 선택지 (Other) 를 고르고 내용을 적어 주세요.

## Question 1
스토리를 unit 으로 어떻게 묶을까요?

A) Epic 그대로 5개: U1 공통 기반 (E0), U2 일반 대사 (E1), U3 메뉴 · 아이템 (E2), U4 오버레이 (E3), U5 학급재판 (E4). E1 unit 이 스토리 12개로 큼

B) E1 을 나눠 7개 안팎 (AI 권고):
- U1 기본 번역 흐름: 프로필 · 설정 · 캡처 · 변화 감지 · 모델 호출 · 번역 창 · 자동 번역 (US-01 ~ 05, US-07) - 끝나면 "대사가 바뀌면 번역 창에 번역이 뜸"
- U2 번역 품질: 화자 표기 · 용어집 · STM · 후보 수집 (US-08, 09, 11, 14)
- U3 조작 · 저장: 단축키 · 기록 · 캐시 · 서빙 전환 · 설정 즉시 적용 · 재번역 루프 (US-02 즉시 적용 부분, US-06, 12, 13, 15, 16, 17)
- U4 메뉴 · 아이템 (E2), U5 오버레이 (E3), U6 학급재판 (E4)
- (US-18 플레이 확인은 U3 끝에)

C) 크게 2개 + 나중 unit: U1 = E0 + E1 전체, U2 = E2, 이후 오버레이 · 학급재판

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 2
가장 큰 위험인 "4K + VLM + GPU 공유에서 3초 안에 되는가" 를 언제 확인할까요?

A) 맨 앞에 측정용 unit (U0) 을 둠: ModelClient · 영역 자르기 · `tools/benchmark.py` 만 먼저 만들어 실제 스크린샷으로 모델 · 영역 · 축소 조합을 측정하고, 결과로 모델 · 방식을 정한 뒤 본 개발 시작 (AI 권고: 모델 선택이 이후 설계 전부에 영향)

B) 첫 unit (기본 번역 흐름) 안에서 함께 측정

C) 다 만든 뒤 Performance Validation 에서 확인

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
용어집 초안 작성 (US-10, 공개 자료 조사 → 사용자 검토) 은 어디에 둘까요?

A) 용어집 기능이 들어가는 unit 안의 작업으로 둠

B) 코드와 별도인 데이터 작업 unit 으로 분리 (코드 unit 과 나란히 진행 가능, 사용자 검토 시간 확보)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
구체화를 미룬 오버레이 (US-22) · 학급재판 (US-21) unit 은 어떻게 다룰까요?

A) 지금 unit 으로 정의만 해 두고 "구체화 필요" 로 표시. Construction 에서 그 unit 차례가 오면 스토리를 먼저 구체화

B) 지금은 unit 을 만들지 않고, 2차 완료 뒤 Inception 일부 (User Stories · Units Generation) 를 다시 열어 추가

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
unit 하나가 끝났을 때 어떤 상태여야 할까요?

A) 매 unit 끝에 `python main.py` 로 실제 실행해 볼 수 있는 상태 (기능은 늘어가되 항상 동작)

B) 첫 unit 이후부터 실행 가능하면 됨 (중간 unit 은 일부 기능만 완성되어도 됨)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

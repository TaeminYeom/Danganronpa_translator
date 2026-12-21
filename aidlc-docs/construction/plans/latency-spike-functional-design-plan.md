# Functional Design 계획 - U0 latency-spike

**입력**: unit-of-work.md (U0), unit-of-work-story-map.md (U0: US-04 AC-04-1 · AC-04-4, US-06 AC-06-1 · AC-06-2, US-07 AC-07-4 · AC-07-5 측정 준비), components.md (C05 DialogueHandler, C08 ModelClient), services.md (benchmark 도구)
**산출물 위치**: `aidlc-docs/construction/latency-spike/functional-design/`

## Unit 맥락

- **책임**: 모델 호출 첫 버전 (OpenAI 호환), 대사 화면 영역 자르기 · 축소 · 요청 구성 · 결과 해석 첫 버전, 측정 도구 `tools/benchmark.py`, VRAM 상한 산출, 측정 결과로 모델 · 영역 · 축소 결정
- **경계**: 화면 캡처 · 변화 감지 · 번역 창 · 용어집 · 문맥은 다루지 않음 (U1 · U2). 입력은 저장된 스크린샷
- **기술 중립 범위**: 이 단계는 측정 절차 · 판정 규칙 · 결과 형식 · 데이터 구조를 정함. 어떤 모델 · 라이브러리를 쓸지는 NFR Requirements

## 실행 체크리스트

- [x] 1. 아래 질문 답변을 반영해 규칙 확정
- [x] 2. domain-entities.md 작성 (측정 조합, 측정 결과, 번역 결과, 영역, VRAM 표본 등)
- [x] 3. business-rules.md 작성 (결과 해석 · 검증 규칙, 영역 · 축소 규칙, 측정 · 판정 규칙, 오류 규칙)
- [x] 4. business-logic-model.md 작성 (측정 흐름, VRAM 상한 산출 흐름, 결정 흐름)
- [x] 5. 스토리 AC 반영 확인 (U0 배정 AC 가 규칙 · 흐름에 모두 대응)

- frontend-components.md: 만들지 않음 (U0 에 UI 없음, 측정 결과는 콘솔 · 파일)

---

## 질문 (Questions)

각 질문의 `[Answer]:` 태그 뒤에 선택지 문자를 적어 주세요. 맞는 선택지가 없으면 마지막 선택지 (Other) 를 고르고 내용을 적어 주세요.

## Question 1
측정에 쓸 스크린샷은 무엇으로 할까요? (지금 있는 `a.webp`, `제목 없음.webp` 는 1000x562 로 줄어든 이미지라, 실제 4K 캡처와 이미지 크기 · 글자 선명도가 다름)

A) 사용자가 게임을 4K 로 실행해 대사 화면 스크린샷 10 ~ 20장을 찍어 `tests/data/` 에 넣음 (다른 화자 · 대사 길이 · 강조 용어 포함). 기존 2장도 함께 사용

B) 기존 2장만 사용 (4K 측정은 U1 에서 실제 캡처로)

C) A 와 같되 5장 정도로 적게

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
모델이 돌려줄 화자 이름은 어떤 형태여야 할까요? (U2 에서 용어집으로 한국어 표기로 바꿀 예정)

A) 화면에 보이는 일본어 원문 그대로 (`コマエダ ナギト`). 한국어 변환은 용어집이 담당 (용어집에 없으면 다른 필드의 모델 번역 사용)

B) 일본어 원문 + 모델이 번역한 한국어 둘 다 (`speaker_source`, `speaker_translation`)

C) 한국어 번역만

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 3
모델 응답이 JSON 형식에서 조금 벗어난 경우 (앞뒤에 설명 글, ```json 코드 블록으로 감쌈 등) 어떻게 할까요?

A) 너그럽게 처리: 코드 블록 · 앞뒤 글을 걷어 내고 첫 JSON 객체를 꺼내 필수 항목 (화자 · 원문 · 번역) 이 있으면 통과. 그래도 안 되면 형식 오류

B) 엄격하게 처리: 응답 전체가 정확한 JSON 이어야 통과 (서버의 JSON 형식 강제 옵션 사용 전제)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
화자 이름이 없는 대사 (나레이션, 독백 등) 는 어떻게 표시할까요?

A) 화자 항목을 빈 값으로 허용 (형식 오류 아님)

B) 화자 항목에 "나레이션" 같은 고정 값을 넣게 함

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
번역할 영역 (대사창 등) 의 위치는 어떤 기준으로 적을까요?

A) 비율 좌표 (화면 너비 · 높이에 대한 0 ~ 1 값). 해상도가 바뀌어도 그대로 쓸 수 있음

B) 픽셀 좌표 (4K 기준). 정확하지만 해상도가 바뀌면 다시 적어야 함

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
이미지 축소는 어떤 기준으로 조합을 만들까요?

A) 긴 변 픽셀 수 기준 (예: 원본, 1920, 1280, 960, 640)

B) 원본 대비 비율 기준 (예: 100%, 50%, 33%, 25%)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 7
조합 하나를 몇 번 측정할까요? (첫 요청은 모델 로드 · 캐시 영향으로 느릴 수 있음)

A) 첫 1회는 예열로 버리고, 이미지마다 3회 측정 → 중앙값 · 90번째 백분위 · 최대값

B) 예열 1회 + 이미지마다 5회

C) 예열 없이 이미지마다 1회 (빠르게 훑기)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
측정할 때 게임을 켜 둘까요? (게임이 GPU 를 같이 쓰면 응답이 느려질 수 있음)

A) 두 번 측정: 게임 끈 상태 (모델 자체 속도) 와 게임 켠 상태 (실제 조건). 결정은 게임 켠 상태 기준

B) 게임 켠 상태만

C) 게임 끈 상태만 (게임 영향은 U1 · Performance Validation 에서)

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 9
측정 결과로 모델 · 영역 · 축소를 어떻게 고를까요?

A) 조합마다 "90% 가 3초 이내" 를 넘는 것만 후보로 두고, 그 후보들의 번역 결과를 사용자가 직접 보고 고름 (품질은 사용자 판단, 요구사항 Q11 C)

B) 3초 기준을 넘는 조합 중 가장 큰 모델 · 가장 큰 이미지를 자동 선택

C) A 와 같되, 3초 기준을 넘는 조합이 하나도 없으면 가장 빠른 조합들의 결과를 보고 외부 엔드포인트 전환 여부를 사용자가 결정

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
VRAM 상한 산출 (게임 · Windows 최대 사용량 측정) 은 어떻게 할까요?

A) benchmark 도구에 "VRAM 기록" 모드를 둠: 사용자가 게임을 플레이하는 동안 N분 (기본 10분) 동안 일정 간격으로 GPU 메모리 사용량을 기록하고 최대치 · 상한 (`24GB - 최대치 - 1.5GB`) 을 출력

B) 사용자가 작업 관리자 · nvidia-smi 로 직접 보고 값을 알려 줌 (도구 기능 없음)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
측정 결과는 어떤 형태로 남길까요?

A) 콘솔 표 + 파일 저장 (조합별 요약 표와 번역 결과를 `data/benchmarks/<날짜시각>.csv` 와 `.md`) - 비교 · 문서 첨부용

B) 콘솔 표만

X) Other (please describe after [Answer]: tag below)

[Answer]: A

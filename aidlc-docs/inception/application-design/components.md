# 컴포넌트 (Components)

**입력**: requirements.md (FR-01 ~ FR-16, NFR-01 ~ NFR-08), stories.md (US-01 ~ US-22), application-design-plan.md (확정 사항)

## 패키지 배치 (작업 공간 루트)

```
main.py                      실행 진입점 (python main.py --profile sdr2)
screen_translator/           게임과 무관한 번역 엔진 (아래 컴포넌트)
profiles/sdr2/               슈퍼 단간론파2 프로필 (profile.yaml, glossary.yaml, 판별용 기준 이미지)
config/settings.yaml         공통 설정
config/secrets.yaml          API 키 (저장소에 올리지 않음, 환경 변수로 대신 가능)
data/                        SQLite 파일, 후보 내보내기 파일, 오류 로그, 창 위치, 녹화 자료
tools/benchmark.py           응답 시간 측정 도구 (기존 translate.py 정리)
tools/record.py              플레이 녹화 도구 (U1)
tools/replay.py              녹화 재생 시험 도구 (U1)
tests/                       시험 코드, 시험용 스크린샷은 test/data/ (슈퍼 단간론파2)
requirements.txt             의존성 목록
```

- 엔진 패키지 이름 `screen_translator` 는 게임과 무관하다는 뜻으로 정한 가칭. Code Generation 에서 바꿀 수 있음

## 컴포넌트 목록

| ID | 컴포넌트 | 한 줄 목적 | 관련 요구사항 |
| --- | --- | --- | --- |
| C01 | ConfigStore | 설정 · 프로필 · 비밀 값 읽기, 검증, 파일 변경 감시와 즉시 적용 알림 | FR-01, FR-08, FR-15, NFR-06, NFR-08 |
| C02 | ScreenCapturer | 지정 창 · 모니터 · 영역의 화면 캡처 | FR-02 |
| C03 | ChangeDetector | 화면 변화 · 안정 상태 판정 (대사 다 나타남) | FR-03, NFR-03, NFR-07 |
| C04 | ScreenClassifier | 지금 화면의 종류 판별 (특징 비교 → 실패 시 VLM) | FR-07 |
| C05 | ScreenHandler (종류별) | 화면 종류별 영역 자르기 · 요청 구성 · 결과 해석 | FR-04, FR-07, NFR-07 |
| C06 | Glossary | 용어집 읽기, 요청에 넣을 항목 선택, 화자 이름 변환, 불일치 검사 | FR-09, FR-10, NFR-04, NFR-07 |
| C07 | ContextMemory | 직전 대사 N개 (STM) 보관 · 제공 | FR-08 |
| C08 | ModelClient | OpenAI 호환 API 호출 (이미지 포함), 제한 시간 · 오류 처리 | FR-04, FR-15, NFR-01, NFR-05, NFR-06, NFR-08 |
| C09 | QualityReviewer | 번역 평가 · 재번역 판단 (선택 기능) | FR-14 |
| C10 | CandidateCollector | 용어집에 없는 고유명사 후보 추출 | FR-11 |
| C11 | TranslationStore | 번역 기록 · 캐시 · 후보 저장 (SQLite), 후보 텍스트 내보내기 | FR-11, FR-12, FR-13, NFR-01, NFR-07 |
| C12 | Display (인터페이스) | 번역 결과 · 상태 표시. 구현: TranslationWindow (US-05), Overlay (US-22) | FR-05, FR-16, NFR-06 |
| C13 | HotkeyManager | 전역 단축키 등록 · 해제, 눌림 알림 | FR-06 |

- NFR-02 (게임 FPS · VRAM) 는 컴포넌트 하나가 아니라 S1 (캡처 · 번역 빈도) 과 `tools/benchmark.py` (VRAM 측정) 가 맡음. FPS 를 지키는 방법은 U1 NFR Design (`nfr-design-patterns.md` 2장)

- 서비스 (컴포넌트들을 엮는 흐름) 는 `services.md`: S1 TranslationPipeline, S2 ControlService, S3 ConfigReloadService, S4 AppBootstrap

---

## C01 ConfigStore
- **목적**: 사용자가 편집하는 YAML 파일 (설정 · 프로필 · 용어집 경로) 과 비밀 값 (API 키) 을 읽어 검증된 설정 객체로 제공
- **책임**:
  - `config/settings.yaml`, `profiles/<이름>/profile.yaml` 읽기, 빠진 항목은 기본값 (요청 제한 10초, 표시 5줄, 재번역 루프 꺼짐 등)
  - 형식 오류 시 파일 · 항목을 알려 주는 오류 발생 (AC-01-3)
  - API 키는 환경 변수 또는 `config/secrets.yaml` 에서만 읽음 (AC-06-3)
  - 파일 변경 감시 → 바뀐 항목을 구독자에게 알림 (Q8 B: 모든 설정 즉시 적용)
- **인터페이스**: 현재 설정 조회, 변경 구독, 감시 시작 · 중지

## C02 ScreenCapturer
- **목적**: 프로필이 지정한 대상 (게임 창 또는 모니터) 을 캡처
- **책임**: 대상 찾기 (프로그램 파일 이름 · 모니터 번호), 전체 · 영역 캡처, 기준 크기로 맞추기, 대상 변경 시 재설정 (즉시 적용)
- **인터페이스**: 새 화면 기다리기, 최근 화면 조회, 시작 · 정지, 대상 재설정
- **비고**: 캡처를 계속 켜 두고 최신 화면 1장만 보관 (U1 NFR Design PU1-P1). 테두리 없는 창 기준

## C03 ChangeDetector
- **목적**: 매 캡처마다 "바뀌었나", "다 나타나서 멈췄나" 를 판정해, 번역할 시점만 알림
- **책임**: 감시 영역의 이전 프레임과 비교, 안정 상태 판정 (타이핑 효과 대응), 같은 화면 반복 알림 방지
- **인터페이스**: 프레임 입력 → 판정 (변화 없음 / 변화 중 / 안정됨), 지금 대사 조회, 상태 초기화, 수동 번역한 화면 표시 (`mark_handled`), 번역 실패 표시 (`mark_failed`)
- **비고**: 판정 규칙은 U1 `business-rules.md` 2장. 시작값은 녹화 자료로 조정

## C04 ScreenClassifier
- **목적**: 안정된 화면이 어떤 종류 (대사 · 메뉴 · 아이템 · 증거품 · 학급재판) 인지 판별
- **책임**: 프로필의 화면 종류별 특징 (기준 이미지 · 색 · 위치) 과 비교, 판별 실패 시 "미판별" 반환 → VLM 판별 경로 (Q5 C)
- **인터페이스**: 프레임 → 화면 종류 또는 미판별
- **단계**: U1 은 대사 여부만 판별 (진행 아이콘 또는 `AUTO` 표시 + 글자 유무, 대사가 아니면 모두 미판별), U4 에서 메뉴 · 아이템 · 증거품 (프로필의 `panels` 에 등록한 화면을 정해진 자리의 색으로 알아봄, `PanelReader`), U6 에서 학급재판 구분을 추가

## C05 ScreenHandler (화면 종류별)
- **목적**: 화면 종류마다 다른 영역 · 프롬프트 · 결과 형식을 한곳에 모음 (Q4 A). 2차 · 3차는 처리기 추가로 확장
- **구현 (예정)**: DialogueHandler (E1), PanelHandler (E2, 메뉴 · 아이템 · 증거품. U4 설계에서 MenuHandler · ItemHandler 를 하나로 합침), TrialHandler (E4, 구체화 후), UnknownHandler (미판별 화면: VLM 에게 종류 판별 + 번역을 함께 요청)
- **책임**: 번역할 영역 자르기 · 축소, 요청 메시지 구성 (지시문 + 용어집 항목 + STM + 이미지), 모델 응답 해석 · 형식 검증 → 번역 결과
- **인터페이스**: 요청 구성, 응답 해석, 캐시 키 재료 제공
- **등록**: 프로필의 화면 종류 이름 ↔ 처리기 연결 (HandlerRegistry)

## C06 Glossary
- **목적**: 고유명사 표기 일관성 (FR-09)
- **책임**: `glossary.yaml` 읽기 (원어, 한국어, 분류, 말투), 요청에 넣을 항목 제공 (전부), 화자 이름 변환 (AC-08-1), 번역문의 용어집 불일치 검사 (AC-09-2), 용어집에 있는지 조회 (후보 판정용)
- **인터페이스**: 항목 선택, 화자 변환, 불일치 검사, 포함 여부 조회, 다시 읽기
- **비고**: 초안 작성 (US-10) 은 이 컴포넌트가 읽는 데이터 파일을 만드는 작업 (Code Generation 단계 산출물)

## C07 ContextMemory
- **목적**: 직전 대사 N개를 요청 문맥으로 제공 (FR-08)
- **책임**: 최근 대사 (화자 · 원문 · 번역) 보관, N 변경 즉시 반영 (AC-11-3), 번역이 끝난 일반 대사만 쌓음 (메뉴, 나타나는 중의 번역은 제외. 같은 대사는 마지막 번역으로 바꿈)
- **인터페이스**: 추가, 최근 N개 조회, N 변경, 비우기

## C08 ModelClient
- **목적**: 모델 서버 호출을 한곳에 모음 (Q9 B: OpenAI 호환 API 하나로 통일, Ollama 도 `/v1/chat/completions` 사용)
- **책임**: 이미지 포함 chat 요청, JSON 형식 응답 요청, 제한 시간 (기본 10초), 연결 오류 · 시간 초과를 정해진 오류로 변환, 요청 소요 시간 측정 (스트리밍 첫 토큰 시간 포함 여부는 NFR Design), 서버 · 모델 설정 즉시 교체
- **인터페이스**: chat 요청 1회, 설정 교체
- **비고**: 공통 인터페이스는 유지해, 필요하면 나중에 Ollama 전용 구현을 추가할 수 있음

## C09 QualityReviewer
- **목적**: 선택 기능인 재번역 루프 (FR-14, 기본 꺼짐)
- **책임**: 번역 결과 평가 (기준 · 방법은 Functional Design), 재번역 필요 여부 · 횟수 판단
- **인터페이스**: 평가 → 통과 · 재번역 필요

## C10 CandidateCollector
- **목적**: 용어집 보완용 고유명사 후보 추출 (FR-11)
- **책임**: 번역 결과에서 화자 이름 · 『』 와 `“ ”` 강조어 후보 추출, 용어집과 대조 (기존 후보와의 중복은 C11 이 제외)
- **인터페이스**: 결과 → 새 후보 목록

## C11 TranslationStore
- **목적**: SQLite 파일 하나에 기록 · 캐시 · 후보 저장 (Q7 A)
- **책임**: 번역 기록 저장 (시각, 프로필, 화면 종류, 화자, 원문, 번역, 소요 시간, 재번역 횟수, 불일치 표시, 자동 · 수동 구분), 캐시 조회 · 저장 (재실행 후에도 유지), 후보 저장 · 텍스트 내보내기, 3초 이내 비율 계산 (AC-15-2)
- **인터페이스**: 기록 추가, 캐시 조회 · 저장, 후보 추가 · 내보내기, 통계 조회

## C12 Display (인터페이스)
- **목적**: 결과를 사용자에게 보여주는 부분을 바꿔 끼우기 (AC-05-4, AC-22-4)
- **구현**: TranslationWindow (US-05, 세로 모니터 별도 창), Overlay (US-22, 이후)
- **책임**: 번역 결과 추가 표시 (최근 N줄), 원문 표시 켜기 · 끄기, 상태 표시 (번역 중 · 오류 · 켜짐 · 꺼짐 등), 창 위치 · 크기 저장
- **인터페이스**: 결과 표시, 상태 표시, 원문 표시 전환, 표시 설정 교체
- **비고**: UI 라이브러리는 NFR Requirements 에서 결정 (Q3 D). 다른 스레드에서 직접 부르지 않고 UI 스레드로 전달 (services.md)

## C13 HotkeyManager
- **목적**: 게임에 포커스가 있어도 동작하는 전역 단축키 (FR-06)
- **책임**: 설정의 단축키 등록 · 해제 · 재등록 (즉시 적용), 눌림 → 동작 이름 알림
- **인터페이스**: 등록, 해제, 동작 콜백 연결

---

## 컴포넌트 ↔ 스토리 배정

| 스토리 | 컴포넌트 · 서비스 |
| --- | --- |
| US-01 게임 프로필 선택 | C01, S4 |
| US-02 설정 파일 | C01, S3 |
| US-03 화면 캡처 | C02 |
| US-04 VLM 번역 · 결과 검증 | C05, C08, S1 |
| US-05 번역 창 | C12 (TranslationWindow) |
| US-06 서빙 전환 | C08, C01 |
| US-07 자동 번역 | C03, C04 (대사 여부), S1 (+ C02, C05, C08) |
| US-08 화자 한국어 표기 | C06, C05 (DialogueHandler) |
| US-09 용어집 적용 | C06, C05 |
| US-10 용어집 초안 | C06 (데이터 파일 `profiles/sdr2/glossary.yaml`) |
| US-11 STM | C07, C01 (즉시 적용) |
| US-12 켜기 · 끄기 단축키 | C13, S2 |
| US-13 다시 번역 · 원문 보기 | C13, S2, C12 |
| US-14 후보 수집 | C10, C11 |
| US-15 번역 기록 | C11, S1 |
| US-16 캐시 | C11, C05 (캐시 키 재료), S1 |
| US-17 재번역 루프 | C09, S1 |
| US-18 일반 대사 플레이 확인 | S1 (전체 흐름), C11 (기록 · 후보로 문제 확인) |
| US-19 메뉴 번역 | C04, C05 (MenuHandler) |
| US-20 아이템 · 증거품 번역 | C04, C05 (ItemHandler), C06 |
| US-21 학급재판 (구체화 전) | C04, C05 (TrialHandler 예정) |
| US-22 오버레이 | C12 (Overlay 구현 예정) |

- 스토리가 없는 컴포넌트: 없음 (C01 ~ C13 모두 하나 이상 배정)

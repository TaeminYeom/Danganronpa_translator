# Unit of Work

**입력**: unit-of-work-plan.md (확정 사항), stories.md, components.md, services.md
**배포 형태**: 단일 프로세스 Python 프로그램 1개. unit 은 개발 순서상의 논리적 묶음 (Module)

## 진행 규칙

- 순서: **U0 → U1 → U2 → U3 → U4 → U5 → U6**. unit 하나마다 Construction 의 unit 별 stage (Functional Design, NFR Requirements, NFR Design, Code Generation) 를 끝내고 다음으로 넘어감. 각 stage 실행 여부는 unit 차례에 다시 판단
- U1 이후 `python main.py` 로 실행 가능해야 함
- 중간 unit (U2) 은 컴포넌트 완성 · 단독 시험까지만 해도 됨. **각 epic 의 마지막 unit (U3, U4, U5, U6) 끝에는 그 epic 기능이 모두 연결되어 실행 가능해야 함**
- U5 · U6 은 **구체화 필요**: 차례가 오면 해당 스토리 (US-22, US-21) 의 세부 AC 를 먼저 채운 뒤 진행

## Unit 목록

| Unit | 이름 | Epic | 구체화 | 완료 시 할 수 있게 되는 것 |
| --- | --- | --- | --- | --- |
| U0 | latency-spike (응답 시간 측정) | E0 일부 | 완료 | 저장된 스크린샷으로 모델 · 영역 · 축소 조합별 응답 시간을 재고, 사용할 모델 · 방식을 정함 |
| U1 | core-pipeline (기본 번역 흐름) | E0 + E1 일부 | 완료 | `python main.py --profile sdr2` 실행 → 단축키로 현재 대사를 번역하고, 대사가 바뀌면 자동으로도 번역 창에 번역이 뜸 |
| U2 | translation-quality (번역 품질) | E1 | 완료 | 용어집 · 화자 표기 · 직전 대사 문맥 · 후보 추출 기능 완성 (단독 시험), SDR2 용어집 초안 작성 완료 |
| U3 | control-storage (조작 · 저장) | E1 (마지막) | 완료 | 나머지 단축키, 기록 · 캐시, 설정 즉시 적용, 서빙 전환, 재번역 루프 + U2 연결. 일반 대사 플레이 확인 (US-18) |
| U4 | menu-item-screens (메뉴 · 아이템) | E2 | 완료 | 메뉴 · 아이템 · 증거품 화면을 판별해 번역 |
| U5 | overlay (오버레이) | E3 | **필요** | 게임 화면 위 자막으로 번역 표시 |
| U6 | class-trial (학급재판) | E4 | **필요** | 학급재판 미니게임 화면 번역 |

---

## U0 latency-spike (응답 시간 측정)

- **목적**: 가장 큰 위험 (2560x1440 게임 화면 + VLM + GPU 공유에서 3초) 을 먼저 확인하고, 이후 unit 이 쓸 모델 · 영역 · 축소 방식을 정함
- **포함 컴포넌트**: C08 ModelClient (OpenAI 호환 구현, 첫 버전), C05 DialogueHandler 의 영역 자르기 · 축소 · 요청 구성 · 결과 해석 (첫 버전), `tools/benchmark.py` (기존 `translate.py` 정리)
- **할 일**:
  - Ollama `/v1/chat/completions` 로 이미지 요청 · JSON 응답 확인, think 끄기 방법 실측, 서버 설정 (`OLLAMA_KEEP_ALIVE=-1`, 문맥 길이) 확인
  - 저장된 스크린샷 (사용자가 찍은 2560x1440 게임 스크린샷 `test/data/*.jpg` 25장. 기존 `a.webp`, `제목 없음.webp` 는 2X2 화면이라 제외, BR-U0-04) 으로 조합별 측정: 전체 화면 / 대사창만, 축소 비율, 모델 후보
  - 게임 실행 중 게임 · Windows 최대 VRAM 측정 → 모델 VRAM 상한 산출 (AC-07-5)
  - 측정 결과와 결정 (모델, 영역, 축소) 을 문서로 남김
- **완료 기준**: 측정 표와 결정 기록 존재, `tools/benchmark.py` 실행 가능, ModelClient · DialogueHandler 단독 시험 통과
- **예상 stage**: Functional Design 은 결과 해석 규칙 정도로 가벼움, NFR Requirements (모델 · 서빙 후보) 중심

## U1 core-pipeline (기본 번역 흐름)

- **목적**: 처음으로 "게임을 켜 두면 자동으로 번역이 뜨는" 상태를 만듦
- **포함 컴포넌트 · 서비스**: C01 ConfigStore (읽기 · 검증 · 기본값, 감시 제외), C02 ScreenCapturer, C03 ChangeDetector, C04 ScreenClassifier (첫 버전: 대사 화면인지 아닌지만 판별), C05 ScreenHandler 인터페이스 · HandlerRegistry · DialogueHandler, C08 ModelClient (U0 결과 반영), C12 Display 인터페이스 · TranslationWindow, C13 HotkeyManager · S2 ControlService ("현재 화면 다시 번역" 동작만), S1 TranslationPipeline (캐시 · 용어집 · 문맥 · 기록 없이 기본 흐름, 수동 · 자동 대기 칸, 오류 표시 · 오류 로그), S4 AppBootstrap (`main.py`)
- **보조 도구**: 플레이 녹화 도구 (`tools/`, 화면과 단축키를 누른 시점을 함께 저장. 녹화 자료는 저작권 때문에 저장소에 올리지 않음). 근거: FR-03, NFR-07 (변화 감지를 게임 없이 시험, AC-07-7)
- **진행 순서** (2026-12-22 변경, 자동 감지 기준이 까다로운 부분이라 나머지 흐름과 분리해 확인):
  1. **수동 번역**: 단축키를 누르면 현재 대사를 캡처 → 번역 → 번역 창에 표시 (AC-13-1)
  2. **녹화**: 수동 번역으로 플레이하며 화면과 단축키 시점을 저장. 일반 진행, 빠른 넘기기, 오토 모드, 화자 없는 대사, 메뉴 여닫기를 포함
  3. **자동 인식**: 녹화 자료로 C03 판정 규칙을 정하고 재생 시험을 통과한 뒤 켬. 수동 단축키는 그대로 남김
- **대사가 아닌 화면** (U4 전까지): 자동 번역을 하지 않음. 수동 단축키를 누르면 화면 종류와 상관없이 대사 영역만 DialogueHandler 로 번역
- **데이터**: `config/settings.yaml`, `profiles/sdr2/profile.yaml` (캡처 대상, 대사창 영역, 대사 화면 특징 = 글자 영역 · 진행 아이콘 · `AUTO` 위치와 판정 값), `requirements.txt`
- **완료 기준**: `python main.py --profile sdr2` 로 실행해 대사 화면에서 번역 창에 화자 · 번역이 표시됨 (수동 단축키 · 자동 모두), 서버가 꺼져도 종료되지 않음
- **자동 인식 완료 기준** (녹화한 대사 구간 재생): 다 나타난 대사를 감지하지 못한 경우 0건 (C04 가 대사 화면이 아니라고 잘못 판별한 것도 셈. 감지했지만 대기 중 더 새로운 대사에 밀려 번역하지 않은 것과, 연달아 나온 같은 대사는 세지 않음), 같은 대사를 자동으로 두 번 이상 요청한 경우 0건 (실패하거나 버려진 뒤의 재시도는 세지 않음), 대사가 아닌 화면을 자동으로 번역한 경우 0건, 타이핑 도중 화면을 최종 번역으로 표시한 경우 0건. 응답 시간 (AC-07-4) 의 최종 확인은 그대로 U3 끝
- **설계 입력**: U0 에서 넘긴 항목과 확인 결과는 `aidlc-docs/construction/latency-spike/model-decision.md` 5장

## U2 translation-quality (번역 품질)

- **목적**: 고유명사 일관성과 문맥 반영
- **포함 컴포넌트**: C06 Glossary, C07 ContextMemory, C10 CandidateCollector, DialogueHandler 의 요청 구성에 용어집 · 문맥 항목 반영
- **데이터 작업**: `profiles/sdr2/glossary.yaml` 초안 작성 (공개 자료 근거 포함) → 사용자 검토 (US-10)
- **완료 기준**: 각 컴포넌트 단독 시험 통과, 용어집 초안 작성 완료 (사용자 검토는 나중에 해도 됨). 파이프라인 연결은 U3 끝까지 (중간 unit)

## U3 control-storage (조작 · 저장) - E1 마지막 unit

- **목적**: 플레이 중 조작과 기록 · 캐시, 설정 즉시 적용으로 E1 을 완성하고 실제 플레이로 확인
- **포함 컴포넌트 · 서비스**: C11 TranslationStore (SQLite, 후보 내보내기), C13 HotkeyManager · S2 ControlService 의 나머지 동작 (켜기 · 끄기, 원문 보기), S3 ConfigReloadService + C01 파일 감시, C09 QualityReviewer, C08 외부 엔드포인트 · API 키 처리, U2 컴포넌트를 S1 에 연결
- **완료 기준**: E1 의 모든 스토리와 U3 에 배정된 E0 의 AC (AC-02-4, AC-06-3, AC-06-4) 연결 · 실행 가능, 캐시를 붙인 뒤 수동 번역이 캐시를 쓰지 않는 것 재확인 (AC-13-1), US-18 플레이 확인 (프롤로그 ~ 챕터 1 일반 대사) 수행

## U4 menu-item-screens (메뉴 · 아이템) - E2 마지막 unit

- **목적**: 대사가 아닌 화면 번역
- **포함 컴포넌트**: C04 ScreenClassifier 확장 (U1 의 대사 여부 판별에 메뉴 · 아이템 · 증거품 구분 추가, 특징 비교), MenuHandler, ItemHandler (증거품 포함), UnknownHandler (판별 실패 → VLM 판별), 프로필에 화면 종류별 특징 · 영역 추가
- **완료 기준**: 메뉴 · 아이템 · 증거품 화면에서 번역이 표시되고, 대사 화면 번역이 그대로 동작

## U5 overlay (오버레이) - E3, 구체화 필요

- **목적**: 게임 화면 위 자막 표시 (최종 목표 표시 방식)
- **포함 컴포넌트**: C12 Display 의 Overlay 구현, 표시 방식 전환 설정
- **진행 전 할 일**: US-22 세부 AC (위치 · 글자 크기 · 투명도 등) 구체화, 화면 모드 · 캡처 방식과의 관계 확인
- **완료 기준 (잠정)**: AC-22-1 ~ AC-22-4

## U6 class-trial (학급재판) - E4, 구체화 필요

- **목적**: 학급재판 미니게임 화면 번역
- **포함 컴포넌트**: TrialHandler (미니게임 종류별), C04 판별 특징 추가, 필요 시 C03 감지 방식 확장 (움직이는 글자)
- **진행 전 할 일**: US-21 을 미니게임 종류별 스토리 · AC 로 구체화
- **완료 기준 (잠정)**: AC-21-1

---

## 코드 위치

- 애플리케이션 코드는 작업 공간 루트 (components.md 패키지 배치: `main.py`, `screen_translator/`, `profiles/`, `config/`, `tools/`, `tests/`). `aidlc-docs/` 에는 코드를 두지 않음
- unit 별 설계 문서는 `aidlc-docs/construction/<unit 이름>/` (예: `aidlc-docs/construction/latency-spike/`)

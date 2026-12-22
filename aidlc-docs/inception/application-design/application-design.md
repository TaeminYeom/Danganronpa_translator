# Application Design (통합 요약)

상세 문서: [components.md](components.md) · [component-methods.md](component-methods.md) · [services.md](services.md) · [component-dependency.md](component-dependency.md)

## 설계 결정 요약

| 항목 | 결정 | 근거 |
| --- | --- | --- |
| 실행 구조 | 단일 프로세스 + 스레드 (캡처, 번역 작업 1개, UI 메인) + 큐 | Q1 A |
| 새 대사 처리 | 대기는 수동 1건 + 자동 1건 (자동은 최신 우선). 끝난 번역은 순서대로 모두 표시 | Q2 A, U1 Functional Design Q5 A · Q6 A 로 일부 변경 (2026-12-22) |
| UI | Display 인터페이스로 분리, 라이브러리는 NFR Requirements 에서 결정 | Q3 D |
| 화면 종류 | 종류별 ScreenHandler 등록 구조 (대사 → 메뉴 · 아이템 → 학급재판 추가) | Q4 A |
| 종류 판별 | 프로필 특징 비교 우선, 실패 시 VLM 판별 (UnknownHandler) | Q5 C |
| 사용자 편집 파일 | YAML | Q6 A |
| 기록 · 캐시 · 후보 | SQLite 1개 + 후보 텍스트 내보내기 | Q7 A |
| 설정 변경 | 모든 설정 즉시 적용 (S3 이 컴포넌트별 `reconfigure` 호출) | Q8 B |
| 모델 호출 | OpenAI 호환 API 구현 1개 (Ollama `/v1` · 외부 공통). 상시 로드 · 문맥 길이는 Ollama 서버 설정 | Q9 B |
| translate.py | `tools/benchmark.py` 측정 도구로 정리 | Q10 A |

## 구성

```
main.py (S4 AppBootstrap)
screen_translator/
  config       C01 ConfigStore, S3 ConfigReloadService
  capture      C02 ScreenCapturer, C03 ChangeDetector, C04 ScreenClassifier
  handlers     C05 ScreenHandler + HandlerRegistry (Dialogue, Menu, Item, Unknown, 이후 Trial)
  translation  C06 Glossary, C07 ContextMemory, C08 ModelClient, C09 QualityReviewer, C10 CandidateCollector
  storage      C11 TranslationStore (SQLite)
  display      C12 Display 인터페이스, TranslationWindow (이후 Overlay)
  control      C13 HotkeyManager, S2 ControlService
  pipeline     S1 TranslationPipeline
profiles/sdr2/  profile.yaml, glossary.yaml, 판별용 기준 이미지
config/         settings.yaml, secrets.yaml (저장소 제외)
tools/          benchmark.py (응답 시간 측정), 플레이 녹화 도구 (U1)
```

- 모듈 나눔은 제안이며, 파일 단위 구성은 Code Generation 에서 확정

## 핵심 흐름 (S1)

```
자동: 캡처 -> 변화 판정 (안정됨) -> 종류 판별 -> [자동 대기 칸, 최신 우선]
수동: 단축키 -> 캡처 스레드가 현재 화면 1회 캡처 (캐시 무시) -> [수동 대기 칸, 먼저 처리]
-> 처리기: 캐시 조회 -> (적중 아니면) 용어집 + 문맥 + 이미지로 요청 -> 모델 호출 -> 결과 검증 (1회 재요청)
-> (선택) 품질 평가 · 재번역 -> 화자 표기 변환 · 불일치 검사 · 후보 추출
-> 기록 · 캐시 · 후보 저장 -> [표시 큐] -> 번역 창
```

## 바꿔 끼울 수 있는 지점

| 지점 | 인터페이스 | 지금 구현 | 이후 |
| --- | --- | --- | --- |
| 게임 정보 | 프로필 YAML | 슈퍼 단간론파2 | 2X2 프로필 |
| 화면 종류 | ScreenHandler | 대사 (U1) | 미판별 · 메뉴 · 아이템 (E2, U4), 학급재판 (E4) |
| 표시 | Display | TranslationWindow | Overlay (E3) |
| 모델 서버 | ModelClient + 엔드포인트 설정 | Ollama `/v1` | 다른 로컬 도구, 외부 엔드포인트 (설정만) |

## 요구사항 · 스토리 대응

- 모든 스토리 US-01 ~ US-22 가 컴포넌트 · 서비스에 배정됨 (components.md 배정 표)
- FR-01 ~ FR-16 이 컴포넌트에 대응 (components.md 목록 표). NFR 대응: NFR-01 (S1 소요 시간 기록, 큐 최신 우선, benchmark 도구), NFR-02 · 03 (캡처 스레드 · 판정 방식은 NFR Design), NFR-05 (C08 오류 변환, S1 오류 표시), NFR-06 (인터페이스 분리), NFR-07 (컴포넌트가 서로 직접 호출하지 않아 개별 시험 가능), NFR-08 (`main.py` 직접 실행)

## 다음 단계로 넘기는 결정

| 결정 | 넘기는 곳 |
| --- | --- |
| UI 라이브러리, 캡처 방식 · 라이브러리, 단축키 라이브러리, YAML · 이미지 처리 라이브러리 | NFR Requirements |
| Ollama OpenAI 호환 경로의 think 끄기 · 이미지 입력 실측 | NFR Requirements |
| 스레드 · 큐 세부, 영역 축소 · 첫 토큰 시간 측정, 3초 초과 조정 순서 | NFR Design |
| 변화 · 안정 판정 규칙, 캐시 키, 용어집 항목 선택 · 불일치 판정, 후보 추출 규칙, 품질 평가 방법, 데이터 형식 | Functional Design |

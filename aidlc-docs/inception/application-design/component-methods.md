# 컴포넌트 메서드 (Component Methods)

- 시그니처는 Python 3.12 타입 표기. 이름 · 세부 타입은 Code Generation 에서 조정 가능
- **상세 비즈니스 규칙 (판정 기준, 재시도 조건, 캐시 키 계산 등) 은 Functional Design 에서 정한다**

## 공통 데이터 타입

| 타입 | 주요 필드 | 설명 |
| --- | --- | --- |
| `Region` | `x, y, width, height` | 화면 영역 (캡처 대상 기준 좌표) |
| `Frame` | `image`, `captured_at` | 캡처한 이미지와 시각 |
| `ScreenType` | 문자열 (`dialogue`, `menu`, `item`, `evidence`, `trial`, `unknown`) | 화면 종류 |
| `ChangeState` | `UNCHANGED`, `CHANGING`, `STABLE` | 변화 판정 결과 |
| `ChatMessage` | `role`, `text`, `images` | 모델 요청 메시지 |
| `ModelResponse` | `text`, `elapsed_s`, `first_token_s`, `input_tokens`, `output_tokens` | 모델 응답 원문과 시간 |
| `TranslationResult` | `screen_type`, `speaker`, `source`, `translation`, `items` (메뉴 · 아이템처럼 여러 항목일 때) | 검증된 번역 결과 |
| `ContextEntry` | `speaker`, `source`, `translation` | STM 항목 |
| `GlossaryEntry` | `source`, `target`, `category` | 용어집 항목 |
| `Mismatch` | `source`, `expected`, `found` | 용어집 불일치 |
| `Candidate` | `source`, `translation`, `kind`, `first_seen` | 고유명사 후보 |
| `LogRecord` | 시각, 프로필, 화면 종류, 화자, 원문, 번역, 소요 시간, 재번역 횟수, 불일치, 캐시 적중 여부, 자동 · 수동 구분 | 번역 기록 1건 |
| `Settings` / `Profile` | 설정 · 프로필 값 묶음 | C01 이 만드는 검증된 객체 |
| `DisplayStatus` | `ON`, `OFF`, `ERROR(메시지)` | 표시 상태 |

## C01 ConfigStore

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `load(profile_name: str) -> tuple[Settings, Profile]` | 프로필 이름 → 설정 · 프로필 | 처음 읽기 · 검증 (실패 시 `ConfigError`: 파일 · 항목 포함) |
| `current() -> tuple[Settings, Profile]` | - → 현재 값 | 최신 설정 조회 |
| `secret(name: str) -> str \| None` | 키 이름 → 값 | 환경 변수 → secrets.yaml 순으로 비밀 값 조회 |
| `subscribe(callback: Callable[[ConfigChange], None]) -> None` | 콜백 → - | 바뀐 항목 알림 구독 |
| `start_watching() -> None` / `stop_watching() -> None` | - | 파일 변경 감시 |

## C02 ScreenCapturer

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `capture(region: Region \| None = None) -> Frame` | 영역 (없으면 대상 전체) → 프레임 | 캡처 1회 |
| `reconfigure(target: CaptureTarget) -> None` | 창 제목 · 모니터 번호 → - | 대상 교체 (즉시 적용) |

## C03 ChangeDetector

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `update(frame: Frame) -> ChangeState` | 프레임 → 판정 | 변화 · 안정 판정 |
| `reset() -> None` | - | 기준 초기화 (설정 변경 시) |
| `mark_handled(frame: Frame) -> None` | 수동 번역한 프레임 → - | 다 나타난 대사면 같은 대사를 다시 `STABLE` 로 알리지 않음. 나타나는 중이면 완료 알림은 그대로 함 |
| `reconfigure(watch_region: Region, params: DetectParams) -> None` | 감시 영역 · 판정 값 → - | 즉시 적용 |

## C04 ScreenClassifier

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `classify(frame: Frame) -> ScreenType` | 프레임 → 종류 (`unknown` 포함) | 특징 비교 판별 |
| `reconfigure(features: dict[ScreenType, ScreenFeature]) -> None` | 화면 종류별 특징 → - | 즉시 적용 |

## C05 ScreenHandler (인터페이스) · HandlerRegistry

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `screen_type: ScreenType` (속성) | - | 담당 화면 종류 |
| `crop(frame: Frame) -> Frame` | 프레임 → 자르고 축소한 프레임 | 번역할 영역 준비 |
| `build_messages(frame: Frame, glossary: list[GlossaryEntry], context: list[ContextEntry]) -> list[ChatMessage]` | 이미지 · 용어집 항목 · 문맥 → 메시지 | 요청 구성 |
| `parse(response: ModelResponse) -> TranslationResult` | 응답 → 결과 (실패 시 `ParseError`) | 형식 검증 · 변환 |
| `cache_key(frame: Frame) -> str` | 자른 프레임 → 키 | 캐시 조회용 키 (계산 방식은 Functional Design) |
| `HandlerRegistry.get(screen_type: ScreenType) -> ScreenHandler` | 종류 → 처리기 | 처리기 찾기 (`unknown` → UnknownHandler) |
| `HandlerRegistry.register(handler: ScreenHandler) -> None` | 처리기 → - | 처리기 등록 (2차 · 3차 확장) |

## C06 Glossary

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `load(path: Path) -> None` / `reload() -> None` | 경로 → - | 읽기 · 다시 읽기 |
| `select_for(hint_text: str \| None) -> list[GlossaryEntry]` | 이전 원문 등 힌트 → 항목 | 요청에 넣을 항목 고르기 (선택 기준은 Functional Design) |
| `speaker_name(source_name: str) -> str \| None` | 원어 화자 → 한국어 표기 | 화자 변환 |
| `contains(source: str) -> bool` | 원어 → 여부 | 후보 판정용 |
| `check(result: TranslationResult) -> list[Mismatch]` | 결과 → 불일치 | 표기 불일치 검사 |

## C07 ContextMemory

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `add(entry: ContextEntry) -> None` | 항목 → - | 대사 추가 |
| `recent() -> list[ContextEntry]` | - → 최근 N개 | 문맥 조회 |
| `set_size(n: int) -> None` | N → - | 개수 변경 (즉시, 0 = 끔) |
| `clear() -> None` | - | 비우기 |

## C08 ModelClient

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `chat(messages: list[ChatMessage], options: GenerationOptions) -> ModelResponse` | 메시지 · 생성 옵션 → 응답 | OpenAI 호환 `/v1/chat/completions` 호출 (실패 시 `ModelUnavailable`, `ModelTimeout`) |
| `reconfigure(endpoint: EndpointConfig) -> None` | 주소 · 모델 · 키 · 제한 시간 → - | 서버 · 모델 교체 (즉시 적용) |

## C09 QualityReviewer

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `review(frame: Frame, result: TranslationResult) -> ReviewVerdict` | 이미지 · 결과 → 통과 / 재번역 (+ 이유) | 품질 평가 (방법은 Functional Design) |

## C10 CandidateCollector

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `extract(result: TranslationResult) -> list[Candidate]` | 결과 → 새 후보 | 용어집 · 기존 후보에 없는 고유명사 추출 |

## C11 TranslationStore

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `append_log(record: LogRecord) -> None` | 기록 → - | 번역 기록 |
| `cache_get(key: str) -> TranslationResult \| None` | 키 → 결과 | 캐시 조회 |
| `cache_put(key: str, result: TranslationResult) -> None` | 키 · 결과 → - | 캐시 저장 |
| `add_candidates(items: list[Candidate]) -> int` | 후보 → 새로 추가된 수 | 중복 제외 저장 |
| `export_candidates(path: Path) -> None` | 경로 → - | 후보 텍스트 내보내기 |
| `latency_stats(since: datetime \| None = None) -> LatencyStats` | 기간 → 3초 이내 비율 등 (자동 · 수동 따로) | AC-15-2, AC-07-4 확인 (AC-07-4 는 자동 번역 기준) |

## C12 Display (인터페이스)

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `show_result(result: TranslationResult) -> None` | 결과 → - | 번역 추가 표시 |
| `show_status(status: DisplayStatus) -> None` | 상태 → - | 켜짐 · 꺼짐 · 오류 표시 |
| `toggle_source() -> None` | - | 원문 표시 전환 |
| `reconfigure(options: DisplayOptions) -> None` | 표시 줄 수 · 글자 크기 등 → - | 즉시 적용 |
| `run() -> None` | - | UI 이벤트 루프 실행 (메인 스레드) |

## C13 HotkeyManager

| 메서드 | 입력 → 출력 | 목적 |
| --- | --- | --- |
| `register(bindings: dict[str, str], on_action: Callable[[str], None]) -> None` | 동작 이름 ↔ 키 조합, 콜백 → - | 전역 단축키 등록 |
| `unregister_all() -> None` | - | 해제 |
| `reconfigure(bindings: dict[str, str]) -> None` | 새 조합 → - | 재등록 (즉시 적용) |

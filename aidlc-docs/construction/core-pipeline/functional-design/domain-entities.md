# 도메인 엔티티 (Domain Entities) - U1 core-pipeline

**범위**: 슈퍼 단간론파2 대사 화면의 수동 · 자동 번역과 번역 창
**근거 표기**: Q1 ~ Q17 · D1 ~ D13 = `aidlc-docs/construction/plans/core-pipeline-functional-design-plan.md`
**규칙**: `business-rules.md` (BR-U1-xx)

## 1. 설정 · 프로필

| 엔티티 | 설명 | 주요 속성 (기본값) |
| --- | --- | --- |
| Settings | `config/settings.yaml`, 게임과 무관한 설정 | 아래 표 |
| Profile | `profiles/<이름>/profile.yaml`, 게임별 값 (D7) | `name`, `capture_target`, `translate_region`, `scale`, `instruction`, `dialogue_screen`, `glossary_path` |
| CaptureTarget | 캡처할 대상 | `kind` (window · monitor), `process_name` (예: `DR2_us.exe`) 또는 `monitor`, `base_size` (기준 크기, 2560x1440) |
| DialogueScreenSpec | 대사 화면 판정에 쓰는 값 | `text_area`, `progress_icon: MarkerSpec`, `auto_mark: MarkerSpec`, 판정 값 (business-rules.md 2장) |
| MarkerSpec | 화면 표시 1개 | `area: RegionSpec`, `min_vivid_ratio` |
| WindowState | 번역 창 위치 · 크기 (`data/window_state.json`) | `x`, `y`, `width`, `height` |

- `RegionSpec`, `StackedRegion` 은 U0 엔티티 그대로 (비율 좌표)
- WindowState 는 프로그램이 쓰는 값이라, 사용자가 편집하는 `settings.yaml` 과 나눔

### Settings 항목

| 묶음 | 항목 | 기본값 | U1 에서의 쓰임 |
| --- | --- | --- | --- |
| server | `base_url`, `model`, `api_key_env` | `http://127.0.0.1:11501/v1`, `gemma4:26b`, 없음 | 사용 |
| server | `timeout_s`, `connect_timeout_s`, `prepare_timeout_s` | 10, 3, 300 | 사용 |
| generation | `max_tokens`, `temperature`, `reasoning_effort` | 512, 0.1, none | 사용 |
| capture | `interval_s` | 0.1 (시작값) | 사용 |
| auto | `enabled` | true (자동 인식 완료 뒤, D10) | 사용 |
| hotkeys | `translate_now` | `F9` | 사용 |
| display | `lines`, `font_size`, `always_on_top`, `show_source` | 5, 32, true, false | 사용 |
| context | `lines` | 3 | 읽기 · 검증만. 동작은 U2 · U3 |
| review | `enabled`, `max_retries` | false, 1 | 읽기 · 검증만. 동작은 U3 |

- `context`, `review` 는 AC-02-1 · AC-02-3 이 요구하는 항목이라 U1 의 설정 파일에 미리 둠
- `glossary_path` 도 읽기만 함 (AC-01-1). U2 전에는 파일이 없어도 오류가 아님

## 2. 화면 · 대사 인식

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| Frame | 캡처한 게임 화면 1장 (기준 크기로 맞춘 것) | `no` (화면 번호), `image`, `captured_at` |
| ScreenEvidence | 프레임 1장에서 읽은 판정 근거 | `icon_visible`, `auto_visible`, `text_present`, `signature` |
| TextSignature | 글자 영역에서 배경을 뺀 글자 모양. 두 화면의 글자가 같은지 비교하는 데 씀 | 글자 픽셀 위치 |
| Dialogue | 화면에 나타난 대사 1개 | `dialogue_id`, `signature`, `appeared_at`, `completed_at` (다 나타난 시각), `state` |
| ChangeState | 변화 판정 결과 (Application Design) | `UNCHANGED`, `CHANGING`, `STABLE` |

### Dialogue 상태

| 상태 | 뜻 | 다음 상태 |
| --- | --- | --- |
| APPEARING | 글자가 나타나는 중 | COMPLETE, 또는 사라짐 (버림) |
| COMPLETE | 다 나타남, 번역 요청함 | TRANSLATED, FAILED, SKIPPED |
| TRANSLATED | 번역 성공 또는 "대사 없음" | - |
| FAILED | 번역 실패 | 다시 나타나거나 단축키를 누르면 COMPLETE |
| SKIPPED | 대기 중 더 새로운 화면에 밀려 번역하지 않음 | 마지막 대사인 채로 다시 나타나거나 단축키를 누르면 COMPLETE |

## 3. 번역 작업 · 결과

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| TranslationJob | 번역 요청 1건 | `job_no` (만든 순서), `trigger` (auto · manual), `frame`, `dialogue_id` (자동 인식이 없거나 꺼져 있으면 없음), `partial` (나타나는 중 여부), `started_at` |
| JobSlots | 대기 칸 2개 | `manual` (최대 1건), `auto` (최대 1건) |
| TranslationResult | U0 엔티티 그대로 | `speaker_source`, `speaker_translation`, `source`, `translation` |
| TranslationOutcome | 작업 1건의 최종 결과 | `job`, `kind` (OK · EMPTY · FAILED), `result`, `error_kind`, `retried`, `elapsed_s` |

- `started_at`: 자동 = 대사가 다 나타난 시각 (`completed_at`), 수동 = 단축키를 누른 시각
- `elapsed_s`: `started_at` 부터 표시를 요청한 시각까지. U1 은 계산만 하고, 저장은 U3 의 번역 기록이 맡음

### 오류 종류 (error_kind)

| 값 | 원인 (C05 · C08) | 묶음 |
| --- | --- | --- |
| FORMAT | `ParseError` (형식이 맞지 않음, 원문 · 번역 중 하나만 빔) | 응답 오류 |
| GENERATION | `ModelGenerationError` (서버가 생성 도중 중단) | 응답 오류 |
| UNAVAILABLE | `ModelUnavailable` (연결 실패) | 서버 오류 |
| TIMEOUT | `ModelTimeout` (제한 시간 초과) | 서버 오류 |
| HTTP | `ModelHTTPError` (모델 없음, 인증 실패 등) | 서버 오류 |
| INTERNAL | 그 밖의 예상하지 못한 오류 | 내부 오류 |

## 4. 표시 · 오류 기록

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| DisplayLine | 번역 창의 대사 1줄 | `dialogue_id` (없을 수 있음), `kind` (TRANSLATED · FAILED), `speaker`, `translation`, `source`, `error_kind` |
| DisplayStatus | 상태 줄에 보이는 상태 | `SEARCHING_WINDOW`, `PREPARING_MODEL`, `ERROR(메시지)`, `TRANSLATING`, `NO_DIALOGUE`, `READY` |
| DisplayMessage | 표시 큐에 넣는 요청 | `show_outcome(outcome)`, `show_status(status)` |
| ErrorLogEntry | 오류 로그 1건 (`data/logs/`) | 시각, `error_kind`, 자동 · 수동, `job_no`, 재요청 여부, 최종 결과, 모델 응답 원문 (있을 때), 오류 메시지 |

## 5. 녹화 자료

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| RecordingSession | 녹화 1회 (`data/recordings/<날짜시각>/`) | `profile`, `started_at`, `interval_s`, 화면 크기, `dropped_frames`, 상황 메모 |
| RecordedFrame | 캡처 1장의 기록 | `index`, `captured_at`, `region_image` (바뀌었을 때만 새로 저장, 아니면 앞 이미지 번호) |
| OverviewFrame | 전체 화면 압축본 (1초에 1장) | `captured_at`, `image` |
| HotkeyEvent | 단축키를 누른 시점 | `pressed_at` |
| AnswerSheet | 재생 시험의 정답 (녹화 1회당 1개) | `confirmed_by_user`, `dialogues: list[ExpectedDialogue]`, `non_dialogue_ranges` |
| ExpectedDialogue | 정답 대사 1개 | `appeared_at`, `completed_at`, `ended_at`, `mode` (일반 · 오토), 메모 |
| ReplayReport | 재생 시험 결과 | 완료 기준 4개의 건수와 해당 프레임 번호 |

## 관계

```text
Profile 1 --- 1 DialogueScreenSpec
Frame 1 --- 1 ScreenEvidence
Dialogue 1 --- * TranslationJob      (자동 최대 1건 + 수동 여러 건, 실패하거나 버려진 뒤 다시 나타나면 자동 추가)
TranslationJob 1 --- 1 TranslationOutcome
Dialogue 1 --- 0..1 DisplayLine      (같은 대사는 한 줄, Q7 A)
RecordingSession 1 --- * RecordedFrame, OverviewFrame, HotkeyEvent
RecordingSession 1 --- 1 AnswerSheet 1 --- * ExpectedDialogue
```

## 데이터 위치

| 데이터 | 위치 | 저장소 |
| --- | --- | --- |
| 설정 · 프로필 | `config/settings.yaml`, `profiles/sdr2/profile.yaml` | 올림 |
| 창 위치, 오류 로그, 녹화 · 정답 | `data/window_state.json`, `data/logs/`, `data/recordings/` | 올리지 않음 (`data/` 는 git 제외. 게임 화면 · 대사가 들어 있음) |

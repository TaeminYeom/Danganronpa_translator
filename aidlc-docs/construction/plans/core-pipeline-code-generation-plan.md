# Code Generation 계획 - U1 core-pipeline

> **이 계획이 U1 Code Generation 의 유일한 기준 (single source of truth) 이다.** Part 2 는 아래 Step 을 순서대로 실행하고, 마칠 때마다 체크박스를 `[x]` 로 바꾼다. 계획에 없는 코드는 만들지 않는다.

## Unit 맥락

| 항목 | 내용 |
| --- | --- |
| 프로젝트 유형 | Brownfield (U0 코드 있음, 시험 156개 통과 중), workspace 루트 `d:\repo\translate_danganronpa` |
| 구현 스토리 · AC | US-01 (AC-01-1 ~ 4), US-02 (AC-02-1 ~ 3), US-03 (AC-03-1, 2), US-04 (AC-04-2 ~ 4), US-05 (AC-05-1 ~ 4), US-07 (AC-07-1 ~ 3, AC-07-7), US-13 (AC-13-1) |
| 따르는 설계 | functional-design/ (BR-U1-xx), nfr-requirements/ (NFR-U1-01 ~ 27), nfr-design/ (PU1-xx, logical-components.md) |
| 다른 unit 의존 | U0 의 `ModelClient`, `DialogueHandler`, `ImageOps`, `ResponseParser`, `SecretResolver` |
| 제공 인터페이스 | `FrameSource`, `HandlerRegistry`, `DisplayBoard`, `TranslationPipeline`, `ConfigStore` (U2 ~ U5 가 이어 씀) |
| 소유 데이터 | DB 없음. `config/settings.yaml`, `profiles/sdr2/profile.yaml`, `data/window_state.json`, `data/logs/`, `data/recordings/` |
| 경계 | 용어집 · 문맥 (U2), 켜기 · 끄기 / 원문 단축키 · 번역 기록 DB · 캐시 · 설정 즉시 적용 (U3), 메뉴 · 아이템 (U4), 오버레이 (U5) 는 만들지 않음 |

## 기존 파일 처리 (brownfield)

| 파일 | 처리 |
| --- | --- |
| `screen_translator/translation/model_client.py` | 고침: 요청 전체 마감, `close()` (PU1-R1, R7). 측정 도구에도 함께 적용됨 |
| `screen_translator/handlers/parsing.py` | 고침: 문자열 안 줄바꿈 허용, "대사 없음" 구분. "대사 없음" 은 앱만 정상으로 보고, 측정 도구는 지금처럼 형식 오류로 세어 U0 결과와 비교할 수 있게 둠 |
| `screen_translator/handlers/dialogue.py` | 고침: 지시문을 밖에서 받음. 안 주면 지금 문구 (측정 도구 그대로) |
| `tests/fakes.py`, `requirements.txt`, `README.md` | 덧붙임 |
| `tools/bench/`, `tools/benchmark.py`, `config/benchmark*.yaml`, `config/secrets.yaml`, `test/data*/`, `requirements.md` | 건드리지 않음 |

## 사용자가 함께해야 하는 곳

Part 2 는 아래 네 곳에서 멈추고 기다린다.

| Step | 할 일 |
| --- | --- |
| 10 | 게임을 켜고 `F9` 로 번역해 보기 (캡처 · 번역 창 · 글자 크기 확인) |
| 13 | 상황별로 플레이하며 녹화 |
| 15 | AI 가 만든 녹화 정답 확인 |
| 16 | 조정한 판정 규칙 확인 |

---

## 단계 1: 수동 번역

### Step 1: 의존성
- [x] `.venv` 에 `windows-capture` 2.0.1, `numpy` 2.5.5, `opencv-python` 5.1.0.95, `PySide6-Essentials` 6.12.1 설치 (PyPI 에서 내려받음), `requirements.txt` 에 `==` 로 추가
- [x] 기존 시험 156개가 그대로 통과하는지 확인, `opencv-python` 라이선스 확인
- 대상: **AC-01-4**, NFR-U1-19

### Step 2: 설정 · 프로필
- [x] `screen_translator/config/models.py` (`Settings`, `Profile` 등 자료형), `screen_translator/config/store.py` (`ConfigStore`: 읽기, 기본값, 오류를 모두 모아 알리기, 프로필 목록)
- [x] `config/settings.yaml` (기본값과 설명. 자동 번역은 Step 16 전까지 꺼짐), `profiles/sdr2/profile.yaml` (프로그램 이름, 기준 크기, 번역 영역 · 축소, 지시문, 판정 위치 · 값)
- [x] `tests/test_config_store.py`: 기본값, 빠진 필수 항목, 모르는 항목, 범위, 오류 여러 개, 새 프로필 추가, 실제 두 파일 읽기
- 대상: **AC-01-1 ~ 3, AC-02-1 ~ 3**, BR-U1-01 ~ 07

### Step 3: 모델 호출 · 결과 해석 보완
- [x] `model_client.py`, `parsing.py`, `dialogue.py` 고침 (위 표), `screen_translator/handlers/registry.py` (`HandlerRegistry`)
- [x] `tests/test_model_client.py`, `tests/test_parsing.py`, `tests/test_dialogue.py` 에 추가: 응답 전 · 도중 멈추는 가짜 서버에서 마감 안에 끝남, 그 뒤 요청 정상, `close()`, 줄바꿈 든 JSON, 둘 다 빔 · 하나만 빔
- 대상: **AC-04-4**, BR-U1-40, 41, 44, 47, PU1-R1, R2, P6, NFR-U1-04, 10

### Step 4: 대기 칸 · 서버 복구 · 번역 작업
- [x] `screen_translator/pipeline/jobs.py` (작업 · 결과 자료형), `slots.py` (`JobSlots`), `server_gate.py` (`ServerGate`), `worker.py` (`TranslationWorker`), `screen_translator/display/messages.py` (`DisplayQueue`, 표시 상태)
- [x] `tests/fakes.py` 에 `FakeClock`, `tests/test_slots.py`, `tests/test_server_gate.py`, `tests/test_worker.py`: 버리는 규칙과 순서 (기능 설계의 순서 예시), 재요청 1회, 오류별 결과, 5초 · 30초 확인, 끊긴 동안 작업 유지, 외부 서버는 확인 안 함
- 대상: **AC-04-2, AC-04-3**, BR-U1-30 ~ 34, 42 ~ 48, PU1-R2, R3, R5, NFR-U1-05

### Step 5: 화면 캡처
- [x] `screen_translator/capture/source.py` (`Frame`, `FrameSource`), `window_finder.py`, `window_capturer.py`, `supervisor.py` (창 찾기, 끊김 감지, 다시 시작)
- [x] `tests/fakes.py` 에 `FakeFrameSource`, `tests/test_capture.py`: 최신 1장만 보관, 같은 화면을 다시 주지 않음, 깨우기, 기준 크기로 맞추기, 제목 줄 자르기 계산, 3초 끊김 · 간격 늘리기, 최소화
- 대상: **AC-03-1**, BR-U1-60 ~ 62, 67 ~ 69, PU1-R4, P1, P3, NFR-U1-03

### Step 6: 수동 번역 흐름
- [x] `screen_translator/pipeline/capture_stage.py` (`CaptureStage`: 수동 요청 처리, 화면 1장 처리의 뼈대, 녹화용 연결 지점), `pipeline.py` (`TranslationPipeline`: 스레드 시작 · 정지)
- [x] `tests/test_capture_stage.py`, `tests/test_pipeline.py`: 단축키 → 작업, 창이 없을 때, 번역 영역만 전달, 가짜로 전체 흐름 1회, 멈춘 서버가 있어도 3초 안에 정지
- 대상: **AC-03-2, AC-13-1**, BR-U1-14, 63, 64, PU1-R5, R7, P2, P5

### Step 7: 번역 창
- [x] `screen_translator/display/board.py` (`DisplayBoard`: 줄 · 상태 줄 규칙), `window.py` (`TranslationWindow`), `window_state.py` (`WindowStateStore`)
- [x] 창 요소마다 바뀌지 않는 `objectName` 을 붙임 (자동화 친화 규칙의 `data-testid` 대신)
- [x] `tests/test_display_board.py`, `tests/test_window_state.py`, `tests/test_window.py` (화면 없이 그리는 Qt 모드): 줄 추가 · 바꾸기 · 실패 줄, 상태 우선순위, 외부 서버 표시, 깨진 위치 파일, 화면 밖 위치, 긴 대사에서 최신 줄이 다 보임
- 대상: **AC-05-1 ~ 4**, BR-U1-49 ~ 59, PU1-P8, SE1

### Step 8: 단축키 · 로그 · 한 번만 실행
- [x] `screen_translator/control/hotkeys.py` (`HotkeyManager`), `control/service.py` (`ControlService`), `screen_translator/logs.py` (`ErrorLog`), `screen_translator/single_instance.py`
- [x] `tests/test_hotkeys.py` (키 이름 해석, 등록 실패 알림), `tests/test_logs.py` (파일 교체, 이어지는 오류 묶기, 키 가리기, 쓸 수 없는 폴더), `tests/test_single_instance.py`
- 대상: **AC-13-1**, BR-U1-08, 35, 46, 65, PU1-R6, R8, SE2 ~ SE4, NFR-U1-15 ~ 17

### Step 9: 앱 실행
- [x] `screen_translator/app.py` (`AppBootstrap`), `main.py`: `--profile`, 시작 · 종료 순서, 외부 서버 알림
- [x] `tests/test_app.py`: 프로필 없음 · 형식 오류의 안내와 종료 코드, 종료 단계 중 하나가 실패해도 나머지 진행
- [x] 게임 없이 실행 확인: 창이 뜨고 "게임 창을 찾는 중", 모델 준비, 닫으면 3초 안에 종료
- 대상: **AC-01-1, AC-01-3**, BR-U1 흐름 1, PU1-R7, NFR-U1-14

### Step 10: 실제 게임 확인 (사용자와 함께) 🔸
- [x] 게임을 켜고 `F9` 로 대사 5개 이상 번역: 화자 · 번역 표시, 게임 포커스 유지, 글자 크기 · 위치
- [x] 게임 최소화 → 복원, 게임 종료 → 재실행, Ollama 종료 → 재실행 뒤 저절로 이어지는지. 창 모드는 가능하면 확인
- [x] 발견한 문제를 고치고 결과를 code-summary.md 에 기록
- 대상: **AC-03-1, AC-04-3, AC-05-1 ~ 3, AC-13-1**, NFR-U1-06 ~ 11, 13, 25 ~ 27

## 단계 2: 녹화

### Step 11: 녹화 도구
- [x] `tools/record.py`, `tools/recording/writer.py`, `tools/recording/reader.py`
- [x] `tests/test_recording.py`: 저장 → 다시 읽기가 같음, 바뀌지 않은 화면은 시각만, 넘친 화면 수, 디스크 부족 때 녹화만 멈춤, 종료 때 남은 화면 저장
- 대상: AC-07-7 준비, BR-U1-70 ~ 73, NFR-U1-18, 23, 24, PU1-P7

### Step 12: 화면 판정 (시작값) 과 재생 시험 도구
- [x] `screen_translator/recognition/evidence.py`, `change_detector.py`, `classifier.py`, `CaptureStage` 에 자동 번역 연결
- [x] `tools/replay.py`: 녹화 → 앱과 같은 처리 → 완료 기준 4개 집계
- [x] `tests/test_evidence.py`, `tests/test_change_detector.py`, `tests/test_classifier.py`, `tests/test_replay.py`: 합성 화면, 앞 아이콘이 남은 화면, 오토 모드, 같은 대사 반복, 실패 뒤 재등장, 수동과 섞임. `test/data/` · `test/data_4k/` 이미지가 있으면 판정 확인 (없으면 건너뜀)
- 대상: **AC-07-1 ~ 3, AC-07-7**, BR-U1-10 ~ 22, 36, 76, NFR-U1-02, 20, 21, PU1-P2, P4, T1 ~ T3

### Step 13: 녹화 (사용자) 🔸
> 보류 (2026-12-22 사용자 결정): Step 13 ~ 16 은 녹화가 가능해지면 이어 감. 그동안 Step 17 과 U2 를 먼저 진행. Step 16 이 끝나면 README · code-summary 를 한 번 더 고침

- [ ] 조정용: 일반 진행, 빠른 넘기기, 오토 모드, 화자 없는 대사, 메뉴 여닫기, 한두 글자 대사, 대사 없는 화면 이동. 상황마다 `--note` 를 적어 1회 이상
- [ ] 확인용: 위 상황을 섞어 이어서 플레이한 것 1회 이상, 대사 50개 이상. 규칙을 조정할 때는 보지 않음
- Step 10 이 끝난 뒤 시작. 자세한 실행 방법은 그때 안내
- 대상: BR-U1-74, 77

첫 조정용 녹화 `20261222-235304`의 정답과 시작·완료 화면을 만들고 대사 경계를 사용자에게 확인받았다. 일반 대사, 백로그 열기·닫기, 수첩 메뉴 전환이 담겼다. 백로그를 별도의 비대사 구간으로 표시하고, 닫은 직후 복원된 대사는 직전과 같은 대사로 표시했다. 현재 규칙에서는 백로그 표시 중 요청이 0건이었고, 열기 직전과 닫은 직후에 같은 대사를 다시 요청한 경우가 1건씩 있었다.

빠른 넘기기 `20261223-000555`와 게임 오토 모드 `20261223-000734`의 정답 초안을 만들었다. 빠른 넘기기는 약 38.4초에 시작하며, 앞부분에 처음부터 떠 있던 대사는 한 건으로 세었다. 현재 규칙을 초안으로 재생한 결과 빠른 넘기기에서 대사 25건 중 19건을 놓쳤고, 오토 모드 녹화는 대사 4건 모두 요청했다. 두 녹화 모두 중복, 비대사, 완료 전 요청은 0건이었다. 한 프레임만 보이는 대사의 완성 여부를 포함해 경계 확인이 남았다.

## 단계 3: 자동 인식

### Step 14: 정답 초안
- [ ] 녹화마다 정답 파일 초안 작성 (`confirmed_by_user: false`). 확인하기 쉽게 대사마다 시작 · 완료 화면을 모은 그림을 함께 만듦 (`data/recordings/` 안에만)
- 대상: BR-U1-72, 75

### Step 15: 정답 확인 (사용자) 🔸
- [ ] 사용자가 정답을 확인하고 `confirmed_by_user: true` 로 바꿈
- 대상: BR-U1-75

### Step 16: 판정 규칙 조정 · 자동 번역 켜기 🔸
- [ ] 조정용 녹화로 규칙 · 값을 고쳐 완료 기준 4개가 모두 0건 → 확인용 녹화에서도 0건인지 확인 (아니면 그 녹화를 조정용으로 옮기고 새 녹화를 요청)
- [ ] 바뀐 규칙 · 값을 `business-rules.md` 에 반영하고 사용자 확인을 받음
- [ ] `auto.enabled` 기본값을 켜짐으로 바꾸고, 실제 게임에서 자동 번역 확인 (사용자)
- 대상: **AC-07-1 ~ 3, AC-07-7**, BR-U1-10 ~ 22, 76, 77, NFR-U1-01

조정용 녹화로 발견한 백로그 전후 중복을 줄였고, 사용자가 승인한 완성 화면 두 장 기준을 재생 시험에 반영했다. 직전 대사의 진행 아이콘이 남아 새 대사의 앞부분만 요청하는 경우도 회귀 시험에 추가해 수정했다. 일반 진행은 확인된 정답으로, 빠른 넘기기와 게임 오토 모드는 정답 초안으로 재생 검사를 진행했다. 확인용 녹화와 기본값 변경은 보류한다.

## 마무리

### Step 17: 문서 · 전체 점검
- [x] `README.md`: 실행 방법, 설정, 전제 (테두리 없는 창, 마우스 조작, HDR 미확인), GPU 의 모델 비우기, 녹화 방법, U1 상태
- [x] `aidlc-docs/construction/core-pipeline/code/code-summary.md`: 만든 · 고친 파일, 시험 결과, 계획과 달라진 점, 실제 게임 확인 결과
- [x] 전체 시험 실행, 새 가상 환경에 `requirements.txt` 만으로 설치해 실행되는지 확인, 사본 파일 (`*_new.*` 등) 이 없는지, 라이브러리를 정해진 파일에서만 쓰는지 확인
- 대상: **AC-01-4**, BR-U1-66, NFR-U1-09, 19, 22

## 이 stage 에서 하지 않는 확인

| 항목 | 확인하는 곳 |
| --- | --- |
| 3시간 연속 실행과 메모리 (NFR-U1-12) | Build and Test |
| 3초 이내 90% (AC-07-4) | U3 끝, Performance Validation |
| 게임 FPS 80% (AC-07-6) | Performance Validation |

## 스토리 추적

| 스토리 | AC → Step | 완료 |
| --- | --- | --- |
| US-01 게임 프로필 선택 | AC-01-1 → 2, 9 / AC-01-2 → 2 / AC-01-3 → 2, 9 / AC-01-4 → 1, 17 | [x] |
| US-02 설정 파일 (U1 분) | AC-02-1 ~ 3 → 2 | [x] |
| US-03 화면 캡처 | AC-03-1 → 5, 10 / AC-03-2 → 6 | [x] |
| US-04 VLM 번역 · 결과 검증 (U1 분) | AC-04-2 → 4 / AC-04-3 → 4, 10 / AC-04-4 → 3 | [x] |
| US-05 번역 창 | AC-05-1 ~ 3 → 7, 10 / AC-05-4 → 7 | [x] |
| US-07 자동 번역 (U1 분) | AC-07-1 ~ 3 → 12, 16 / AC-07-7 → 11, 12, 16 | [ ] |
| US-13 다시 번역 (U1 분) | AC-13-1 → 6, 8, 10 | [x] |

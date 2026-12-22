# 논리 컴포넌트 (Logical Components) - U1 core-pipeline

외부 인프라 (메시지 브로커, 캐시 서버 등) 는 없다. 한 프로세스 안의 스레드 · 대기 칸 · 큐로 만든다.
파일 위치는 제안이며 Code Generation 계획에서 확정한다. 패턴 ID 는 `nfr-design-patterns.md`.

## 스레드와 전달 통로

| 스레드 | 하는 일 | 받는 통로 |
| --- | --- | --- |
| UI (메인) | 번역 창, 50ms 마다 표시 큐 처리 | 표시 큐 |
| 화면 수신 (캡처 라이브러리가 만듦) | 받은 화면을 기준 크기로 줄여 보관 | - |
| 캡처 | 판정, 작업 만들기, 창 찾기, 캡처 다시 시작 | 최신 화면 1칸, 수동 요청, 번역 실패 알림 |
| 번역 | 서버 상태 확인 · 준비 · 번역 | 대기 칸 2개 |
| 단축키 | Windows 메시지 받기 (`RegisterHotKey` 는 등록한 스레드로만 알림이 옴) | - |
| 녹화 저장 (녹화 도구만) | PNG · 기록 쓰기 | 저장 대기열 20장 |

```text
게임 창 -> [화면 수신] -> 최신 화면 1칸 -> [캡처] -> 대기 칸 (수동 1, 자동 1) -> [번역] -> 표시 큐 -> [UI]
                                             ^                                  |
[단축키] -- 수동 요청 -----------------------+<------- 실패한 대사 번호 --------+
```

## 컴포넌트

### 앱 (`screen_translator/`)

| 컴포넌트 | 위치 (제안) | 책임 | 패턴 |
| --- | --- | --- | --- |
| `ConfigStore` (C01) | `config/store.py` | 설정 · 프로필 읽기, 기본값, 오류 모아 알리기 | BR-U1-01 ~ 07 |
| `SecretResolver` | `config/secrets.py` (U0) | 키 찾기 | PU1-SE2 |
| `FrameSource` (Protocol) | `capture/source.py` | 캡처의 공통 인터페이스: 다음 새 화면 기다리기, 최근 화면, 깨우기, 시작 · 정지 | PU1-P1, P2 |
| `WindowCapturer` (C02) | `capture/window_capturer.py` | `windows-capture` 사용. 테두리 · 커서 끄기, 창 모드의 제목 줄 자르기, 기준 크기로 줄이기, 최신 1장 보관 | PU1-P1 ~ P3 |
| `WindowFinder` | `capture/window_finder.py` | `ctypes` 로 프로그램 이름 → 창 핸들, 최소화 여부, 게임 화면 영역 | BR-U1-61, 67 |
| `CaptureSupervisor` | `capture/supervisor.py` | 창 찾기 → 캡처 시작 → 끊김 감지 → 다시 시작. 상태 계산은 시계를 받는 함수 | PU1-R4 |
| `ScreenEvidenceReader` | `recognition/evidence.py` | 화면에서 아이콘 · `AUTO` · 글자 읽기 | PU1-P4, BR-U1-10, 11 |
| `ChangeDetector` (C03) | `recognition/change_detector.py` | 대사 번호, 다 나타남 판정, 마지막 대사 | BR-U1-12, 15 ~ 22 |
| `ScreenClassifier` (C04) | `recognition/classifier.py` | 대사 화면 여부 | BR-U1-13 |
| `DialogueHandler` (C05), `HandlerRegistry` | `handlers/` (U0) | 자르기 · 요청 · 해석. 지시문은 프로필에서 받도록 바꿈 | PU1-P5 |
| `OpenAICompatibleClient` (C08) | `translation/model_client.py` (U0) | 요청 전체 마감, 연결 닫기 (`close`), 닫힌 뒤 새 연결 | PU1-R1, R7 |
| `JobSlots` | `pipeline/slots.py` | 수동 1칸 + 자동 1칸. 넣기 (버려진 작업을 돌려줌), 꺼내기 (수동 먼저), 닫기. 잠금 1개 | E4, BR-U1-30 ~ 33 |
| `CaptureStage` | `pipeline/capture_stage.py` | 화면 1장 처리, 수동 요청 처리, 실패 알림 반영. 녹화 도구가 화면 · 단축키를 함께 받을 수 있는 연결 지점 (`observers`) | PU1-P2, T1, R5 |
| `ServerGate` | `pipeline/server_gate.py` | 준비 중 · 준비됨 · 끊김 상태와 다음에 할 일 계산 | PU1-R3 |
| `TranslationWorker` | `pipeline/worker.py` | 작업 1건 처리 (재요청 1회 포함), 결과 전달, 소요 시간 · 오류 로그 | PU1-R2, R5 |
| `TranslationPipeline` (S1) | `pipeline/pipeline.py` | 캡처 · 번역 스레드 시작과 정지 | PU1-R7 |
| `DisplayQueue` | `display/messages.py` | 표시 요청 넣기 · 꺼내기 (`queue.Queue`) | PU1-P8 |
| `DisplayBoard` | `display/board.py` | 줄 목록 · 상태 줄 우선순위 계산 (Qt 없음). U5 오버레이도 사용 | PU1-T1, BR-U1-50 ~ 57 |
| `TranslationWindow` (C12) | `display/window.py` | PySide6 로 그리기. 모니터별 배율, 포커스를 뺏지 않고 띄우기, 외부 서버 표시 | PU1-P8, SE1, BR-U1-58 |
| `WindowStateStore` | `display/window_state.py` | 창 위치 · 크기 JSON. 임시 파일에 쓴 뒤 바꿔 넣어 도중에 꺼져도 깨지지 않게 함 | NFR-U1-25 |
| `HotkeyManager` (C13) | `control/hotkeys.py` | 전용 스레드에서 등록 · 메시지 받기 · 해제 | PU1-SE4, BR-U1-65 |
| `ControlService` (S2) | `control/service.py` | 단축키 → 수동 번역 요청 | BR-U1-35 |
| `ErrorLog` | `logs.py` | `logging` 파일 교체 (5MB x 5), 이어지는 같은 오류 묶기, 키 가리기 | PU1-R5, R6, SE2, SE3 |
| `SingleInstance` | `single_instance.py` | 이미 실행 중인지 확인 | PU1-R8 |
| `AppBootstrap` (S4) | `app.py`, 진입점 `main.py` | 구성 · 시작 · 종료 순서 | PU1-R7 |

### 녹화 · 재생 도구 (`tools/`)

| 컴포넌트 | 위치 (제안) | 책임 | 패턴 |
| --- | --- | --- | --- |
| 녹화 도구 | `tools/record.py` | `python tools/record.py --profile sdr2 --note "오토 모드"`. 앱을 그대로 띄우고 `CaptureStage` 의 연결 지점에 `RecordingWriter` 를 붙임. 창을 닫으면 끝나고 시간 · 용량 · 빠진 화면 수를 알림. `--note` 는 꼭 적어야 함 | Q3 A, BR-U1-70 ~ 74 |
| `RecordingWriter` | `tools/recording/writer.py` | 저장 스레드, 대기열 20장, 영역 PNG · 전체 화면 JPEG · 기록 JSON Lines, 디스크 여유 확인 | PU1-P7, SE5 |
| `RecordingReader` | `tools/recording/reader.py` | 녹화를 저장된 시각 그대로 `Frame` 으로 돌려줌 | PU1-T3 |
| 재생 시험 도구 | `tools/replay.py` | 녹화 → `CaptureStage` 의 화면 1장 처리 → 완료 기준 4개 집계 | BR-U1-76 |

## 라이브러리 경계 (NFR-U1-22)

| 라이브러리 | 쓰는 파일 |
| --- | --- |
| `windows-capture` | `capture/window_capturer.py` 만 |
| `PySide6` | `display/window.py`, `app.py` (이벤트 루프) 만 |
| `ctypes` (Windows 기능) | `capture/window_finder.py`, `control/hotkeys.py`, `single_instance.py` 만 |
| `openai`, `httpx2` | `translation/model_client.py` 만 |
| `cv2`, `numpy` | `capture/`, `recognition/`, 화면을 Pillow 로 바꾸는 `CaptureStage` |

- 바꿔 끼우기: `dxcam` 으로 바꾸면 `FrameSource` 구현만 추가. U5 오버레이는 `DisplayBoard` 를 쓰는 창만 추가
- Windows 전용 모듈은 그 파일 안에서만 불러와, 나머지는 게임 · 창 없이 시험할 수 있음

## 의존 방향

```text
main.py -> app -> pipeline -> recognition, handlers, translation
               -> capture, control, display, config, logs
tools/record.py, tools/replay.py -> screen_translator   (반대 방향은 없음)
```

- `pipeline` 은 `FrameSource` · `ModelClient` 인터페이스와 `DisplayQueue` 만 알고, 캡처 라이브러리와 Qt 는 모른다
- 순환 의존 없음

## 시험 구성 (NFR-U1-20, 21)

| 대상 | 방법 |
| --- | --- |
| `ScreenEvidenceReader`, `ScreenClassifier` | 작은 합성 이미지. `test/data/`, `test/data_4k/` 이미지가 있으면 함께 확인하고 없으면 건너뜀 |
| `ChangeDetector` | 근거 (아이콘 · 글자) 목록을 차례로 넣음: 나타나는 중, 앞 아이콘이 남음, 오토 모드, 같은 대사 반복, 실패 뒤 재등장 |
| `JobSlots` | 버리는 규칙, 꺼내는 순서, 닫은 뒤 깨어나기 |
| `CaptureStage` | `FakeFrameSource`: 같은 화면을 두 번 판정하지 않음, 창이 없을 때의 단축키 |
| `ServerGate`, `CaptureSupervisor` | `FakeClock` 으로 5초 · 30초 · 3초 경계 |
| `TranslationWorker` | `FakeModelClient` (U0): 재요청 1회, 오류별 결과, 끊긴 동안 작업 유지 |
| `OpenAICompatibleClient` | 응답 도중 멈추는 로컬 가짜 서버: 마감 시간 안에 끝남, 다음 요청 정상 |
| `DisplayBoard` | 줄 바꾸기, 실패 줄, 상태 줄 우선순위 |
| `ConfigStore`, `WindowStateStore`, `ErrorLog` | 임시 폴더: 오류 모으기, 깨진 파일, 파일 교체, 키 가리기 |
| 녹화 재생 | 녹화 자료가 있을 때만 실행 |
| 캡처 · 단축키 · 창 | 자동 시험 없음. 게임을 켜고 확인하는 수동 절차 (Build and Test) |

- 가짜는 `tests/fakes.py` 에 추가: `FakeFrameSource`, `FakeClock`

## 기타 파일

| 파일 | 내용 |
| --- | --- |
| `requirements.txt` | `windows-capture`, `numpy`, `opencv-python`, `PySide6-Essentials` 를 `==` 로 추가 |
| `config/settings.yaml`, `profiles/sdr2/profile.yaml` | domain-entities.md 1장의 항목 |
| `README.md` | 실행 방법, 전제 (테두리 없는 창, 색 설정), GPU 의 모델을 비우는 방법 `ollama stop gemma4:26b` (Q4 A) |

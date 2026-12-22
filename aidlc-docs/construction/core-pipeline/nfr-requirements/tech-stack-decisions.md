# 기술 스택 결정 (Tech Stack Decisions) - U1 core-pipeline

U0 의 결정 (Python 3.12, `.venv`, `openai` SDK, Pillow, PyYAML, pytest, Ollama 설정, `gemma4:26b`) 은 그대로 쓰고, 여기에는 U1 에서 더하는 것만 적습니다.
버전은 2026-12-22 에 PyPI 에서 본 최신판입니다. Code Generation 에서 설치 · 시험한 버전을 `requirements.txt` 에 `==` 로 고정합니다.

## 결정 표

| 영역 | 결정 | 선택 근거 | 고려한 다른 안 |
| --- | --- | --- | --- |
| 게임 화면 모드 | 테두리 없는 창 | Q1 C. 실제 사용 모드이고 캡처 확인됨. 게임 위에 다른 창을 띄울 수 있어 U5 오버레이에도 맞음 | 전체 화면 전용 모드 (확인 안 함) |
| 화면 캡처 | `windows-capture` 2.0.1 (Windows Graphics Capture), 창 핸들로 지정 | Q3 A. 게임 위에 겹친 창이 섞이지 않고, U5 의 오버레이 글자도 캡처되지 않음. 간격 지정 · 테두리 끄기 동작 확인 | `dxcam` 0.3.0 (모니터 캡처, 동작 확인됨. `windows-capture` 에 문제가 생기면 C02 안에서 교체) |
| 게임 창 찾기 | Windows 기능을 표준 라이브러리 `ctypes` 로 호출. 프로그램 파일 이름으로 찾음 | 창 제목 부분 일치는 다른 창을 잡을 수 있음 | 라이브러리의 창 이름 찾기, `psutil` · `pywin32` (의존성 추가) |
| 화면 판정 계산 | `numpy` 2.5.5 + `opencv-python` 5.1.0.95 | `windows-capture` 가 이미 필요로 하는 라이브러리라 늘어나는 것이 없음. 줄이기 + 판정 13.3ms | Pillow 만 사용 (84ms, 0.1초 주기를 따라가기 어려움) |
| 번역 이미지 자르기 · 회전 · PNG | Pillow (U0 코드 그대로) | U0 에서 품질 · 속도를 확인한 경로를 유지 | OpenCV 로 통일 (모델에 가는 그림이 달라짐) |
| 번역 창 | `PySide6-Essentials` 6.12.1 | Q4 A. 모니터별 배율, 줄바꿈, 항상 위, 포커스를 뺏지 않는 창을 지원. U5 의 투명 · 클릭 통과 창에도 사용 | tkinter (Q4 B), 전체 `PySide6` (안 쓰는 부가 기능까지 설치) |
| 전역 단축키 | Windows `RegisterHotKey` 를 `ctypes` 로 호출 | Q5 A. 게임 중 6 / 6 확인, 겹치는 키는 등록 실패로 알 수 있음, 다른 키 입력을 보지 않음 | `pynput` (Q5 B), `keyboard` (2020년 뒤로 새 버전 없음) |
| 스레드 · 큐 | 표준 라이브러리 `threading`, `queue` | Application Design Q1 A | 별도 프로세스, asyncio |
| UI 로 전달 | 표시 큐를 UI 스레드가 꺼내 씀 | BR-U1-59. 번역 흐름이 Qt 를 알지 못해 U5 에서 바꾸기 쉬움 | 번역 흐름에서 Qt 신호를 직접 사용 |
| 오류 로그 | 표준 라이브러리 `logging` (크기별 파일 교체) | N8. 의존성 없음 | 별도 로그 라이브러리 |
| 창 위치 저장 | JSON 파일 (`data/window_state.json`) | 프로그램만 읽고 씀. 사용자가 편집하는 YAML 과 나눔 | `settings.yaml` 에 덮어쓰기 (주석이 사라질 수 있음) |
| 녹화 형식 | PNG 파일 (Pillow, 압축 1단계) + 기록은 JSON Lines, 전체 화면은 1280x720 JPEG 1초 1장 | Q6 A. 손실 없음. 도중에 꺼져도 그때까지의 자료를 쓸 수 있음 | JPEG 95 (Q6 B), WebP 무손실 (167ms, 느림), 동영상 (손실 또는 별도 도구) |
| 녹화 정답 | YAML 파일 | 사용자가 직접 보고 고침 | JSON |

## `requirements.txt` 에 더할 것

| 라이브러리 | 쓰는 곳 |
| --- | --- |
| `windows-capture` | C02 |
| `numpy`, `opencv-python` | C02 (크기 맞추기), C03, C04 |
| `PySide6-Essentials` | C12 |

- 지금 `.venv` 에 `numpy` 가 설치되어 있지만 `requirements.txt` 에는 없음. 이번에 목록에 넣어 맞춤
- 라이선스: `windows-capture` MIT, `numpy` BSD 계열, `PySide6-Essentials` LGPL-3.0. 소스를 공개하고 실행 파일로 묶어 배포하지 않으므로 (NFR-08) 목록에 적는 것으로 충분하다고 봄. `opencv-python` 은 설치할 때 확인

## 나중에 정할 것

| 항목 | 정하는 곳 |
| --- | --- |
| 캡처 라이브러리의 화면 전달 방식 (계속 받기) 과 "1회 캡처" 의 연결 | 정함: NFR Design PU1-P1, P2 |
| 스레드 종료 순서, 모델 준비 중 작업 처리 | 정함: NFR Design PU1-R7, R3 |
| 오버레이 창 구현 | U5 |

## 사용자가 할 일

- 없음. 라이브러리는 Code Generation 에서 `.venv` 에 설치

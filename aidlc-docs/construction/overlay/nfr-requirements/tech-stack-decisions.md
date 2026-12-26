# 기술 선택 (Tech Stack Decisions) - U5 overlay

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 언어·앱 모델 | 기존 Python 단일 프로세스 | 현재 main.py와 모든 U1–U4 흐름에 연결된 실행 형태를 유지한다. |
| UI | 기존 PySide6 / Qt 표시 뷰 | C12의 기존 UI 스레드, DisplayQueue, DisplayBoard 상태를 공유한다. 별도 렌더링 서비스나 브라우저 런타임이 필요하지 않다. |
| 게임 창 식별·기하 | 기존 Windows API 래퍼와 창 탐색 경계 확장 | screen_translator/capture/window_finder.py가 이미 게임 프로세스 창과 클라이언트 영역을 제공한다. OS 호출을 기존 경계에 모은다. |
| 게임 영상 수집 | 기존 windows-capture와 FrameSource | 현재 캡처 대상·대기열·변화 감지를 유지하고, overlay 좌표 추적을 위해 별도 전체 화면 캡처를 시작하지 않는다. |
| 자막 위치·보호 영역 | 기존 프로필 비율 좌표와 Qt 논리 좌표 변환 | SDR2 화면별 영역은 profiles/sdr2/profile.yaml에 있고, 공통 표시 계산은 게임 이름·고정 좌표를 알 필요가 없다. |
| 번역 결과·저장 | 기존 DisplayQueue, DisplayBoard, TranslationOutcome, SQLite 기록·캐시 | 결과를 중복 생성하거나 U3 기록 형식을 이행할 근거가 없다. |
| 새 런타임 패키지 | 추가하지 않음 | 저장소의 PySide6, windows-capture, NumPy, OpenCV, Pillow로 창·영상·UI 통합이 가능하다. 오버레이 전용 외부 라이브러리를 도입할 요구가 없다. |
| 서버·이미지 전송 | 기존 ModelClient와 설정을 유지 | overlay 렌더링은 이미 만들어진 결과만 소비한다. 주소·인증 정보·전송 범위를 추가하지 않는다. |
| 검증 | 기존 pytest와 Qt offscreen 테스트 경로 | 순수 좌표·상태 로직을 게임/모델 없이 검증하고, OS 캡처 격리와 FPS는 수동 플레이 검증으로 분리한다. |

기술 스택 추가 승인은 필요하지 않다. 실제 전체 화면 호환성과 캡처 격리 방식은 코드 변경만으로 증명하지 않고, 지원 모드의 게임 플레이 검증에서 판정한다.

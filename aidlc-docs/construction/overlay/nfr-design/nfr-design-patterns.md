# NFR 설계 패턴 - U5 overlay

## 범위와 실행 모델

오버레이는 C12의 두 번째 출력 경로다. Python 단일 프로세스, 한 SDR2 게임 대상, 초당 10회 캡처와 기존 PySide6 UI 스레드를 유지한다. DisplayQueue가 50ms마다 소비되는 기존 이벤트 루프에서 결과·설정·창 상태를 적용한다. 레이아웃·포커스만 바뀌면 UI를 갱신하고 캡처 또는 모델 번역을 다시 시작하지 않는다.

## 패턴

| ID | 패턴 | 동작 |
| --- | --- | --- |
| PN-U5-01 | 이벤트 기반 표시 | UI 스레드가 기존 DisplayQueue를 읽는다. 실제 번역·설정·창 상태 메시지가 바뀔 때 필요한 뷰만 새로 그린다. idle 때 별도의 고빈도 캡처와 애니메이션 타이머를 만들지 않는다. |
| PN-U5-02 | 현재 대상·대사 게이트 | 현재 캡처 세대와 대사 ID를 표시 판단에 함께 사용한다. 게임 창 교체·캡처 재시작 때 세대를 바꾸고 이전 세대의 결과를 자막에서 제외한다. UI 전환 자체가 새 번역을 만들지 않는다. |
| PN-U5-03 | 게임 창 기준 좌표 | 프로세스 이름으로 찾은 현재 게임 HWND의 클라이언트 영역, 모니터·DPI와 프로필 비율을 바탕으로 자막의 실제 위치를 다시 계산한다. 창 최소화·포커스 이탈 때 자막 HWND를 감춘다. |
| PN-U5-04 | 입력 비활성 최상위 창 | 오버레이 최상위 QWidget에 Qt WindowTransparentForInput과 WindowDoesNotAcceptFocus를 설정하고, 기존 TranslationWindow의 WA_ShowWithoutActivating 동작을 따른다. 입력은 Qt 위젯에서 따로 처리하지 않는다. |
| PN-U5-05 | 화면 캡처 자기 혼입 차단 | 게임 HWND 캡처 경로를 우선 검증한다. 모니터 캡처 경로에는 오버레이 최상위 창의 캡처 제외 속성을 설정하고, 이후 FrameSource가 받은 실제 화면에 오버레이 글자가 없는지 확인한다. 설정 실패나 프레임 검증 불가 시 자막을 감추고 기존 별도 창에 결과를 보여 준다. |
| PN-U5-06 | 안전한 별도 창 전환 | 비지원 전체 화면·창 분실·캡처 격리 실패·뷰 예외를 같은 모드 선택 상태에 전달한다. 자막을 숨기고 기존 별도 창에 오류 원인을 표시한다. 복귀 때는 새로 관찰한 대사만 자막 후보로 삼는다. |
| PN-U5-07 | 배치와 가림 검사 | 게임 클라이언트 기준 Qt 논리 좌표로 배치한다. 모니터나 배율이 바뀌면 좌표 변환, 줄바꿈과 보호 영역 회피를 다시 계산한다. 전체 내용을 안전하게 배치할 수 없으면 별도 창에서 읽는다. 위치 오차는 보호 영역을 피한 뒤 결정된 예상 위치와 실제 위치의 차이를 비교한다. 두 위치는 같은 좌표계에서 비교하며 가로·세로 오차는 각각 해당 클라이언트 치수의 1% 이내여야 한다. |
| PN-U5-08 | 경계별 반복 시험 | 고정 입력으로 배치·줄바꿈·보호 영역과 상태 전이·지연 결과 필터링을 확인한다. 실제 SDR2에서 입력과 포커스, 실제 캡처 프레임의 자막 혼입, 100%·125%·150%·200% 배율과 모니터 이동, 각 30분 FPS 및 VRAM·안정성을 확인한다. 확인하지 않은 캡처·창 모드·배율 조합은 검증 대기로 기록한다. |

## F9 표시 예외

- 같은 캡처 대상과 같은 미판별 화면임이 확인된 F9 결과만 별도 창과 오버레이 모두에 표시한다. 화면 일치를 확인할 수 없으면 별도 창에만 표시한다. (NFR-U5-01)
- 일반 대사 F9 요청 대기 중에만 이전 자막을 옅게 표시한다. 요청 완료나 화면 이탈 시 대기 표시를 내린다. 늦은 결과가 현재 자막을 갱신할 수 없는 조건은 그대로 적용한다. (NFR-U5-14)

## 캡처 제외의 Windows 조건

Windows의 SetWindowDisplayAffinity에 WDA_EXCLUDEFROMCAPTURE 값을 줄 수 있다. Microsoft 문서는 이 값을 Windows 10 version 2004에서 지원하며 DWM이 데스크톱을 합성할 때 동작한다고 설명한다. OS API의 성공 반환만을 프레임 분리의 증거로 삼지 않는다. 실제 FrameSource 프레임을 확인해야 한다. 이는 보안 경계가 아니다.

Qt의 WindowTransparentForInput은 해당 창을 표시 전용으로 취급해 입력 이벤트가 아래 창으로 통과하도록 요청한다. WindowDoesNotAcceptFocus와 기존 WA_ShowWithoutActivating을 함께 적용한다. 최종 검증은 게임에 실제 클릭·키 입력을 보내 수행한다.

## 문서 참조

- [Qt for Python Qt window flags](https://doc.qt.io/qtforpython-6.10/PySide6/QtCore/Qt.html)
- [Microsoft SetWindowDisplayAffinity](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity)

## NFR ↔ pattern ↔ component 추적

| NFR | Pattern | Logical component |
| --- | --- | --- |
| NFR-U5-01 | PN-U5-01, PN-U5-03 | C02 / FrameSource |
| NFR-U5-02 | PN-U5-01, PN-U5-02 | OverlayModeController, OverlaySurface, DisplayQueue |
| NFR-U5-03 | PN-U5-03, PN-U5-07 | GameWindowTracker, OverlaySurface |
| NFR-U5-04 | PN-U5-01, PN-U5-08 | OverlaySurface, C02 / CaptureSupervisor |
| NFR-U5-05 | PN-U5-01, PN-U5-05 | CaptureIsolationGuard, C02 / FrameSource |
| NFR-U5-10 | PN-U5-04, PN-U5-08 | OverlaySurface, DisplayQueue |
| NFR-U5-11 | PN-U5-03, PN-U5-07, PN-U5-08 | GameWindowTracker, SubtitleLayout |
| NFR-U5-12 | PN-U5-07, PN-U5-08 | SubtitleLayout, OverlaySurface |
| NFR-U5-13 | PN-U5-01, PN-U5-02 | OverlayModeController, ConfigStore |
| NFR-U5-14 | PN-U5-02, PN-U5-06 | OverlayModeController, CaptureSupervisor |
| NFR-U5-20 | PN-U5-06 | CaptureIsolationGuard, CaptureSupervisor |
| NFR-U5-21 | PN-U5-03, PN-U5-04 | GameWindowTracker, OverlaySurface |
| NFR-U5-22 | PN-U5-05, PN-U5-06 | GameWindowTracker, CaptureIsolationGuard |
| NFR-U5-23 | PN-U5-06, PN-U5-08 | OverlaySurface, CaptureIsolationGuard |
| NFR-U5-30 | PN-U5-05, PN-U5-08 | CaptureIsolationGuard, DisplayQueue |
| NFR-U5-31 | PN-U5-02 | OverlayModeController, DisplayQueue |
| NFR-U5-32 | PN-U5-05, PN-U5-08 | CaptureIsolationGuard, CaptureSupervisor |
| NFR-U5-40 | PN-U5-07, PN-U5-08 | SubtitleLayout, ConfigStore |
| NFR-U5-41 | PN-U5-03, PN-U5-07 | GameWindowTracker, SubtitleLayout |
| NFR-U5-42 | PN-U5-02 | OverlayModeController, ConfigStore, DisplayBoard |
| NFR-U5-43 | PN-U5-06, PN-U5-08 | OverlayModeController, DisplayQueue |

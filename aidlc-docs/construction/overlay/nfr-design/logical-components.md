# 논리 컴포넌트 - U5 overlay

| 컴포넌트 | 책임·입력 | 출력·실패 처리 | 연결 NFR |
| --- | --- | --- | --- |
| OverlayModeController | DisplayQueue의 DisplayBoard 결과·OptionsUpdate와 현재 화면 ID, 최신 대상 상태를 받는다. 표시 경로 선택과 이전 세대 결과 검사를 UI 스레드에서 수행한다. | 현재 대사와 허용된 F9 결과·대기 표시를 OverlaySurface에 전달한다. 별도 창 모드·정보 화면이면 TranslationWindow를 유지한다. 설정 오류에서는 이전 유효 설정을 쓴다. | NFR-U5-01, NFR-U5-02, NFR-U5-10, NFR-U5-13, NFR-U5-14, NFR-U5-31, NFR-U5-42 |
| GameWindowTracker | 기존 WindowFinder의 프로세스 매칭을 확장해 HWND, 클라이언트 화면 좌표, 최소화·포커스·DPI와 대상 세대를 제공한다. UI 주기 안에서 최신 값을 갱신한다. | 창 상태 변경 이벤트에 좌표·가시 상태를 보낸다. 창을 못 찾으면 OverlayModeController에 호환 오류를 보낸다. | NFR-U5-03, NFR-U5-11, NFR-U5-21, NFR-U5-22, NFR-U5-41 |
| SubtitleLayout | 자막 문자열·화자·원문, 사용자 값과 클라이언트 기하, SDR2 프로필의 보호 영역을 입력받는다. | 배율에 맞춘 실제 사각형과 줄바꿈을 반환한다. 모든 텍스트가 보호 영역과 클라이언트 안에 놓이지 않으면 실패를 반환한다. | NFR-U5-11, NFR-U5-12, NFR-U5-40, NFR-U5-41 |
| OverlaySurface | SubtitleLayout 결과를 투명한 Qt top-level QWidget에 표시한다. 입력을 소비하지 않고 포커스를 받지 않는다. | 번역 결과·기하 변경 때만 갱신하고, hide/show/paint 실패를 호출자에게 알린다. 창을 다시 만들 때 현재 대상 세대를 확인한다. | NFR-U5-02, NFR-U5-03, NFR-U5-04, NFR-U5-10, NFR-U5-12, NFR-U5-21, NFR-U5-23 |
| CaptureIsolationGuard | 캡처 종류, overlay HWND의 캡처 제외 요청 결과, FrameSource 최근 화면을 검사한다. | 캡처된 화면이 격리되었음을 확인한 때만 자막 표시를 허용한다. 혼입·확인 실패 때 hide와 별도 창 전환을 요청한다. | NFR-U5-05, NFR-U5-20, NFR-U5-22, NFR-U5-23, NFR-U5-30, NFR-U5-32 |
| ConfigStore 확장 | 기존 display 설정과 같은 방식으로 overlay mode, 가로 중심·하단 여백 비율, 글자 크기·배경 불투명도를 읽고 검증한다. | 유효한 설정 변경만 DisplayQueue의 OptionsUpdate로 보낸다. 잘못된 전체 묶음은 기존 유효값을 유지하고 설정 오류를 알린다. | NFR-U5-13, NFR-U5-40, NFR-U5-41, NFR-U5-42 |
| 기존 C02 / FrameSource / CaptureSupervisor | 현재 HWND 또는 모니터의 프레임을 기존 단일 프레임 슬롯에 제공하며 재연결·대기 상태를 알린다. | 캡처 주기와 번역 입력을 유지한다. 새 화면·대상 세대가 바뀌면 이전 OverlaySurface 결과를 무효화한다. | NFR-U5-01, NFR-U5-04, NFR-U5-05, NFR-U5-14, NFR-U5-20, NFR-U5-23, NFR-U5-32 |
| 기존 C12 / DisplayQueue / DisplayBoard | 번역 결과, 상태, 줄 수와 원문 토글을 공유한다. | 정보 화면·이력·자세한 오류는 별도 창에서 읽게 한다. 모드 전환은 결과를 다시 번역하거나 저장하지 않는다. | NFR-U5-02, NFR-U5-10, NFR-U5-13, NFR-U5-14, NFR-U5-30, NFR-U5-31, NFR-U5-42, NFR-U5-43 |

## 데이터 흐름

1. CaptureSupervisor가 현재 Frame과 대상 세대를 표시 파이프라인에 전달한다.
2. 기존 번역 파이프라인이 결과를 DisplayQueue에 넣는다.
3. OverlayModeController가 현재 대사 ID·대상 세대·표시 모드를 비교한다.
4. overlay 모드이고 캡처 격리 검증이 통과하면 현재 대사, 동일 미판별 화면에 대한 F9 결과 또는 유효한 F9 대기 표시를 SubtitleLayout에 전달한다. SubtitleLayout은 현재 모니터 배율에 따라 게임 클라이언트 좌표에서 배치를 계산한다.
5. OverlaySurface를 갱신한다. 입력은 대상 게임으로 통과한다.
6. 창 상태나 캡처 안전성에 문제가 생기면 자막을 숨기고 TranslationWindow에 원인을 남긴다.

UI와 설정 변경을 모두 기존 표시 큐로 전달해 QTimer와 설정 감시 작업자가 서로 QWidget을 직접 호출하지 않게 한다.

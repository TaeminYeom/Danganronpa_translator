# 논리 컴포넌트 (Logical Components) - U4 menu-item-screens

| 파일 | 하는 일 | 새로 / 고침 |
| --- | --- | --- |
| `config/models.py`, `store.py` | `ColorMark`, `PanelSpec`, 프로필의 `panels`, `generation.panel_max_tokens` | 고침 |
| `recognition/panels.py` | `PanelReader` (알아보기, 글자 모양), `PanelDetector` (안정 · 마지막 요청 · 번호) | 새로 |
| `recognition/shape.py` | 정보 화면의 같은 글자 판정 (칸별) | 고침 |
| `handlers/panel.py` | `PanelHandler` (메뉴 · 아이템 · 증거품), `UnknownHandler` | 새로 |
| `handlers/registry.py`, `dialogue.py`, `parsing.py` | 처리기 찾기, 앞부분 돌려주기, 결과의 화면 종류 | 고침 |
| `pipeline/capture_stage.py` | 정보 화면 → 대사 순서의 판정, `F9` 의 순서 | 고침 |
| `pipeline/translate_job.py`, `jobs.py`, `last_dialogue.py`, `worker.py` | 화면 종류별 처리기 · 캐시 · 최대 출력, 기록의 종류 | 고침 |
| `display/board.py` | 화자 줄 없는 줄 | 고침 |
| `storage/records.py`, `text_files.py`, `tools/show_records.py` | 응답 시간을 대사와 정보 화면으로 나눔, 텍스트 기록의 종류 | 고침 |
| `app.py` | 새 정의 연결, 저장하면 바로 적용 | 고침 |
| `tools/check_screens.py` | 저장된 화면이 맞게 가려지는지, 자리의 색, 번역 미리 보기 | 새로 |

- C04 ScreenClassifier 의 "종류 판별" 은 두 곳이 나눠 맡는다: 등록한 화면은 `PanelReader`, 대사는 `ScreenClassifier`. 모르는 화면은 `UnknownHandler` 가 모델에 묻는다
- 스레드는 늘지 않는다. 판정은 캡처 스레드, 요청은 번역 스레드
- `recognition/` · `handlers/` 는 지금처럼 스레드 · 표시 · 저장을 모른다

## NFR 대응

| NFR | 패턴 · 확인 방법 |
| --- | --- |
| NFR-U4-01, 11, 12 | PU4-P2, `check_screens --translate` |
| NFR-U4-02 | PU4-P1, 시간 시험 |
| NFR-U4-03, 13 | PU4-P2, R2, 실제 모델 확인과 `check_glossary --translate` |
| NFR-U4-04 | PU4-C1, C2, U3 의 캐시 |
| NFR-U4-10 | PU4-T1, `check_screens` |
| NFR-U4-20 ~ 24 | PU4-R1, R2, C2, T1, `check_screens` |

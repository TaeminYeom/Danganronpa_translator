# Code Generation 계획 - U4 menu-item-screens

> **이 계획이 U4 Code Generation 의 유일한 기준 (single source of truth) 이다.** 위에서부터 실행하고 마칠 때마다 `[x]` 로 바꾼다. 계획에 없는 코드는 만들지 않는다.

## Unit 맥락

| 항목 | 내용 |
| --- | --- |
| 프로젝트 유형 | Brownfield (시험 683개 통과 · 1개 건너뜀), workspace 루트 `d:\repo\translate_danganronpa` |
| 구현 스토리 · AC | US-19 (AC-19-1, 2), US-20 (AC-20-1, 2) |
| 따르는 설계 | BR-U4-01 ~ 50, NFR-U4-01 ~ 24, PU4-xx |
| 의존 | U1 의 캡처 · 대사 판정, U2 의 용어집, U3 의 캐시 · 기록 · 재번역 |
| 제공 인터페이스 | `PanelSpec`, `PanelHandler`, `UnknownHandler` (U6 이 씀) |
| 소유 데이터 | 없음. 기록과 캐시는 U3 의 표를 그대로 씀 |

## 기존 파일 처리

- `logical-components.md` 의 "고침" 파일은 그 자리에서 고친다. U1 ~ U3 의 규칙을 확인하는 시험은 지우지 않는다. 규칙이 바뀐 것 (없는 종류를 대사로 번역) 만 고친다
- `config/settings.yaml` 과 `profiles/sdr2/profile.yaml` 에는 항목을 더하기만 한다. `glossary.yaml` 과 비밀 파일은 건드리지 않는다

## 사용자가 함께해야 하는 곳

- Step 8: 게임에서 아이템 · 증거품 · 다른 메뉴 화면을 찍어 정의를 더하고, 자동 번역이 실제로 되는지 확인

---

### Step 1: 설정 · 프로필
- [x] `config/models.py`, `store.py`: `ColorMark`, `PanelSpec`, `panels`, `panel_max_tokens` 와 검증
- [x] 시험: 정의 읽기, 겹친 이름, 빠진 항목 · 틀린 색의 위치가 오류에 나옴, 정의가 없는 프로필
- 대상: BR-U4-05, 06, 37

### Step 2: 정보 화면 판정
- [x] `recognition/shape.py` (칸별 비교), `recognition/panels.py`
- [x] 시험: 알아보기, 순서, 안정, 새 화면 없이 안정, 이동, 다시 열기, 실패 뒤 다시 요청, 글자 하나 차이, 시간
- 대상: BR-U4-01, 02, 11 ~ 14, 17, 40, 50, NFR-U4-02

### Step 3: 처리기
- [x] `handlers/panel.py`, `registry.py`, `dialogue.py`, `parsing.py`
- [x] 시험: 앞부분이 대사와 글자까지 같음, 종류별 지시, `note`, 화자를 버림, 모르는 종류, 읽을 글자 없음
- 대상: AC-19-2, BR-U4-23 ~ 26, 30 ~ 33, 35

### Step 4: 캡처 쪽 연결
- [x] `pipeline/jobs.py`, `last_dialogue.py`, `capture_stage.py`
- [x] 시험: 자동 번역의 순서, 닫고 같은 대사로 돌아옴, `F9` 의 네 갈래, 자동이 꺼졌을 때, 판정 값 바꾸기, 버려진 작업
- 대상: AC-19-1, AC-20-1, BR-U4-03, 04, 10, 15, 16, 20 ~ 23

### Step 5: 번역 쪽 연결
- [x] `pipeline/translate_job.py`, `worker.py`, `app.py`
- [x] 시험: 캐시 저장 · 재사용 · 정의 바뀜, 모르는 화면은 저장 안 함, 문맥 · 후보에 안 들어감, 최대 출력, 재번역 루프 · 수동 재번역, 정의가 없어진 작업, 기록의 종류, U3 의 캐시 조건 값이 그대로
- 대상: AC-20-2, BR-U4-27, 34 ~ 37, 42, 43, PU4-C2, R1, NFR-U4-24

### Step 6: 표시 · 기록
- [x] `display/board.py`, `storage/records.py`, `text_files.py`, `tools/show_records.py`
- [x] 시험: 화자 줄이 없음, 같은 줄 바꾸기, 새 줄, 실패, 응답 시간을 나눔, 텍스트 기록
- [x] 앱 전체 흐름 시험 (가짜 캡처): 대사 → 메뉴 → 선택 이동 → 대사
- 대상: AC-19-2, BR-U4-24, 40, 41, 43, 44

### Step 7: 프로필 · 확인 도구 · 실제 모델 · 문서
- [x] `profiles/sdr2/profile.yaml`: 메인 메뉴, 도움말, 수첩 통신부의 정의. `config/settings.yaml` 의 항목과 설명
- [x] `tools/check_screens.py` 와 시험. `manifest.yaml` 에 화면 이름 (`screen`) 을 더함
- [x] 실제 모델로 NFR-U4-01, 03, 10 ~ 13 확인
- [x] `code-summary.md`, `README.md`, 앞 산출물 (components.md 등) 과 달라진 점 맞춤
- 대상: NFR-U4-01, 03, 10 ~ 13, 21, 23

### Step 8: 게임에서 확인 (사용자)
- [x] 수첩 첫 화면 · 교칙 · 지도 · 미획득 선물 화면을 등록하고 통신부 샘플을 추가함. 저장 화면 51장의 판별과 로컬 모델 번역 검사 39건 통과
- [x] 실제 게임에서 `F8`로 자동 번역이 동작하는 것을 사용자 확인
- [ ] 획득한 선물의 상세, 언령 목록, 아직 등록하지 않은 수첩 메뉴와 저장 화면을 확보해 판별과 번역을 확인
- [x] 실제 게임에서 메뉴 선택을 옮기면 자동 번역이 갱신되는 것을 사용자 확인
- [x] 메인 메뉴와 교칙 화면에서 배경이나 그림만 움직일 때 번역이 반복되지 않고 문구가 바뀌면 갱신되는 것을 사용자 확인
- 이어서 U1 녹화를 진행하고, 남은 화면이 플레이 중 열리면 U4 검증용으로 캡처한다.
- 대상: AC-19-1, AC-20-1

# Code Generation 계획 - U3 control-storage

> **이 계획이 U3 Code Generation 의 유일한 기준 (single source of truth) 이다.** Part 2 는 아래 Step 을 순서대로 실행하고, 마칠 때마다 체크박스를 `[x]` 로 바꾼다. 계획에 없는 코드는 만들지 않는다.

## Unit 맥락

| 항목 | 내용 |
| --- | --- |
| 프로젝트 유형 | Brownfield (U0 ~ U2 코드 있음, 시험 537개 통과 · 1개 건너뜀), workspace 루트 `d:\repo\translate_danganronpa` |
| 구현 스토리 · AC | US-02 (AC-02-4), US-06 (AC-06-3, 4), US-07 (AC-07-4 ~ 6 확인), US-11 (AC-11-3), US-12, US-13 (AC-13-1 재확인, AC-13-2, 3), US-14 (AC-14-1 저장, AC-14-2), US-15, US-16, US-17, US-18 |
| 따르는 설계 | functional-design/ (BR-U3-01 ~ 109), nfr-requirements/ (NFR-U3-01 ~ 62), nfr-design/ (PU3-xx, logical-components.md) |
| 다른 unit 의존 | U1 의 캡처 · 번역 스레드 · 번역 창 · 단축키, U2 의 용어집 · 문맥 · 후보 · 결과 처리 |
| 제공 인터페이스 | `TranslationStore`, `QualityReviewer`, `RuntimeConfig`, 확장된 번역 창 (U4 · U5 가 씀) |
| 소유 데이터 | `data/translations.db` (`records`, `cache`, `candidates`), `data/records/`, `data/candidates/` |
| 경계 | 일반 대사만. 화면 종류 판별은 U4, 오버레이는 U5 |

## 기존 파일 처리 (brownfield)

| 파일 | 처리 |
| --- | --- |
| `screen_translator/app.py`, `pipeline/` (`worker`, `capture_stage`, `slots`, `server_gate`, `jobs`, `pipeline`), `capture/` (`supervisor`, `window_capturer`), `control/`, `display/` (`board`, `messages`, `window`), `config/` (`models`, `store`), `handlers/` (`dialogue`, `prompt`), `logs.py` | 고침 |
| 위 파일의 시험 | 새 동작에 맞게 고치고 덧붙임. U1 · U2 의 규칙을 확인하는 시험은 지우지 않음 |
| `config/settings.yaml` | 단축키 3개와 설명을 더함. 이미 적힌 값은 바꾸지 않음 |
| `profiles/sdr2/profile.yaml` | 이름 띠 · 이름 줄의 위치를 더함 |
| `profiles/sdr2/glossary.yaml`, 비밀 파일 | 건드리지 않음 |
| `tools/record.py`, `tools/replay.py`, `tools/recording/` | 동작이 그대로인지 시험으로 확인. 앱 구성을 함께 쓰므로 맞춰야 하는 곳만 고침 |
| `requirements.txt` | 바꾸지 않음 |

## 사용자가 함께해야 하는 곳

| 곳 | 할 일 |
| --- | --- |
| Step 12 의 마지막 확인 | 게임을 켜고 `F8`, `F9`, `Shift+F9`, `F10` 을 한 번씩 눌러 봄 (약 5분). 지금 어려우면 뒤로 미룰 수 있음 |
| Step 14 | 프롤로그 ~ 챕터 1 플레이. U1 의 녹화 · 조정 (U1 Step 13 ~ 16) 뒤에 함 |

---

### Step 1: 자료형 · 설정 항목
- [x] `config/models.py`, `store.py`: `toggle_auto` · `toggle_source` · `improve` 단축키, 단축키 겹침 검사, `speaker_box` · `speaker_line`, 파일 하나만 다시 읽기
- [x] `config/runtime.py` (`RuntimeConfig`), `storage/records.py` (저장 자료형), `pipeline/jobs.py` (수동 재번역, 대사 화면 여부, 줄 번호, 캐시 · 재번역 정보)
- [x] 시험: 기본값, 겹치는 단축키, 이름 위치가 없을 때, `RuntimeConfig` 를 글로 출력해도 키가 없음
- 대상: **AC-12-3**, BR-U3-01, 70, 78, 80, PU3-R5, SE1

### Step 2: 대사 모양
- [x] `recognition/shape.py`: 화면 형태, 대사 · 이름 모양 뽑기, 압축, 비교
- [x] 저장된 화면으로 소설형의 이름 줄 위치와 기준을 정하고 `profile.yaml` 에 적음. 측정 결과를 `business-rules.md` 2장의 표에 채움
- [x] 시험: 저장된 화면 42장 (같은 대사 · 다른 대사 · 잡음), 같은 글자에 다른 이름, 짧은 대사
- 대상: **AC-16-3**, BR-U3-10 ~ 12, 28, PU3-C1, T2

### Step 3: 저장소
- [x] `storage/store.py` (`TranslationStore`): 열기 · 검사 · 형식 번호, 한 번에 저장, 캐시 조회 · 바꾸기, 번역 조건 비교, 후보 중복 빼기, 통계, 실패한 저장 다시 쓰기
- [x] `storage/text_files.py`: 날짜별 기록, 후보 파일, 다시 만들기
- [x] 시험: `logical-components.md` 시험 구성의 저장 · 캐시 · 번역 조건 줄, 20,000개 조회 0.15초, 1건 저장 50ms, 만든 후보 파일이 용어집 형식 검사를 통과함
- 대상: **AC-14-1, 2, AC-15-1 ~ 4, AC-16-2, 4**, BR-U3-13, 14, 21 ~ 23, 27, 40 ~ 45, 50 ~ 55, 81, 90 ~ 93, PU3-R1 ~ R4, P1, NFR-U3-02, 03, 53, 61

### Step 4: 평가 · 재번역 요청
- [x] `review/prompts.py`, `review/reviewer.py`, `handlers/prompt.py` · `dialogue.py` 에 앞부분 뒤에 붙일 글 받기
- [x] 시험: 규칙 4개의 경계값, 가짜 모델의 통과 · 실패 · 이상한 응답, 첫 번째 · 두 번째 요청 글, 길이 한도, 앞부분이 번역 요청과 글자까지 같음
- 대상: **AC-17-1, 2**, BR-U3-61 ~ 63, 66, 102, 103, 109, PU3-R6, P3, C2, A3, NFR-U3-12, 21

### Step 5: 번역 1건의 처리
- [x] `pipeline/translate_job.py`: 캐시 → 요청 (용어집 · 문맥) → 버려짐 확인 → 재번역 루프 → 결과 처리. `pipeline/last_dialogue.py`: 수동 재번역의 대상
- [x] `pipeline/worker.py`: 위 처리를 부르고 표시 → 저장 순서로 이어 줌, 같은 용어집으로 모델 준비
- [x] 시험: 캐시에 있으면 모델 호출 0번, `F9` 는 항상 호출, 저장하지 않는 경우, 재번역 횟수와 형식 오류 재요청, 수동 재번역 (성공 · 실패 · 바뀐 것 없음 · 대상 없음), 저장이 실패해도 표시됨
- 대상: **AC-08-1, AC-09-1, 2, AC-11-1, AC-13-1, 3, AC-16-1, AC-17-2, 3**, BR-U3-20, 24 ~ 26, 30 ~ 33, 60, 64 ~ 69, 94, 100 ~ 108, PU3-P2, A1, C3

### Step 6: 번역 창
- [x] `display/messages.py`, `board.py`, `window.py`: 줄 번호로 바꾸기, 새 상태와 순서, 자동 번역 표시, 원문 전환, 표시 옵션 · 외부 서버 표시 바꾸기
- [x] 시험: 상태 순서, 원문 전환, 줄 수를 늘리고 줄이기, 지워진 줄, 포커스를 빼앗지 않음
- 대상: **AC-12-1, AC-13-2**, BR-U3-06, 07, 33, 72, 90, 104, 105, PU3-A2, NFR-U3-62

### Step 7: 자동 번역 켜기 · 끄기와 단축키
- [x] `pipeline/capture_stage.py`, `slots.py`: 실행 중에 켜고 끄기, 대기 중인 자동 작업 비우기, `F9` 때 대사 화면 판정, 수동 재번역 요청
- [x] `control/hotkeys.py`, `service.py`: 동작 4개, 동작별 다시 등록, 실패하면 이전 키로 되돌리기
- [x] 시험: 꺼져 있을 때 판정 · 모델 호출 없음, 켜면 떠 있는 대사부터, 마지막 대사는 다시 요청하지 않음, 등록 실패
- 대상: **AC-12-1, 2, AC-13-1**, BR-U3-02 ~ 05, 32, 77, 107, PU3-P5, NFR-U3-05

### Step 8: 설정 즉시 적용
- [x] `config/reload.py`: 파일 감시, 파일별 검사, 새 묶음 만들기, 바뀐 항목 찾기
- [x] 받는 쪽: `worker.py` · `server_gate.py` (서버 · 용어집 · 문맥 수), `capture_stage.py` · `supervisor.py` · `window_capturer.py` (대상 · 주기 · 판정 값), `logs.py` (새 키 가림)
- [x] 시험: `logical-components.md` 시험 구성의 설정 줄, 진행 중인 번역은 이전 설정으로 끝남, 외부 전환 때 표시가 먼저, 준비 요청 건너뛰기
- 대상: **AC-02-4, AC-06-4, AC-11-3**, BR-U3-34, 52, 70 ~ 77, 82 ~ 85, PU3-R5, P4, SE2, NFR-U3-06, 32, 60

### Step 9: 앱 연결 · 전체 흐름 시험
- [x] `app.py`, `pipeline/pipeline.py`: 시작 (용어집 · DB · 안내 문구), 감시 스레드, 종료 순서. `config/settings.yaml` 의 항목과 설명
- [x] 시험: 가짜 캡처 · 가짜 모델로 번역 → 저장 → 다시 실행 → 캐시에서 표시, 가짜 키가 어느 파일에도 없음, 종료 시간, 녹화 · 재생 도구가 그대로 동작
- 대상: **AC-06-3, 4, AC-16-2**, BR-U3-34, 71, 80, 85, 91, PU3-R7, SE1, SE3, NFR-U3-31, 33, 40, 42, 43, 50, 52

### Step 10: 기록 확인 명령
- [x] `tools/show_records.py`: 비율 · 중앙값 · 최대, `--since`, `--rebuild-text`
- [x] 시험: 빼는 것 (캐시, 서버 대기, 실패), 기록 없음, 앱이 켜져 있을 때 다시 만들기 거절
- 대상: **AC-15-2**, BR-U3-43, 44, NFR-U3-07

### Step 11: 번역 품질 확인 명령
- [x] `tools/check_review.py`, `test/data_4k/bad_translations.yaml` (측정에 쓴 틀린 번역 10개)
- [x] 시험: 가짜 모델로 합격 · 미달 · 서버 꺼짐
- 대상: NFR-U3-20 ~ 23, 51, PU3-T4

### Step 12: 실제 모델 · 실행 확인
- [x] `check_review.py` 를 실제 모델로 실행해 NFR-U3-20 ~ 23 확인. 미달이면 문구를 조정하고, 그래도 안 되면 결과를 알리고 기준을 사용자와 정함
- [x] 재번역 루프를 켠 시간 (NFR-U3-04), 저장된 번역의 표시 시간 (NFR-U3-01) 측정
- [x] `check_glossary.py --translate` 로 U2 의 품질이 그대로인지 확인
- [x] 게임 없이 앱을 실행해 설정 · 용어집을 고쳤을 때 2초 안에 적용되는지 확인. 확인에 쓴 설정은 원래대로 돌려놓음
- [ ] **(사용자)** 게임을 켠 상태에서 단축키 4개 확인
- 대상: **AC-02-4, AC-13-1 ~ 3, AC-16-1, AC-17-2**, NFR-U3-01, 04, 06

### Step 13: 문서 · 전체 점검
- [x] `README.md`: 단축키, 기록 · 후보 보는 방법, 설정 즉시 적용, 재번역, 명령, U2 · U3 상태
- [x] `aidlc-docs/construction/control-storage/code/code-summary.md`
- [x] 전체 시험, 사본 파일 · 새 라이브러리 · 의존 방향 점검
- 대상: NFR-U3-50, 52

### Step 14: 플레이 확인 (U1 의 녹화 · 조정 뒤)
- [ ] 캐시 기준값을 녹화 자료로 다시 확인
- [ ] **(사용자)** 자동 번역으로 프롤로그 ~ 챕터 1 플레이. NFR 요구사항 9장의 항목 측정
- [ ] 발견한 문제 정리, 사용자의 번역 품질 판단 → U3 완료 승인
- 대상: **AC-07-4 ~ 6, AC-16-1, AC-18-1, 2**, BR-U3-95, NFR-U3-07, 11, NFR-U2-05

---

## 스토리 추적

| 스토리 | Step | 완료 |
| --- | --- | --- |
| US-02 설정 즉시 적용 (AC-02-4) | 8, 12 | [x] |
| US-06 서버 전환 (AC-06-3, 4) | 1, 8, 9 | [x] |
| US-07 성능 확인 (AC-07-4 ~ 6) | 14 | [ ] |
| US-08, 09, 11 용어집 · 문맥 연결 (AC-11-3 포함) | 5, 8, 9 | [x] |
| US-12 자동 번역 켜기 · 끄기 | 1, 6, 7, 12 | [ ] (게임 확인만 남음) |
| US-13 다시 번역 · 원문 보기 · 수동 재번역 | 5 ~ 7, 12 | [ ] (게임 확인만 남음) |
| US-14 후보 저장 | 3, 5 | [x] |
| US-15 번역 기록 | 3, 5, 10 | [x] |
| US-16 번역 캐시 | 2, 3, 5, 9, 12, 14 | [ ] (게임 확인만 남음) |
| US-17 재번역 루프 | 4, 5, 11, 12 | [x] |
| US-18 플레이 확인 | 14 | [ ] |

## 요구사항 추적 (Step 에 직접 적지 않은 것)

| 항목 | 다루는 곳 |
| --- | --- |
| NFR-U3-10 (지우지 않고 보관) | 삭제 기능을 만들지 않음 |
| NFR-U3-30 (강제 종료에도 깨지지 않음) | Step 3 의 저장 방식 (PU3-R1). NFR Design 에서 10번 확인함 |
| NFR-U3-41 (암호화하지 않음) | 만들 것 없음 |

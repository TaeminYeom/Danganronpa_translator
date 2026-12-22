# 코드 요약 (Code Summary) - U3 control-storage

번역 기록 · 캐시 · 후보 저장, 재번역 루프와 수동 재번역, 단축키 4개, 설정 즉시 적용을 만들고 U2 의 용어집 · 문맥을 앱에 연결했다. 게임을 켜야 하는 확인만 남았다 (6장).

## 1. 실제 모델 확인 (Step 12, 2026-12-22)

조건: `gemma4:26b`, 게임을 켜지 않음, 앱과 같은 코드

| 항목 | 결과 | 기준 |
| --- | --- | --- |
| 정상 번역 19개를 틀렸다고 함 | 0 (6번 재어 모두 0) | 1 이하 (NFR-U3-20) 합격 |
| 틀린 번역 10개를 찾음 | 9 (6번 모두 9) | 8 이상 (NFR-U3-20) 합격 |
| 틀린 번역 10개를 고침 | 10 (6번 모두 10) | 9 이상 (NFR-U3-22) 합격 |
| 정상 번역에 없는 내용을 더함 | 처음 1개 → 문구를 고친 뒤 3번 모두 0개 | 0 (NFR-U3-23) 합격 |
| 재번역 루프, 평가를 통과할 때 | 중앙값 1.18 ~ 1.27초 | 1.5초 (NFR-U3-04) 합격 |
| 재번역 루프, 한 번 다시 번역할 때 | 중앙값 2.13 ~ 2.33초 | 2.5초 (NFR-U3-04) 합격 |
| 저장된 번역의 표시 | 10번 모두 0.08 ~ 0.13초 | 0.5초 (NFR-U3-01) 합격 |
| 설정 저장 → 적용 | 글자 크기 0.64초, 문맥 1.00초, 오류 표시 0.94초, 용어집 1.01초 | 2초 (NFR-U3-06) 합격 |
| U2 의 번역 품질 | 40장의 화자, 용어 7번 모두 맞음. 중앙값 0.70초 | NFR-U2-20 합격 |

- 찾지 못한 틀린 번역은 늘 같은 것이다: "감시하는 건지 지켜보는 건지" 를 "감시하고 있는 게 틀림없어" 로 옮긴 것
- 저장된 번역의 표시와 설정 적용은 앱을 실행해 쟀다. 저장된 화면을 가짜 캡처로 보내고 실제 모델로 번역했다. 설정 파일은 임시 폴더의 사본을 썼다

### 수동 재번역의 문구를 고침 (NFR-U3-23)

원문이 `飼育委員` 뿐인데 용어집의 "초고교급 사육위원" 에 끌려 "초고교급" 을 덧붙였다. 같은 화면에서 번역 · 평가 요청을 섞어 8번씩 비교했다.

| 문구 | 덧붙인 횟수 |
| --- | --- |
| "틀린 곳이 없으면 그대로" 만 더함 | 4 / 8 |
| 번역을 구절마다 원문과 대조하게 함 + "틀린 곳이 없으면 그대로" (**적용**) | 0 / 8 |

- "원문에 없는 내용을 더하지 말 것" 을 더 자세히 쓰는 것만으로는 14번 가운데 14번 덧붙였다
- 같은 요청만 되풀이하면 결과가 늘 같아 차이가 드러나지 않는다. 문구를 다시 고칠 때는 다른 요청을 섞어 잴 것

## 2. 계획 · 설계와 달라진 점

| 항목 | 내용 |
| --- | --- |
| 캐시 색인 | 글자 픽셀 수에 더해 8 x 16 칸별 픽셀 수도 색인에 넣음. 비슷한 글자 수의 대사가 많을 때 저장이 94ms 까지 걸리던 것을 줄임 |
| 소설형의 비교 영역 | 글자 비교 영역의 왼쪽을 이름 줄 시작까지 넓힘 (`business-rules.md` 2장) |
| 텍스트 다시 만들기 | 내용이 달라지는 이전 파일은 `.bak<번호>` 로 남김. DB 를 새로 만든 적이 있으면 텍스트에만 남은 기록이 있을 수 있기 때문 |
| 상태 줄 | 창이 좁으면 단축키 안내를 빼고 "준비됨" 만 보임 |
| 다시 읽기 | 새 용어집을 읽지 못해 거절한 프로필은, 그 용어집을 고치면 저절로 다시 시도 |
| `tools/check_glossary.py` | 화면 읽기와 서버 연결을 함수로 나눔. `check_review.py` 가 함께 씀 |
| 고쳤는지 판정 (확인 도구) | 틀린 번역마다 고친 번역에 있어야 할 말을 `bad_translations.yaml` 에 적어 자동으로 가림. 없는 내용을 더했는지는 바뀐 번역을 보여 주고 사람이 판단 |

## 3. 만든 파일

| 파일 | 하는 일 |
| --- | --- |
| `screen_translator/config/runtime.py` | 실행 중에 쓰는 설정 묶음 (키는 글로 출력되지 않음) |
| `screen_translator/config/reload.py` | 설정 · 프로필 · 용어집 파일 감시와 즉시 적용 |
| `screen_translator/recognition/shape.py` | 대사 · 이름 모양 뽑기와 비교 |
| `screen_translator/storage/` | 저장 자료형, SQLite 저장소, 텍스트 파일 |
| `screen_translator/review/` | 평가 규칙, 모델 평가, 재번역 요청의 글 |
| `screen_translator/pipeline/translate_job.py` | 번역 1건의 처리: 캐시 → 요청 → 재번역 루프 → 결과 처리 |
| `screen_translator/pipeline/last_dialogue.py` | 수동 재번역의 대상 |
| `tools/show_records.py`, `tools/check_review.py` | 응답 시간 보기, 품질 확인 |
| `test/data_4k/bad_translations.yaml` | 정해 둔 틀린 번역 10개 |

## 4. 고친 파일

| 위치 | 바뀐 점 |
| --- | --- |
| `app.py`, `pipeline/pipeline.py` | 용어집 · DB 열기, 설정 감시 스레드, 바뀐 부분에만 알리기 |
| `pipeline/worker.py`, `server_gate.py`, `slots.py`, `jobs.py` | 표시 → 저장, 실행 중 서버 · 용어집 바꾸기, 자동 작업만 비우기 |
| `pipeline/capture_stage.py`, `recognition/change_detector.py`, `evidence.py` | 실행 중 켜기 · 끄기, `F9` 때 한 장으로 판정, 수동 재번역 요청 |
| `capture/supervisor.py`, `window_capturer.py` | 캡처 대상 · 주기 바꾸기 |
| `control/hotkeys.py`, `service.py` | 동작 4개, 바뀐 키만 다시 등록 |
| `display/messages.py`, `board.py`, `window.py` | 새 상태, 자동 번역 표시, 원문 전환, 줄 바꾸기 |
| `config/models.py`, `store.py`, `glossary/glossary.py`, `translation/context.py`, `handlers/`, `logs.py` | 새 설정 항목, 파일 하나만 읽기, 할 일 넣기, 새 키 가리기 |
| `config/settings.yaml`, `profiles/sdr2/profile.yaml`, `README.md` | 단축키 · 설명, 이름 위치, 사용 방법 |

- 새 라이브러리 없음, 사본 파일 없음. `storage` · `review` 는 스레드 · 표시 · 캡처를 불러오지 않음
- `profiles/sdr2/glossary.yaml` 과 비밀 파일은 건드리지 않음

## 5. 시험

전체 시험은 게임 · 모델 서버 없이 실행된다. 683개 통과, 1개 건너뜀 (U2 까지 537개)

| 파일 | 내용 |
| --- | --- |
| `test_store.py` | 저장 · 캐시 · 후보 · 통계, 깨진 DB, 잠긴 DB, 20,000개 속도 |
| `test_shape.py` | 저장된 화면 42장으로 같은 대사 · 다른 대사 · 잡음 |
| `test_review.py`, `test_translate_job.py` | 규칙의 경계값, 재번역 루프, 수동 재번역, 캐시를 쓰고 안 쓰는 경우 |
| `test_reload.py`, `test_runtime.py` | 바꾸기, 잘못된 값, 쓰는 도중, 잠깐 지워짐, 외부 서버의 키 |
| `test_full_flow.py` | 앱 전체: 번역 → 저장 → 다시 실행 → 캐시 표시, 키가 어느 파일에도 없음, 종료 시간 |
| `test_show_records.py`, `test_check_review.py` | 도구의 판정과 종료 코드 |
| `test_window.py`, `test_display_board.py`, `test_capture_stage.py` 등 | 새 동작을 더함 |

## 6. 남은 확인 (게임이 필요함)

| 할 일 | 계획 |
| --- | --- |
| 게임을 켠 상태에서 `F8`, `F9`, `Shift+F9`, `F10` 확인 | Step 12 마지막 항목 |
| 플레이 녹화 → 자동 번역 조정 | U1 Step 13 ~ 16 |
| 캐시 기준값을 녹화로 다시 확인, 프롤로그 ~ 챕터 1 플레이 | Step 14 |

# 도메인 엔티티 (Domain Entities) - U3 control-storage

**범위**: 번역 기록, 캐시, 저장된 후보, 통계, 번역 평가, 설정 변경, 자동 번역 상태
**근거 표기**: Q1 ~ Q6 · D1 ~ D21 = `aidlc-docs/construction/plans/control-storage-functional-design-plan.md`
**규칙**: `business-rules.md` (BR-U3-xx)

## 1. 번역 기록

| 엔티티 | 설명 |
| --- | --- |
| LogRecord | 끝난 번역 1건. 성공과 실패를 모두 남기고 "대사 없음" 은 남기지 않음 |

| 속성 | 뜻 |
| --- | --- |
| `finished_at` | 표시를 요청한 시각 |
| `profile`, `screen_type` | 프로필 이름, 화면 종류 (U3 에서는 `dialogue`) |
| `trigger` | 자동 · 수동 · 수동 재번역 |
| `status` | 성공, 또는 오류 종류 (U1 ErrorKind) |
| `speaker_source`, `speaker` | 화자 원문, 표시한 화자 |
| `source`, `translation` | 원문, 번역. 실패면 빈 값 |
| `elapsed_s` | 소요 시간. 자동 = 대사가 다 나타난 때부터, 수동 = 단축키를 누른 때부터 |
| `from_cache` | 저장된 번역을 씀 |
| `partial` | 대사가 나타나는 중에 누름 |
| `waited_recovery` | 서버가 꺼졌거나 준비 중이라 기다림 |
| `retry_count`, `review_reasons` | 재번역 루프가 다시 번역한 횟수와 이유 |
| `mismatches` | 용어집 불일치 목록 (원어, 용어집 표기) |
| `model`, `external` | 모델 이름, 외부 서버 여부. 서버 주소는 남기지 않음 |

## 2. 캐시

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| DialogueShape | 화면에서 뽑은 대사의 생김새. 같은 대사인지 비교하는 값 | `text` (대사 글자 모양), `speaker` (화자 이름 모양), `layout` (대사창형 · 소설형) |
| CacheEntry | 저장된 번역 1개 | `profile`, `shape`, `result` (모델이 준 화자 · 원문 · 번역), `basis`, `saved_at` |
| TranslationBasis | 그 번역을 만든 조건 | `model`, `request_id` (지시문 · 번역 영역 · 축소 비율이 같은지 확인하는 값), `terms` (원문에 나온 용어집의 원어 → 표기), `speech` (화자의 말투 설명) |

- `shape` 는 **번역에 보낸 그 화면** 에서 뽑음. 그래서 글자가 덜 나타난 화면이 저장되더라도 다 나타난 대사와 섞이지 않음
- `result` 의 화자는 용어집을 적용하기 전 값. 꺼낼 때 지금 용어집을 적용함
- 화면 이미지는 저장하지 않음. 글자의 위치만 흑백으로 남김

## 3. 후보 · 통계

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| StoredCandidate | 저장된 후보 | U2 의 Candidate + `profile`. 원문 (U2 BR-U2-07 의 비교 방법) 이 같으면 같은 후보 |
| LatencyStats | 응답 시간 요약. 자동 · 수동 따로 | `count`, `within_3s`, `ratio`, `median_s`, `max_s`, 뺀 건수 (캐시, 서버 대기) |

## 4. 번역 평가

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| ReviewVerdict | 번역 1개의 평가 결과 | `passed`, `reasons`, `checked_by` (규칙 · 모델) |

| 이유 | 찾는 쪽 |
| --- | --- |
| 용어집 표기와 다름 | 규칙 |
| 번역문에 가나 · 한자가 남음 | 규칙 |
| 번역이 원문과 같음 | 규칙 |
| 번역이 원문의 절반보다 짧음 (빠진 내용) | 규칙 |
| 오역 · 빠진 내용 · 어색한 문장 (모델이 쓴 짧은 설명) | 모델 |

## 5. 상태 · 설정

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| AutoState | 자동 번역이 켜져 있는지. 메모리에만 있음 | `enabled` |
| LastDialogue | 수동 재번역의 대상. 메모리에만 있음 | 최근 대사의 화면, 결과, 앞서 나온 번역들, 문맥 · 캐시에 넣었는지 |
| ConfigChange | 파일 하나를 다시 읽은 결과 | `file`, `changed` (바뀐 항목), `issues` (잘못된 항목). `issues` 가 있으면 적용하지 않음 |

### 설정 · 프로필에 더하는 항목

| 파일 | 항목 | 기본값 |
| --- | --- | --- |
| `settings.yaml` | `hotkeys.toggle_auto` | `F8` |
| `settings.yaml` | `hotkeys.toggle_source` | `F10` |
| `settings.yaml` | `hotkeys.improve` (수동 재번역) | `Shift+F9` |
| `profile.yaml` | `dialogue_screen.speaker_box`: 대사창형의 이름 띠 위치와 띠 색 비율 | 없음 (프로필에 적음) |
| `profile.yaml` | `dialogue_screen.speaker_line`: 소설형의 이름 줄 위치 | 없음 (프로필에 적음) |

- 두 이름 위치가 프로필에 없으면 캐시를 쓰지 않고 시작할 때 알림. 이름을 비교하지 못하면 다른 인물의 대사를 구분할 수 없기 때문

## 6. 데이터 위치

| 데이터 | 위치 | 비고 |
| --- | --- | --- |
| 기록 · 캐시 · 후보 원본 | `data/translations.db` (SQLite) | 기준이 되는 원본 |
| 기록 텍스트 | `data/records/<프로필>/<날짜>.txt` | 번역이 끝날 때마다 뒤에 덧붙임 |
| 후보 텍스트 | `data/candidates/<프로필>.yaml` | 새 후보가 나올 때마다 다시 씀 |

- `data/` 는 저장소에 올라가지 않음
- 텍스트 파일은 원본에서 다시 만들 수 있음

## 7. 관계

```text
TranslationJob --화면--> DialogueShape --비교--> CacheEntry
CacheEntry --> TranslationBasis --지금 용어집 · 모델과 비교--> 씀 / 새로 번역

TranslationOutcome + ProcessedResult (U2) --> LogRecord --> DB, 기록 텍스트
                                          \-> StoredCandidate --> DB, 후보 텍스트
LogRecord --*--> LatencyStats
```

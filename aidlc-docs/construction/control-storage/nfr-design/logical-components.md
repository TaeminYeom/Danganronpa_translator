# 논리 컴포넌트 (Logical Components) - U3 control-storage

외부 인프라는 없다. 새 스레드는 설정 감시 1개뿐이고, DB 는 파일 하나다.
파일 위치는 제안이며 Code Generation 계획에서 확정한다. 패턴 ID 는 `nfr-design-patterns.md`.

## 스레드

| 스레드 | U3 에서 더하는 일 |
| --- | --- |
| UI (메인) | 자동 번역 표시, 원문 보기, 새 상태, 표시 옵션 바꾸기 |
| 캡처 | 자동 번역 켜기 · 끄기, `F9` 때 대사 화면 판정, 캡처 · 판정 설정 바꾸기 |
| 번역 | 캐시 조회, 용어집 · 문맥, 평가 · 재번역, 결과 처리, 저장, 서버 · 용어집 바꾸기 |
| 단축키 | 동작 4개 |
| **설정 감시 (새로 추가)** | 0.5초마다 파일 확인, 읽기 · 검사, 새 묶음 만들기 |

- 스레드 사이에는 바꿀 수 없는 객체만 넘긴다. DB · 문맥 · 최근 대사는 번역 스레드만 바꾼다

## 컴포넌트

### 새로 만드는 것 (`screen_translator/`)

| 컴포넌트 | 위치 (제안) | 책임 | 패턴 |
| --- | --- | --- | --- |
| `TranslationStore` (C11) | `storage/store.py` | DB 열기 · 검사 · 형식 번호, 1건 저장, 캐시 조회 · 바꾸기, 후보 중복 빼기, 통계, 실패한 저장 다시 쓰기 | PU3-R1 ~ R3, P1, P2 |
| 저장 자료형 | `storage/records.py` | `LogRecord`, `CacheEntry`, `TranslationBasis`, `LatencyStats` | PU3-SE1 |
| 텍스트 파일 | `storage/text_files.py` | 날짜별 기록 덧붙이기, 후보 파일 다시 쓰기, DB 에서 다시 만들기 | PU3-R4 |
| `DialogueShape` · 뽑기 · 비교 | `recognition/shape.py` | 화면에서 대사 · 이름 모양과 화면 형태 뽑기, 압축, 같은지 판정 | PU3-P1, C1 |
| `QualityReviewer` (C09) | `review/reviewer.py` | 규칙 4개 → 모델 평가 → 통과 여부와 이유 | PU3-R6 |
| 평가 · 재번역 요청 | `review/prompts.py` | 고정된 앞부분 뒤에 붙일 글 만들기, 평가 응답 읽기, 길이 한도 | PU3-P3, C2, A3 |
| `ConfigReloader` (S3, C01 감시) | `config/reload.py` | 파일 감시, 파일별 검사, 새 묶음 만들기, 바뀐 항목 찾기 | PU3-R5 |
| `RuntimeConfig` | `config/runtime.py` | 설정 · 프로필 · 용어집 · 서버 연결 값을 담은 바꿀 수 없는 묶음. 키는 글로 출력되지 않게 함 | PU3-R5, SE1 |
| `LastDialogue` | `pipeline/last_dialogue.py` | 수동 재번역의 대상 | PU3-A1, C3 |

### 고치는 것

| 컴포넌트 | 바뀌는 점 |
| --- | --- |
| `App`, `launch` (S4) | 용어집 · DB 열기, 길이 검사, 외부 서버 안내 문구, 감시 스레드 시작 · 정지, 부품 연결 |
| `CaptureStage` | 자동 번역 상태를 실행 중에 바꿈, `F9` 때 대사 화면인지 판정, 수동 재번역 요청 받기 |
| `CaptureSupervisor`, `WindowCapturer` | 캡처 대상 · 주기 바꾸기 |
| `TranslationWorker` | 기능 설계 흐름 2 전체. 커지지 않도록 번역 1건의 처리는 `pipeline/translate_job.py` 로 나눔 |
| `JobSlots` | 자동 작업만 비우기 (`F8` 로 끌 때), 기다리는 작업이 있는지 보기 |
| `ServerGate` | 서버 · 모델이 바뀌면 처음 상태로, 필요하면 준비만 다시 |
| `TranslationJob`, `TranslationOutcome` | 종류에 "수동 재번역", 대사 화면 여부, 대상, 줄 번호, 캐시 · 재번역 정보 |
| `DialogueHandler`, `PromptBuilder` | 앞부분 뒤에 붙일 글을 받음 |
| `HotkeyManager` (C13), `ControlService` (S2) | 동작 4개, 동작별 다시 등록과 되돌리기 |
| `DisplayBoard`, `DisplayQueue`, `TranslationWindow` (C12) | 줄 번호, 새 상태 4개와 순서, 자동 번역 표시, 옵션 바꾸기 |
| `ConfigStore` (C01) | 단축키 3개, 겹침 검사, 이름 위치, 파일 하나만 다시 읽기 |

### 도구 (`tools/`)

| 명령 | 하는 일 | 필요한 것 |
| --- | --- | --- |
| `show_records.py --profile sdr2 [--since 날짜]` | 자동 · 수동 · 수동 재번역별 3초 이내 비율, 중앙값, 최대, 뺀 건수 | DB (읽기 전용, 앱을 켠 채로 써도 됨) |
| 위 명령 + `--rebuild-text` | 기록 · 후보 텍스트를 DB 에서 다시 만듦. 앱이 켜져 있으면 하지 않고 알림 | DB |
| `check_review.py --profile sdr2` | 평가와 수동 재번역의 품질을 기준과 비교 | 모델 서버, `test/data_4k/` 의 이미지 |

- 종료 코드는 U2 의 확인 도구와 같음: 0 문제없음, 1 기준 미달, 2 확인하지 못함

## DB 구성 (`data/translations.db`)

| 표 | 내용 | 찾는 기준 |
| --- | --- | --- |
| `records` | 번역 기록 (domain-entities.md 1장) | 프로필 + 시각 |
| `cache` | 대사 · 이름 모양, 번역 조건, 결과 | 프로필 + 화면 형태 + 판정 설정 + 글자 픽셀 수 |
| `candidates` | 후보 | 프로필 + 비교용 원문 (중복 불가) |

- 형식 번호는 SQLite 의 `user_version` 에 둔다. 앱보다 새 번호의 DB 는 고치지 않고, 저장 없이 번역하면서 알린다
- 불일치 목록, 재번역 이유, 번역 조건의 용어는 JSON 글로 넣는다

## 번역 1건의 순서 (번역 스레드)

```text
새 묶음 적용 -> 작업 꺼내기
  -> [자동] 모양 뽑기 -> store.find -> 조건 확인 -> 맞으면 결과로
  -> 요청 (용어집 · 문맥) -> 응답 해석 -> 버려짐 확인
  -> [루프 켜짐] reviewer
  -> ResultProcessor (화자 · 불일치 · 후보 · 문맥)
  -> 표시 큐 -> store.save -> 텍스트 파일 -> LastDialogue 바꾸기
```

수동 재번역은 모양 뽑기와 캐시 조회를 건너뛰고, 대상의 화면 · 앞선 번역으로 요청한다. 문맥은 그 대사 앞의 것만 넣는다.

## 의존 방향

```text
app -> 모든 부품
pipeline -> storage, review, recognition, handlers, glossary, translation, display.messages
review -> handlers.prompt, glossary, translation.model_client
storage -> recognition.shape, glossary (자료형), handlers.parsing
config.reload -> config.store, config.secrets, config.runtime, glossary.loader
tools -> storage, review, config
```

- `storage` 와 `review` 는 스레드 · 화면 표시 · 캡처를 모른다

## U2 가 넘긴 연결 (code-summary.md 5장)

| 연결할 것 | 맡는 곳 |
| --- | --- |
| 용어집 열기, 길이 검사, 외부 안내 문구 | `launch`, `ConfigReloader` |
| 모델 준비 요청에 같은 용어집 | `TranslationWorker` |
| 용어집 · 직전 대사로 요청, 버려짐 확인 | `pipeline/translate_job.py` |
| 결과 처리 → 화자 표시, 불일치 · 후보 저장 | `pipeline/translate_job.py`, `TranslationStore` |
| "용어집이 적용되지 않음" 상태 | `DisplayBoard` |
| 직전 대사 수, 용어집 바꾸기 | `RuntimeConfig` 를 받는 번역 스레드 |
| 게임을 켠 속도 | 플레이 확인, `show_records.py` |

## 시험 구성 (NFR-U3-50, 51)

| 대상 | 방법 |
| --- | --- |
| `TranslationStore` | 임시 DB: 저장 · 조회, 셋을 한 번에 저장, 잠김 · 쓰기 실패 뒤 다시 쓰기, 200건 넘기기, 깨진 파일, 더 새로운 형식 번호 |
| 캐시 판정 | 저장된 화면: 같은 대사 · 다른 대사 · 잡음. 만든 모양: 같은 글자에 다른 이름, 짧은 대사, 둘 이상 맞을 때 |
| 번역 조건 | 표기 변경 · 추가 · 삭제, 말투, 모델, 지시문, 관계없는 항목을 고쳤을 때 |
| 평가 | 규칙 4개의 경계값, 기호만 있는 대사, 가짜 모델의 통과 · 실패 · 이상한 응답, 최대 횟수, 다시 번역 실패 |
| 수동 재번역 | 첫 번째 · 두 번째 요청 글과 temperature, 누른 뒤 새 대사가 나왔을 때, 줄이 지워졌을 때, 실패, 대상이 없을 때 |
| `ConfigReloader` | 파일 바꾸기 · 잘못된 값 · 쓰는 도중 · 잠깐 지워짐 · 연달아 저장, 단축키로 바꾼 상태 유지, 키 없는 외부 서버 |
| 켜기 · 끄기 | 끄면 대기 작업이 비워지고 모델을 부르지 않는지, 켜면 떠 있는 대사부터 요청하는지 |
| 단축키 | 가짜 등록 함수: 동작별 등록, 실패 뒤 되돌리기, 겹침 |
| 번역 창 | 새 상태의 순서, 자동 번역 표시, 원문 전환, 줄 수 바꾸기, 줄 번호로 바꾸기 |
| 키 보호 | 가짜 키로 전체 흐름을 거친 뒤 모든 파일에서 찾기 |
| 전체 흐름 | 가짜 캡처 + 가짜 모델: 번역 → 저장 → 다시 실행 → 캐시에서 표시 (모델 호출 0번), `F9` 는 모델 호출 |

## 기타 파일

| 파일 | 내용 |
| --- | --- |
| `config/settings.yaml` | 단축키 3개, 바로 적용된다는 설명, 재번역 루프의 시간 안내 |
| `profiles/sdr2/profile.yaml` | 이름 띠 · 이름 줄의 위치 |
| `test/data_4k/bad_translations.yaml` | 정해 둔 틀린 번역 10개 |
| `README.md` | 단축키, 기록 · 후보 보는 방법, 설정 즉시 적용, 명령 |
| `requirements.txt` | 바뀌지 않음 (NFR-U3-52) |

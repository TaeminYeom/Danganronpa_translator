# 논리 컴포넌트 (Logical Components) - U2 translation-quality

외부 인프라 (캐시 서버, 데이터베이스 등) 는 없다. 새 스레드와 큐도 없다. 앱에서는 U2 의 컴포넌트를 U1 의 번역 스레드 안에서 부른다 (연결은 U3).
파일 위치는 제안이며 Code Generation 계획에서 확정한다. 패턴 ID 는 `nfr-design-patterns.md`.

## 컴포넌트

### 앱 (`screen_translator/`)

| 컴포넌트 | 위치 (제안) | 책임 | 패턴 |
| --- | --- | --- | --- |
| `Glossary`, `GlossaryEntry` (C06) | `glossary/glossary.py` | 바꿀 수 없는 용어집. 전체 항목, 원어 → 표기 목록, 화자 변환, 불일치 검사, 원어 포함 여부 | PU2-P2, P3 |
| 용어집 읽기 | `glossary/loader.py` | `glossary.yaml` 읽기 · 형식 검사. 오류를 모두 모아 알림 | PU2-R1 |
| 글자 맞추기 | `glossary/text.py` | 비교용 글자 만들기 (NFKC + 공백 제거). 화자 · 불일치 · 후보 · 문맥이 함께 씀 | PU2-P2, BR-U2-07 |
| `CandidateCollector` (C10) | `glossary/candidates.py` | 용어집에 없는 화자, 강조된 말 뽑기 | BR-U2-50 ~ 58 |
| `ContextMemory`, `ContextEntry` (C07) | `translation/context.py` | 직전 대사 최근 50개 보관, 같은 대사 바꾸기, 최근 N개 조회 | BR-U2-40 ~ 47, PU2-SE1 |
| `PromptBuilder` | `handlers/prompt.py` | 고정된 앞부분 만들기 · 재사용, 직전 대사 붙이기 · 빼기, 앞부분 길이 검사 | PU2-P1, C1 ~ C3 |
| 토큰 어림 · 버려짐 판정 | `handlers/prompt.py` | `estimate_tokens(글)`, `text_was_dropped(글, 입력 토큰)` | PU2-C1, R2 |
| `DialogueHandler` (C05) | `handlers/dialogue.py` (U0 · U1) | `PromptBuilder` 로 요청을 만들도록 바꿈. 용어집과 직전 대사가 없으면 U1 의 요청과 글자까지 같음 | BR-U2-16 |
| `ResultProcessor` | `pipeline/result_processor.py` | 화자 → 불일치 → 후보 → 문맥 순서로 처리하고 단계마다 오류를 막음. 바뀐 결과 · 불일치 · 후보를 돌려줌 | PU2-R3 |
| `ConfigStore` (C01) | `config/store.py` (U1) | `context.lines` 0 ~ 20 검사 추가 | NFR-U2-14 |

### 도구 (`tools/`)

| 컴포넌트 | 위치 (제안) | 책임 | 패턴 |
| --- | --- | --- | --- |
| 용어집 확인 도구 | `tools/check_glossary.py` | 아래 표 | PU2-T3, T4 |

| 명령 | 하는 일 | 필요한 것 |
| --- | --- | --- |
| `python tools/check_glossary.py --profile sdr2` | 형식 오류 · 표기 충돌 · 길이 검사, 항목 수, "미확인" 항목 목록 | 없음 (서버를 쓰지 않음) |
| 위 명령 + `--translate` | 저장된 대사 화면을 번역해 화면마다 화자 · 번역 · 시간을 보여 주고, 맨 끝에 틀린 화자 · 용어와 합격 여부를 알려 줌 | 모델 서버, `test/data/` · `test/data_4k/` 의 이미지 |

- 종료 코드: 0 문제없음, 1 용어집 오류 또는 기준 미달, 2 확인하지 못함 (서버 꺼짐, 이미지 없음)
- 용어집 파일과 정답 목록은 읽기만 한다 (BR-U2-06). 서버 주소는 앱과 같은 설정을 쓰고, 외부 서버면 전송된다고 알린다
- 저장된 화면은 이어지는 대사가 아닐 수 있으므로 직전 대사는 넣지 않는다

## 인터페이스

| 부르는 곳 | 인터페이스 |
| --- | --- |
| 용어집 읽기 | `load_glossary(path) -> Glossary`. 오류면 `ConfigError`. 다시 읽기 = 다시 불러 새 객체로 바꿈. `open_glossary(프로필 폴더, glossary_path) -> (Glossary 또는 None, 안내 문구)` |
| 용어집 | `entries()`, `forms()`, `speaker_name(원어 화자)`, `contains(원어)`, `check(결과) -> 불일치 목록` |
| 요청 구성 | `DialogueHandler.build_messages(prepared, glossary=None, context=())`. `glossary` 는 `Glossary` 객체 |
| 결과 처리 | `ResultProcessor.process(결과, glossary, dialogue_id, partial, seen_at) -> ProcessedResult(result, mismatches, candidates)` |

- `build_messages` 가 항목 목록 대신 `Glossary` 객체를 받는 이유: 같은 객체면 만들어 둔 앞부분을 그대로 쓸 수 있다 (PU2-P1)

## 의존 방향

```text
tools/check_glossary.py -> pipeline.result_processor, handlers, glossary, config, translation
pipeline.result_processor -> glossary, translation.context, handlers.parsing
handlers.dialogue -> handlers.prompt -> glossary.glossary, translation.context
glossary.loader -> config.store (오류 자료형)
glossary.glossary, glossary.candidates -> handlers.parsing (결과 자료형만), glossary.text
translation.context -> glossary.text
```

- `handlers.parsing` 과 `glossary.text` 는 프로젝트의 다른 모듈을 부르지 않으므로 순환이 생기지 않는다
- 용어집 · 문맥 · 후보는 스레드, 표시, 캡처, 모델 서버를 모른다

## U3 에서 연결할 곳

| U1 의 위치 | 연결할 것 |
| --- | --- |
| `launch` (`app.py`) | `glossary_path` 가 있으면 읽기, 길이 검사, 항목 수 알림, 외부 서버 안내 문구 (PU2-SE2) |
| `TranslationWorker._prepare` | 같은 용어집으로 모델 준비 요청 (NFR-U2-03) |
| `TranslationWorker._translate` | 용어집 · `recent(dialogue_id)` 로 요청 구성, 버려짐 판정 → 로그 · 상태 줄 (PU2-R2) |
| `TranslationWorker._finish` 앞 | `ResultProcessor.process` → 바뀐 화자를 표시, 불일치 · 후보를 저장 |
| `DisplayBoard` | 새 상태 "용어집이 적용되지 않음" 과 우선순위 |

- 문맥을 읽고 쓰는 일은 모두 번역 스레드가 하므로 잠금이 필요 없다. 설정 변경 (직전 대사 수, 용어집) 도 번역 스레드가 다음 작업을 시작할 때 반영한다

## 시험 구성 (NFR-U2-50, 51)

| 대상 | 방법 |
| --- | --- |
| 용어집 읽기 | 임시 파일: 문법 오류, 그리고 모르는 항목 · 빠진 항목 · 숫자 값 · 두 번 적은 이름 · 표기 충돌 · 근거 이름 오류가 한 번에 모두 나오는지 |
| 화자 변환 | 전체 이름, 성 · 이름, 전각 공백, 같은 성을 가진 두 사람, `???`, 용어집에 없는 이름 |
| 불일치 검사 | 긴 원어 우선, 한 글자 원어 제외, 줄 끝에서 나뉜 용어, 같은 원어 한 번만 |
| `CandidateCollector` | 『』 · `“ ”` · 겹친 강조, 문장 끝 기호, 개수가 다를 때, `partial` |
| `ContextMemory` | 같은 번호 바꾸기, 번호가 없을 때 앞부분 합치기, 지금 대사 빼기, N 0 · 3 · 20, 50개 넘기기 |
| `PromptBuilder` | 순서, 앞부분이 요청마다 같은지, 비었을 때 U1 요청과 같은지, 한도를 넘을 때 오래된 대사부터 빠지는지 |
| 토큰 어림 · 버려짐 판정 | 이번에 측정한 값 (2,648 / 2,557 / 204), 토큰 수가 없을 때, 짧은 요청 |
| `ResultProcessor` | 단계마다 일부러 오류를 내어 나머지가 계속되는지, 로그에 대사 내용이 없는지, 용어집 2배에서 10ms 이하 |
| 실제 `glossary.yaml` | 형식 · 충돌 · 길이 |
| 확인 도구 | 가짜 모델 (`FakeModelClient`): 합격, 다시 번역해 합격, 미달, 서버 꺼짐 |

## 기타 파일

| 파일 | 내용 |
| --- | --- |
| `profiles/sdr2/profile.yaml` | `glossary_path` 지정, 지시문에 호칭 안내 (BR-U2-14) 와 말줄임표 안내 (E12, 확인 뒤 적용함) |
| `README.md` | 용어집 고치는 방법, 확인 도구 사용법 |
| `requirements.txt` | 바뀌지 않음 (NFR-U2-53) |

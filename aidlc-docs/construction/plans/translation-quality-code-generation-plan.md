# Code Generation 계획 - U2 translation-quality

> **이 계획이 U2 Code Generation 의 유일한 기준 (single source of truth) 이다.** Part 2 는 아래 Step 을 순서대로 실행하고, 마칠 때마다 체크박스를 `[x]` 로 바꾼다. 계획에 없는 코드는 만들지 않는다.

## Unit 맥락

| 항목 | 내용 |
| --- | --- |
| 프로젝트 유형 | Brownfield (U0 · U1 코드 있음, 시험 413개 통과 · 1개 건너뜀), workspace 루트 `d:\repo\translate_danganronpa` |
| 구현 스토리 · AC | US-08 (AC-08-1, 2), US-09 (AC-09-1 ~ 5), US-10 (AC-10-1 ~ 4), US-11 (AC-11-1, 2), US-14 (AC-14-1 의 추출, AC-14-3) |
| 따르는 설계 | functional-design/ (BR-U2-01 ~ 67), nfr-requirements/ (NFR-U2-01 ~ 60), nfr-design/ (PU2-xx, logical-components.md) |
| 다른 unit 의존 | U0 · U1 의 `DialogueHandler`, `TranslationResult`, `ConfigStore` 의 오류 자료형, `OpenAICompatibleClient` (확인 도구) |
| 제공 인터페이스 | `load_glossary`, `Glossary`, `ContextMemory`, `CandidateCollector`, `ResultProcessor`, `text_was_dropped` (U3 이 번역 스레드에 연결) |
| 소유 데이터 | DB 없음. `profiles/sdr2/glossary.yaml` (사람만 고침) |
| 경계 | 앱에 연결, 상태 줄 알림, 불일치 · 후보 저장, 설정 즉시 적용은 U3. 이 unit 을 마쳐도 번역 창에는 아직 용어집이 적용되지 않음 |

## 기존 파일 처리 (brownfield)

| 파일 | 처리 |
| --- | --- |
| `screen_translator/handlers/dialogue.py`, `handlers/registry.py` | 고침: 요청에 용어집 · 직전 대사를 넣음. 둘 다 없으면 지금 요청과 글자까지 같음 (측정 도구 그대로) |
| `screen_translator/config/store.py` | 고침: `context.lines` 최대 20 |
| `profiles/sdr2/profile.yaml` | 고침: `glossary_path`, 지시문의 호칭 안내. 말줄임표 안내는 Step 7 의 확인을 통과할 때만. **지시문은 앱도 바로 쓰므로 수동 번역에 바로 적용됨** |
| `profiles/sdr2/glossary.yaml` | 이미 만든 초안. 코드 생성 중에는 고치지 않음. 새 검사에서 오류가 나오면 고치기 전에 알림 |
| `tests/test_dialogue.py`, `tests/test_config_store.py`, `README.md`, 설정 파일의 `context` 설명 | 고침 · 덧붙임. `test_dialogue.py` 의 "용어집은 아직 지원 안 함" 시험은 새 동작으로 바꾸고, "프로필 지시문 = 측정한 문구" 시험은 "측정한 설명으로 시작함" 으로 바꿈 |
| `screen_translator/app.py`, `pipeline/worker.py`, `display/`, `capture/`, `recognition/`, `tools/bench/`, `requirements.txt`, `test/data*/`, 비밀 파일 | 건드리지 않음 |

## 사용자가 함께해야 하는 곳

없음. 게임을 켜지 않아도 된다. Step 7 은 모델 서버 (Ollama) 와 저장된 화면만 쓴다.

---

### Step 1: 용어집 읽기
- [x] `screen_translator/glossary/__init__.py`, `text.py` (비교용 글자), `glossary.py` (`GlossaryEntry`, 바꿀 수 없는 `Glossary`: 전체 항목, 원어 → 표기, 포함 여부), `loader.py` (`load_glossary`: 형식 · 표기 충돌 · 근거 이름 · 두 번 적은 이름 검사, 오류를 모두 모아 알림)
- [x] `config/store.py`: `context.lines` 0 ~ 20
- [x] `tests/test_glossary_loader.py`: 정상, 오류 종류마다 안내 문구, 오류 여러 개를 한 번에, 문법 오류의 줄 번호, 실제 `glossary.yaml` 의 형식 · 충돌. `tests/test_config_store.py` 에 21 거부 추가
- 대상: **AC-10-1 ~ 3**, BR-U2-01, 03 ~ 07, 44, PU2-R1, P3, NFR-U2-14, 30, 51, 60

### Step 2: 화자 표기 · 불일치 · 후보
- [x] `glossary.py` 에 `speaker_name`, `check` 추가, `screen_translator/glossary/candidates.py` (`CandidateCollector`)
- [x] `tests/test_glossary.py`, `tests/test_candidates.py`: `logical-components.md` 시험 구성의 화자 변환 · 불일치 · 후보 줄, 기능 설계의 예시 (타나카 간다무) 와 경계 사례
- 대상: **AC-08-1, AC-08-2, AC-09-2 ~ 4, AC-14-1 (추출), AC-14-3**, BR-U2-20 ~ 35, 50 ~ 58, PU2-P2

### Step 3: 직전 대사
- [x] `screen_translator/translation/context.py` (`ContextMemory`, `ContextEntry`)
- [x] `tests/test_context.py`: 같은 번호 바꾸기, 번호가 없을 때 앞부분 합치기, `……` 처럼 기호뿐인 원문, 지금 대사 빼기, N 0 · 3 · 20, 50개 넘기기
- 대상: **AC-11-1, AC-11-2**, BR-U2-40 ~ 47

### Step 4: 요청 구성
- [x] `screen_translator/handlers/prompt.py` (`PromptBuilder`, `estimate_tokens`, `text_was_dropped`, 앞부분 길이 검사), `dialogue.py` · `registry.py` 고침
- [x] `tests/test_prompt.py`, `tests/test_dialogue.py`: 순서와 안내 문구, 앞부분이 요청마다 같음, 비었을 때 U1 요청과 같음, 한도를 넘을 때 오래된 대사부터 빠짐, 측정한 값으로 버려짐 판정, 실제 용어집이 한도 안에 있음
- 대상: **AC-09-1, AC-10-4, AC-11-1, AC-11-2**, BR-U2-10 ~ 19, PU2-P1, C1 ~ C3, R2, NFR-U2-02, 03, 10 ~ 12, 51

### Step 5: 결과 처리
- [x] `screen_translator/pipeline/result_processor.py` (`ResultProcessor`, `ProcessedResult`)
- [x] `tests/test_result_processor.py`: 전체 순서, `partial` · 대사 없음, 단계마다 오류를 내도 나머지가 계속됨, 로그에 대사 내용이 없음, 용어집 2배에서 대사 1개 10ms 이하
- 대상: **AC-08-1, 2, AC-09-2, AC-14-1**, BR-U2-20 ~ 58 의 연결, PU2-R3, SE1, NFR-U2-04, 31, 40, 50

### Step 6: 용어집 확인 도구
- [x] `tools/check_glossary.py`: 형식 · 길이 검사, "미확인" 목록, `--translate` (저장된 대사 화면 번역, 합격 판정, 종료 코드 0 · 1 · 2)
- [x] `tests/test_check_glossary.py`: 가짜 모델로 합격, 다시 번역해 합격, 미달, 서버 꺼짐, 이미지 없음, 정답 원문이 있을 때와 없을 때
- 대상: **AC-09-4, AC-10-3**, NFR-U2-20, 52, PU2-T3, T4, BR-U2-06, 67

### Step 7: 프로필 연결 · 실제 모델 확인
- [x] `profiles/sdr2/profile.yaml` 에 `glossary_path: glossary.yaml` 과 호칭 안내를 넣음
- [x] `check_glossary.py --translate` 로 40장 확인: NFR-U2-20 합격, 시간이 NFR-U2-01 안 (게임을 끈 상태)
- [x] 말줄임표 안내를 더해 다시 확인. `nfr-design-patterns.md` 6장의 조건 세 가지를 모두 만족할 때만 남김
- [x] 직전 대사 3개를 넣은 번역 확인 (저장된 화면을 순서대로, 임시 스크립트로 앱과 같은 코드를 부름): 직전 대사가 결과에 섞이지 않는지, 시간
- 대상: **AC-08-1, AC-09-1, 5, AC-10-4, AC-11-1**, BR-U2-14, NFR-U2-01, 20, E12

### Step 8: 문서 · 전체 점검
- [x] `README.md`: 용어집 고치는 방법 (항목 설명, 오류가 났을 때), 확인 도구 사용법, U2 상태 (앱 적용은 U3 부터)
- [x] `aidlc-docs/construction/translation-quality/code/code-summary.md`: 만든 · 고친 파일, 시험 결과, 실제 모델 확인 결과, 계획과 달라진 점, U3 에서 연결할 것
- [x] 전체 시험 실행, 사본 파일이 없는지, 새 라이브러리가 없는지, 의존 방향이 설계와 같은지 확인
- 대상: NFR-U2-50, 53, 60

---

## 스토리 추적

| 스토리 | Step | 완료 |
| --- | --- | --- |
| US-08 화자 이름 한국어 표기 (표시 연결은 U3) | 2, 5, 7 | [x] |
| US-09 용어집 적용 (연결 · 기록은 U3) | 2, 4 ~ 7 | [x] |
| US-10 용어집 초안 (초안은 작성됨) | 1, 4, 6, 7 | [x] |
| US-11 직전 대사 문맥 (AC-11-3 은 U3) | 3, 4, 7 | [x] |
| US-14 고유명사 후보 (저장은 U3) | 2, 5 | [x] |

## 요구사항 추적 (Step 에 직접 적지 않은 것)

| 항목 | 다루는 곳 |
| --- | --- |
| NFR-U2-05, 41 | U3 (게임을 켠 상태의 속도, 외부 서버 안내 문구) |
| NFR-U2-13 | 바꾸는 것 없음 (서버 설정 유지) |
| NFR-U2-21 | 사용자가 플레이하며 판단 (U3 연결 뒤) |
| BR-U2-02, 60 ~ 66 | 용어집 초안에 이미 반영 (2026-12-22) |

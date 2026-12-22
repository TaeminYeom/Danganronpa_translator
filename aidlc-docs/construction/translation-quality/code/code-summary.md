# 코드 요약 (Code Summary) - U2 translation-quality

용어집 · 화자 표기 · 직전 대사 · 후보 추출을 만들고 단독으로 시험했다. **앱 (`main.py`) 에는 아직 연결하지 않았다** (U3). 앱에 바로 반영된 것은 프로필 지시문의 호칭 · 말줄임표 안내 두 줄뿐이다.

## 1. 실제 모델 확인 (Step 7, 2026-12-22)

조건: 저장된 대사 화면 40장, `gemma4:26b`, 게임을 켜지 않음, 앱과 같은 코드

| 항목 | 결과 | 기준 |
| --- | --- | --- |
| 화자 | 40 / 40 | NFR-U2-20 합격 |
| 용어 | 7 / 7 (정답 원문으로 검사 6, 모델이 읽은 원문으로 검사 1) | NFR-U2-20 합격 |
| 시간 (용어집 · 말투) | 중앙값 0.66초, 최대 0.92초 | - |
| 시간 (+ 직전 대사 3개, 40장을 순서대로) | 중앙값 0.78초, 최대 1.06초 | NFR-U2-01 (1.2초 · 2초) 만족 |
| 직전 대사가 결과에 섞임 | 0장. 화자 · 용어도 모두 맞음 | AC-11-1 |
| 후보 | 3개: `夢` → 꿈, `新入生` → 신입생, `蜃気楼の金鷹` → 신기루의 금매 | - |

- 직전 대사 확인은 말줄임표 안내를 넣기 직전의 지시문으로 했다
- 한계: 이름이 있는 화자는 4명, 용어는 7번뿐이다. 정답은 사용자 확인 전이다
- 후보에는 강조된 보통 낱말도 들어온다 (`夢`, `新入生`). 용어집에 넣을지는 사람이 고른다 (BR-U2-58)

### 말줄임표만 있는 대사 (E12): 적용함

| 화면 | 안내가 없을 때 | 안내를 넣은 뒤 |
| --- | --- | --- |
| `20261222105735_18.png` (`………………`) | 3번 모두 빈 대사 → "대사 없음" | 3번 모두 말줄임표로 번역 (점의 개수는 원문과 다를 수 있음) |
| `20261221203131_1.jpg` (정말 빈 대사) | 3번 모두 "대사 없음" | 3번 모두 "대사 없음" |
| 40장 전체 | 합격 | 합격 |

## 2. 계획 · 설계와 달라진 점

| 항목 | 내용 |
| --- | --- |
| 용어집 오류의 위치 | 몇 번째 항목인지에 더해 줄 번호도 알려 줌. 예: `2번째 항목 (超高校級, 4번째 줄): 빠진 항목: target` |
| `open_glossary` 추가 | 프로필 폴더에서 용어집을 찾고, 없으면 안내 문구를 돌려줌. 확인 도구와 U3 의 앱 시작이 함께 씀 |
| `terms_in` 추가 | 글에 나온 용어를 찾는 부분을 불일치 검사에서 나눔. 확인 도구가 확인한 용어 수를 세는 데 씀 |
| `CandidateCollector` | 용어집을 생성할 때 받음. 용어집을 바꿔 끼울 수 있게 `ResultProcessor` 가 대사마다 새로 만듦 |
| 화자 판정 (확인 도구) | 정답과 글자가 같거나, 성만 읽었어도 같은 인물로 표시되면 맞은 것으로 봄 |
| 메모장으로 저장한 파일 | 파일 맨 앞에 붙는 표시 (BOM) 가 있어도 읽음 |

## 3. 만든 · 고친 파일

| 구분 | 파일 | 하는 일 |
| --- | --- | --- |
| 만듦 | `screen_translator/glossary/text.py` | 전각 · 반각, 띄어쓰기를 무시하는 비교용 글자 |
| 만듦 | `screen_translator/glossary/glossary.py` | 용어집, 화자 변환, 불일치 검사 |
| 만듦 | `screen_translator/glossary/loader.py` | `glossary.yaml` 읽기, 오류 모아 알리기 |
| 만듦 | `screen_translator/glossary/candidates.py` | 고유명사 후보 뽑기 |
| 만듦 | `screen_translator/translation/context.py` | 직전 대사 보관 |
| 만듦 | `screen_translator/handlers/prompt.py` | 요청 글 구성, 길이 한도, 글이 버려졌는지 판정 |
| 만듦 | `screen_translator/pipeline/result_processor.py` | 결과 처리 네 단계, 단계별 오류 막기 |
| 만듦 | `tools/check_glossary.py` | 용어집 확인 도구 |
| 고침 | `screen_translator/handlers/dialogue.py`, `handlers/registry.py` | 요청에 용어집 · 직전 대사를 넣음. 없으면 이전 요청과 글자까지 같음 |
| 고침 | `screen_translator/config/store.py`, `config/settings.yaml` | 직전 대사 수 최대 20, 설명 |
| 고침 | `profiles/sdr2/profile.yaml` | `glossary_path`, 호칭 · 말줄임표 안내 |
| 고침 | `README.md` | 용어집 고치는 방법, 확인 도구, U2 상태 |

- `profiles/sdr2/glossary.yaml` 은 기능 설계 때 만든 초안 그대로다. 새 검사에서 오류가 나오지 않았다
- 새 라이브러리 없음, 사본 파일 없음, 의존 방향은 설계와 같음

## 4. 시험

전체 537개 통과, 1개 건너뜀 (U1 까지 413개 → 124개 늘어남). 게임 · 모델 서버 없이 실행된다.

| 파일 | 내용 |
| --- | --- |
| `tests/test_glossary_loader.py` | 오류 종류별 안내, 한 번에 모으기, 실제 용어집의 형식 |
| `tests/test_glossary.py` | 화자 변환, 불일치 검사 |
| `tests/test_candidates.py` | 후보 뽑기 |
| `tests/test_context.py` | 직전 대사 |
| `tests/test_prompt.py` | 요청 순서, 앞부분이 늘 같음, 길이 한도, 버려짐 판정 |
| `tests/test_result_processor.py` | 전체 흐름, 단계별 오류, 로그에 대사가 없음, 용어집 2배에서 10ms 이하 |
| `tests/test_check_glossary.py` | 합격 · 미달 판정, 서버 · 이미지 문제 |
| `tests/test_dialogue.py`, `tests/test_config_store.py` | 새 동작에 맞춰 고치고 더함 |

## 5. U3 에서 연결할 것

| 위치 | 할 일 |
| --- | --- |
| `app.py` `launch` | `open_glossary` → 안내 출력, `prompt.too_long` 검사, 외부 서버 안내 문구에 용어집 · 직전 대사 추가 |
| `TranslationWorker._prepare` | 같은 용어집으로 모델 준비 요청 |
| `TranslationWorker._translate` | `build_messages(prepared, glossary, context.recent(dialogue_id))`, 응답 뒤 `text_was_dropped` → 로그 · 상태 줄 |
| 결과 표시 앞 | `ResultProcessor.process` → 화자 표시, 불일치 · 후보 저장 |
| `DisplayBoard` | "용어집이 적용되지 않음" 상태와 우선순위 |
| 설정 즉시 적용 | 직전 대사 수 `set_size`, 용어집은 다시 읽어 통째로 바꿈 |
| 확인 | 게임을 켠 상태의 속도, 2초를 넘는 번역이 있는지 (NFR-U2-05) |

# 도메인 엔티티 (Domain Entities) - U2 translation-quality

**범위**: 용어집, 직전 대사 문맥, 고유명사 후보
**근거 표기**: Q1 ~ Q6 · D1 ~ D14 = `aidlc-docs/construction/plans/translation-quality-functional-design-plan.md`
**규칙**: `business-rules.md` (BR-U2-xx)

## 1. 용어집

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| Glossary | 프로필 1개의 용어집 (`profiles/<이름>/glossary.yaml`) | `sources` (근거 자료 이름 → 주소), `entries` |
| GlossaryEntry | 용어집 항목 1개 | 아래 표 |

### GlossaryEntry

| 속성 | 뜻 | 인명 | 지명 · 용어 |
| --- | --- | --- | --- |
| `category` | 분류: `person` · `place` · `term` | 필수 | 필수 |
| `source` | 대사에 나오는 원어 | 필수 (예: `日向 創`) | 필수 (예: `超高校級`) |
| `target` | 한국어 표기 | 필수 (예: 히나타 하지메) | 필수 (예: 초고교급) |
| `speaker` | 화면의 화자 표기. 여러 개일 수 있음 | 있으면 적음 (예: `ヒナタ ハジメ`) | 쓰지 않음 |
| `short_forms` | 성 · 이름만 부를 때의 원어 → 표기 | 있으면 적음 (예: `日向` → 히나타, `創` → 하지메) | 쓰지 않음 |
| `speech` | 말투 설명 한 줄 | 말투가 특이한 인물만 (Q3 B) | 쓰지 않음 |
| `evidence` | 근거로 삼은 공개 자료 (`sources` 의 이름) | 필수. 없으면 빈 목록 + `note` | 필수. 없으면 빈 목록 + `note` |
| `note` | 검토할 때 볼 설명 (표기가 갈리는 이유 등) | 선택 | 선택 |

- **원어 (form)**: 항목 하나가 가진 원어 → 표기 짝. 인명은 `speaker`, `source`, `short_forms` 를 모두 펼친 것이고, 지명 · 용어는 `source` 하나
- `evidence`, `note` 는 사람이 보는 값이며 모델에 보내지 않음

파일 모양 (예시):

```yaml
sources:
  jawiki: https://...
entries:
  - category: person
    source: 日向 創
    target: 히나타 하지메
    speaker: ヒナタ ハジメ
    short_forms: {日向: 히나타, 創: 하지메}
    evidence: [jawiki]
  - category: term
    source: 超高校級
    target: 초고교급
    evidence: [jawiki]
```

## 2. 문맥

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| ContextMemory | 직전 대사 보관함. 메모리에만 있음 (D9) | `size` (요청에 넣을 개수 N, 기본 3), 보관 중인 항목 |
| ContextEntry | 번역이 끝난 대사 1개 | `speaker` (용어집 표기를 적용한 화자), `source`, `translation`, `dialogue_id` (자동 번역이 꺼져 있으면 없음) |

## 3. 검사 · 후보

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| Mismatch | 원문에 용어집의 말이 있는데 번역문에 그 표기가 없음 | `source` (원어), `expected` (용어집 표기) |
| Candidate | 용어집에 없는 고유명사 후보 | `source`, `translation` (짝을 못 찾으면 빈 값), `kind` (`speaker` · `emphasis`), `first_seen` (시각), `sentence` (짝을 못 찾았을 때 대사 원문과 번역) |

- Mismatch 에 실제로 쓰인 표기 (`found`) 는 두지 않음. 번역문의 어느 말이 잘못된 표기인지 프로그램이 알 수 없고, 기록에 번역문 전체가 함께 남기 때문 (Application Design 에서 변경)

## 4. 데이터 소유와 저장

| 데이터 | 위치 | 쓰는 쪽 |
| --- | --- | --- |
| 용어집 | `profiles/sdr2/glossary.yaml` (저장소에 포함) | 사람만. 프로그램은 읽기만 함 (AC-14-3) |
| 문맥 | 메모리 | 번역 흐름 (U3 에서 연결) |
| 불일치 · 후보 | U3 의 저장소 (C11) | U2 는 결과값을 만들어 돌려주기만 함 |

## 5. 관계

```text
Profile --glossary_path--> Glossary --*--> GlossaryEntry --*--> 원어 -> 표기

TranslationResult (U0)
   + Glossary -> 화자 표기, Mismatch 목록
   + Glossary -> Candidate 목록
   -> ContextEntry -> ContextMemory -> 다음 요청
```

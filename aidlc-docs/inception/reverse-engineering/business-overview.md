# 비즈니스 개요 (Business Overview)

## 비즈니스 맥락 도식

```mermaid
flowchart LR
    Player["플레이어 (일본어 미숙)"]
    Game["게임 화면<br/>슈퍼 단간론파2 (Windows)"]
    Proto["translate.py<br/>(번역 프로토타입)"]
    Ollama["Ollama 서버<br/>127.0.0.1:11501"]
    VLM["VLM<br/>Qwen3.8-27B-Uncensored"]

    Game -->|"스크린샷 (현재는 수동 저장한 a.webp)"| Proto
    Proto -->|"이미지 + 지시문"| Ollama
    Ollama --> VLM
    VLM -->|"speaker / source / translation JSON"| Ollama
    Ollama --> Proto
    Proto -->|"콘솔 출력 + 지연 시간"| Player
```

### 텍스트 대안

```
[게임 화면] --(수동 스크린샷 a.webp)--> [translate.py] --(이미지+지시문)--> [Ollama :11501 / VLM]
[Ollama / VLM] --(JSON: speaker, source, translation)--> [translate.py] --(콘솔 출력)--> [사용자]
```

## 비즈니스 설명

- **비즈니스 설명**: 일본어로 된 비주얼 노벨 · 어드벤처 게임 (목표: 슈퍼 단간론파 2X2, 현재 테스트 대상: 슈퍼 단간론파2) 화면 속 글자를 한국어로 번역해 보여주는 개인용 도구. 현재 코드는 **실현 가능성 확인용 프로토타입**이다. 저장된 게임 스크린샷 1장을 로컬 VLM 에 보내 번역 결과와 응답 지연 시간을 측정한다.
- **비즈니스 트랜잭션**:
  - **T1. 단일 화면 번역 (VLM 1단계 방식)**: 스크린샷 → base64 인코딩 → Ollama `/api/chat` 요청 → 화자 · 일본어 원문 · 한국어 번역 JSON 텍스트를 받아 출력
  - **T2. 지연 시간 측정 (benchmark)**: 같은 요청을 5회 반복해 load · prefill · decode · total · wall 시간을 출력 (모델이 메모리에 올라온 뒤의 응답 시간 확인)
- **비즈니스 용어집**:

| 용어 | 의미 |
| --- | --- |
| 대사창 (dialogue box) | 화면 아래 대사가 표시되는 상자. 위에 화자 이름 (양식화된 가타카나 로고) 이 붙음 |
| 화자 (speaker) | 대사를 말하는 캐릭터. 예: コマエダ ナギト (고마에다 나기토), モノクマ (모노쿠마) |
| 원문 (source) | 화면에 표시된 일본어 텍스트 |
| 번역 (translation) | 원문의 한국어 번역 |
| 강조 용어 | 대사 안에서 주황색 · 『』 로 강조된 게임 고유 용어. 예: 『コロシアイ修学旅行』 |
| VLM | Vision-Language Model. 이미지를 직접 입력받아 글자 인식과 번역을 한 번에 수행 |
| Cascade 방식 | OCR 로 글자를 먼저 뽑고 텍스트 번역 모델로 번역하는 2단계 방식 (현재 미구현, requirements.md 에서 대안으로 언급) |
| STM (Short Translate Memory) | 직전 대사 몇 개를 프롬프트에 넣어 문맥을 주는 기법 (미구현) |
| 용어집 (glossary) | 인명 · 고유 용어의 고정 번역 목록 (미구현) |

## 컴포넌트 수준 비즈니스 설명

### translate.py

- **목적**: 로컬 VLM 이 게임 스크린샷에서 일본어 대사를 읽고 한국어로 번역할 수 있는지, 그리고 그 속도가 실사용 가능한지 확인
- **책임**:
  - 테스트 이미지 `a.webp` 를 읽어 base64 로 인코딩
  - 번역 지시문과 함께 Ollama Chat API 호출
  - 모델 응답 (JSON 텍스트) 과 단계별 소요 시간 출력
  - 같은 요청 5회 반복으로 응답 시간 안정성 측정

### 테스트 이미지 (a.webp, 제목 없음.webp)

- **목적**: 번역 대상 게임 화면 샘플 (1000x562 크기의 화면 캡처)
- **내용**:
  - `a.webp`: CHAPTER 1, 화자 コマエダ ナギト, 대사 「…彼のキョウキを調べたいんだよ。」
  - `제목 없음.webp`: PROLOGUE, 화자 モノクマ, 대사 「今から『コロシアイ修学旅行』を始めまーす！」 (강조 용어 포함)
- **참고**: 코드는 `a.webp` 만 사용. `제목 없음.webp` 는 코드에서 참조하지 않음
- **정정 (2026-12-21, U0 Functional Design)**: 두 이미지는 출시 예정작 **슈퍼 단간론파 2X2** 스크린샷임 (사용자 확인). 슈퍼 단간론파2 스크린샷 (2560x1440) 은 `test/data/` 에 별도로 있음

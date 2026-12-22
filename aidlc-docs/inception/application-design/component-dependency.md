# 컴포넌트 의존성 (Component Dependency)

## 의존성 매트릭스

행이 열을 사용한다 (● = 직접 호출, ○ = 큐 · 콜백으로 간접 전달).

| 사용 ↓ / 대상 → | C01 | C02 | C03 | C04 | C05 | C06 | C07 | C08 | C09 | C10 | C11 | C12 | C13 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 TranslationPipeline | ● | ● | ● | ● | ● | ● | ● | ● | ● | ● | ● | ○ | |
| S2 ControlService | | | | | | | | | | | | ○ | ○ |
| S3 ConfigReloadService | ○ | ● | ● | ● | | ● | ● | ● | | | | ○ | ● |
| S4 AppBootstrap | ● | ● | ● | ● | ● | ● | ● | ● | ● | ● | ● | ● | ● |
| C05 ScreenHandler | | | | | | | | | | | | | |
| C09 QualityReviewer | | | | | | | | ● | | | | | |
| C10 CandidateCollector | | | | | | ● | | | | | | | |

- C01 ~ C08, C11 ~ C13 은 다른 컴포넌트를 직접 부르지 않는다 (서비스가 엮음)
- S2 는 C02 · C03 을 직접 부르지 않고 S1 캡처 스레드에 수동 번역을 요청함 (services.md S2)
- C05 는 C06 · C07 의 결과 (항목 목록) 를 인자로 받을 뿐 직접 의존하지 않음
- C09 는 평가 요청을 위해 C08 사용, C10 은 포함 여부 조회를 위해 C06 사용
- **순환 의존**: 없음. 서비스 → 컴포넌트 단방향, 컴포넌트끼리는 C09 → C08, C10 → C06 두 개뿐

## 통신 패턴

| 패턴 | 어디서 | 이유 |
| --- | --- | --- |
| 대기 칸 2개 (수동 1건, 자동 1건 최신 우선) | 캡처 스레드 → 번역 작업 스레드 | 번역 중 새 대사가 와도 표시가 밀리지 않고, 수동 요청은 버려지지 않음 (Q2 A, U1 Q5 A) |
| 번역 실패 알림 (대사 번호) | 번역 작업 스레드 → 캡처 스레드 | 실패한 대사가 다시 나타나면 다시 요청 (AC-04-3). C03 은 캡처 스레드만 다룸 |
| 수동 번역 요청 (누른 시각) | S2 → 캡처 스레드 (S1) | 화면 캡처를 한 스레드에서만 함 |
| 표시 큐 | S1 · S2 · S3 → UI 메인 스레드 (C12) | UI 는 메인 스레드에서만 다룸 |
| 콜백 (관찰자) | C01 → S3, C13 → S2 | 파일 변경 · 단축키 눌림 알림 |
| 직접 호출 (동기) | 서비스 → 컴포넌트 | 같은 스레드 안의 단계 처리 |
| HTTP (OpenAI 호환) | C08 → 모델 서버 (Ollama `/v1` 또는 외부) | Q9 B |
| SQLite 파일 | C11 → `data/` | Q7 A |
| YAML 파일 | C01 · C06 → `config/`, `profiles/` | Q6 A |

## 데이터 흐름

```mermaid
flowchart LR
    subgraph CaptureThread["캡처 스레드"]
        CAP["C02 ScreenCapturer"]
        DET["C03 ChangeDetector"]
        CLS["C04 ScreenClassifier"]
    end
    Q1[["번역 대기 칸<br/>(수동 1, 자동 1)"]]
    subgraph WorkerThread["번역 작업 스레드"]
        HND["C05 ScreenHandler"]
        GLO["C06 Glossary"]
        CTX["C07 ContextMemory"]
        MDL["C08 ModelClient"]
        REV["C09 QualityReviewer"]
        CND["C10 CandidateCollector"]
        STO[("C11 TranslationStore<br/>SQLite")]
    end
    Q2[["표시 큐"]]
    subgraph UIThread["UI 메인 스레드"]
        DSP["C12 Display"]
    end
    SRV(["모델 서버<br/>OpenAI 호환"])
    HK["C13 HotkeyManager"]
    CFG["C01 ConfigStore"]

    CAP --> DET --> CLS --> Q1 --> HND
    HND --> STO
    GLO --> HND
    CTX --> HND
    HND --> MDL --> SRV
    MDL --> HND
    HND --> REV
    HND --> CND --> STO
    HND --> Q2 --> DSP
    HK -->|"수동 번역 요청 (S2)"| CAP
    HK -->|"상태 · 원문 전환 (S2)"| Q2
    CFG -->|"변경 알림 (S3)"| DSP
    CFG -->|"변경 알림 (S3)"| MDL
```

### 텍스트 대안

```
[캡처 스레드]  C02 캡처 -> C03 변화 판정 -> C04 종류 판별 -> (번역 대기 칸: 수동 1건, 자동 1건)
[번역 스레드]  C05 처리기: C11 캐시 조회 -> C06 용어집 + C07 문맥으로 요청 구성
               -> C08 모델 호출 (OpenAI 호환 서버) -> C05 결과 검증
               -> (선택) C09 평가 -> C10 후보 추출 -> C11 기록 · 캐시 · 후보 저장
               -> (표시 큐)
[UI 스레드]    C12 Display 표시
[단축키]       C13 -> S2 -> 캡처 스레드 (수동 번역 요청) / 표시 큐 (상태, 원문 전환)
[설정 감시]    C01 -> S3 -> 각 컴포넌트 reconfigure (UI 는 표시 큐 경유)
```

- 도식은 데이터 흐름 위주로 단순화함. S3 은 C01 변경 알림을 C02 · C03 · C04 · C06 · C07 · C08 · C13 · C12 모두에 전달 (services.md 표 참조)

# Unit 의존성 (Unit of Work Dependency)

## 의존성 매트릭스

행 unit 이 열 unit 에 의존한다. ● = 기술 의존 (앞 unit 의 코드 · 결과를 사용), ○ = 순서 의존 (요구사항 진행 순서 1차 → 2차 → 오버레이 → 3차)

| 의존 ↓ / 대상 → | U0 | U1 | U2 | U3 | U4 | U5 | U6 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| U0 latency-spike | | | | | | | |
| U1 core-pipeline | ● | | | | | | |
| U2 translation-quality | | ● | | | | | |
| U3 control-storage | | ● | ● | | | | |
| U4 menu-item-screens | | ● | ● | ● | | | |
| U5 overlay | | ● | | | ○ | | |
| U6 class-trial | | ● | | | ● | ○ | |

## 의존 내용

| 의존 | 내용 |
| --- | --- |
| U1 → U0 | ModelClient · DialogueHandler 첫 버전, 측정으로 정한 모델 · 영역 · 축소 |
| U2 → U1 | ScreenHandler 인터페이스 (요청 구성에 용어집 · 문맥을 넣는 자리), 결과 타입 |
| U3 → U1 | S1 파이프라인 (기록 · 캐시를 끼울 자리), ConfigStore (감시 추가), HotkeyManager · ControlService (U1 의 "현재 화면 다시 번역" 에 켜기 · 끄기, 원문 보기 동작 추가) |
| U3 → U2 | Glossary · ContextMemory · CandidateCollector 를 S1 에 연결, 후보를 TranslationStore 에 저장 |
| U4 → U1 · U2 · U3 | HandlerRegistry, ScreenClassifier (U1 의 대사 여부 판별에 종류 구분 추가), 용어집 (증거품 이름), 기록 · 캐시 · 단축키가 새 화면 종류에도 적용 |
| U5 → U1 | Display 인터페이스 (TranslationWindow 와 바꿔 끼움) |
| U5 → U4 (순서) | 요구사항상 2차 뒤 진행 (FR-16). 기술 의존은 없음 |
| U6 → U4 | ScreenClassifier · UnknownHandler 구조에 학급재판 판별 · 처리기 추가 |
| U6 → U5 (순서) | 요구사항상 오버레이 뒤 진행 (FR-16). 기술 의존은 없음 |

## 점검

- **순환 의존**: 없음. 모든 의존이 번호가 작은 unit 을 향함
- **진행 순서와 일치**: 의존하는 unit 이 항상 뒤에 옴 (U0 → U1 → U2 → U3 → U4 → U5 → U6)
- **공유 자원**: 같은 코드 베이스 · 프로필 파일 · 설정 파일. unit 이 차례로 진행되므로 동시 수정 충돌 없음

## 도식

```mermaid
flowchart LR
    U0["U0 latency-spike"] --> U1["U1 core-pipeline"]
    U1 --> U2["U2 translation-quality"]
    U1 --> U3["U3 control-storage"]
    U2 --> U3
    U3 --> U4["U4 menu-item-screens"]
    U4 -.->|"순서"| U5["U5 overlay<br/>구체화 필요"]
    U1 --> U5
    U4 --> U6["U6 class-trial<br/>구체화 필요"]
    U5 -.->|"순서"| U6
```

### 텍스트 대안

```
U0 -> U1 -> U2 -> U3 -> U4 -> (순서) U5 -> (순서) U6
U1 -> U3, U1 -> U5, U4 -> U6 (기술 의존)
```

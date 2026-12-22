# 실행 계획 (Execution Plan)

**입력**: reverse-engineering (architecture, component-inventory, technology-stack, dependencies), requirements.md (FR-01 ~ FR-16, NFR-01 ~ NFR-08), requirement-verification-questions.md · requirement-clarification-questions.md (답변), stories.md (E0 ~ E4, US-01 ~ US-22), personas.md (P-01)

## 상세 분석 요약

### 변환 범위 (Brownfield 전용)
- **변환 유형**: Architectural (애플리케이션 구조 재작성. 인프라 변경 없음)
- **주요 변경**: 77줄 절차형 실험 스크립트 `translate.py` 를 여러 모듈로 된 상주형 프로그램으로 바꿈. 화면 캡처 → 변화 감지 → VLM 번역 → 표시의 반복 처리, 게임별 프로필, 용어집 · 문맥, 기록 · 캐시, 단축키, 번역 창 (이후 오버레이) 추가
- **관련 컴포넌트**: `translate.py` (기존 요청 · 측정 로직을 모델 호출 부분의 출발점으로 재사용 또는 측정용 도구로 유지), 신규 모듈 다수, 외부 Ollama 서버 (설정만 사용, 변경 없음), 테스트 이미지 2개 (시험 입력)

### 변경 영향 평가
- **사용자에게 보이는 변경**: Yes - 번역 창, 단축키, 자동 번역, 용어집 · 후보 파일, 이후 오버레이
- **구조 변경**: Yes - 단일 스크립트 → 캡처 · 감지 · 번역 · 표시 · 프로필 · 저장 모듈로 분리
- **데이터 모델 변경**: Yes (신규) - 프로필 · 설정 · 용어집 · 후보 · 번역 기록 · 캐시 형식 정의 필요 (기록 · 캐시 · 후보는 SQLite 파일 1개, Application Design Q7 A)
- **API 변경**: Yes (호출 측) - Ollama API 외에 OpenAI 호환 `/v1/chat/completions` 호출 추가. 이 프로그램이 제공하는 API 는 없음
- **NFR 영향**: Yes - 응답 시간 3초 (NFR-01), 게임과 GPU 공유 · FPS 80% (NFR-02), 변화 없을 때 모델 호출 안 함 (NFR-03, CPU 5% 기준은 2026-12-22 철회), 오류 처리 (NFR-05)

### 컴포넌트 관계 (Brownfield 전용)
- **주 컴포넌트**: 번역 프로그램 (작업 공간 루트, 현재 `translate.py`)
- **인프라 컴포넌트**: 없음
- **공유 컴포넌트**: 없음 (단일 패키지)
- **의존 컴포넌트**: 없음 (이 프로그램을 호출하는 서비스 없음)
- **지원 컴포넌트**: Ollama 서버 (외부 프로세스, Configuration-only: 모델 이름 · 주소 설정), OpenAI 호환 외부 엔드포인트 (선택, Configuration-only)

| 컴포넌트 | 변경 유형 | 변경 이유 | 우선순위 |
| --- | --- | --- | --- |
| 번역 프로그램 | Major | 구조 재작성, 기능 추가 | Critical |
| Ollama 서버 | Configuration-only | 모델 교체 · keep_alive 등 설정 조정 가능성 | Important |
| 외부 엔드포인트 | Configuration-only | 성능 부족 시 선택 사용 | Optional |

### 위험 평가
- **위험 수준**: Medium - 개인용 로컬 프로그램이라 영향 범위는 작지만, 미지수가 큼: 2560x1440 게임 화면 + VLM + GPU 공유에서의 실제 응답 시간, 전체 화면 모드 캡처 · 오버레이 가능 여부, 타이핑 효과 처리, 학급재판 화면 처리
- **롤백 복잡도**: Easy - 배포 없음, 기존 `translate.py` 와 파일 기반 데이터뿐
- **테스트 복잡도**: Moderate - 핵심 로직은 저장된 스크린샷 · 가짜 응답으로 시험 가능 (NFR-07), 응답 시간 · FPS 는 실제 게임 실행이 필요

## 워크플로우 시각화

```mermaid
flowchart TD
    Start(["사용자 요청"])

    subgraph INCEPTION["🔵 INCEPTION PHASE"]
        WD["Workspace Detection<br/><b>COMPLETED</b>"]
        RE["Reverse Engineering<br/><b>COMPLETED</b>"]
        RA["Requirements Analysis<br/><b>COMPLETED</b>"]
        US["User Stories<br/><b>COMPLETED</b>"]
        WP["Workflow Planning<br/><b>COMPLETED</b>"]
        AD["Application Design<br/><b>EXECUTE</b>"]
        UG["Units Generation<br/>(Planning + Generation)<br/><b>EXECUTE</b>"]
    end

    subgraph CONSTRUCTION["🟢 CONSTRUCTION PHASE"]
        FD["Functional Design<br/><b>EXECUTE</b>"]
        NFRA["NFR Requirements<br/><b>EXECUTE</b>"]
        NFRD["NFR Design<br/><b>EXECUTE</b>"]
        ID["Infrastructure Design<br/><b>SKIP</b>"]
        CG["Code Generation<br/>(Planning + Generation)<br/><b>EXECUTE</b>"]
        BT["Build and Test<br/><b>EXECUTE</b>"]
    end

    subgraph OPERATIONS["🟡 OPERATIONS PHASE"]
        DPL["Deployment Pipeline<br/><b>SKIP</b>"]
        ENV["Environment Provisioning<br/><b>SKIP</b>"]
        DEX["Deployment Execution<br/><b>SKIP</b>"]
        OBS["Observability Setup<br/><b>SKIP</b>"]
        INC["Incident Response<br/><b>SKIP</b>"]
        PERF["Performance Validation<br/><b>EXECUTE</b>"]
        FBO["Feedback and Optimization<br/><b>SKIP</b>"]
    end

    Start --> WD
    WD --> RE
    RE --> RA
    RA --> US
    US --> WP
    WP --> AD
    AD --> UG
    UG --> FD
    FD --> NFRA
    NFRA --> NFRD
    NFRD -.-> ID
    NFRD --> CG
    CG -.->|"다음 unit"| FD
    CG --> BT
    BT --> PERF
    PERF --> End(["완료"])

    style WD fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style RE fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style RA fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style US fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style WP fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style AD fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style UG fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style FD fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style NFRA fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style NFRD fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style ID fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style CG fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style BT fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style DPL fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style ENV fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style DEX fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style OBS fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style INC fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style PERF fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style FBO fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style INCEPTION fill:#BBDEFB,stroke:#1565C0,stroke-width:3px,color:#000
    style CONSTRUCTION fill:#C8E6C9,stroke:#2E7D32,stroke-width:3px,color:#000
    style OPERATIONS fill:#FFF59D,stroke:#F57F17,stroke-width:3px,color:#000
    style Start fill:#CE93D8,stroke:#6A1B9A,stroke-width:3px,color:#000
    style End fill:#CE93D8,stroke:#6A1B9A,stroke-width:3px,color:#000

    linkStyle default stroke:#333,stroke-width:2px
```

### 텍스트 대안

```
INCEPTION
  Workspace Detection      COMPLETED
  Reverse Engineering      COMPLETED
  Requirements Analysis    COMPLETED
  User Stories             COMPLETED
  Workflow Planning        COMPLETED
  Application Design       EXECUTE
  Units Generation         EXECUTE
CONSTRUCTION (unit 마다 반복)
  Functional Design        EXECUTE
  NFR Requirements         EXECUTE
  NFR Design               EXECUTE
  Infrastructure Design    SKIP
  Code Generation          EXECUTE
  Build and Test           EXECUTE (모든 unit 뒤 1회)
OPERATIONS
  Deployment Pipeline      SKIP
  Environment Provisioning SKIP
  Deployment Execution     SKIP
  Observability Setup      SKIP
  Incident Response        SKIP
  Performance Validation   EXECUTE
  Feedback and Optimization SKIP
```

## 실행할 Phase

### 🔵 INCEPTION PHASE
- [x] Workspace Detection (COMPLETED)
- [x] Reverse Engineering (COMPLETED)
- [x] Requirements Analysis (COMPLETED)
- [x] User Stories (COMPLETED)
- [x] Execution Plan (COMPLETED)
- [x] Application Design - EXECUTE (COMPLETED)
  - **근거 (Rationale)**: 기존 코드에 컴포넌트가 없고 새 컴포넌트가 다수 필요 (프로필, 캡처, 변화 감지, 모델 호출 (Ollama · OpenAI 호환), 용어집 · 문맥, 표시 (번역 창 · 이후 오버레이), 단축키, 기록 · 캐시). 컴포넌트 경계와 의존성, 특히 표시 · 모델 호출을 바꿔 끼울 수 있는 구조 (NFR-06, AC-05-4, AC-22-4) 를 먼저 정해야 함
- [x] Units Generation - EXECUTE (COMPLETED)
  - **근거 (Rationale)**: 스토리 22개가 epic 5개 (E0 ~ E4) 와 진행 순서 (1차 → 2차 → 오버레이 → 3차) 로 나뉘어 있어, 구현 단위와 순서를 정해야 함. E3 · E4 는 상세화를 뒤로 미뤘으므로 unit 도 나중 진행 · 재계획 대상으로 표시

### 🟢 CONSTRUCTION PHASE
(unit 별 진행 상태는 `aidlc-docs/aidlc-state.md` 의 Units 표에서 관리)
(unit 별 stage 는 아래가 기본 결정이며, Units Generation 뒤 unit 마다 해당 여부를 다시 확인한다. 예: 설정 위주의 작은 unit 은 Functional Design 을 건너뛸 수 있음)

- [ ] Functional Design - EXECUTE
  - **근거 (Rationale)**: 설계로 미룬 비즈니스 로직이 많음 - 대사 타이핑 효과 처리 · 변화 감지 시점 (FR-03), 캐시 판정 기준 (FR-13), 용어집 적용 · 불일치 판정 (FR-09), 후보 추출 규칙 (FR-11), 결과 검증 · 재시도 (FR-04), 재번역 루프 (FR-14), 프로필 · 기록 · 캐시 데이터 형식
- [ ] NFR Requirements - EXECUTE
  - **근거 (Rationale)**: 측정 가능한 성능 NFR (3초, FPS 80%, VRAM 상한 산식) 이 있고, 기술 스택 선택이 남아 있음 (화면 캡처 방식 · 라이브러리, 번역 창 UI, 전역 단축키, 이미지 처리, 모델 · 서빙 도구 후보)
- [ ] NFR Design - EXECUTE
  - **근거 (Rationale)**: NFR 을 구조에 반영해야 함 - 캡처 · 번역 · 표시의 비동기 처리, 영역 자르기 · 축소, 요청 제한 시간 · 재시도, 캐시, 3초 초과 시 조정 순서, 서버 오류 시 계속 동작
- [ ] Infrastructure Design - SKIP
  - **근거 (Rationale)**: 클라우드 · 서버 · 배포 인프라가 없음. 개인 PC 에서 Python 으로 직접 실행 (NFR-08). Ollama 는 이미 설치된 외부 프로세스이고 설정값만 바꿈. 외부 엔드포인트도 주소 · 키 설정뿐
- [ ] Code Generation - EXECUTE (ALWAYS)
  - **근거 (Rationale)**: 구현 계획과 코드 생성 필요
- [ ] Build and Test - EXECUTE (ALWAYS)
  - **근거 (Rationale)**: 빌드, 테스트, 검증 필요. 저장된 스크린샷 · 가짜 응답 기반 단위 · 통합 테스트 (NFR-07)

### 🟡 OPERATIONS PHASE
- [ ] Deployment Pipeline - SKIP
  - **근거 (Rationale)**: 배포 대상 없음. 개인 PC 에서 스크립트 직접 실행, 실행 파일 패키징도 범위 밖
- [ ] Environment Provisioning - SKIP
  - **근거 (Rationale)**: 실행 환경 (Windows 11, Python 3.12, Ollama, GPU) 이 이미 준비되어 있음. 의존성 설치는 Build and Test 지침에 포함
- [ ] Deployment Execution - SKIP
  - **근거 (Rationale)**: 확인된 배포 대상 없음
- [ ] Observability Setup - SKIP
  - **근거 (Rationale)**: 운영 서비스가 아닌 개인용 프로그램. 관측 수단은 번역 기록 (FR-12, 소요 시간 포함) 으로 충분
- [ ] Incident Response - SKIP
  - **근거 (Rationale)**: 운영 서비스 아님. 서버 오류 시 동작은 NFR-05 로 프로그램 안에서 처리
- [ ] Performance Validation - EXECUTE
  - **근거 (Rationale)**: 성능 NFR 을 실제 환경에서만 확인할 수 있음 - 게임 (2560x1440) 실행 중 응답 시간 90% 3초 이내 (AC-07-4), VRAM 측정 · 상한 (AC-07-5), 30분 플레이 FPS 80% 이상 (AC-07-6). 실행 환경 (사용자 PC) 은 확인됨. 게임 실행 · 측정은 사용자가 하고, AI 는 측정 절차 · 판정 · 결과 정리를 맡음
- [ ] Feedback & Optimization - SKIP
  - **근거 (Rationale)**: 아직 운영 데이터 없음. 성능 미달 시 조정은 NFR-01 의 조정 순서로 Performance Validation 안에서 다룸

## 패키지 변경 순서 (Brownfield 전용)
단일 패키지라 패키지 간 순서는 없음. 패키지 안의 진행 순서 (unit 순서는 Units Generation 에서 확정):

1. **E0 공통 기반** - 다른 모든 스토리가 의존 (프로필 · 설정 · 캡처 · 모델 호출 · 번역 창)
2. **E1 일반 대사 (1차)** - E0 위에 자동 번역 · 용어집 · 문맥 · 단축키 · 기록 · 캐시
3. **E2 메뉴 · 아이템 · 증거품 (2차)** - E1 의 감지 · 번역 흐름을 다른 화면 종류로 확장
4. **E3 오버레이** - E2 완료 뒤 US-22 구체화 후 진행 (표시 부분 교체)
5. **E4 학급재판 (3차)** - 오버레이 완료 뒤 US-21 구체화 후 진행

- **업데이트 방식**: Sequential
- **Critical Path**: E0 (모델 호출 · 캡처 · 표시), 그리고 응답 시간 측정 결과 (모델 · 영역 · 축소 결정)
- **테스트 체크포인트**: E0 완료 시 슈퍼 단간론파2 스크린샷 (`test/data/`) 으로 번역 창 표시 확인, E1 완료 시 US-18 (실제 플레이 확인), E2 완료 시 메뉴 · 아이템 화면 확인
- **롤백 전략**: 기존 `translate.py` 는 새 구조로 옮긴 뒤에도 Code Generation 계획에서 처리 방법 (측정 도구로 유지 또는 대체) 을 정함. 파일 기반 데이터라 되돌리기 쉬움

## 예상 일정
- **전체 Phase 수**: 실행 stage 9개 (Inception 2 + Construction unit 별 4 + Build and Test 1 + Operations 1, 완료 5 제외)
- **예상 소요 기간**: 정확한 추정 어려움. Inception 남은 2 stage 는 질문 · 답변 왕복 포함 1 ~ 2 세션. Construction 은 unit 수에 비례하며, E3 · E4 는 앞 단계 완료 뒤 재계획이 필요하므로 이번 진행 범위는 E0 ~ E2 를 우선으로 봄

## 성공 기준
- **주 목표**: 슈퍼 단간론파2 를 플레이하며 대사 · 메뉴 · 아이템 화면의 한국어 번역을 조작 없이 3초 안에 읽을 수 있음 (이후 오버레이 · 학급재판으로 확장)
- **핵심 결과물**: 모듈화된 번역 프로그램 (작업 공간 루트), 슈퍼 단간론파2 프로필 · 용어집, 설정 파일, 의존성 파일, 테스트, 성능 검증 결과
- **품질 게이트**:
  - 모든 Must 스토리의 AC 충족 (E3 · E4 는 구체화 후)
  - 게임 · 모델 없이 도는 테스트 통과 (NFR-07)
  - Performance Validation 에서 NFR-01 · NFR-02 · NFR-03 기준 충족 또는 조정 결과 기록
  - US-18 실제 플레이 확인에서 사용자가 품질 수용
- **통합 테스트**: 캡처 → 감지 → 번역 → 표시 → 기록 · 캐시가 저장된 스크린샷 연속 입력으로 함께 동작
- **운영 준비**: 해당 없음 (모니터링 · 알림 대신 번역 기록 · 오류 표시)

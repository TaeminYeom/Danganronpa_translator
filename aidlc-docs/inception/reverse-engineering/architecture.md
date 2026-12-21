# 시스템 아키텍처 (System Architecture)

## 시스템 개요

단일 Python 스크립트 (`translate.py`) 가 같은 PC 에서 실행 중인 Ollama 서버에 HTTP 로 요청을 보내는 2-프로세스 구조이다. 게임 화면 캡처, 화면 변화 감지, 번역 결과 표시 (오버레이) 기능은 아직 없다. 입력은 디스크에 저장된 이미지 1장이고 출력은 콘솔 텍스트이다.

실행 환경 (requirements.md 기준): Windows, i7-10700K, DDR4 64GB, RTX 3090 24GB. 게임과 모델 서빙이 같은 PC 의 CPU · GPU · VRAM 을 나눠 쓴다.

## 아키텍처 도식

```mermaid
flowchart TB
    subgraph PC["Windows PC (단일 장비)"]
        subgraph Script["translate.py (Python 3.12)"]
            Load["이미지 로드 + base64"]
            Req["요청 payload 구성"]
            Call1["1회 호출 + 시간 출력"]
            Bench["5회 반복 측정"]
        end
        Img[("a.webp<br/>로컬 파일")]
        subgraph OllamaSrv["Ollama 서버 :11501"]
            Model["Qwen3.8-27B-Uncensored<br/>(VLM, GPU 상주)"]
        end
        Game["게임 프로세스<br/>(현재 코드와 연결 없음)"]
        GPU[("RTX 3090 24GB")]
    end

    Img --> Load --> Req --> Call1
    Req --> Bench
    Call1 -->|"POST /api/chat"| OllamaSrv
    Bench -->|"POST /api/chat x5"| OllamaSrv
    Model --- GPU
    Game -.- GPU
```

### 텍스트 대안

```
Windows PC
  translate.py : a.webp 로드 -> base64 -> payload -> POST /api/chat (1회 + 5회 반복)
  Ollama :11501 : Qwen3.8-27B-Uncensored (VLM), keep_alive=-1 로 GPU 상주
  게임 프로세스 : 현재 코드와 연결 없음, GPU 를 모델과 공유
```

## 컴포넌트 설명

### translate.py

- **목적**: VLM 1단계 번역의 품질 · 지연 시간 확인
- **책임**: 이미지 인코딩, 요청 구성, API 호출, 결과 · 시간 출력, 반복 측정
- **의존성**: `requests` 패키지, Ollama 서버 (`http://127.0.0.1:11501`), 로컬 파일 `a.webp`
- **유형**: Application (실험 스크립트)

### Ollama 서버 (외부 프로세스, 저장소 밖)

- **목적**: 로컬 LLM · VLM 서빙
- **책임**: 모델 로드 · 상주, Chat API 제공, 단계별 시간 정보 반환
- **의존성**: GPU (RTX 3090), 모델 `orcarouter/Qwen3.8-27B-Uncensored:latest`
- **유형**: 외부 서비스 (저장소에 설정 · 실행 스크립트 없음, 기본 포트 11434 가 아닌 11501 사용)

### 테스트 이미지

- **목적**: 입력 샘플
- **유형**: Test 데이터

## 데이터 흐름

```mermaid
sequenceDiagram
    participant S as translate.py
    participant F as a.webp
    participant O as Ollama :11501
    participant M as VLM

    S->>F: 바이너리 읽기
    F-->>S: 이미지 바이트
    S->>S: base64 인코딩, payload 구성
    S->>O: POST /api/chat (stream=false, think=false, keep_alive=-1)
    O->>M: 이미지 + 지시문 (num_ctx 4096, num_predict 256, temperature 0.1)
    M-->>O: JSON 텍스트 (speaker, source, translation)
    O-->>S: message.content + duration · token 수
    S->>S: 결과와 시간 출력
    loop 5회
        S->>O: 같은 payload 로 POST /api/chat (Session 재사용)
        O-->>S: 응답 + duration
        S->>S: load / prefill / decode / total / wall 출력
    end
```

### 텍스트 대안

```
1. translate.py 가 a.webp 를 읽어 base64 로 인코딩
2. POST /api/chat -> VLM 이 JSON 텍스트 생성 -> 결과 + 시간 출력
3. 같은 요청을 5회 반복하며 단계별 시간 출력
```

## 연동 지점

- **외부 API**: Ollama Chat API `POST http://127.0.0.1:11501/api/chat` - 이미지 포함 대화 요청으로 글자 인식 + 번역
- **데이터베이스**: 없음
- **서드파티 서비스**: 없음 (모두 로컬). 모델 파일은 Ollama 레지스트리의 `orcarouter/Qwen3.8-27B-Uncensored` 에서 받은 것으로 보임

## 인프라 컴포넌트

- **인프라 정의 (IaC)**: 없음
- **배포 모델**: 없음 (개인 PC 에서 스크립트 직접 실행)
- **네트워킹**: localhost (127.0.0.1) HTTP 통신만 사용. 인증 · TLS 없음

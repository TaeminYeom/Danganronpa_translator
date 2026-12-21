# 코드 구조 (Code Structure)

## 빌드 시스템

- **유형**: 없음 (빌드 · 패키지 관리 파일 없음: `requirements.txt`, `pyproject.toml` 등 없음)
- **설정**: 없음. `python translate.py` 로 직접 실행하는 형태. 실행 전 `requests` 설치와 Ollama 서버 (포트 11501) 실행이 필요

## 주요 클래스/모듈

클래스 · 함수 정의 없음. 모듈 최상위에 순서대로 실행되는 코드만 있다.

```mermaid
flowchart TB
    M["translate.py (모듈 최상위)"]
    B1["1. 이미지 로드 · base64 (line 5-6)"]
    B2["2. payload 정의 (line 8-30)"]
    B3["3. 단일 호출 + 결과 · 시간 출력 (line 32-53)"]
    B4["4. Session 으로 5회 반복 측정 (line 58-77)"]
    M --> B1 --> B2 --> B3 --> B4
```

### 텍스트 대안

```
translate.py
  1. 이미지 로드 · base64      (line 5-6)
  2. payload 정의              (line 8-30)
  3. 단일 호출 + 출력          (line 32-53)
  4. 5회 반복 측정             (line 58-77)
```

### 기존 파일 목록

- `translate.py` - VLM 번역 요청과 지연 시간 측정 프로토타입 (77줄)
- `a.webp` - 테스트 입력 이미지 (CHAPTER 1 대사 화면, 코드에서 사용)
- `제목 없음.webp` - 테스트 이미지 (PROLOGUE 대사 화면, 코드에서 미사용)
- `requirements.md` - 사용자가 작성한 요구사항 메모 (Python 의존성 파일이 아님)

AI-DLC 도구 파일 (`.claude/`, `.aidlc-rule-details/`, `aidlc-docs/`) 은 애플리케이션 코드가 아니므로 제외

## 설계 패턴

### 절차형 스크립트 (Procedural Script)

- **위치**: `translate.py` 전체
- **목적**: 빠른 실험
- **구현**: 함수 없이 최상위 코드가 위에서 아래로 실행됨. 설정값 (모델 이름, URL, 이미지 경로, 생성 옵션) 이 코드에 직접 적혀 있음

### 구조화 출력 지시 (Prompted JSON Output)

- **위치**: `translate.py` line 13-18 (지시문)
- **목적**: 화자 · 원문 · 번역을 분리된 필드로 받기
- **구현**: 지시문으로 "JSON만 출력하라" 고 요구. Ollama 의 `format` (JSON schema) 옵션은 사용하지 않으며, 응답을 JSON 으로 파싱 · 검증하지 않고 문자열 그대로 출력

### 모델 상주 (Keep Alive)

- **위치**: `translate.py` line 24 (`"keep_alive": -1`)
- **목적**: 매 요청마다 모델을 다시 로드하는 지연 제거
- **구현**: 모델이 VRAM 에 무기한 상주. 게임과 VRAM 을 나눠 쓰는 점과 맞물림

### HTTP 연결 재사용

- **위치**: `translate.py` line 58 (`requests.Session()`)
- **목적**: 반복 측정 시 TCP 연결 재사용
- **구현**: 첫 단일 호출은 Session 없이 `requests.post`, 반복 측정만 Session 사용

## 핵심 의존성

### requests

- **버전**: 고정 없음 (현재 환경 설치 버전 2.34.2)
- **사용**: `requests.post`, `requests.Session().post`, `raise_for_status()`, `.json()`
- **목적**: Ollama HTTP API 호출

### Python 표준 라이브러리 (base64, time)

- **버전**: Python 3.12.10 (현재 환경)
- **사용**: `base64.b64encode` (이미지 인코딩), `time.perf_counter` (wall time 측정)
- **목적**: 이미지 전송 형식 변환, 시간 측정

# 의존성 (Dependencies)

## 내부 의존성

```mermaid
flowchart LR
    T["translate.py"]
    A[("a.webp")]
    R["requests"]
    O["Ollama :11501"]
    T -->|"파일 읽기 (Runtime)"| A
    T -->|"import (Runtime)"| R
    T -->|"HTTP (Runtime)"| O
```

### 텍스트 대안

```
translate.py --(파일 읽기)--> a.webp
translate.py --(import)-----> requests
translate.py --(HTTP)-------> Ollama :11501
```

### translate.py 가 a.webp 에 의존

- **유형**: Runtime
- **이유**: 입력 이미지 경로가 상대 경로 `"a.webp"` 로 고정. 작업 디렉터리가 저장소 루트가 아니면 실행 실패

### translate.py 가 Ollama 서버에 의존

- **유형**: Runtime
- **이유**: 번역 수행 주체. 서버가 꺼져 있거나 모델이 없으면 `requests` 연결 오류 · HTTP 오류로 종료

## 외부 의존성

### requests

- **버전**: 고정 없음 (현재 환경 2.34.2)
- **목적**: Ollama HTTP API 호출
- **라이선스**: Apache-2.0

### Ollama

- **버전**: 미확인
- **목적**: 로컬 모델 서빙 (저장소 밖 별도 설치)
- **라이선스**: MIT

### orcarouter/Qwen3.8-27B-Uncensored

- **버전**: `latest` 태그 (고정 없음)
- **목적**: 이미지 속 일본어 인식 + 한국어 번역
- **라이선스**: 미확인 (커뮤니티 파생 모델. 원 모델 Qwen 계열 라이선스와 파생 모델 조건 확인 필요)

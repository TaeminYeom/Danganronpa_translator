# 기술 스택 결정 (Tech Stack Decisions) - U0 latency-spike

라이브러리 버전은 Code Generation 에서 `.venv` 에 설치할 때의 안정판을 `requirements.txt` 에 `==` 로 고정한다 (지금 버전 번호를 정하지 않음).

## 결정 표

| 영역 | 결정 | 선택 근거 | 고려한 다른 안 |
| --- | --- | --- | --- |
| 언어 · 실행 | Python 3.12 (지금 3.12.10 설치됨), 프로젝트 `.venv` | NFR-08, Q11 A. 시스템 Python 과 분리해 의존성 고정 | 시스템 Python 에 설치 (Q11 C) |
| 의존성 관리 | `requirements.txt`, `==` 고정 | Q11 A. 측정 재현성 (NFR-U0-23) | `>=` 최소 버전 (Q11 B) |
| 모델 서버 | Ollama 0.40.25, `127.0.0.1:11501`, `OLLAMA_CONTEXT_LENGTH=8192`, `OLLAMA_KEEP_ALIVE=-1` | 이미 설치 · 사용 중. `/v1` 이 문맥 · 유지 시간을 요청마다 받지 않아 서버 설정으로 고정 (Q5 A). 전체 화면 입력 토큰 약 2,100 개라 8192 로 충분 | 문맥 4096 유지 (Q5 B), 기본 32768 (VRAM 더 씀) |
| 모델 | `orcarouter/Qwen3.8-27B-Uncensored:latest` (27.3B, Q4_K_M) 하나 | Q1 A. NFR-01 조정 순서상 작은 모델은 통과 조합이 없을 때 추가 (측정 결과: Step 14 에서 사용자가 받은 후보까지 비교한 뒤 `gemma4:26b` 로 결정, 대안 Qwen3.8-27B. `../model-decision.md`) | 작은 VLM 동시 측정 (Q1 B), 외부 엔드포인트 비교 (Q1 C) |
| 모델 호출 방식 | OpenAI 호환 `/v1/chat/completions`, `reasoning_effort: "none"`, 기본 `stream: false` (첫 토큰 시간은 아래 절) | Application Design Q9 B, 확인 측정 #2 (think 꺼짐 확인) | Ollama 전용 `/api/chat` (Q3 B 조건부 대안으로 보류) |
| 호출 라이브러리 | `openai` 공식 SDK (`base_url` = 서버 주소, 로컬은 자리 채움 키) | Q7 B. 외부 엔드포인트 전환 시 같은 코드, `reasoning_effort` 를 정식 인자로 받음, 스트리밍 처리 내장 | `requests` (Q7 A), `httpx` 직접 사용 (Q7 C) |
| Ollama 정보 조회 | `httpx` 로 `/api/version`, `/api/ps` 조회 (`openai` SDK 가 이미 의존하는 라이브러리, 직접 쓰므로 `requirements.txt` 에도 고정) | 서버 정보 기록 (NFR-U0-10), VRAM 모드의 모델 로드 확인 (BR-U0-27). 새 라이브러리 종류를 늘리지 않음 | `requests` 추가 사용 |
| 응답 형식 | 프롬프트로 JSON 요청 + 너그러운 해석, `response_format` 안 씀 | Q8 A. 외부 엔드포인트 호환성, BR-U0-10 이 코드 블록 응답 처리 | `json_object` 강제 (Q8 B), 둘 다 측정 (Q8 C) |
| 출력 토큰 | `max_tokens` 512 | Q9 B. 4개 항목 JSON 확인 측정에서 73 토큰, 긴 대사 · 예외 상황 여유 | 256 (Q9 A), 384 (Q9 C) |
| 이미지 처리 | `Pillow`: 자르기 · 축소 (비율 1.0, 0.5) · PNG 인코딩 | Q6 A (PNG), BR-U0-05 ~ 08. Python 이미지 처리 표준 | JPEG 90 (Q6 B), 두 형식 측정 (Q6 C) |
| 설정 · 목록 파일 | `PyYAML` (지금 설치됨): `test/data/manifest.yaml`, 측정 설정 | Application Design 결정 (사용자 편집 파일 = YAML) | - |
| GPU 메모리 읽기 | `nvidia-smi` 명령 (subprocess, 1초 간격) | Q10 A. 설치 불필요, 지금 동작 확인 (드라이버 610.88) | `nvidia-ml-py` (Q10 B) |
| 시험 | `pytest` | Q12 A. 가짜 응답 · 경계값 시험을 짧게 작성 | `unittest` (Q12 B) |
| 결과 파일 | 표준 라이브러리 `csv`, MD 는 문자열 생성 | 의존성 없이 BR-U0-22 형식 충족 | pandas (불필요한 의존성) |
| 통계 | 표준 라이브러리 `statistics.median` + nearest-rank p90 직접 계산 | BR-U0-19 의 정의를 그대로 구현 · 시험 | numpy (불필요한 의존성) |

## 첫 토큰 시간 (BR-U0-17)

- 기본은 `stream: false` 로 전체 응답 시간을 잰다 (판정 기준)
- 첫 토큰 시간은 BR-U0-17 대로 "얻을 수 있을 때만" 기록한다. `openai` SDK 의 스트리밍으로 얻을 수 있으므로, 측정 도구에 스트리밍 사용 여부 옵션을 두고 기본값은 Code Generation 계획에서 정한다 (스트리밍 여부가 전체 시간에 주는 영향을 확인한 뒤)

## 보류된 결정 (조건부)

| 조건 | 조치 | 근거 |
| --- | --- | --- |
| 새 모델 후보가 `reasoning_effort: "none"` 으로 think 가 꺼지지 않음 | ModelClient 에 Ollama 전용 `/api/chat` (`think: false`) 경로 추가. 그 경로는 `httpx` 로 호출 | Q3 B, NFR-U0-03 |
| 통과 조합 없음 | NFR-01 조정 순서의 다음 조치 (더 작은 모델 → 외부 엔드포인트). 외부 엔드포인트는 사용자가 고를 때만, 키 규칙 NFR-U0-18 | BR-U0-24, Q1 A |

## 사용자 작업 (Code Generation 측정 전)

1. Windows 사용자 환경 변수 추가: `OLLAMA_CONTEXT_LENGTH=8192`, `OLLAMA_KEEP_ALIVE=-1` (지금 미설정 확인, `OLLAMA_HOST=127.0.0.1:11501` 은 설정됨)
2. Ollama 다시 시작

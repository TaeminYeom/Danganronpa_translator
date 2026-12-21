# API 문서 (API Documentation)

이 저장소는 API 를 **제공하지 않는다**. 외부 API (Ollama) 를 **호출만** 한다. 아래 REST API 는 `translate.py` 가 사용하는 외부 API 이다.

## REST API

### Ollama Chat (호출 대상, 외부)

- **Method**: POST
- **Path**: `http://127.0.0.1:11501/api/chat`
- **목적**: 이미지가 포함된 대화 요청을 보내 화면 속 일본어 대사의 화자 · 원문 · 한국어 번역을 받음
- **요청**: (`translate.py` line 8-30)

| 필드 | 값 | 의미 |
| --- | --- | --- |
| `model` | `orcarouter/Qwen3.8-27B-Uncensored:latest` | 사용할 VLM |
| `messages[0].role` | `user` | 사용자 메시지 1개 (system 메시지 없음) |
| `messages[0].content` | 화자 · 원문 추출 후 한국어 번역, `speaker` · `source` · `translation` 필드 JSON 만 출력하라는 한국어 지시문 | 번역 지시 |
| `messages[0].images` | `[base64 문자열]` | 입력 스크린샷 |
| `think` | `false` | 추론 (thinking) 출력 끔 |
| `stream` | `false` | 한 번에 전체 응답 |
| `keep_alive` | `-1` | 모델을 메모리에 무기한 유지 |
| `options.num_ctx` | `4096` | context 길이 |
| `options.num_predict` | `256` | 최대 생성 token 수 |
| `options.temperature` | `0.1` | 낮은 무작위성 |

- **응답**: 코드가 사용하는 필드

| 필드 | 사용 위치 | 의미 |
| --- | --- | --- |
| `message.content` | line 41 | 모델 출력 (JSON 형식 텍스트, 파싱하지 않음) |
| `load_duration` | line 43-49, 72-75 | 모델 로드 시간 (ns) |
| `prompt_eval_duration` | 같음 | 입력 처리 (prefill) 시간 (ns) |
| `eval_duration` | 같음 | 출력 생성 (decode) 시간 (ns) |
| `total_duration` | 같음 | 서버 측 전체 시간 (ns) |
| `prompt_eval_count` | line 51 | 입력 token 수 (이미지 token 포함) |
| `eval_count` | line 52 | 출력 token 수 |

## 내부 API

없음. 함수 · 클래스 정의가 없어 다른 코드에서 재사용할 수 있는 인터페이스가 없다.

## 데이터 모델

### 번역 결과 (모델 출력, 지시문으로만 정의)

- **필드**:
  - `speaker` - 화자 이름 (일본어 또는 번역 여부 미정의)
  - `source` - 일본어 원문
  - `translation` - 한국어 번역
- **관계**: 없음
- **검증**: 없음. 지시문으로 형식만 요청하며 코드에서 JSON 파싱 · 필드 존재 확인을 하지 않음. 모델이 코드 블록 (```json) 으로 감싸거나 다른 텍스트를 붙여도 그대로 출력됨

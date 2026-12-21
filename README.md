# 게임 화면 번역기 (Screen Translator)

**슈퍼 단간론파2** 의 일본어 게임 화면을 캡처해 VLM (이미지를 읽는 언어 모델) 으로 읽고, 한국어 번역을 옆 모니터의 창에 띄우는 Windows 프로그램입니다.
출시 예정인 **슈퍼 단간론파 2x2** 에 쓰기 전에 만들어 보는 시제품이기도 합니다. 2x2 는 엔진 코드를 고치지 않고 게임 프로필을 하나 더 추가해서 지원하는 것이 목표입니다.

> **현재 상태**: 첫 단계 (U0) 인 **응답 시간 측정 도구**만 있습니다. 실제로 게임을 번역하는 프로그램 (`python main.py`) 은 다음 단계 (U1) 에서 만듭니다.

## 목표

- 대사가 바뀌면 사용자가 아무것도 누르지 않아도 번역이 뜬다
- 대사가 다 나타난 뒤 **3초 안에** 번역이 표시된다 (기록된 대사의 90% 이상 기준)
- 게임과 같은 PC 에서 **로컬 모델**로 처리한다 (RTX 3090 24GB 를 게임과 나눠 씀)
- 고유명사는 용어집대로, 화자 이름은 한국어 표기로 일관되게 옮긴다
- 게임별 정보 (캡처 대상, 화면 영역, 용어집, 프롬프트 보조 정보) 는 프로필 파일로 분리한다

번역 방식은 **VLM 한 번 호출**입니다. 잘라낸 화면 이미지를 보내면 모델이 화자 · 일본어 원문 · 한국어 번역을 JSON 으로 돌려줍니다. OCR 결과를 번역 모델에 넘기는 2단계 방식은 지금 범위에서 제외했습니다 (요구사항 FR-04).

## 처리 흐름 (계획)

```
게임 화면 캡처 → 대사 영역 변화 감지 → 영역 자르기 · 축소 → VLM (Ollama, OpenAI 호환 API)
   → 결과 형식 검증 → 용어집 · 화자 표기 적용 → 번역 창 표시 · 기록 · 캐시
```

- 화면이 바뀌지 않으면 모델을 부르지 않습니다
- 기본은 로컬 Ollama 입니다. 로컬 속도가 모자라면 사용자가 설정으로 고른 경우에만 OpenAI 호환 외부 엔드포인트를 씁니다 (이때 화면 이미지와 대사가 외부로 전송됨)

## 개발 단계

| 단계 | 이름 | 완료되면 할 수 있는 것 | 상태 |
| --- | --- | --- | --- |
| U0 | latency-spike (응답 시간 측정) | 저장된 스크린샷으로 모델 · 영역 · 축소 조합별 응답 시간을 재고, 쓸 모델 · 방식을 정함 | 완료 |
| U1 | core-pipeline (기본 번역 흐름) | `python main.py --profile sdr2` 실행 → 단축키로 현재 대사를 번역 (먼저 구현), 이어서 대사가 바뀌면 자동으로 번역 창에 번역이 뜸 | 다음 차례 |
| U2 | translation-quality (번역 품질) | 용어집 · 화자 표기 · 직전 대사 문맥 반영 | 예정 |
| U3 | control-storage (조작 · 저장) | 나머지 단축키 (켜기 · 끄기, 원문 보기), 번역 기록 · 캐시, 설정 즉시 적용, 서버 전환 | 예정 |
| U4 | menu-item-screens (메뉴 · 아이템) | 메뉴 · 아이템 · 증거품 화면 번역 | 예정 |
| U5 | overlay (오버레이) | 게임 화면 위 자막으로 표시 | 예정 |
| U6 | class-trial (학급재판) | 학급재판 미니게임 화면 번역 | 예정 |

## U0 결과 요약

슈퍼 단간론파2 스크린샷 20장으로 모델 9개를 비교했습니다 (2560x1440 화면, 이미지당 3회).

| 고른 조합 | 값 |
| --- | --- |
| 모델 | `gemma4:26b` (Ollama) |
| 영역 | `dialogue_stacked`: 왼쪽 세로 이름 띠를 시계 방향 90° 돌려 위에 붙이고, 그 아래 대사 띠를 붙인 이미지 |
| 축소 | 0.5 (1280 폭) |
| 응답 시간 | 중앙값 0.80초, 90번째 백분위 0.94초 (목표 3초) |
| 화자 인식 | 30 / 30 (대사창형), 30 / 30 (소설형) |
| 게임 실행 중 | VRAM 최대 21.8 GB / 24 GB, 게임 끊김 없음 (실제 플레이 확인) |

대안은 `Qwen3.8-27B` 입니다. 자세한 내용은 아래 문서에 있습니다.

- 결정 기록: [aidlc-docs/construction/latency-spike/model-decision.md](aidlc-docs/construction/latency-spike/model-decision.md)
- 모델별 비교: [aidlc-docs/construction/latency-spike/model-comparison.md](aidlc-docs/construction/latency-spike/model-comparison.md)

## 실행 환경

- Windows 11, Python 3.12
- NVIDIA GPU (`nvidia-smi` 사용). 개발 PC 는 i7-10700K, DDR4 64GB, RTX 3090 24GB
- [Ollama](https://ollama.com) (OpenAI 호환 `/v1` 사용)
- 게임 해상도 2560x1440

## 준비

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Ollama 설정 (한 번)

1. Windows 사용자 환경 변수를 추가합니다.
   - `OLLAMA_CONTEXT_LENGTH` = `8192` (문맥 길이. OpenAI 호환 `/v1` 은 요청마다 정할 수 없어 서버에서 정함)
   - `OLLAMA_KEEP_ALIVE` = `-1` (모델을 계속 올려 둠)
2. Ollama 를 다시 시작합니다.
3. 측정 설정 `config/benchmark.yaml` 의 `server.base_url` 이 Ollama 주소와 같은지 확인합니다 (기본 `http://127.0.0.1:11501/v1`).

## 응답 시간 측정

측정 이미지는 `test/data/manifest.yaml` 에 적힌 대사 화면입니다. 목록을 확인한 뒤 `confirmed_by_user: true` 로 바꿔야 측정이 시작됩니다.

> 게임 스크린샷은 저작권 때문에 저장소에 들어 있지 않습니다 (`.gitignore`). 게임 (2560x1440) 에서 직접 찍은 화면을 `test/data/` 에 넣고, `manifest.yaml` 의 파일 이름 · 화면 종류를 거기에 맞춰 고쳐 쓰세요.

```powershell
# 게임을 끈 상태에서
python tools/benchmark.py run
python tools/benchmark.py run --region dialogue_stacked --scale 0.5 --model gemma4:26b   # 일부 조합만
```

- 조합 = 모델 × 영역 × 축소. 후보는 `config/benchmark.yaml` 의 `models` · `regions` · `scales`
  - 영역: `full` (화면 전체), `dialogue_box` (화면 아래 62%), `dialogue_stacked` (왼쪽 이름 띠를 시계 방향 90° 돌려 위에 + 화면 아래 띠)
- 모델을 바꿀 때 다른 모델이 VRAM 에 올라가 있으면 내립니다 (이번 측정이 올린 모델은 바로, 미리 올라가 있던 모델은 확인 뒤). `OLLAMA_KEEP_ALIVE=-1` 이라 남은 모델이 다음 측정을 느리게 하기 때문입니다
- 요청마다 다른 표시 (request id) 를 붙여 서버 캐시가 결과를 부풀리지 않게 합니다
- 조합마다 예열 1회 뒤, 이미지 전체를 3회차로 나눠 잽니다 (같은 이미지가 연달아 가지 않게)
- 판정: 소요 시간 (전처리 + 요청) 의 90번째 백분위 ≤ 3초, 시간 초과 0건
- 결과: `data/benchmarks/<날짜시각>.csv` (측정 1회 = 1줄), `.md` (조합 요약, 통과 조합의 번역 결과). `data/` 는 저장소에 올리지 않습니다

## VRAM 기록

브라우저 · VS Code 같은 무거운 앱을 끄고 게임 (2560x1440) 을 실행한 상태에서:

```powershell
python tools/benchmark.py vram              # 기본 10분, 1초 간격
python tools/benchmark.py vram --duration 300
```

기록이 끝나면 모델 VRAM 상한 (= 24,576 MB − 기록 최대치 − 1,536 MB) 을 `data/benchmarks/vram-<날짜시각>.md` 에 남깁니다.
이후 `run` 의 요약에 모델 VRAM 사용량과 이 상한이 함께 나옵니다.
단, 이 사용량은 Ollama 가 보고한 값이라 모델에 따라 틀릴 수 있습니다 (`gemma4:26b` 는 1.3 GB 로 보고, 실제 약 19.2 GB). 의심되면 `nvidia-smi` 로 모델을 올리기 전후를 비교하세요.

## 외부 엔드포인트 (선택)

`server.base_url` 을 외부 OpenAI 호환 주소로 바꾸면 이미지 · 대사가 외부로 전송되므로 실행 때 확인을 받습니다.
Ollama 가 아닌 서버는 `server.type: openai` 로 두면 Ollama 전용 조회 (버전 · VRAM · 모델 내리기) 를 건너뜁니다.
OpenAI 새 모델처럼 `max_tokens` 를 받지 않는 서버는 `generation.max_tokens_param: max_completion_tokens` 로 바꿉니다.
예시 설정: `config/benchmark-openai.yaml` (`python tools/benchmark.py run --config config/benchmark-openai.yaml`).
API 키는 설정 파일에 쓰지 말고, `server.api_key_env` 에 환경 변수 이름을 적은 뒤 그 환경 변수나 `config/secrets.yaml` (저장소 제외) 에 넣습니다.

```yaml
# config/secrets.yaml
api_keys:
  MY_API_KEY: "..."
```

## 시험

```powershell
python -m pytest
```

모델 서버 · GPU 없이 실행됩니다 (가짜 응답 · 가짜 전송 사용).

## 폴더 구성

```
screen_translator/        번역 프로그램 본체 (U1 부터 채워 나감)
  config/                 비밀 값 읽기 (환경 변수, config/secrets.yaml)
  handlers/               화면 영역 자르기 · 회전 · 축소, 대사 화면 프롬프트, 응답 JSON 해석
  translation/            OpenAI 호환 모델 클라이언트 (시간 제한, 오류 구분)
tools/
  benchmark.py            측정 도구 실행 (run, vram)
  bench/                  측정 설정 · 진행 · 통계 · 보고서 · VRAM 기록 · Ollama 정보
config/benchmark.yaml     측정 설정 (서버, 모델 후보, 영역, 축소)
config/benchmark-openai.yaml  OpenAI 외부 모델 비교 측정 설정
test/data/                측정용 슈퍼 단간론파2 스크린샷 목록 (manifest.yaml, 이미지는 저장소 제외)
test/data_2x2/            슈퍼 단간론파 2x2 스크린샷 자리 (이미지는 저장소 제외)
tests/                    pytest 시험
requirements.md           처음 적은 아이디어 메모
aidlc-docs/               요구사항 · 설계 · 결정 기록 (아래 참고)
```

## 개발 방식과 문서

이 프로젝트는 AI-DLC (AI 주도 개발 생애주기) 절차로 AI 와 함께 진행합니다. 단계마다 질문 · 답변 파일과 산출물을 남기고, 사용자가 승인한 뒤 다음 단계로 넘어갑니다.

| 문서 | 내용 |
| --- | --- |
| [aidlc-docs/aidlc-state.md](aidlc-docs/aidlc-state.md) | 지금 어느 단계인지 |
| [aidlc-docs/inception/requirements/requirements.md](aidlc-docs/inception/requirements/requirements.md) | 기능 요구 (FR) · 비기능 요구 (NFR) |
| `aidlc-docs/inception/` | 사용자 스토리, 컴포넌트 설계, 개발 단계 (Unit) 나누기 |
| `aidlc-docs/construction/latency-spike/` | U0 의 설계, 코드 요약, 측정 결과와 모델 결정 |
| [aidlc-docs/audit.md](aidlc-docs/audit.md) | 단계별 요청 · 승인 기록 |

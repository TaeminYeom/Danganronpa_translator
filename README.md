# 게임 화면 번역기 (Screen Translator)

**슈퍼 단간론파2** 의 일본어 게임 화면을 캡처해 VLM (이미지를 읽는 언어 모델) 으로 읽고, 한국어 번역을 옆 모니터의 창에 띄우는 Windows 프로그램입니다.
출시 예정인 **슈퍼 단간론파 2x2** 에 쓰기 전에 만들어 보는 시제품이기도 합니다. 2x2 는 엔진 코드를 고치지 않고 게임 프로필을 하나 더 추가해서 지원하는 것이 목표입니다.

> **현재 상태**: `python main.py --profile sdr2` 로 실행한 뒤 `F9` 를 누르면 지금 화면의 대사를 번역합니다 (실제 게임에서 확인). 대사가 바뀔 때 저절로 번역하는 기능 (`F8`) 은 플레이 녹화로 정확도를 확인하기 전이라, 시작할 때는 꺼져 있습니다.

## 목표

- 대사가 바뀌면 사용자가 아무것도 누르지 않아도 번역이 뜬다
- 대사가 다 나타난 뒤 **3초 안에** 번역이 표시된다 (기록된 대사의 90% 이상 기준)
- 게임과 같은 PC 에서 **로컬 모델**로 처리한다 (RTX 3090 24GB 를 게임과 나눠 씀)
- 고유명사는 용어집대로, 화자 이름은 한국어 표기로 일관되게 옮긴다
- 게임별 정보 (캡처 대상, 화면 영역, 용어집, 프롬프트 보조 정보) 는 프로필 파일로 분리한다

번역 방식은 **VLM 한 번 호출**입니다. 잘라낸 화면 이미지를 보내면 모델이 화자 · 일본어 원문 · 한국어 번역을 JSON 으로 돌려줍니다. OCR 결과를 번역 모델에 넘기는 2단계 방식은 지금 범위에서 제외했습니다 (요구사항 FR-04).

## 처리 흐름

```
게임 화면 캡처 → 대사 영역 변화 감지 → 영역 자르기 · 축소 → VLM (Ollama, OpenAI 호환 API)
   → 결과 형식 검증 → 용어집 · 화자 표기 적용 → 번역 창 표시 · 기록 · 캐시
```

- 한 번 번역한 대사가 다시 나오면 모델을 부르지 않고 저장된 번역을 바로 보여 줍니다 (자동 번역일 때)
- 화면이 바뀌지 않으면 모델을 부르지 않습니다
- 기본은 로컬 Ollama 입니다. 로컬 속도가 모자라면 사용자가 설정으로 고른 경우에만 OpenAI 호환 외부 엔드포인트를 씁니다 (이때 화면 이미지와 대사가 외부로 전송됨)

## 개발 단계

| 단계 | 이름 | 완료되면 할 수 있는 것 | 상태 |
| --- | --- | --- | --- |
| U0 | latency-spike (응답 시간 측정) | 저장된 스크린샷으로 모델 · 영역 · 축소 조합별 응답 시간을 재고, 쓸 모델 · 방식을 정함 | 완료 |
| U1 | core-pipeline (기본 번역 흐름) | `python main.py --profile sdr2` 실행 → 단축키로 현재 대사를 번역 (먼저 구현), 이어서 대사가 바뀌면 자동으로 번역 창에 번역이 뜸 | 진행 중 (단축키 번역 완료, 자동 번역은 녹화로 조정 예정) |
| U2 | translation-quality (번역 품질) | 용어집 · 화자 표기 · 직전 대사 문맥 반영 | 완료 |
| U3 | control-storage (조작 · 저장) | 나머지 단축키 (켜기 · 끄기, 원문 보기, 고쳐서 다시 번역), 번역 기록 · 캐시, 설정 즉시 적용, 서버 전환 | 기능 완성, 플레이 확인 남음 |
| U4 | menu-item-screens (메뉴 · 아이템) | 메뉴 · 아이템 · 증거품 화면 번역 | 실게임 자동 번역 확인, 획득한 선물 상세 · 언령 · 저장 등 추가 화면 검증 남음 |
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
- 게임은 **테두리 없는 창 모드**로 실행. 캡처한 화면은 2560x1440 으로 맞춰 처리하며, 3840x2160 모니터에서 확인했습니다
- 마우스 · 키보드 조작 기준입니다. 컨트롤러로 조작할 때 나오는 진행 아이콘은 자동 번역이 알아보지 못합니다
- Windows HDR 을 켠 상태는 확인하지 않았습니다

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

## 번역 프로그램 실행

1. Ollama 와 게임을 켭니다. 켜는 순서는 상관없습니다.
2. 프로그램을 실행합니다. 번역 창이 뜨고, 모델이 준비될 때까지 십여 초 걸릴 수 있습니다.

   ```powershell
   .venv\Scripts\activate
   python main.py --profile sdr2
   ```

3. 게임에서 대사가 나왔을 때 `F9` 를 누르면 번역 창에 화자와 번역이 뜹니다. 끝내려면 번역 창을 닫습니다.

### 단축키

| 키 | 하는 일 |
| --- | --- |
| `F8` | 자동 번역 켜기 · 끄기. 지금 상태는 번역 창 아래에 늘 보입니다 |
| `F9` | 지금 화면을 새로 번역 |
| `Shift+F9` | 가장 최근 번역이 마음에 들지 않을 때 고쳐서 다시 번역. 게임이 다음 대사로 넘어갔어도 됩니다. 처음에는 틀린 곳만 고치고, 두 번째부터는 다른 표현으로 바꿉니다 |
| `F10` | 일본어 원문 보기 · 숨기기 |

키는 `config/settings.yaml` 의 `hotkeys` 에서 바꿉니다. 다른 프로그램이 쓰는 키면 번역 창에 알려 줍니다.

- 게임이나 Ollama 를 껐다 켜도 프로그램은 계속 기다렸다가 저절로 이어집니다
- `(화자 미확인)` 은 화자를 읽지 못했거나, 화자 이름이 원래 없는 대사라는 뜻입니다
- 대사가 아닌 화면에서도 `F9` 를 누르면 번역합니다. 프로필에 등록한 도움말 · 메인 메뉴 · 수첩 첫 화면 · 통신부 · 교칙 · 지도 · 선물은 자동 번역도 됩니다 (아래 "메뉴 · 아이템 화면 등록")
- 오류와 소요 시간은 `data/logs/app.log` 에 남습니다. 화면 이미지와 API 키는 남기지 않습니다

### 설정

| 파일 | 내용 |
| --- | --- |
| `config/settings.yaml` | 서버 주소 · 모델, 제한 시간, 단축키, 표시 줄 수 · 글자 크기, 원문 함께 표시, 자동 번역 켜기 (`auto.enabled`), 직전 대사 수, 재번역 루프 (`review.enabled`) |
| `profiles/sdr2/profile.yaml` | 게임별 값: 캡처할 게임, 번역할 화면 영역, 모델에 주는 설명, 대사 화면 판정 값, 자동으로 번역할 메뉴 · 아이템 화면 |
| `profiles/sdr2/glossary.yaml` | 용어집 (아래 참고) |

파일을 저장하면 실행 중인 프로그램에 2초 안에 적용됩니다. 잘못된 값이 있으면 그 파일의 변경을 적용하지 않고, 번역 창에 어느 항목인지 알려 줍니다.
`server.base_url` 을 외부 주소로 바꾸면 화면 이미지, 대사, 용어집이 그 서버로 전송됩니다.

재번역 루프를 켜면 번역할 때마다 틀린 곳을 확인하고 다시 번역합니다. 번역 하나에 0.5 ~ 1.5초가 더 걸리므로 기본은 꺼져 있습니다. 평소에는 `Shift+F9` 로 마음에 들지 않는 번역만 고치는 편이 빠릅니다.

### 번역 기록과 용어집 후보

| 위치 | 내용 |
| --- | --- |
| `data/records/sdr2/<날짜>.txt` | 번역한 대사 (화자, 원문, 번역, 걸린 시간) |
| `data/candidates/sdr2.yaml` | 용어집에 없는 고유명사 후보. 쓸 항목을 `glossary.yaml` 로 옮기면 여기에서 빠집니다 |
| `data/translations.db` | 위 내용의 원본과 저장된 번역 (캐시). 지우면 기록과 캐시가 사라집니다 |

```powershell
python tools/show_records.py --profile sdr2                      # 3초 안에 번역한 비율, 중앙값, 최대
python tools/show_records.py --profile sdr2 --since 2026-12-22   # 이 날짜부터
python tools/show_records.py --profile sdr2 --rebuild-text       # 위 텍스트 파일을 원본에서 다시 만들기 (프로그램을 끄고)
```

용어집, 모델, 지시문을 바꾸면 그 영향을 받는 대사만 새로 번역합니다.

### 메뉴 · 아이템 화면 등록

자동 번역은 대사와, `profiles/sdr2/profile.yaml` 의 `panels` 에 등록한 화면만 합니다. 등록하지 않은 화면은 `F9` 로 번역합니다.
화면을 등록하려면 화면에 늘 같은 색으로 칠해진 자리 1 ~ 3곳을 특징으로 적습니다. 적는 방법은 그 파일의 `panels` 위에 있습니다.

```powershell
python tools/check_screens.py --profile sdr2 --color test/data_4k/item.png 0.05 0.08 0.3 0.05   # 이 자리의 색 (x y 너비 높이, 0 ~ 1)
python tools/check_screens.py --profile sdr2               # 저장된 화면이 모두 맞게 가려지는지 확인
python tools/check_screens.py --profile sdr2 --translate   # 번역까지 확인 (Ollama 필요, 약 1분)
```

찍은 화면은 `test/data_4k/` 에 넣고 `manifest.yaml` 에 파일 이름, 종류 (`screen_type`), 등록한 이름 (`screen`) 을 적습니다.

### 용어집 고치기

> **스포일러 주의**: `glossary.yaml` 의 "이야기 뒷부분" 아래에는 결말을 짐작할 수 있는 이름과 용어가 있습니다.

`profiles/sdr2/glossary.yaml` 은 AI 가 공개 자료를 보고 쓴 초안입니다. 마음에 들지 않는 표기는 `target` 을 고치면 됩니다. 항목을 더할 때는 이렇게 적습니다.

```yaml
  - category: person              # person (인명), place (지명), term (용어)
    source: 日向 創                # 대사에 나오는 원어
    target: 히나타 하지메           # 한국어 표기
    speaker: ヒナタ ハジメ          # 화면의 화자 표기 (인명만)
    short_forms: {日向: 히나타, 創: 하지메}   # 성 · 이름만 부를 때 (인명만)
    speech: 말끝을 "~츄" 로 맺음    # 말투가 특이한 인물만
    evidence: []                  # 근거 자료 이름. 없으면 [] 로 두고 note 에 이유를 적음
    note: 직접 정함                # 설명. 모델에는 보내지 않음
```

저장하면 실행 중인 프로그램에 바로 적용됩니다. 고친 뒤에는 확인 도구로 살펴볼 수 있습니다. 게임은 켜지 않아도 됩니다.

```powershell
python tools/check_glossary.py --profile sdr2               # 잘못 적은 항목, 서로 다른 표기, 길이 검사
python tools/check_glossary.py --profile sdr2 --translate   # 저장된 대사 화면을 번역해 화자 · 용어 확인 (Ollama 필요)
```

- 잘못된 항목은 `2번째 항목 (超高校級, 4번째 줄): 빠진 항목: target` 처럼 위치와 이유를 모두 알려 줍니다
- 자료에서 확인하지 못한 항목 ("미확인") 의 목록도 보여 줍니다. 이 항목부터 살펴보는 것이 좋습니다
- 평가와 `Shift+F9` 의 품질은 `python tools/check_review.py --profile sdr2` 로 잽니다 (일부러 틀리게 만든 번역 10개를 찾고 고치는지, 약 1분)
- 용어집이 너무 길면 몇 개를 줄여야 하는지 알려 줍니다. 지금의 두 배 정도까지는 괜찮습니다

### GPU 메모리 비우기

번역 창을 닫아도 모델은 GPU 메모리에 남습니다 (약 19GB). 비우려면 Ollama 주소를 지정하고 모델을 내립니다.

```powershell
$env:OLLAMA_HOST = "127.0.0.1:11501"
ollama stop gemma4:26b
```

## 플레이 녹화와 재생 시험

자동 번역의 판정 규칙을 조정할 때 쓰는 개발용 도구입니다.

```powershell
python tools/record.py --profile sdr2 --note "오토 모드"   # 번역하면서 녹화. 번역 창을 닫으면 끝남
python tools/replay.py                                    # 저장된 녹화를 자동 번역 판정에 넣어 시험 (게임 · 모델 불필요)
```

- 결과는 `data/recordings/<날짜시각>/` 에 저장되고 저장소에는 올리지 않습니다
- 30분에 약 14GB 를 씁니다. 디스크 여유가 5GB 아래로 내려가면 녹화만 멈추고 번역은 계속됩니다
- 재생 시험은 녹화 폴더의 정답 파일 `answers.yaml` 과 비교합니다. 형식은 `tools/replay.py` 맨 위에 있습니다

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
main.py                   번역 프로그램 실행
screen_translator/        번역 프로그램 본체
  app.py                  각 부분을 연결하고 시작 · 종료
  capture/                게임 창 찾기, 화면 캡처, 끊기면 다시 시작
  recognition/            대사 · 메뉴 화면 판정, 새 대사 감지, 같은 대사 비교
  pipeline/               캡처 → 대기 → 번역 → 표시의 흐름, 서버 복구
  display/                번역 창
  control/                단축키
  storage/                번역 기록 · 캐시 · 후보 저장
  review/                 번역 평가, 재번역 요청
  config/                 설정 · 비밀 값 읽기, 설정 즉시 적용
  glossary/               용어집 읽기 · 검사, 화자 표기, 표기 불일치, 고유명사 후보
  handlers/               화면 영역 자르기 · 회전 · 축소, 요청 글 구성, 응답 JSON 해석
  translation/            OpenAI 호환 모델 클라이언트 (시간 제한, 오류 구분), 직전 대사 보관
tools/
  benchmark.py            측정 도구 실행 (run, vram)
  bench/                  측정 설정 · 진행 · 통계 · 보고서 · VRAM 기록 · Ollama 정보
  record.py, replay.py    플레이 녹화, 재생 시험
  recording/              녹화 저장 · 읽기
  check_glossary.py       용어집 확인
  check_screens.py        메뉴 · 아이템 화면 정의 확인
  check_review.py         평가 · 재번역 품질 확인
  show_records.py         응답 시간 보기, 텍스트 기록 다시 만들기
config/settings.yaml      번역 프로그램 설정
profiles/sdr2/            슈퍼 단간론파2 프로필과 용어집
config/benchmark.yaml     측정 설정 (서버, 모델 후보, 영역, 축소)
config/benchmark-openai.yaml  OpenAI 외부 모델 비교 측정 설정
test/data/                측정용 슈퍼 단간론파2 스크린샷 목록 (manifest.yaml, 이미지는 저장소 제외)
test/data_4k/             3840x2160 스크린샷 목록 (이미지는 저장소 제외)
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
| `aidlc-docs/construction/core-pipeline/` | U1 의 설계, 코드 요약, 실제 게임 확인 결과 |
| `aidlc-docs/construction/translation-quality/` | U2 의 설계, 코드 요약, 번역 확인 결과 |
| `aidlc-docs/construction/control-storage/` | U3 의 설계, 코드 요약 |
| `aidlc-docs/construction/menu-item-screens/` | U4 의 설계, 코드 요약, 화면 번역 확인 결과 |
| [aidlc-docs/audit.md](aidlc-docs/audit.md) | 단계별 요청 · 승인 기록 |

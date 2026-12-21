# 도메인 엔티티 (Domain Entities) - U0 latency-spike

**범위**: 슈퍼 단간론파2 (SDR2) 기준 (확인 Q2 A). 게임 화면 2560x1440.
**근거 표기**: 계획 질문 Q1 ~ Q11, 확인 질문 CQ1 · CQ2 (`aidlc-docs/construction/plans/latency-spike-functional-design-*.md`)

## 엔티티 목록

| 엔티티 | 설명 | 주요 속성 |
| --- | --- | --- |
| BenchmarkImage | 측정에 쓰는 저장된 스크린샷 1장 | `path`, `screen_type` (dialogue · menu · handbook 등), `game` (sdr2), `note`, `use_in_benchmark` (예 · 아니요) |
| ImageManifest | BenchmarkImage 목록 파일 (사용자가 확인) | `images: list[BenchmarkImage]`, `confirmed_by_user` |
| RegionSpec | 번역할 영역 (비율 좌표, Q5 A) | `name` (예: full, dialogue_box), `x`, `y`, `width`, `height` (모두 0 ~ 1) |
| StackedRegion | 여러 영역을 잘라 이어 붙인 영역 (Step 14 추가) | `name` (예: dialogue_stacked), `parts` = RegionPart 목록 (`region: RegionSpec`, `rotate`: 시계 방향 0 · 90 · 180 · 270). 위에서 아래로 왼쪽 정렬, 빈 곳 검은색 |
| ScaleSpec | 영역 이미지 축소 비율 (Q6 B) | `ratio` (1.0, 0.5) |
| ModelSpec | 측정할 모델 · 서버 | `name`, `endpoint` (OpenAI 호환 주소), `notes` (think 끄기 방법 등) |
| Combination | 측정 조합 1개 | `model: ModelSpec`, `region: RegionSpec 또는 StackedRegion`, `scale: ScaleSpec` |
| Run | 요청 1회의 측정 기록 | `combination`, `image`, `attempt` (0 = 예열), `preprocess_s` (자르기 · 축소 · PNG 변환), `elapsed_s` (요청 시간), `total_s` (= `preprocess_s` + `elapsed_s`), `first_token_s` (얻을 수 있을 때), `input_tokens`, `output_tokens`, `raw_text`, `outcome` (ok · parse_error · timeout · server_error), `result` |
| TranslationResult | 모델 응답을 해석한 번역 결과 | `speaker_source` (화면의 일본어 화자, 빈 값 허용), `speaker_translation` (모델의 한국어 화자, 빈 값 허용), `source` (일본어 대사), `translation` (한국어 대사) |
| CombinationSummary | 조합별 집계 | `median_s`, `p90_s`, `max_s`, `ok_count`, `parse_error_count`, `timeout_count`, `server_error_count`, `passes_3s` |
| BenchmarkSession | 측정 1회 실행 전체 | `started_at`, `game_running` (끔, Q8 C), `server_info`, `combinations`, `runs`, `summaries`, 출력 파일 경로 |
| VramSample | GPU 메모리 사용량 표본 1개 | `at`, `used_mb`, `total_mb` |
| VramReport | VRAM 기록 결과 | `duration_s`, `interval_s`, `max_used_mb`, `model_budget_mb`, `model_loaded_warning` |
| ModelDecision | 측정 뒤 사용자 결정 | `chosen: Combination` 또는 `none`, `reason`, `next_action` (없을 때: 조정 순서상 다음 조치), `decided_at` |

## 관계

```
ImageManifest 1 --- * BenchmarkImage
BenchmarkSession 1 --- * Combination ( = ModelSpec x RegionSpec x ScaleSpec )
BenchmarkSession 1 --- * Run           (Combination x BenchmarkImage x attempt)
Run 0..1 --- 1 TranslationResult       (outcome = ok 일 때만)
Combination 1 --- 1 CombinationSummary (세션 안에서)
VramReport 1 --- * VramSample
ModelDecision --- BenchmarkSession 결과 + VramReport 를 근거로 함
```

## 데이터 출처 · 저장 위치

| 데이터 | 위치 | 비고 |
| --- | --- | --- |
| 측정 이미지 | `test/data/*.jpg` (SDR2, 2560x1440, 25장) | 사용자가 찍음 |
| 이미지 목록 | `test/data/manifest.yaml` | AI 가 화면 종류를 표시해 만들고 사용자가 확인 (CQ2 A) |
| 2X2 이미지 | `test/data_2x2/a.webp`, `제목 없음.webp` | 측정 제외, 이후 2X2 프로필용으로 보관 (CQ2 A) |
| 영역 · 축소 · 모델 후보 | 측정 설정 파일 (YAML, 위치는 Code Generation) | 모델 후보 목록은 NFR Requirements 에서 정함 |
| 측정 결과 | `data/benchmarks/<날짜시각>.csv`, `.md` (Q11 A) | |
| VRAM 기록 결과 | `data/benchmarks/vram-<날짜시각>.md` | |
| 결정 기록 | `aidlc-docs/construction/latency-spike/model-decision.md` | 측정 뒤 사용자 결정을 문서로 남김 |

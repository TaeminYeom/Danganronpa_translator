# Traceability Check 결과 — ① Inception (Inception → Construction)

- **점검 시각**: 2026-12-21T23:52:41Z
- **회차**: 2 (1회차 2026-12-21T23:44:47Z: 미통과, OK 91 · GAP 0 · ORPHAN 2 · Deferred 2 · N/A 3)
- **대상 결정**: 인자 `inception` (시작 입력: "둘 다 제안대로 반영하고 재점검해줘", audit.md:1312). U0 완료 뒤, U1 시작 전 재점검
- **입력 파일**:
  - 1회차 뒤 바뀐 파일 (전부 다시 읽음)
    - aidlc-docs/inception/user-stories/stories.md
    - aidlc-docs/inception/application-design/components.md, component-methods.md, services.md, component-dependency.md
    - aidlc-docs/inception/application-design/unit-of-work.md, unit-of-work-story-map.md, unit-of-work-dependency.md
  - 바뀌지 않은 파일 (다시 읽음): aidlc-docs/inception/requirements/requirements.md, aidlc-docs/inception/application-design/application-design.md
  - 바뀌지 않은 파일 (해당 줄만 다시 확인): aidlc-docs/inception/plans/ 의 execution-plan.md, application-design-plan.md, unit-of-work-plan.md, aidlc-docs/construction/latency-spike/ 의 model-decision.md
  - 1회차에 읽은 내용을 그대로 씀: story-generation-plan.md, aidlc-state.md, latency-spike 의 business-rules.md, latency-spike-code-generation-plan.md
  - aidlc-docs/audit.md (보류 · 변경 근거, :1285-1323 새로 읽음)

## 1. 요약

| 항목 | 값 |
| --- | --- |
| 판정 | 통과 (GAP 0 · ORPHAN 0). 일관성 경고 19건은 남음 |
| 정방향 대상 수 | 94 (FR 16 · NFR 8 · AC 70) |
| OK | 92 |
| GAP | 0 |
| Deferred | 2 (AC-21-2, AC-22-5) |
| N/A | 3 (역방향 보조 항목, 정방향 0) |
| ORPHAN (역방향) | 0 |
| 커버리지 | 요구 → 스토리 16/16, AC → Unit 68/70 (나머지 2건 Deferred), NFR → 컴포넌트 8/8 |

1회차와 달라진 연결

- AC-02-4 (설정 즉시 적용) 추가 → US-02 → C01, S3 → U3
- FR-03 · AC-07-1 에 C04 (대사 여부 판별) 추가 → U1
- AC-13-1 의 캡처를 S1 캡처 스레드 (C02, C03 `mark_handled`) 가 맡음 → U1
- AC-15-1 에 수동 번역의 소요 시간과 자동 · 수동 구분 추가 → U3
- 종료 단축키 삭제

## 2. 정방향 추적 (요구 → 하위 산출물)

### ① Inception (4고리)

#### FR

| ID | 내용 요약 | User Story · AC | 컴포넌트 | Unit | 상태 | 대상 · 사유 |
| --- | --- | --- | --- | --- | --- | --- |
| FR-01 | 게임 프로필 | US-01, US-19 | C01, S4 | U1, U4 | OK | stories.md:242, components.md:127 |
| FR-02 | 화면 캡처 | US-03, US-22 | C02 | U1, U5 | OK | stories.md:243, components.md:129 |
| FR-03 | 변화 감지 · 자동 번역 | US-07, US-19 | C03, C04, S1 | U0, U1, U3, U4 | OK | stories.md:244, components.md:133 |
| FR-04 | VLM 번역 | US-04, US-07 | C05, C08, S1 | U0, U1, U3 | OK | stories.md:245. "오류를 기록" 의 담당은 경고 W6 |
| FR-05 | 번역 창 | US-05, US-08, US-13, US-22 | C12 | U1, U2, U3, U5 | OK | stories.md:246, components.md:131 |
| FR-06 | 단축키 3종 | US-12, US-13 | C13, S2 | U1, U3 | OK | stories.md:247, components.md:138-139 |
| FR-07 | 번역 대상 범위 | US-18, US-19, US-20, US-21 | C04, C05, S1 | U3, U4, U6 | OK | stories.md:248 |
| FR-08 | 직전 대사 문맥 | US-11 | C07, C01, S3 | U2, U3 | OK | stories.md:249, components.md:137 |
| FR-09 | 용어집 적용 | US-08, US-09, US-20 | C06, C05 | U2, U4 | OK | stories.md:250, components.md:134-135, 146 |
| FR-10 | 용어집 초안 | US-10 | C06 (데이터 파일) | U2 | OK | components.md:136 |
| FR-11 | 후보 수집 | US-14 | C10, C11 | U2, U3 | OK | components.md:140 |
| FR-12 | 번역 기록 | US-15 | C11, S1 | U3 | OK | components.md:141 |
| FR-13 | 번역 캐시 | US-16 | C11, C05, S1 | U3 | OK | components.md:142 |
| FR-14 | 재번역 루프 | US-17 | C09, S1 | U3 | OK | components.md:143 |
| FR-15 | 설정 · 서빙 전환 | US-02, US-06 | C01, C08, S3 | U0, U1, U3 | OK | stories.md:256, components.md:128, 132 |
| FR-16 | 오버레이 | US-22 | C12 (Overlay) | U5 | OK | components.md:148, unit-of-work.md:73-78 |

#### NFR

| ID | 내용 요약 | User Story · AC | 컴포넌트 | Unit | 상태 | 대상 · 사유 |
| --- | --- | --- | --- | --- | --- | --- |
| NFR-01 | 90% 3초 이내 | US-06, US-07, US-15, US-16 | S1, C08, C11, `tools/benchmark.py` | U0, U1, U3 | OK | application-design.md:61. 소요 시간 정의는 경고 W18 |
| NFR-02 | FPS 80% · VRAM 상한 | US-07 (AC-07-5, AC-07-6), US-22 (AC-22-3) | S1 캡처 스레드, `tools/benchmark.py` | U0, U3, U5 | OK | application-design.md:61, unit-of-work.md:34. components.md 에는 표기 없음 (경고 W10) |
| NFR-03 | 대기 CPU 5% | US-03 (AC-03-3), US-07 (AC-07-3) | C03 | U1 | OK | components.md:27 |
| NFR-04 | 품질 · 일관성 | US-09, US-18 | C06 | U2, U3 | OK | components.md:30 |
| NFR-05 | 오류 처리 | US-04 (AC-04-3) | C08, S1 | U1 | OK | components.md:32 |
| NFR-06 | 유지보수성 | US-01, US-02, US-05 | C01, C08, C12 | U1 | OK | components.md:25, application-design.md:61 |
| NFR-07 | 게임 · 모델 없이 시험 | US-04, US-09, US-16 | C03, C05, C06, C11 | U0, U1, U2, U3 | OK | application-design.md:61. 변화 감지 · 기록은 AC 없음 (경고 W9) |
| NFR-08 | 실행 환경 · 외부 전송 | US-01, US-06 | S4, C01, C08 | U0, U1, U3 | OK | application-design.md:61 |

#### AC

- Unit 근거: unit-of-work-story-map.md:9-15 (U5 · U6 은 unit-of-work.md:78, 85 도 함께)

| ID | 내용 요약 | User Story · AC | 컴포넌트 | Unit | 상태 | 대상 · 사유 |
| --- | --- | --- | --- | --- | --- | --- |
| AC-01-1 | 프로필 값 적용 | US-01 | C01, S4 | U1 | OK | US-01 (전체) |
| AC-01-2 | 새 프로필 추가로 동작 | US-01 | C01, S4 | U1 | OK | US-01 (전체) |
| AC-01-3 | 프로필 오류 안내 후 종료 | US-01 | C01, S4 | U1 | OK | US-01 (전체) |
| AC-01-4 | 의존성 파일로 설치 · 실행 | US-01 | S4, `requirements.txt` | U1 | OK | US-01 (전체) |
| AC-02-1 | 설정 항목이 파일에 있음 | US-02 | C01 | U1 | OK | 명시 |
| AC-02-2 | 다시 실행하면 적용 | US-02 | C01 | U1 | OK | 명시 |
| AC-02-3 | 기본값 사용 | US-02 | C01 | U1 | OK | 명시 |
| AC-02-4 | 재시작 없이 적용, 잘못된 값은 이전 값 유지 | US-02 | C01, S3, C12 | U3 | OK | 명시 (story map:12, 17, 28), services.md:52-69. 새 AC. 캡처 주기는 경고 W21 |
| AC-03-1 | 실제 게임 화면 캡처 | US-03 | C02 | U1 | OK | US-03 (전체) |
| AC-03-2 | 대사창 영역만 자르기 | US-03 | C02 | U1 | OK | US-03 (전체) |
| AC-03-3 | CPU 5% 이하 | US-03 | C03 | U1 | OK | US-03 (전체) |
| AC-04-1 | 세 항목으로 검증 · 변환 | US-04 | C05, C08 | U0 | OK | 명시. 시험 입력은 경고 W7 |
| AC-04-2 | 1회 재요청 · 건너뛰기 · 오류 기록 | US-04 | C05, S1 | U1 | OK | 명시. 오류 기록 담당은 경고 W6 |
| AC-04-3 | 서버 오류 시 계속 동작 | US-04 | C08, S1, C12 | U1 | OK | 명시 |
| AC-04-4 | 가짜 응답 시험 | US-04 | C05 | U0, U1 | OK | 명시 |
| AC-05-1 | 화자 · 번역 표시 | US-05 | C12 | U1 | OK | US-05 (전체) |
| AC-05-2 | 최근 N줄 | US-05 | C12 | U1 | OK | US-05 (전체) |
| AC-05-3 | 세로 모니터 · 창 위치 유지 | US-05 | C12 | U1 | OK | US-05 (전체) |
| AC-05-4 | 표시 부분 분리 | US-05 | C12 | U1 | OK | US-05 (전체) |
| AC-06-1 | Ollama 요청 | US-06 | C08 | U0 | OK | 명시. 문구는 경고 W8 |
| AC-06-2 | OpenAI 호환 요청 | US-06 | C08 | U0 | OK | 명시 |
| AC-06-3 | API 키 보관 | US-06 | C01, C08 | U3 | OK | 명시 |
| AC-06-4 | 외부는 선택 시에만 | US-06 | C01, C08 | U3 | OK | 명시 |
| AC-07-1 | 조작 없이 번역 표시 | US-07 | C03, C04 (대사 여부), S1 | U1 | OK | 명시 (story map:10, 18). 완료 기준은 경고 W20 |
| AC-07-2 | 다 나타난 화면 기준 | US-07 | C03, S1 | U1 | OK | 명시, services.md:48 |
| AC-07-3 | 변화 없으면 호출 없음 | US-07 | C03, S1 | U1 | OK | 명시 |
| AC-07-4 | 90% 3초 이내 | US-07 | S1, C11, `tools/benchmark.py` | U0 (준비), U3 (확인) | OK | 명시. 자동 번역 기준 (story map:20) |
| AC-07-5 | VRAM 상한 | US-07 | `tools/benchmark.py`, C08 | U0 (준비), U3 (확인) | OK | 명시 |
| AC-07-6 | FPS 80% · 멈춤 없음 | US-07 | S1 | U3 (확인) | OK | 명시 |
| AC-08-1 | 화자 용어집 표기 | US-08 | C06, C05 | U2 | OK | US-08 (전체). 예시 화면은 경고 W7 |
| AC-08-2 | 없는 화자는 후보로 | US-08 | C06, C05 | U2 | OK | US-08 (전체) |
| AC-09-1 | 용어집 표기대로 번역 | US-09 | C06, C05 | U2 | OK | US-09 (전체) |
| AC-09-2 | 불일치 표시 | US-09 | C06 (저장은 C11) | U2 | OK | US-09 (전체) |
| AC-09-3 | 공식 표기 의무 없음 | US-09 | C06, C05 | U2 | OK | US-09 (전체) |
| AC-09-4 | 가짜 응답 시험 | US-09 | C06 | U2 | OK | US-09 (전체) |
| AC-10-1 | 초안 항목 · 분류 | US-10 | C06 (데이터) | U2 | OK | US-10 (전체) |
| AC-10-2 | 공개 자료 근거 | US-10 | C06 (데이터) | U2 | OK | US-10 (전체) |
| AC-10-3 | 검토 뒤 프로필에 넣기 | US-10 | C06 (데이터) | U2 | OK | US-10 (전체) |
| AC-11-1 | 직전 대사 3개 | US-11 | C07 | U2 | OK | 명시. 수동 번역이 섞일 때는 경고 W17 |
| AC-11-2 | N = 0 이면 문맥 없음 | US-11 | C07 | U2 | OK | 명시 |
| AC-11-3 | N 실행 중 변경 | US-11 | C07, C01, S3 | U3 | OK | 명시 |
| AC-12-1 | 켜기 · 끄기, 상태 표시 | US-12 | C13, S2, C12 | U3 | OK | US-12 (전체) |
| AC-12-2 | 꺼짐이면 호출 없음 | US-12 | S2, S1 | U3 | OK | US-12 (전체) |
| AC-12-3 | 단축키 조합 변경 | US-12 | C13, C01 | U3 | OK | US-12 (전체) |
| AC-13-1 | 현재 화면 다시 번역 (캐시 무시) | US-13 | C13, S2, S1, C02, C03 | U1 | OK | 명시, services.md:23, 46-48. 경고 W3, W16, W19 |
| AC-13-2 | 원문 보기 전환 | US-13 | C13, S2, C12 | U3 | OK | 명시 |
| AC-14-1 | 후보 기록 | US-14 | C10, C11 | U2 (추출), U3 (저장) | OK | 명시 |
| AC-14-2 | 중복 기록 없음 | US-14 | C10, C11 | U3 | OK | 명시 |
| AC-14-3 | 자동 추가 없음 | US-14 | C10 | U2 | OK | 명시 |
| AC-15-1 | 기록 항목 · 소요 시간 · 자동 · 수동 구분 | US-15 | C11, S1 | U3 | OK | US-15 (전체), services.md:36, component-methods.md:21. 시점 표현은 경고 W18 |
| AC-15-2 | 3초 이내 비율 | US-15 | C11 | U3 | OK | US-15 (전체), component-methods.md:117 |
| AC-16-1 | 캐시 적중 0.5초 | US-16 | C11, C05, S1 | U3 | OK | US-16 (전체) |
| AC-16-2 | 재실행 뒤 유지 | US-16 | C11 | U3 | OK | US-16 (전체) |
| AC-16-3 | 스크린샷으로 시험 | US-16 | C11, C05 | U3 | OK | US-16 (전체) |
| AC-17-1 | 기본 꺼짐 | US-17 | C09, C01 | U3 | OK | US-17 (전체) |
| AC-17-2 | 최대 횟수까지 재번역 | US-17 | C09, S1 | U3 | OK | US-17 (전체) |
| AC-17-3 | 재번역 기록 | US-17 | C11, S1 | U3 | OK | US-17 (전체) |
| AC-18-1 | 플레이어 품질 수용 | US-18 | S1 | U3 | OK | US-18 (전체) |
| AC-18-2 | 문제가 기록으로 남음 | US-18 | S1, C11 | U3 | OK | US-18 (전체) |
| AC-19-1 | 메뉴 번역 | US-19 | C04, C05 (MenuHandler) | U4 | OK | US-19 (전체) |
| AC-19-2 | 화자 없이 표시 | US-19 | C05 (MenuHandler) | U4 | OK | US-19 (전체) |
| AC-20-1 | 이름 · 설명 번역 | US-20 | C04, C05 (ItemHandler) | U4 | OK | US-20 (전체) |
| AC-20-2 | 용어집 적용 | US-20 | C06, C05 | U4 | OK | US-20 (전체) |
| AC-21-1 | 논스톱 의논 번역 | US-21 | C04, C05 (TrialHandler) | U6 | OK | unit-of-work.md:85 |
| AC-21-2 | 세부 AC 추가 (구체화) | US-21 | C04, C05 (TrialHandler) | U6 | Deferred | story-generation-plan.md:32, 146 (Q7 B), unit-of-work-plan.md:30, 102 (Q4 A) |
| AC-22-1 | 오버레이 표시 | US-22 | C12 (Overlay) | U5 | OK | unit-of-work.md:78 |
| AC-22-2 | 입력 통과 | US-22 | C12 (Overlay) | U5 | OK | unit-of-work.md:78 |
| AC-22-3 | FPS 80% | US-22 | C12 (Overlay) | U5 | OK | unit-of-work.md:78 |
| AC-22-4 | 표시 방식 전환 | US-22 | C12, C01 | U5 | OK | unit-of-work.md:78 |
| AC-22-5 | 세부 AC 추가 (구체화) | US-22 | C12 (Overlay) | U5 | Deferred | audit.md:187-190, unit-of-work-plan.md:30, 102 (Q4 A) |

## 3. 역방향 추적 (근거 없는 항목)

| 항목 | 위치 | 상태 | 사유 |
| --- | --- | --- | --- |
| 플레이 녹화 도구 | unit-of-work.md:43, 46 | N/A | 기술 보조 (C03 규칙 결정 · 재생 시험용, FR-03 · NFR-07 지원). 사용자 승인 audit.md:1233-1243. 문서 표기는 경고 W4 |
| `ContextMemory.clear()` | component-methods.md:87 | N/A | FR-08 저장소의 초기화용 보조 메서드. 부르는 흐름은 services.md 에 없음 |
| story map U3 행의 "U2 연결" | story map:12 | N/A | US-08 · 09 · 11 · 14 를 S1 에 연결하는 작업 표기. 별도 요구 아님 |

- ORPHAN: 없음. 1회차 2건의 확인 결과
  - 종료 단축키: **해소**. services.md:75 는 "창 닫기" 만 남음. 산출물 (audit · 점검 결과 제외) 에서 "종료 단축키" 검색 결과 0건
  - STM 외 모든 설정 즉시 적용: **해소**. AC-02-4 (stories.md:42) 가 생겨 S3 (services.md:52-69) 와 각 `reconfigure` · `reload` 의 출처가 됨. U3 배정 (story map:12, 17, 28)
- 이번에 새로 생긴 항목의 출처
  - C03 `mark_handled` (component-methods.md:48) → AC-13-1, AC-07-2
  - C04 첫 버전 (unit-of-work.md:42) → AC-07-1 (story map:18), FR-07 1차 범위
  - 자동 · 수동 구분 (component-methods.md:21, 117) → AC-15-1
  - U1 자동 인식 완료 기준 (unit-of-work.md:51): 감지 → AC-07-1, 중복 → AC-07-3, 대사가 아닌 화면 → AC-07-1 · FR-07 1차, 타이핑 도중 → AC-07-2
- 나머지 C01 ~ C13 책임 · 메서드, S1 ~ S4, story map 행은 1회차와 같이 출처가 있음

## 4. 일관성 경고

### 1회차 경고의 상태 (해소 4 · 일부 해소 0 · 남음 11)

| 경고 | 상태 | 근거 |
| --- | --- | --- |
| W1 누락 0건 ↔ 최신 우선 | 해소 | 최신 우선 큐에서 밀린 대사는 세지 않는다고 명시 (unit-of-work.md:51). 큐 정책 (services.md:14, 37) 과 맞음. 새 문구의 모호함은 W20 |
| W2 수동 번역 흐름 | 해소 | 캡처는 항상 S1 캡처 스레드 (services.md:23, 46, component-dependency.md:10, 18, 28, 72). 초기화 대신 `mark_handled` 로 같은 대사의 자동 재번역을 막음 (component-methods.md:47-48). 새로 생긴 문제는 W16, W17, W19 |
| W3 AC-13-1 재확인 배정 | 남음 | story map:19 에 U3 재확인이 적혀 있지만 U3 행 (:12) 은 AC-13-2 만, U3 완료 기준 (unit-of-work.md:65) 에도 없음 |
| W4 녹화 도구 표기 | 남음 | components.md:14, services.md:77, application-design.md:35 에 `benchmark.py` 만 있음. 출처 요구 표기도 없음 (unit-of-work.md:43) |
| W5 U1 의 화면 판별 | 해소 | C04 첫 버전이 U1 에 들어감 (unit-of-work.md:42, 70, components.md:68). U4 전의 대사가 아닌 화면 처리도 정해짐 (unit-of-work.md:48, services.md:39). U4 뒤의 수동 번역은 W19 |
| W6 오류 기록 담당 | 남음 | requirements.md:47, stories.md:56 ↔ components.md:106, component-methods.md:21 에 오류 항목 없음. U1 은 "기록 없이" (unit-of-work.md:42), C11 은 U3 |
| W7 시험 이미지 `a.webp` | 남음 | stories.md:55, 97, components.md:15, unit-of-work.md:33, execution-plan.md:202 ↔ 2X2 프로필은 범위 밖 (requirements.md:164, 181), SDR2 설정으로는 화자를 놓침 (model-decision.md:98) |
| W8 AC-06-1 문구 | 남음 | stories.md:73 "서빙 종류 · Ollama API" ↔ components.md:89, component-methods.md:94 (OpenAI 호환 하나, 종류 설정 없음) |
| W9 NFR-07 일부만 AC | 남음 | requirements.md:163 의 변화 감지 · 기록에 해당하는 AC 없음. 변화 감지는 U1 재생 시험 (unit-of-work.md:47, 51) 으로 보완 |
| W10 컴포넌트 표의 NFR | 남음 | components.md:25-37 에 NFR-01 · 02 · 07 · 08 없음. NFR-02 의 FPS 책임은 application-design.md:61 에서 NFR Design 으로 넘기는 표기뿐 |
| W11 수동 번역의 소요 시간 | 해소 | 단축키를 누른 시점부터 (stories.md:152, services.md:36), AC-07-4 와 따로 집계 (story map:20, component-methods.md:117). 다른 문서와의 차이는 W18 |
| W12 execution-plan.md 예전 상태 | 남음 | execution-plan.md:15 "DB 없음" ↔ components.md:105 SQLite, :126, :154, :156 의 예전 진행 표기 |
| W13 계획의 US-13 배정 | 남음 | unit-of-work-plan.md:59 는 US-13 을 U3 에만 둠 |
| W14 스토리 안의 추적 표기 | 남음 | 추적 표 (stories.md:259, 264) 의 NFR-02 → US-22, NFR-07 → US-09 · US-16 이 "관련" 줄 (:103, :158, :203) 에 없음 |
| W15 잘못된 FR 번호 | 남음 | model-decision.md:83 의 FR-11 은 FR-09 의 오기로 보임 |

### 새 경고 (8건)

U1 Functional Design 전에 정하면 좋은 것

- **W16 수동 요청이 버려지거나 표시되지 않을 수 있음**: AC-13-1 은 누르면 "새로 번역해 표시한다" (stories.md:137). 그런데 번역 큐는 크기 1 이라 수동 작업이 기다리는 동안 다음 대사가 안정되면 버려짐 (services.md:14, 26). 번역 중에 새 작업이 생기면 결과가 표시되지 않고 기록만 됨 (:37). 대사가 나타나는 중에 누른 경우 (:48) 특히 생기기 쉬움. 수동 작업의 항목에 작업 번호가 없어 (:23, 자동은 :26 에 있음) 최신 여부를 어떻게 판정할지도 정해져 있지 않음
- **W20 C04 첫 버전의 데이터와 완료 기준**
  - C04 는 프로필의 화면 종류별 특징과 비교함 (components.md:66). U1 데이터에는 캡처 대상과 대사창 영역만 있고 (unit-of-work.md:49), 특징 추가는 U4 에만 적힘 (:70)
  - 완료 기준 "다 나타난 대사를 감지하지 못한 경우 0건" (unit-of-work.md:51) 이 C03 의 감지만 뜻하는지, C04 가 대사를 미판별로 잘못 봐서 번역하지 않은 경우도 세는지 분명하지 않음

U2 · U3 · U4 전에 정하면 되는 것

- **W17 수동 번역 결과의 저장**: 번역이 끝나면 항상 C07 에 대사를 추가하고 결과를 이어서 표시함 (services.md:36, component-methods.md:123)
  - 같은 대사를 수동으로 다시 번역하면 이전 번역이 "직전 대사" 로 들어감. 대사가 나타나는 중에 누르면 일부만 나온 대사와 완성된 대사가 둘 다 들어감. AC-11-1 의 "직전 대사 3개" (stories.md:121) 와 맞지 않음
  - U4 전에는 메뉴 화면도 DialogueHandler 로 처리하므로 (services.md:39) "일반 대사만 쌓음" (components.md:85) 과도 어긋남
- **W18 소요 시간 정의가 문서마다 다름**
  - NFR-01 은 "대사가 다 나타난 시점부터", 대상은 "기록된 대사" 전체 (requirements.md:130, 132). FR-12 에도 자동 · 수동 구분이 없음 (:96). AC-07-4 · AC-15-2 본문도 자동 번역만 센다고 적지 않음 (stories.md:89, 153). 자동만 센다는 내용은 story map:20 과 component-methods.md:117 에만 있음
  - 시작: AC-15-1 은 "다 나타난 시점", 설계는 "안정 판정 시각" (services.md:36). 안정되기를 기다린 시간이 빠짐
  - 끝: AC-15-1 은 "표시까지", 설계는 "표시 요청까지" (services.md:36)
  - 따로 집계하는 것은 AI 가 정한 기본값으로 기록됨 (audit.md:1306). 사용자 확인 기록은 찾지 못함
- **W19 U4 뒤 수동 번역의 화면 종류**: 수동 번역 단계는 C04 를 거치지 않음 (services.md:23). U4 전에는 DialogueHandler 로 고정이지만 (:39, unit-of-work.md:48), U4 뒤에 종류를 어떻게 정하는지가 S1 · S2 와 U4 항목 (unit-of-work.md:70-71) 에 없음
- **W21 캡처 주기의 즉시 적용**: AC-02-4 와 Q8 B 는 모든 설정이 대상이고 캡처 주기는 설정 항목임 (stories.md:38, 42). S3 의 적용 대상 표에는 캡처 주기가 없음 (services.md:57-66)
- **W23 U3 완료 기준이 E1 만 가리킴**: U3 에는 E0 스토리의 AC-02-4, AC-06-3, AC-06-4 도 있음 (story map:12). 완료 기준은 "E1 의 모든 스토리" (unit-of-work.md:65)

문서 정정

- **W22 요약 문서에 이번 변경이 반영되지 않음**
  - application-design.md:43 의 핵심 흐름에 수동 번역 경로 없음. :54 는 "미판별" 처리를 지금 구현으로 적었지만 UnknownHandler 는 U4 (services.md:39)
  - components.md:61 의 C03 인터페이스에 `mark_handled` 없음
  - requirements.md FR-15 (:111) 에 즉시 적용이 없어, AC-02-4 의 근거가 설계 답변 (Q8 B) 뿐임
- 의존 표 · 도식은 확인 결과 맞음: S2 행에서 C03 직접 호출이 빠지고 (component-dependency.md:10, 18), 도식 · 텍스트 대안도 S2 → 캡처 스레드로 바뀜 (:72, :87). unit 의존 표도 C04 의 단계 나눔과 맞음 (unit-of-work-dependency.md:25)

## 5. 보완 제안

| 대상 | 문제 | 보완할 산출물 | 담당 stage |
| --- | --- | --- | --- |
| W16 | 수동 요청이 버려지거나 표시되지 않음 | services.md S1 · S2 에 규칙 추가 (예: 대기 중인 수동 작업은 버리지 않음, 같은 대사의 자동 결과가 나올 때까지는 수동 결과를 표시), 수동 작업에 작업 번호 | Application Design, U1 Functional Design |
| W20 | C04 첫 버전의 데이터 · 완료 기준 | unit-of-work.md:49 에 대사 화면 특징 추가, :51 에 C04 오판별도 세는지 명시 | Units Generation |
| W17 | 수동 결과가 문맥에 중복으로 들어감 | services.md:36 에 규칙 추가 (예: 같은 대사는 마지막 결과로 바꿈, 나타나는 중의 결과와 대사가 아닌 화면은 넣지 않음) | Application Design, U2 · U3 Functional Design |
| W18 | 소요 시간 정의 차이 | requirements.md NFR-01 · FR-12, stories.md AC-07-4 · AC-15-2 에 자동 번역 기준 명시. services.md:36 의 시작 · 끝 시점을 AC-15-1 과 맞춤. 따로 집계하는 것을 사용자에게 확인 | Requirements Analysis, User Stories, Application Design |
| W19 | U4 뒤 수동 번역의 화면 종류 | services.md:23, 39 와 unit-of-work.md U4 항목 | Application Design, Units Generation |
| W21, W22 | 표 · 요약 누락 | services.md S3 표, application-design.md:43, 54, components.md:61, requirements.md FR-15 | Application Design, Requirements Analysis |
| W3, W23 | U3 배정 · 완료 기준 | story map U3 행에 AC-13-1 (캐시 무시 확인), unit-of-work.md:65 에 AC-13-1 재확인과 AC-02-4 · AC-06-3 · AC-06-4 | Units Generation |
| W4 | 녹화 도구 표기 없음 | components.md 패키지 배치, services.md 보조 도구, unit-of-work.md 에 근거 (FR-03 · NFR-07) | Application Design, Units Generation |
| W6 | 오류 기록 담당 없음 | components.md · component-methods.md 에 오류 기록 책임, U1 의 기록 위치 | Application Design, U1 Functional Design |
| W7, W8 | AC 문구가 실제 입력 · 설계와 다름 | stories.md AC-04-1 · AC-08-1 · AC-06-1, components.md:15, unit-of-work.md:33 | User Stories, Application Design, Units Generation |
| W9, W10, W14 | NFR 표기 누락 | stories.md, components.md 컴포넌트 표 | User Stories, Application Design |
| W12, W13, W15 | 예전 표기 · 오기 | execution-plan.md, unit-of-work-plan.md, model-decision.md | 문서 정정 |
| AC-21-2, AC-22-5 | 구체화 보류 | stories.md, story map (U6 · U5 차례에) | User Stories |

## 6. 한계

- AI 가 문서를 대조한 결과이며 기계 검증 (2.x `traceability.json` + 검사 엔진) 이 아님
- 통과는 연결이 끊긴 곳이 없다는 뜻이며, 일관성 경고 19건 (남음 11 · 새로 8) 은 판정 기준에 들어가지 않음
- 컴포넌트 메서드 · 책임에는 ID 가 없어 이름과 내용으로 대조함
- AC 의 컴포넌트는 components.md 의 스토리 단위 배정과 책임 설명으로 연결함 (AC 단위 배정표 없음)
- W16, W17 은 문서의 흐름을 따라가며 찾은 것으로, 실제 동작으로 확인하지 않음
- `git diff` 를 실행할 수 없어 바뀐 파일의 현재 내용을 1회차에 읽은 내용과 비교함
- U0 의 구현 · 시험 결과는 이 점검 범위 (① 의 4고리) 가 아니라 판정에 쓰지 않음

## 7. 사람 확인

- [ ] 점검 결과 검토 완료 (승인자: [ ], 시각: [ ])

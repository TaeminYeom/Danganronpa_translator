# Unit ↔ 스토리 매핑 (Unit of Work Story Map)

스토리가 두 unit 에 걸치면 AC 단위로 나눔.

## Unit 별 스토리

| Unit | 스토리 (AC 범위) |
| --- | --- |
| U0 latency-spike | US-04 (AC-04-1, AC-04-4 첫 버전), US-06 (AC-06-1, AC-06-2: OpenAI 호환 호출), US-07 (AC-07-4 · AC-07-5 의 측정 준비: 응답 시간 측정, VRAM 상한 산출) |
| U1 core-pipeline | US-01 (전체), US-02 (AC-02-1, AC-02-2, AC-02-3), US-03 (전체), US-04 (AC-04-2, AC-04-3, AC-04-4), US-05 (전체), US-07 (AC-07-1 ~ AC-07-3), US-13 (AC-13-1) |
| U2 translation-quality | US-08 (전체), US-09 (전체), US-10 (전체), US-11 (AC-11-1, AC-11-2), US-14 (AC-14-1 추출, AC-14-3) |
| U3 control-storage | US-06 (AC-06-3, AC-06-4), US-07 (AC-07-4 ~ AC-07-6 확인), US-11 (AC-11-3 즉시 적용), US-12 (전체), US-13 (AC-13-2), US-14 (AC-14-1 저장, AC-14-2), US-15 (전체), US-16 (전체), US-17 (전체), US-18 (전체), U2 연결 |
| U4 menu-item-screens | US-19 (전체), US-20 (전체) |
| U5 overlay | US-22 (구체화 후) |
| U6 class-trial | US-21 (구체화 후) |

- US-02 의 AC-02-2 는 "다시 실행하면 적용" 이라 U1 에서 충족. 재시작 없는 즉시 적용 (Application Design Q8 B) 은 U3 의 S3 에서 구현
- US-13 의 AC-13-1 (현재 화면 다시 번역) 은 U1 의 수동 번역으로 먼저 구현 (2026-12-22 변경). U1 에는 캐시가 없으므로 "캐시를 쓰지 않고" 조건은 U3 에서 캐시를 붙인 뒤 다시 확인
- US-07 의 성능 AC (AC-07-4 ~ AC-07-6) 최종 확인은 U3 끝 플레이와 Operations 의 Performance Validation

## 스토리 별 Unit (역방향)

| 스토리 | Unit |
| --- | --- |
| US-01 게임 프로필 선택 | U1 |
| US-02 설정 파일 | U1 (즉시 적용 구현은 U3) |
| US-03 화면 캡처 | U1 |
| US-04 VLM 번역 · 결과 검증 | U0, U1 |
| US-05 번역 창 | U1 |
| US-06 서빙 전환 | U0, U3 |
| US-07 자동 번역 | U0, U1, U3 |
| US-08 화자 한국어 표기 | U2 |
| US-09 용어집 적용 | U2 |
| US-10 용어집 초안 | U2 |
| US-11 STM | U2, U3 |
| US-12 켜기 · 끄기 단축키 | U3 |
| US-13 다시 번역 · 원문 보기 | U1, U3 |
| US-14 후보 수집 | U2, U3 |
| US-15 번역 기록 | U3 |
| US-16 캐시 | U3 |
| US-17 재번역 루프 | U3 |
| US-18 일반 대사 플레이 확인 | U3 |
| US-19 메뉴 번역 | U4 |
| US-20 아이템 · 증거품 번역 | U4 |
| US-21 학급재판 | U6 |
| US-22 오버레이 | U5 |

- 배정되지 않은 스토리: 없음 (US-01 ~ US-22 모두 배정)
- 스토리가 없는 unit: 없음

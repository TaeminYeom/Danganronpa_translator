# NFR Design 계획 - U4 menu-item-screens

**입력**: `menu-item-screens/nfr-requirements/`, `functional-design/`, U1 ~ U3 패턴
**산출물 위치**: `aidlc-docs/construction/menu-item-screens/nfr-design/`

## NFR Requirements 분석

| 범주 | 설계로 정할 것 | 질문 |
| --- | --- | --- |
| 복원력 | 설정을 바꾸는 사이 화면 정의가 사라진 작업 | 없음. 모르는 화면으로 번역 |
| 확장성 | 해당 없음 (한 사람이 한 PC) | 없음 |
| 성능 | 특징 비교 순서, 서버가 읽어 둔 앞부분의 재사용 | 없음. 측정으로 정함 |
| 보안 | 해당 없음 (새 정보 없음) | 없음 |
| 논리 컴포넌트 | 파일 위치, 대사 판정과의 관계 | 없음. U3 구조를 따름 |

- 사용자가 정해야 하는 것이 없어 질문하지 않는다 (위임, 2026-12-22T08:58:40Z)

## 실행 체크리스트

- [x] 1. nfr-design-patterns.md
- [x] 2. logical-components.md
- [x] 3. NFR-U4 와 패턴 대응 확인

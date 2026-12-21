# 코드 품질 평가 (Code Quality Assessment)

## 테스트 커버리지

- **전체**: None
- **단위 테스트**: 없음
- **통합 테스트**: 없음 (스크립트 실행 자체가 수동 통합 확인 역할)

## 코드 품질 지표

- **린트**: Not configured
- **코드 스타일**: Consistent (짧은 단일 파일, PEP 8 에 대체로 맞음)
- **문서화**: Poor (docstring · 주석 · 실행 방법 안내 없음)

## 기술 부채

- **설정값 하드코딩**: 모델 이름, 서버 URL · 포트, 이미지 경로, 생성 옵션이 코드에 직접 적힘 (`translate.py` line 5, 9, 25-29, 35, 64)
- **함수 · 구조 없음**: 재사용 불가. 화면 캡처 · 번역 · 표시로 확장하려면 구조 재작성 필요
- **중복 코드**: 단일 호출 (line 34-39) 과 반복 호출 (line 63-68) 이 같은 요청 · 오류 처리 반복
- **응답 검증 없음**: 모델 출력을 JSON 으로 파싱 · 검증하지 않음 (`translate.py` line 41). Ollama `format` 옵션 미사용
- **일관성 없는 필드 접근**: 단일 호출은 `result.get(key, 0)` 로 안전하게 읽지만 반복 측정은 `result['load_duration']` 로 읽어 필드가 없으면 `KeyError` (line 72-75)
- **오류 처리 최소**: `raise_for_status()` 외 연결 실패 · timeout 처리 없음. `requests.post` 에 timeout 미지정 → 서버 무응답 시 무한 대기
- **의존성 미기록**: `requirements.txt` 등 없음
- **요구 기능 미구현** (requirements.md 대비): 게임 화면 자동 캡처, 화면 글자 변화 감지 후 자동 번역, 번역 결과 화면 표시, 메뉴 · 아이템 설명 번역, 직전 대사 문맥 (STM), 용어집, 번역 품질 평가 루프, OCR cascade 방식 비교
- **자원 점유**: `keep_alive: -1` 로 27B 모델이 VRAM 에 무기한 상주. 게임과 VRAM 을 나눠 쓰는 환경에서 영향 측정 필요

## 패턴과 안티 패턴

- **좋은 패턴**:
  - 단계별 시간 (load · prefill · decode · total) 과 token 수를 출력해 성능 병목을 나눠 볼 수 있음
  - `think: false`, 낮은 `temperature`, `num_predict` 제한으로 응답 지연 · 변동을 줄임
  - 반복 측정에 `requests.Session` 으로 연결 재사용
  - 구조화 출력 (speaker, source, translation) 을 요구해 이후 처리하기 쉬운 형태 지향
- **안티 패턴**:
  - 모듈 최상위 실행 코드 (`translate.py` 전체, `if __name__ == "__main__":` 없음)
  - 매직 값 하드코딩 (line 9, 35, 64)
  - 외부 호출에 timeout 없음 (line 34, 63)

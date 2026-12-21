# 컴포넌트 목록 (Component Inventory)

## 애플리케이션 패키지

- `translate.py` - VLM 1단계 번역 요청과 지연 시간 측정 프로토타입 (단일 파일, 패키지 구조 없음)

## 인프라 패키지

- 없음

## 공용 패키지

- 없음

## 테스트 패키지

- 없음 (테스트 코드 없음)
- 참고: 테스트 입력 데이터로 `a.webp`, `제목 없음.webp` 이미지 2개가 있음 (코드는 `a.webp` 만 사용)

## 외부 실행 구성 요소 (저장소 밖)

- Ollama 서버 (포트 11501) - 모델 서빙
- 모델 `orcarouter/Qwen3.8-27B-Uncensored:latest` - VLM

## 전체 개수

- **전체 패키지**: 1 (단일 스크립트)
- **Application**: 1
- **Infrastructure**: 0
- **Shared**: 0
- **Test**: 0

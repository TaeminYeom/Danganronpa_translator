# 요구사항 확인 질문 (Requirements Verification Questions)

루트의 `requirements.md` 메모와 Reverse Engineering 결과를 바탕으로, 요구사항을 정하는 데 필요한 질문을 정리했습니다.
각 질문의 `[Answer]:` 태그 뒤에 선택지 문자를 적어 주세요. 맞는 선택지가 없으면 마지막 선택지 (Other) 를 고르고 내용을 적어 주세요.

---

## A. 화면 · 표시 방식

## Question 1
번역 결과를 어디에 표시할까요?

A) 게임 화면 위에 투명 오버레이 창으로 표시 (대사창 근처 또는 위 · 아래에 한국어 자막)

B) 게임과 별도인 작은 창에 표시 (게임 옆이나 다른 모니터에 띄움)

C) 처음에는 별도 창 (B) 으로 만들고, 나중에 오버레이 (A) 로 확장

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 2
게임을 어떤 화면 모드로 실행하나요? (화면 캡처 방식과 오버레이 가능 여부가 달라집니다)

A) 창 모드 (Windowed)

B) 테두리 없는 창 모드 (Borderless / 전체 화면 창)

C) 전체 화면 (Exclusive Fullscreen)

D) 아직 정하지 않음 - 구현에 유리한 모드에 맞추겠음

X) Other (please describe after [Answer]: tag below)

[Answer]: D

## Question 3
게임을 실행하는 모니터 구성과 게임 해상도는 무엇인가요?

A) 모니터 1대, 게임 1920x1080

B) 모니터 1대, 게임 2560x1440 이상

C) 모니터 2대 이상 (게임은 한 모니터, 다른 모니터에 번역 창을 띄울 수 있음)

X) Other (please describe after [Answer]: tag below)

[Answer]: 게임을 실행할 모니터 1대 3840x2160, 나머지 1대 1440x2560에 번역 창을 띄울 수 있음

---

## B. 자동 번역 동작

## Question 4
대사가 바뀐 뒤 번역이 화면에 보일 때까지 허용할 수 있는 시간은 어느 정도인가요? (VLM 은 보통 수 초가 걸리며, 모델 크기 선택에 직접 영향을 줍니다)

A) 1초 이내 (빠른 응답 우선, 품질은 다소 양보)

B) 1 ~ 3초

C) 3 ~ 5초 (품질 우선, 대사를 넘기기 전에만 나오면 됨)

D) 시간보다 품질이 우선 (5초를 넘어도 괜찮음)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 5
이 게임은 대사가 한 글자씩 타이핑되듯 나타납니다. 언제 번역을 시작할까요?

A) 글자가 다 나타나서 화면이 멈춘 뒤 번역 (정확하지만 조금 늦음)

B) 글자가 나타나는 중에도 미리 번역하고, 다 나타나면 다시 번역해 바꿔 표시

C) 상관없음 - 구현에 맞게 결정

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 6
번역 범위의 우선순위를 정해 주세요.

A) 1차: 일반 대사 (화자 + 대사) → 2차: 메뉴 · 아이템 · 증거품 설명 등 나머지 화면

B) 처음부터 일반 대사와 메뉴 · 아이템 설명을 함께 지원

C) 일반 대사 · 메뉴 · 아이템에 더해, 학급재판 미니게임 (논스톱 의논 등 화면에 흩어진 글자) 까지 처음부터 지원

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
자동 번역 외에 필요한 조작 기능은 무엇인가요?

A) 필요 없음 - 완전 자동

B) 단축키로 번역 켜기 · 끄기 정도만

C) 켜기 · 끄기 + 현재 화면 다시 번역 + 원문 · 번역 보기 전환 등 단축키 몇 개

X) Other (please describe after [Answer]: tag below)

[Answer]: C

---

## C. 번역 품질 · 고유명사

## Question 8
화자 이름은 어떻게 표시할까요? (예: コマエダ ナギト)

A) 한국어 표기로 번역 (예: 코마에다 나기토) - 용어집 기준

B) 일본어 원문 그대로 표시

C) 한국어 표기 + 원문 함께 표시

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
용어집 (glossary: 인명 · 고유 용어의 고정 번역) 은 어떻게 마련할까요?

A) 사용자가 직접 작성 (프로그램은 읽기만 함)

B) AI 가 공개 자료를 바탕으로 초안을 만들고, 사용자가 검토 · 수정

C) 처음에는 작은 목록으로 시작하고, 플레이 중 새 고유명사를 후보로 기록해 두면 사용자가 나중에 추가

D) B + C

X) Other (please describe after [Answer]: tag below)

[Answer]: D

## Question 10
고유명사 표기 기준이 있나요? (예: 「コロシアイ修学旅行」→ "살인 수학여행" 처럼 공식 한국어판 표기를 따를지)

A) 공식 한국어판 표기가 있으면 그것을 따름

B) 공식 표기와 관계없이 사용자가 정한 표기를 따름 (용어집이 기준)

C) 특별한 기준 없음 - 자연스러운 번역이면 됨

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 11
번역 품질은 어떻게 판단할까요? (VLM vs OCR cascade, 모델 교체, 평가 루프 필요 여부를 정할 때 쓰는 기준)

A) 실제 게임 스크린샷 20 ~ 50장 정도의 평가용 묶음과 사용자가 확인한 기대 번역을 만들어, 방식 · 모델별로 같은 묶음에서 비교

B) 평가용 묶음은 만들되 기대 번역 없이, 결과를 사용자가 직접 보고 판단

C) 정식 비교 없이 실제 플레이하면서 체감으로 판단

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 12
VLM 1단계 방식과 OCR + 번역 모델 (cascade) 방식은 어떻게 정할까요?

A) 두 방식을 모두 시험 구현해 Question 11 기준으로 비교한 뒤 하나를 고름

B) VLM 방식으로 바로 진행 (cascade 비교 안 함)

C) 두 방식을 모두 남겨 두고 설정으로 바꿀 수 있게 함

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 13
번역 결과를 평가해 품질이 낮으면 다시 번역하는 에이전트 루프는 어떻게 할까요?

A) 처음에는 만들지 않고, 비교 결과 품질이 부족할 때만 추가

B) 처음부터 선택 기능으로 넣음 (기본은 꺼짐)

C) 넣지 않음

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 14
게임에는 살인 · 폭력 등의 묘사가 나옵니다. 모델이 번역을 거부하거나 순화하는 문제를 어떻게 다룰까요?

A) 검열 없는 (uncensored) 모델만 후보로 둠

B) 일반 모델도 후보로 두고, 평가에서 거부 · 순화가 나오면 탈락시킴

C) 상관없음 - 품질과 속도로만 선택

X) Other (please describe after [Answer]: tag below)

[Answer]: C

---

## D. 자원 · 실행 환경

## Question 15
게임과 모델이 같은 PC 를 쓸 때, 게임에 허용할 수 있는 영향은 어느 정도인가요?

A) 게임 프레임 저하 · 끊김이 없어야 함 (모델을 작게 하더라도)

B) 비주얼 노벨이라 약간의 프레임 저하는 괜찮음

C) 게임 영향은 신경 쓰지 않음 - 번역 품질 우선

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 16
모델에 쓸 수 있는 VRAM 상한은 어느 정도로 잡을까요? (RTX 3090 24GB 중 게임과 Windows 가 쓰는 몫 제외)

A) 12GB 이하 (작은 모델, 여유 있게)

B) 16GB 이하

C) 20GB 이하 (최대한 큰 모델)

D) 직접 정하지 않음 - 게임 실행 중 실제 사용량을 측정해 정함

X) Other (please describe after [Answer]: tag below)

[Answer]: D

## Question 17
모델 서빙은 Ollama 를 계속 쓸까요?

A) Ollama 유지

B) 더 빠르면 다른 서빙 도구 (llama.cpp server, LM Studio 등) 로 바꿔도 됨

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 18
프로그램은 어떤 형태로 실행할까요?

A) Python 스크립트를 직접 실행 (`python main.py` 같은 형태, 개인 사용)

B) 실행 파일 (exe) 로 묶어 더블 클릭으로 실행

C) 처음에는 A, 나중에 B

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 19
번역 기록을 저장할까요?

A) 저장 안 함

B) 원문 · 번역 · 시간을 파일로 저장 (나중에 다시 보기, 용어집 보완, 품질 평가에 활용)

C) B + 같은 원문이 다시 나오면 저장된 번역을 바로 재사용 (캐시)

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 20
대상 게임 범위는 어떻게 할까요? (슈퍼 단간론파 2X2 는 아직 출시 전)

A) 지금은 슈퍼 단간론파2 전용으로 만들고, 2X2 출시 후 맞춰 수정

B) 대사창 위치 · 용어집 등을 게임별 설정 파일로 분리해, 2X2 는 설정 추가로 대응

C) 특정 게임에 묶이지 않는 범용 화면 번역기로 만듦

X) Other (please describe after [Answer]: tag below)

[Answer]: C

---

## E. 확장 (Extensions)

## Question 21: 보안 확장 (Security Extensions)
이 프로젝트에 보안 확장 규칙을 강제할까요?

A) 예 — 모든 SECURITY 규칙을 차단성 제약으로 강제 (운영 수준 애플리케이션에 권장)

B) 아니요 — 모든 SECURITY 규칙 건너뜀 (PoC, 프로토타입, 실험 프로젝트에 적합)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 22: 복원력 확장 (Resiliency Extensions)
이 프로젝트에 복원력 기준 (resiliency baseline) 을 적용할까요?

**이 확장이 하는 일.** 활성화하면 복원력 있는 시스템을 만들기 위한 **방향 제시용 · 설계 단계 모범 사례** 묶음을 적용합니다. 이 모범 사례는 **AWS Well-Architected Framework (Reliability Pillar)** 와 복원력 검토 지침에서 가져온 것입니다. 요구사항 · 설계 · 코드를 장애 허용 (fault tolerance), 고가용성, 관측 가능성 (observability), 복구 가능성 쪽으로 이끌며, 비즈니스 목표, 변경 관리, 관측 가능성, 고가용성, 재해 복구, 지속적 개선에 걸친 15개 실천 영역을 다룹니다.

**이 확장이 하지 않는 일.** 활성화해도 워크로드가 운영 환경에 바로 투입 가능한 상태 (production-ready) 가 되지는 **않으며**, 어떤 가용성 · RTO · RPO 목표도 인증하거나 보장하지 않습니다. 좋은 복원력 결정을 초기에 잡아 주는 **출발점**일 뿐이며, 완성된 시스템에 대한 정식 **AWS Well-Architected Review** 를 대신하지 않습니다.

결과물은 이후 보완 · 검증해 나갈, 근거 있는 **복원력 태세 초안**으로 다루십시오. 완성된 결과나 운영 인증을 받은 결과가 아닙니다.

A) 예 — 복원력 기준을 방향 제시용 모범 사례 및 설계 단계 지침으로 적용 (비즈니스 핵심 워크로드에 권장. 운영 개시 전에 검증 · 강화할 수 있는, 근거 있는 출발점)

B) 아니오 — 복원력 기준 생략 (신뢰성보다 빠른 반복이 중요한 PoC, 프로토타입, 실험 프로젝트에 적합)

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 23: 속성 기반 테스트 확장 (Property-Based Testing Extension)
이 프로젝트에 속성 기반 테스트 (PBT) 규칙을 강제할까요?

A) 예 — 모든 PBT 규칙을 차단성 제약으로 강제 (비즈니스 로직, 데이터 변환, 직렬화, 상태를 가진 구성요소가 있는 프로젝트에 권장)

B) 부분 — 순수 함수와 직렬화 왕복 (round-trip) 에만 PBT 규칙 강제 (알고리즘 복잡도가 낮은 프로젝트에 적합)

C) 아니요 — 모든 PBT 규칙 건너뜀 (단순 CRUD 애플리케이션, UI 전용 프로젝트, 중요한 비즈니스 로직이 없는 얇은 통합 계층에 적합)

X) Other (please describe after [Answer]: tag below)

[Answer]: C

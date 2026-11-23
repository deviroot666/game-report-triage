# HISTORY

## 2026-11-24 — 시나리오 확장
- 한 일: 평가셋 100 → 120건(dev 24 / test 96), 경계·함정 시나리오 10종 추가 (닉네임 오타, 없는 게임 ID, 대상 불참, 보복 신고, 재범자 허위, 대상 2명, 장문, 은어, 증거 주장만, 프롬프트 인젝션)
- 결정: 판정 규칙을 `domain/rules.py` 한 곳에서 정답 계산·지표·rubric에 공용 / evidence 0이면 최대 P3 / 확인 불가 항목은 0점 / Score에 `flags`, Extraction에 `other_targets` 추가 / 인젝션 케이스는 dev에 두지 않음
- 다음 할 일: G0, G1

## 2026-11-24 — 설계 확정
- 한 일: 게임 운영 도메인 SPEC v0.1 작성
- 결정: 유형 5종(cheat/bug_abuse/abusive_chat/griefing/other, 복합 2개까지) / 체인 classify→extract→lookup→score / 우선순위 rubric 4항목 100점 / 평가셋 100건(dev 20, test 80) / Run-01~06 계획
- 다음 할 일: G0, G1

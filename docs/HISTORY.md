# HISTORY

## 2026-11-24 — G2 완료 (tools, schemas)
- 한 일: `domain/tools.py`(get_match_record·get_user_profile·get_report_history), `domain/schemas.py`(Classification·Extraction·ClaimCheck·Score), `tests/test_tools.py` 11개
- 결정: 조회 실패는 `{"found": false}`(예외 아님), 닉네임은 정확 일치만(유사 검색 없음) / get_user_profile은 user_id·nickname·account_age_days·sanctions만 반환 / DB 파일이 없으면 FileNotFoundError(빈 DB를 만들지 않음) / get_report_history의 사용자 부재도 found=false / `GAME_DB_PATH`로 테스트 DB 주입
- 확인: `pytest -q` 57 passed, `ruff check .` 통과. 모든 시나리오의 `confirmed_90d`가 tool 조회 결과와 일치하는지도 테스트
- 미검증: `Literal[0,1,2]`(정수 enum)를 API `output_config.format`이 받는지(core의 UNVERIFIED 항목)
- 다음 할 일: G3 (prompts + chain)

## 2026-11-24 — G0·G1 완료 (골격, 더미 DB, rules)
- 한 일: 골격(`.claude/`, `.gitignore`, `.env.example`, `requirements.txt`, `pyproject.toml`), `domain/rules.py`(판정 규칙), `domain/queries.py`(sqlite 조회), `db/seed.py`(더미 DB + `db/scenarios.json` 120건), `tests/test_rules.py`, `tests/test_seed.py`
- 결정: `REFERENCE_DATE=2026-11-24`로 90일 창을 고정(시계 무관) / 제재도 90일 내만 재범에 반영 / `target_not_found`·`target_not_in_match` 영향은 모드 점수만, `match_not_found`는 0 / 피해 인원(`victims`)은 DB에 없어 시나리오 값으로 두고 G4에서 신고문에 언급시킴 / `other` 유형 근거는 채팅의 `[광고]` 토큰(SPEC의 마스킹 토큰 목록에 추가) / `claimed_only`는 DB가 보유할 수 없는 증거(음성채팅·스크린샷)라 `unverifiable`로 직접 지정 / 시나리오는 의도(level)를 DB 재조회로 assert해 불일치 시 생성 실패
- 확인: `pytest -q` 46 passed, `ruff check .`·`ruff format --check .` 통과. `python db/seed.py` 2회 실행 결과 DB 해시·scenarios.json 동일. 생성기 초안은 assert가 잡은 결함(bug_abuse에 partial 배정)과 순서 버그를 고친 뒤 통과
- 사고: `ruff format .`이 `docs/SPEC.md` 코드 블록을 포맷함(내용 변경 없음). `git checkout`이 권한 거부되어 미커밋 상태로 둠. `extend-exclude = ["docs"]` 추가
- 다음 할 일: G2 (tools + schemas)

## 2026-11-24 — 시나리오 확장
- 한 일: 평가셋 100 → 120건(dev 24 / test 96), 경계·함정 시나리오 10종 추가 (닉네임 오타, 없는 게임 ID, 대상 불참, 보복 신고, 재범자 허위, 대상 2명, 장문, 은어, 증거 주장만, 프롬프트 인젝션)
- 결정: 판정 규칙을 `domain/rules.py` 한 곳에서 정답 계산·지표·rubric에 공용 / evidence 0이면 최대 P3 / 확인 불가 항목은 0점 / Score에 `flags`, Extraction에 `other_targets` 추가 / 인젝션 케이스는 dev에 두지 않음
- 다음 할 일: G0, G1

## 2026-11-24 — 설계 확정
- 한 일: 게임 운영 도메인 SPEC v0.1 작성
- 결정: 유형 5종(cheat/bug_abuse/abusive_chat/griefing/other, 복합 2개까지) / 체인 classify→extract→lookup→score / 우선순위 rubric 4항목 100점 / 평가셋 100건(dev 20, test 80) / Run-01~06 계획
- 다음 할 일: G0, G1

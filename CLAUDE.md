# game-report-triage 작업 규칙

@docs/SPEC.md
@docs/STATE.md

## 프로젝트
- 게임 유저 신고 → 분류·추출·조회·스코어링 → 검토 우선순위 서비스 (학원 과제)
- 공통 로직은 `llm-triage-core` 패키지(`triage_core`)를 사용한다. 이 repo에는 **도메인 내용만** 둔다
- core에 없는 기능이 필요하면 여기서 구현하지 말고 "core 변경 요청"으로 보고한다

## 명령
- 설치: `pip install -e ../llm-triage-core` (개발) / `pip install -r requirements.txt` (제출용, core 태그 고정)
- DB: `python db/seed.py`
- 테스트: `pytest -q` / 린트: `ruff check .`
- Fake 모드: `TRIAGE_FAKE_LLM=1`
- 평가: `triage-eval run configs/runs/Run-XX.yaml` → `triage-eval report`
- 서버: `triage-serve` / 화면: `streamlit run app.py`

## 작업 방식
- 각 Phase는 Plan mode로 계획을 먼저 보여주고, 사용자 승인 후 구현한다
- 완료 기준 명령(SPEC §11)을 실제로 실행하고 명령과 출력 요약을 보여준다. 실행하지 않은 것을 통과했다고 하지 않는다
- 같은 수정이 2번 실패하면 멈추고 원인과 대안을 보고한다
- SPEC과 다르게 구현하거나 범위 밖 기능을 추가하려면 먼저 승인받는다

## 평가 규칙
- few-shot 예시는 dev split에서만 고른다. test 케이스를 프롬프트 튜닝에 쓰지 않는다
- 정답 라벨은 모델이 만들지 않는다. seed 규칙으로 계산하고 사람이 검수한다
- Run은 한 번에 한 변수만 바꾼다. 실제 API Run은 실행 전에 `--limit 5`로 비용을 측정해 보고하고 승인받는다
- Run 결과가 노이즈 범위(Run-01 표준편차) 이내면 "개선"이라고 쓰지 않는다

## Claude API
- `temperature` 사용 금지. Structured Outputs는 `output_config.format`, Function calling은 `ToolStep`에서만
- 동적 값(신고 원문, 조회 결과)은 system에 넣지 않는다

## 보안·Git
- `.env`, API 키, `*.db`, `logs/` 커밋 금지. 커밋 전 `git status` 확인. `git push --force` 금지
- Phase 단위 커밋: `feat(game): ...` / `test(game): ...` / `data: ...` / `eval: Run-XX ...`

## 보고
- 한국어, 기술 용어는 영어 원문. 결론 먼저, 짧게. 확인된 사실 / 추정 / 미검증 구분

## 작업 상태 관리 (요청하지 않아도 스스로 관리한다)
- 세션 시작 시 `docs/STATE.md`의 "다음 할 일"부터 이어간다
- 단계를 마칠 때마다 `docs/STATE.md`를 **덮어쓴다** (지금 하는 일 · 다음 할 일 · 막힌 점 · 실행 방법, 30줄 이내)
- 목표나 완료 기준이 바뀌면 사용자 승인 후 `docs/SPEC.md` 수정
- 작업이 끝나면 `docs/HISTORY.md` **맨 위에** 추가: 날짜 · 한 일 · 결정 · 다음 할 일. Run 실행 후에는 지표 요약과 채택 여부도 기록
- `docs/HISTORY.md`는 @로 가져오지 않는다

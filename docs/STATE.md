# STATE

## 지금 하는 일
- G0~G3 완료(골격, DB, rules, tools, schemas, prompts, chain). 71 passed, ruff 통과. 다음은 G4

## 다음 할 일
- (사용자 지시: Phase 계획 승인 생략, 바로 진행. 필수 조건·SPEC 이탈·태그·live/실제 Run은 승인 필요)
- G4: `scripts/build_seeds.py`(scenarios.json → seeds.jsonl, 정답은 rules.py로 계산) → cases.jsonl(120건). core `triage-eval gen`은 v0.2 제외라 템플릿/수작업 대체 필요. **사람 검수는 사용자 몫**
- G5: `app.py`(Streamlit, 검토 큐는 core `GET /requests`가 v0.2 제외라 대안 필요) + `triage.yaml` + `eval_spec.yaml` + `configs/runs/Run-01.yaml`
- 마지막: Fake 모드로 `triage-eval run`·`triage-serve`·streamlit 확인

## 막힌 점
- SPEC 이탈 보고 대기: `context: selected`에서 SPEC §5.4의 "신고자 행"을 뺌(core selector가 (ctx, run_vars)만 받아 reporter_id를 모름, 규칙은 신고자 지표를 쓰지 않음). 대신 참가자 닉네임 목록(`participants`)은 유지. cot variant는 core 규칙상 classify·extract·score 전부에 적용됨
- core `llm-triage-core`는 Phase 1~5a 완료(`../llm-triage-core`, pip -e 설치됨). 태그 `v0.1.0`은 사용자 승인 후라서 requirements.txt의 태그는 아직 없음
- 미검증: 실제 API 동작 전부(Fake로만 검증)
- `docs/SPEC.md`에 ruff가 코드 블록 포맷만 바꾼 미커밋 변경이 있음(내용 변경 아님). `git checkout`이 권한 거부되어 되돌리지 못함 → 사용자 결정 대기. pyproject에 `extend-exclude = ["docs"]`를 넣어 재발 방지

## 실행 방법
- python: `C:\simhwa\triage\.venv\Scripts\python.exe`, 항상 `-m pip` / `-m pytest` / `-m ruff`
- DB 생성: `python db/seed.py` → `db/game.db`(gitignore) + `db/scenarios.json`(커밋). 두 번 실행 결과 동일(해시)
- 테스트: `python -m pytest -q` (71 passed) / 린트: `python -m ruff check .` / 포맷: `python -m ruff format .` (docs 제외됨)
- tools: `domain/tools.py`의 `registry`(DB 경로는 `GAME_DB_PATH` 환경변수로 재정의, 없으면 `db/game.db`), 모델: `domain/schemas.py`
- 체인: `domain/chain.py`의 `build_chain(run_vars, model_overrides, *, prompts_dir)`, rubric_v2는 `python scripts/build_rubric.py`로 `domain/rubric.py`에서 생성(테스트가 파일과 일치 확인). few-shot 파일(`prompts/{classify,extract,score}/fewshot.md`)은 G4에서 dev 케이스로 생성(없어도 fewshot=0이면 읽지 않음)
- 판정 규칙: `domain/rules.py`(`judge`, `claim_status`, `expected_tools`), `REFERENCE_DATE = 2026-11-24`(90일 창 기준)
- git: 커밋은 `git -c user.name=deviroot666 -c user.email=deviroot666@users.noreply.github.com commit`

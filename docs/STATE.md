# STATE

## 지금 하는 일
- G0~G5 완료. 146 passed, ruff 통과. Fake 모드 `triage-eval run`·`report`·`triage-serve`·Streamlit 동작 확인(실제 서버+브라우저). 다음은 사람 검수 → G6

## 다음 할 일
- **사람 검수(사용자)**: `python scripts/build_review_sheet.py` → `review/cases_review.xlsx`에서 120건을 읽고 `검수` 칸에 OK/수정필요 → `python scripts/apply_review.py`. 아직 120건 전부 unreviewed(test Run은 reviewed여야 함, 아니면 `--allow-unreviewed`). 수정필요 건은 메모와 함께 알려주면 템플릿/라벨을 고침
- **먼저**: 키가 있는 상태에서 `python scripts/measure_prefix.py`로 실제 prefix 길이 확인. 글자 수 추정으로는 baseline(few-shot 0·rubric v1)의 모든 Step이 최소 캐시 길이 512 tokens 미만이라 캐시가 안 걸릴 수 있음(한글은 추정이 과소일 가능성)
- **일정**: 제출은 목요일(11/26). Max 크레딧은 구독 후 약 7일(11/27쯤)부터 연결 가능해 일정이 빠듯함 → 수요일 오전에 claude.ai 결제의 "API 크레딧" 확인, 없으면 정오쯤 소액 충전 여부 결정(사용자)
- **API 키 없이 실제 모델 Run 가능**: `$env:TRIAGE_LLM_BACKEND="claude-cli"`(구독 로그인, core SPEC §3.1). 실제 CLI로 Run-01 설정의 3케이스(반복 1)를 끝까지 실행해 확인(분류·추출·도구 사용 정답, 3케이스 76초). 10케이스(반복 1, 동시 3) 측정: 160초, 정가 환산 $0.0475, 5시간 한도 16%→16%·주간 4%→4%(정수 단위, 1% 미만). 전체 Run-01(96×2=192체인)은 약 $0.9 환산, 3~50분대(동시성에 따라), 한도는 Run당 최대 약 19% 이하로 추정(상한). 이 백엔드의 Run끼리만 비교 가능
- G6(실제 Run, 승인 후): Run-01 → `--limit 5`로 비용 측정·보고 → 승인 → 실행. Run-02~06은 채택 결과에 따라 parent를 정해 config 작성(지금은 Run-01만 있음)
- (완료) SPEC 이탈 6건(selected의 신고자 행 제외, 세션 검토 큐, 템플릿 신고문, 요청별 models, [광고] 토큰·피해 인원 명시·제재 90일, cot 전 Step 적용)은 사용자 승인으로 SPEC에 반영함

## 막힌 점
- core 태그 `v0.1.0`은 사용자 승인 후라서 requirements.txt의 태그가 아직 없음(개발은 `pip install -e ../llm-triage-core`)
- 미검증: 실제 API 동작 전부(Fake로만 검증), 정수 enum(`evidence_score`)의 API 스키마 허용 여부
- `docs/SPEC.md` §4.1 코드 블록은 ruff가 포맷한 모양으로 커밋됨(내용 변경 없음, 사용자 확인 필요 시 되돌릴 수 있음). `extend-exclude = ["docs"]`로 재발 방지

## 실행 방법
- python: `C:\simhwa\triage\.venv\Scripts\python.exe`, 항상 `-m pip` / `-m pytest` / `-m ruff`
- 데이터: `python db/seed.py` → `build_seeds.py` → `build_cases.py` → `check_cases.py` → `build_fewshot.py` (모두 결정적, 커밋된 data·few-shot이 생성기와 어긋나면 테스트 실패). rubric_v2는 `build_rubric.py`
- 테스트: `python -m pytest -q`(146 passed) / `-m ruff check .` / `-m ruff format .`(docs 제외)
- 서버(Fake): PowerShell에서 `$env:TRIAGE_FAKE_LLM="1"; triage-serve --port 8000` → `$env:BACKEND_URL="http://127.0.0.1:8000"; python -m streamlit run app.py`
- Run 설정: `python scripts/make_run_config.py Run-02 --parent Run-01 --set prompt_variant.fewshot=3` (parent에서 한 변수 그룹만 바꾼 설정 생성, 규칙 위반·오타는 거부)
- 평가(Fake): `triage-eval run configs/runs/Run-01.yaml --limit 3 --allow-unreviewed` → `triage-eval report`
- 검수: `scripts/build_review_sheet.py`(xlsx 생성, `review/`는 gitignore) → `apply_review.py`(결과를 `data/review.json`에 지문과 함께 기록하고 cases.jsonl 재생성)
- 구조: `domain/{rules,queries,tools,schemas,chain,rubric,metrics}.py`, `webui.py`+`app.py`, `prompts/`, `data/`, `triage.yaml`, `eval_spec.yaml`, `models.yaml`, `pricing.yaml`
- 도구 DB 경로는 `GAME_DB_PATH`로 재정의 가능. 판정 기준일 `REFERENCE_DATE=2026-11-24`
- git: 커밋은 `git -c user.name=deviroot666 -c user.email=deviroot666@users.noreply.github.com commit`

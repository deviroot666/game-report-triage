# STATE

## 지금 하는 일
- G0~G5 완료. 124 passed, ruff 통과. Fake 모드 `triage-eval run`·`report`·`triage-serve`·Streamlit 동작 확인(실제 서버+브라우저). 다음은 사람 검수 → G6

## 다음 할 일
- **사람 검수(사용자)**: `data/cases.jsonl` 120건 전부 `label_status: unreviewed`. 신고문이 정답 라벨과 맞는지 읽고 `reviewed`로 바꿔야 test Run 가능(아니면 `--allow-unreviewed`)
- G6(실제 API 필요, 승인 후): Run-01 → `--limit 5`로 비용 측정·보고 → 승인 → 실행. Run-02~06은 채택 결과에 따라 parent를 정해 config 작성(지금은 Run-01만 있음)
- 보고·승인 대기(SPEC 이탈): ① `selected` 컨텍스트에서 신고자 행 제외(core selector가 reporter_id를 못 받음) ② 검토 큐는 core `GET /requests`(v0.2 제외) 대신 세션 큐 ③ 신고문은 LLM `gen` 대신 템플릿 작성(v0.2 제외) ④ core API에 요청별 `models` 필드 추가(화면의 모델 토글용) ⑤ `[광고]` 마스킹 토큰 추가, 피해 인원은 신고문에 명시, 제재는 90일 내만 재범 반영 ⑥ `cot`는 core 규칙상 LLM step 전부(classify·extract·score)에 적용

## 막힌 점
- core 태그 `v0.1.0`은 사용자 승인 후라서 requirements.txt의 태그가 아직 없음(개발은 `pip install -e ../llm-triage-core`)
- 미검증: 실제 API 동작 전부(Fake로만 검증), 정수 enum(`evidence_score`)의 API 스키마 허용 여부
- `docs/SPEC.md`에 ruff가 코드 블록 포맷만 바꾼 미커밋 변경이 남아 있음(내용 변경 없음). `git checkout`이 권한 거부되어 못 되돌림 → 사용자 결정 대기. `extend-exclude = ["docs"]`로 재발 방지

## 실행 방법
- python: `C:\simhwa\triage\.venv\Scripts\python.exe`, 항상 `-m pip` / `-m pytest` / `-m ruff`
- 데이터: `python db/seed.py` → `build_seeds.py` → `build_cases.py` → `check_cases.py` → `build_fewshot.py` (모두 결정적, 커밋된 data·few-shot이 생성기와 어긋나면 테스트 실패). rubric_v2는 `build_rubric.py`
- 테스트: `python -m pytest -q`(124 passed) / `-m ruff check .` / `-m ruff format .`(docs 제외)
- 서버(Fake): PowerShell에서 `$env:TRIAGE_FAKE_LLM="1"; triage-serve --port 8000` → `$env:BACKEND_URL="http://127.0.0.1:8000"; python -m streamlit run app.py`
- 평가(Fake): `triage-eval run configs/runs/Run-01.yaml --limit 3 --allow-unreviewed` → `triage-eval report`
- 구조: `domain/{rules,queries,tools,schemas,chain,rubric,metrics}.py`, `webui.py`+`app.py`, `prompts/`, `data/`, `triage.yaml`, `eval_spec.yaml`, `models.yaml`, `pricing.yaml`
- 도구 DB 경로는 `GAME_DB_PATH`로 재정의 가능. 판정 기준일 `REFERENCE_DATE=2026-11-24`
- git: 커밋은 `git -c user.name=deviroot666 -c user.email=deviroot666@users.noreply.github.com commit`

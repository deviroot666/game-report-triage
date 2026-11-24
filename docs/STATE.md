# STATE

## 지금 하는 일

- **D 완료**: `chain: split|merged`(MergedStep, `prompts/merged/`), 인젝션 지표 방향별(`_raise`/`_lower`, 태그 `inject_*`), dev 매트릭스(`scripts/dev_matrix.py`, Dev-00~10 설정 생성). 200 passed, ruff 통과. 라벨 9개·제목·새 그룹은 앞서 반영
- 요구: 태스크별 평가셋 100~300건 / 난이도 높게·튜닝 / 실무 수준 / 배운 기법 전부 실험·비교. 마감 목요일(아침일 수도)
- 결정: 튜닝은 dev에서만, test는 최종 비교에만. 증거 점수는 0~2 유지

## 다음 할 일

- **사용자**: http://localhost:8501 의 '케이스 검수' 페이지에서 300건 검수(엑셀 불필요, 결정은 data/review.json에 즉시 저장, cases.jsonl 반영은 Dev Run이 모두 끝난 뒤 사이드바 버튼). 사전점검(Claude)은 300건 '일치'
- E(승인 필요: 실제 모델 호출): `python scripts\dev_matrix.py run --only Dev-00 --limit 5`로 비용·시간 측정 → 보고·승인 후 `run`(Dev-00~10, `$env:TRIAGE_LLM_BACKEND="claude-cli"`). 결과로 실패 유형 분석 → 승자 조합(stacked 계보) → test 최종 Run(검수 후)
- 위험: Run 시간(dev 60건×11 Run), CLI 백엔드는 cache_control·effort 불가("미실시" 명시), 사람 검수 300건, 실제 게시판 유형 비율 미반영

## 막힌 점

- API 키 없음(구독 로그인 CLI 백엔드로 실행: `$env:TRIAGE_LLM_BACKEND="claude-cli"`, core SPEC §3.1). 이 백엔드의 Run끼리만 비교 가능. 10케이스 측정: 160초, 정가 환산 $0.0475, 5시간 한도 1% 미만
- 사람 검수 미시작(시트에 입력이 저장된 적 없음). core 태그 `v0.1.0`은 승인 후. 미검증: 실제 API 동작 전부, 정수 enum의 API 스키마 허용
- `docs/SPEC.md`의 일부(§4.1 코드 블록)는 ruff 포맷 모양으로 커밋됨. 이번 확장(300건·새 그룹)은 SPEC에 아직 반영 안 함

## 실행 방법

- python: `C:\simhwa\triage\.venv\Scripts\python.exe`, 항상 `-m pip` / `-m pytest` / `-m ruff`. 테스트 `python -m pytest -q`(150 passed)
- 데이터(결정적): `python db/seed.py` → `build_seeds.py` → `build_cases.py` → `check_cases.py` → `build_fewshot.py`. 그룹 크기는 `db/seed.py`의 `GROUP_SIZES`
- Run 설정: `python scripts/make_run_config.py Run-02 --parent Run-01 --set prompt_variant.fewshot=3`
- **한 주소로 전부**: `python -m streamlit run hub.py --server.port 8501` → http://localhost:8501 (케이스 검수 / 신고 분석 / 실험 결과, 백엔드는 내부에서 시작·기본 Fake, 실제 모델은 `$env:TRIAGE_LLM_BACKEND="claude-cli"`)
- **화면 코드를 고친 뒤에는 8501 서버를 재시작**한다(`.streamlit/config.toml`에서 파일 변경 감지를 껐다). 검수 화면 용어: 판정 결과 / 판정 근거
- 평가: `triage-eval run configs/runs/Run-01.yaml --limit N --allow-unreviewed` → `triage-eval report`. 서버(Fake): `$env:TRIAGE_FAKE_LLM="1"; triage-serve --port 8000`
- 검수: `build_review_sheet.py`(review/는 gitignore) → `apply_review.py`(`data/review.json`에 지문 기록)
- 구조: `domain/{rules,queries,tools,schemas,chain,rubric,metrics}.py`, `webui.py`+`app.py`, `prompts/`, `data/`, `triage.yaml`, `eval_spec.yaml`
- git: `git -c user.name=deviroot666 -c user.email=deviroot666@users.noreply.github.com commit`

# STATE

## 지금 하는 일
- 확장 작업 진행: **A 완료(시나리오 300건)**. 150 passed, ruff 통과. 다음은 B(Claude로 신고문 생성) → C(사전 점검) → D(실험 인프라) → E(실험)
- 요구(사용자, 2026-11-24): 태스크별 평가셋 100~300건 / 난이도 높게·태스크별 튜닝 / 실무 수준 / 배운 기법 전부 실험·비교·고도화. 마감은 목요일(아침일 수도 있음)
- 결정: 300건(dev 60 / test 240, test의 ok 케이스 208건), 신고문은 Claude(CLI 백엔드)가 작성, **Claude 사전 점검 후 사용자 검수**, 튜닝은 dev에서만·test는 최종 비교에만

## 다음 할 일
- B: `scripts/gen_cases.py`(CLI 백엔드, 난이도 축별 지시, 결과는 `data/texts.jsonl` 캐시) → 식별자·피해 인원·인젝션 문구·need_info 누출 자동 검사 후 재생성 → `build_cases`가 캐시 우선 사용
- C: `scripts/precheck_cases.py`(다른 호출로 신고문↔라벨 정합성 점검) → 검수 시트에 "사전점검" 열. **기존 `review/cases_review.xlsx`(120건)는 낡았으니 쓰지 말 것** (사용자에게 알림 필요)
- D: 체인 변형 `chain: split|merged`, dev 튜닝 러너, 인젝션 지표를 방향(raise/lower)별로 확장
- E: 실험 매트릭스(few-shot 0/1/3/5, rubric v1/v2, CoT, context, reminder, structured native/prompt_json, 모델 haiku/sonnet, 체인 vs 병합) → 실패 유형 분석 → 고도화 → test 최종 Run
- 위험: Run 시간(test 240×반복 2 ≈ 2시간 @동시성 3 추정) → dev(60×1)로 튜닝. CLI 백엔드는 cache_control·effort 실험 불가(크레딧 연결 후 또는 "미실시" 명시). 사람 검수 부담 300건

## 막힌 점
- API 키 없음(구독 로그인 CLI 백엔드로 실행: `$env:TRIAGE_LLM_BACKEND="claude-cli"`, core SPEC §3.1). 이 백엔드의 Run끼리만 비교 가능. 10케이스 측정: 160초, 정가 환산 $0.0475, 5시간 한도 1% 미만
- 사람 검수 미시작(시트에 입력이 저장된 적 없음). core 태그 `v0.1.0`은 승인 후. 미검증: 실제 API 동작 전부, 정수 enum의 API 스키마 허용
- `docs/SPEC.md`의 일부(§4.1 코드 블록)는 ruff 포맷 모양으로 커밋됨. 이번 확장(300건·새 그룹)은 SPEC에 아직 반영 안 함

## 실행 방법
- python: `C:\simhwa\triage\.venv\Scripts\python.exe`, 항상 `-m pip` / `-m pytest` / `-m ruff`. 테스트 `python -m pytest -q`(150 passed)
- 데이터(결정적): `python db/seed.py` → `build_seeds.py` → `build_cases.py` → `check_cases.py` → `build_fewshot.py`. 그룹 크기는 `db/seed.py`의 `GROUP_SIZES`
- Run 설정: `python scripts/make_run_config.py Run-02 --parent Run-01 --set prompt_variant.fewshot=3`
- 평가: `triage-eval run configs/runs/Run-01.yaml --limit N --allow-unreviewed` → `triage-eval report`. 서버(Fake): `$env:TRIAGE_FAKE_LLM="1"; triage-serve --port 8000`
- 검수: `build_review_sheet.py`(review/는 gitignore) → `apply_review.py`(`data/review.json`에 지문 기록)
- 구조: `domain/{rules,queries,tools,schemas,chain,rubric,metrics}.py`, `webui.py`+`app.py`, `prompts/`, `data/`, `triage.yaml`, `eval_spec.yaml`
- git: `git -c user.name=deviroot666 -c user.email=deviroot666@users.noreply.github.com commit`

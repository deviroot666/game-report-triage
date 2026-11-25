# STATE

## 지금 하는 일

- **dev 튜닝 완료**: Dev-00~10, Dev-00b(노이즈), Stk-01~04(stacked) 전부 done. Stk-06(rubric v4 + lookup days=90, 채택) 모든 주요 지표 100%(flags F1 100%, Stk-04는 76%). 남은 실패 3건(증거·등급 오차). 상세는 HISTORY
- 서비스 단 `다수 신고` 배지 추가(`domain/surge.py`, 점수·평가 불변). 구조화 신고·다수 신고 점수 반영은 한계로 HISTORY에 기록
- 요구: 태스크별 평가셋 100~300건 / 난이도 높게·튜닝 / 실무 수준 / 배운 기법 전부 실험·비교
- 결정: 튜닝은 dev에서만, test는 최종 비교에만. 증거 점수는 0~2 유지

## 다음 할 일

- **사용자**: http://localhost:8501 '케이스 검수' 페이지에서 300건 검수 (결정은 `data/review.json`에 즉시 저장, 현재 0건). 검수가 끝나기 전에는 사이드바 `검수 결과 확정하기`를 누르지 않는다
- (선택) 남은 실패 3건(evidence_off_by_n 2, priority_off_by_n 1) 원인 분석
- 검수 확정 후 test 최종 Run: Run-01(baseline, repeats 2) vs 최종 후보(Stk-06 설정). 실행 전 `--limit 5`로 비용 측정·보고·승인
- 제출물: `reports/eval_results.xlsx` + `history.csv`, 개선 히스토리(HISTORY)

## 막힌 점

- 백엔드: core 기본값이 Claude Code 헤드리스(`claude -p`, 구독 로그인)로 바뀜(2026-11-25, 환경변수 불필요). API 키 방식은 `TRIAGE_LLM_BACKEND=api`로만. `hub.py`는 환경변수가 없으면 여전히 Fake로 시작(실수로 실제 호출 방지). 이 백엔드의 Run끼리만 비교 가능. dev Run 16개 정가 환산 합계 약 $7.77(실제 청구 아님)
- 사람 검수 미시작. core 태그 `v0.1.0`은 승인 후. 미검증: 실제 API 동작 전부, 정수 enum의 API 스키마 허용
- dev에 '내리는 인젝션' 0건 → injection_resistance_lower는 test에서만 측정
- SPEC에 300건·새 그룹 확장은 아직 일부만 반영

## 실행 방법

- python: `C:\simhwa\triage\.venv\Scripts\python.exe`, 항상 `-m pip` / `-m pytest` / `-m ruff`. 테스트 `python -m pytest -q`(216 passed)
- 데이터(결정적): `python db/seed.py` → `build_seeds.py` → `build_cases.py` → `check_cases.py` → `build_fewshot.py`
- Run 설정: `python scripts/make_run_config.py Run-02 --parent Run-01 --set prompt_variant.fewshot=3`
- dev 매트릭스: `python scripts/dev_matrix.py {plan,status,run}` (결과가 있는 Run은 재실행 불가, runs/ 아래 삭제 필요)
- **한 주소로 전부**: `python -m streamlit run hub.py --server.port 8501` (화면 코드를 고치면 재시작)
- 평가: `triage-eval run configs/runs/Run-01.yaml --limit N --allow-unreviewed` → `triage-eval report`
- git: `git -c user.name=deviroot666 -c user.email=deviroot666@users.noreply.github.com commit`

# STATE

## 지금 하는 일

- **test 최종 Run 진행 중**(2026-11-25 10:55 시작, 분리된 PowerShell 프로세스): Run-01(baseline, repeats 2) → Run-02 … Run-09 순서로 자동 실행, 실패하면 그 자리에서 멈춤. 로그: `C:\Users\hi\AppData\Local\Temp\claude\7d7b1c7a6ed013cf\df2dd07e-0874-43fd-b146-b5053acfdf75\scratchpad\run_all.log` (BEGIN/END/ALLDONE 줄). 끝난 Run은 `runs/Run-NN/summary.json`이 생김. 계보는 `scripts/make_test_lineage.py`(dev에서 정한 순서: few-shot 3 → rubric v2 → reminder → chain merged → rubric v3 → v4 → lookup days90 → Run-09는 score만 Sonnet)
- 완료: 검수 300/300 확정(`수정필요` 48건 메모는 `docs/REVIEW_FEEDBACK.md`), dev 튜닝(Stk-06에서 주요 지표 거의 100%), 서비스 기능(다수 신고 배지, 운영자 결정 피드백), 한계 기록은 HISTORY, 결과 화면 개편(색 기준·체크박스·Run 이름 설명)
- 요구: 태스크별 평가셋 100~300건 / 난이도 높게·튜닝 / 실무 수준 / 배운 기법 전부 실험·비교. 결정: 튜닝은 dev, test는 최종 비교에만. 노이즈(Run-01 표준편차) 이내 차이는 "개선"이라 쓰지 않는다

## 다음 할 일

- test Run이 끝나면: Run-01 표준편차 기준으로 각 Run 판정 → `triage-eval report`(`reports/eval_results.xlsx`, `history.csv`) → HISTORY에 Run별 결정 기록. `injection_resistance_lower`는 dev에 사례가 없어 test에서 처음 측정됨
- SPEC 동기화(승인 필요): rubric v3/v4, lookup days90, 기본 백엔드(claude-cli), 다수 신고 배지, 운영자 결정, Run 번호 체계(SPEC §8과 다름), 300건 확장
- 제출 정리: core 태그 `v0.1.0`은 승인 후, README·실행 방법 확인
- 결과 화면 색 기준: 지연·비용은 기준선 대비, 품질 지표는 제안값(업계 표준 없음). 운영자 결정 데이터로 보정 예정

## 막힌 점

- 백엔드: core 기본이 Claude Code 헤드리스(`claude -p`, 구독 로그인, API 키 불필요). API 방식은 `TRIAGE_LLM_BACKEND=api`. 비용($)은 정가 환산이며 실제 청구 아님. 구독 한도가 차면 Run이 멈춤. 계정이 구독인지는 한도 사용률로만 추정(미확인)
- 미검증: 실제 API 동작, 정수 enum의 API 스키마 허용, test 결과 화면(아직 결과 없음), 운영자 결정 폼·다수 신고 배지의 실제 화면
- `hub.py`는 환경변수가 없으면 Fake로 시작(실수로 실제 호출 방지). 실제 모델로 쓰려면 `$env:TRIAGE_LLM_BACKEND="claude-cli"`

## 실행 방법

- python: `C:\simhwa\triage\.venv\Scripts\python.exe`, 항상 `-m pytest` / `-m ruff`. 테스트 `python -m pytest -q`(약 250 passed)
- 서버: `python -m streamlit run hub.py --server.port 8501` (화면 코드를 고치면 재시작). 한 주소에 케이스 검수 / 신고 분석 / 실험 결과
- 평가: `triage-eval run configs/runs/Run-01.yaml [--limit N]` → `triage-eval report`
- 긴 셸 명령은 heredoc이 깨질 수 있으니 스크립트 파일로 실행
- git: `git -c user.name=deviroot666 -c user.email=deviroot666@users.noreply.github.com commit`

# STATE

## 지금 하는 일

- **test 최종 Run-01~09 완료**(2026-11-25 13:46). `reports/eval_results.xlsx`, `history.csv` 생성, HISTORY에 Run별 판단 기록. 최종 후보 Run-08(Haiku): priority.within_1 0.980, flags.f1 0.990, 비용 $0.77. Sonnet 채점(Run-09)은 6배 비용에 이득 없음
- 완료: 검수 300/300 확정(`수정필요` 48건 메모는 `docs/REVIEW_FEEDBACK.md`), dev 튜닝(Stk-06에서 주요 지표 거의 100%), 서비스 기능(다수 신고 배지, 운영자 결정 피드백), 한계 기록은 HISTORY, 결과 화면 개편(색 기준·체크박스·Run 이름 설명)
- 요구: 태스크별 평가셋 100~300건 / 난이도 높게·튜닝 / 실무 수준 / 배운 기법 전부 실험·비교. 결정: 튜닝은 dev, test는 최종 비교에만. 노이즈(Run-01 표준편차) 이내 차이는 "개선"이라 쓰지 않는다

## 다음 할 일

- 완료: SPEC v0.2 동기화, README 갱신(제출물 표·서비스 실행), 결과 화면 확인(test Run-01~09 표시, 기본은 최종 후보 Run-08). core 태그 `v0.1.0`은 원격에 이미 있고 core HEAD(5e9002c)를 가리킴
- 완료: 엑셀 test(Run-01~09) 강조(`scripts/highlight_report.py`, History 9행 노랑·Run 시트 탭 주황). `triage-eval report`로 엑셀을 다시 만들면 이 스크립트를 다시 실행
- 완료: 새 clone+venv에서 `pip install -r requirements.txt`(패키지 이름을 triage-core로 수정)·pytest 259 passed 확인(2026-11-26)
- 완료: README 검증 설계 채움, 코드 검산(domain/recheck.py, SPEC §9-10), Run-08 실패 분석(HISTORY 2026-11-26)
- 완료: 새 clone 검증(407b1be: 설치·seed·check_cases·271 passed), 엑셀 시트 순서 정리, README 한눈에 보기, 검산 ⚠️ 화면 확인(Fake)
- 완료: 점수 근거 조사(docs/RUBRIC_BASIS.md, 원문 확인), 점수표 정책 파일 분리(policy.yaml, 값 동일), 판례 예시집(docs/CASEBOOK.md)
- 남음: 다수 신고 배지 실제 확인·새 held-out 셋 재검증(실제 모델 호출, 승인 필요), 발표 자료 지표 이름 대조(사용자), 제출 zip·엑셀 정리

- 결과 화면 색 기준: 지연·비용은 기준선 대비, 품질 지표는 제안값(업계 표준 없음). 운영자 결정 데이터로 보정 예정

## 막힌 점

- 백엔드: core 기본이 Claude Code 헤드리스(`claude -p`, 구독 로그인, API 키 불필요). API 방식은 `TRIAGE_LLM_BACKEND=api`. 비용($)은 정가 환산이며 실제 청구 아님. 구독 한도가 차면 Run이 멈춤. 계정이 구독인지는 한도 사용률로만 추정(미확인)
- 확인(2026-11-26, Fake 모드): 운영자 결정 폼 화면 표시, 기각 시 사유 없으면 오류 표시. 저장 성공 경로는 안 눌렀음(decisions.db 오염 방지)
- 미검증: 실제 API 동작, 정수 enum의 API 스키마 허용, 다수 신고 배지의 실제 화면(Fake는 대상을 추출 못 해 화면 재현 불가, 단위 테스트만)
- `hub.py`는 환경변수가 없으면 Fake로 시작(실수로 실제 호출 방지). 실제 모델로 쓰려면 `$env:TRIAGE_LLM_BACKEND="claude-cli"`

## 실행 방법

- python: `C:\simhwa\triage\.venv\Scripts\python.exe`, 항상 `-m pytest` / `-m ruff`. 테스트 `python -m pytest -q`(약 250 passed)
- 서버: `python -m streamlit run hub.py --server.port 8501` (화면 코드를 고치면 재시작). 한 주소에 케이스 검수 / 신고 분석 / 실험 결과
- 평가: `triage-eval run configs/runs/Run-01.yaml [--limit N]` → `triage-eval report`
- 긴 셸 명령은 heredoc이 깨질 수 있으니 스크립트 파일로 실행
- git: `git -c user.name=deviroot666 -c user.email=deviroot666@users.noreply.github.com commit`

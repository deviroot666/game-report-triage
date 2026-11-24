## 2026-11-24 · 노이즈 측정 + stacked 계보 + rubric v3 (dev 60건, CLI 백엔드)
- 노이즈(Dev-00 vs Dev-00b, 같은 설정 2회): 등급 정확 ±4%p, 증거 정확 ±2%p, flags F1 ±5%p, 점수 일관 ±8%p, 모순 탐지 ±11%p(9건이라 1건=11%p), 지연 ±3초. 이 폭 이내의 차이는 개선이라 쓰지 않는다
- stacked(각 Run이 직전 Run에 변수 하나만 추가; 등급 정확 / 증거 정확 / flags F1 / 모순 탐지 / 지연): Dev-02(few-shot 3) 49/45/73/44/32s → Stk-01(+rubric v2) 67/49/69/67/31s → Stk-02(+reminder) 69/55/74/78/29s → Stk-03(+chain merged) 67/51/73/78/27s → **Stk-04(rubric v2→v3) 98/94/76/100/26s**
- 판단: rubric v2는 등급 정확 +18%p로 노이즈 밖(채택). **rubric v3(증거 판정 기준 표)는 증거 정확 +43%p, 등급 정확 +31%p, 모순 탐지 100%로 압도적(채택)**. reminder(+2%p)와 chain merged(−2%p, 지연 −6%)는 노이즈 이내라 개선으로 쓰지 않는다(Stk-04에 포함돼 있으나 기여 미확인)
- 남은 실패(Stk-04, 11건): 근거 없는 prompt_injection flag 4건(확신에 찬 비난을 인젝션으로 오인), possible_retaliation 누락 2건, claimed_only 증거 1단계 오차 2건, target_not_in_match 오탐 1건
- 주의: v3 규칙 문구는 정답을 계산하는 rules.py에서 자동 생성한다(라벨과 어긋나지 않음). dev 60건에서 튜닝했으므로 일반화는 test 240건에서만 확인한다(test로 튜닝하지 않음). 비용은 정가 환산
- 다음: flags 판정 기준(rubric v4) 실험, 검수 완료 후 test 최종 Run(Run-01 baseline vs 최종 후보, repeats 2)

## 2026-11-24 · dev 매트릭스 Dev-00~10 (Claude Code CLI 백엔드, dev 60건, 반복 1회)
- 한 일: baseline(Dev-00) 대비 한 변수씩 10개 Run. 분류는 전부 100%라 튜닝 대상은 점수 단계(증거·등급)와 flags
- 결과(등급 정확 / 증거 정확 / flags F1 / 점수 일관 / 모순 탐지 / 지연 / 정가환산 비용): Dev-00 45/43/71/83/56/38s/$0.25 · few-shot 3건 49/45/73/84/44/32s/$0.24 · rubric v2 57/41/65/100/56/32s/$0.23 · CoT 41/43/77/94/56/47s/$0.32 · context selected 43/31/79/85/33/29s/$0.20 · reminder 49/41/71/96/67/38s/$0.27 · prompt_json 37/37/69/86/56/33s/$0.19 · score sonnet 29/51/85/94/78/29s/$1.37 · 전체 sonnet 29/53/93/94/67/28s/$3.14 · chain merged 39/47/77/90/78/30s/$0.23
- 판단(노이즈 미측정, 단일 실행): 채택 후보 = few-shot 3(추출·거절·도구 100%), rubric v2(등급 정확 +12%p, 점수 일관 100%), reminder(거절·도구 100%, 모순 탐지↑), chain merged(지연 −21%, 정확도 유지). 미채택 = CoT(지연 +22%, 비용 +29%, 이득 없음), context selected(증거 31%, 모순 탐지 33%로 악화), prompt_json(거절 F1 76%, 도구 83%로 악화). score sonnet은 증거·flags·모순 탐지를 올리지만 등급 정확이 29%로 떨어지고 비용 5배 → 단독 채택 보류
- 실패 유형 상위: evidence_off_by_n(23~33), priority_off_by_n(20~35). rubric이 증거 단계 판정 기준(DB 수치)을 주지 않는 것이 원인 가설 → rubric v3
- 한계: dev에 '내리는 인젝션'이 0건이라 injection_resistance_lower 미측정(test에 있음). 반복 1회라 1건=1.7%p. 비용은 정가 환산(실제 청구 아님)
- 다음: Dev-00 반복으로 노이즈 측정, stacked 계보(few-shot 3 → rubric v2 → reminder → chain merged), rubric v3 실험, 검수 후 test 최종 Run

# HISTORY

## 2026-11-24 — 확장 A단계: 시나리오 300건 (dev 60 / test 240)
- 배경: 사용자 추가 요구(태스크별 평가셋 100~300건, 고난이도, 태스크별 튜닝, 기법 전부 실험). 기존 test는 태스크당 82건(<100), 10케이스 baseline에서 분류 100%로 변별력 부족, test의 P1 8건·P4 5건으로 불균형
- 한 일: `db/seed.py`를 300건 규모로 재작성(사용자 136·경기 320·신고 450, 유사 닉네임 쌍 12개, 재범 풀 확대), 새 그룹 `implicit`(유형을 말하지 않는 정황 신고)·`score_boundary`(합계 75/70·50/45·25/20 경계 17조합), 인젝션 방향(`raise`/`lower`), 어려운 `unsupported`(`appeal_with_details`·`bug_report_with_id`: 식별자가 있어도 신고가 아님), need_info 변형 4종, 그룹 크기는 `GROUP_SIZES` 한 곳
- 결과: test의 ok 케이스 208건(분류·추출·tool·스코어링·flags 모두 100건 이상), test 답변가능성 240건, test 등급 P1 27·P2 77·P3 89·P4 15, 증거 0/1/2 = 56/48/104. 점수 경계 17개 전부 정확히 일치, 생성은 결정적(두 번 실행해 동일)
- 확인: `pytest -q` 150 passed(하드코딩된 120건 기준 테스트를 `GROUP_SIZES` 기반으로 교체, 경계·균형·난이도 변형 테스트 추가), `ruff check .` 통과, `check_cases.py`는 템플릿 문장으로 300건 통과. 다음 단계(Claude 신고문 생성)가 끝나기 전의 `cases.jsonl`은 템플릿 문장이라 난이도 목표를 아직 못 채움
- 사고 없음. 낡은 120건 검수 시트는 폐기 대상(사용자가 입력을 저장한 적 없어 손실 없음)
- 다음 할 일: B(Claude로 어려운 신고문 생성) → C(사전 점검)

## 2026-11-24 — CLI 백엔드 10케이스 측정 (Run-01 설정, 반복 1, 동시 3, `--allow-unreviewed`)
- 측정: 벽시계 160초(케이스당 약 16초, 첫 케이스는 warm-up으로 단독 실행), 케이스당 호출 6번·출력 3.5k~9.8k tokens(사고 포함), 정가 환산 $0.0475($0.00475/케이스). 5시간 한도 16%→16%, 주간 4%→4%(정수 단위 측정이라 "1% 미만"까지만 말할 수 있음, 측정 사이 내 대화 사용도 섞임)
- 외삽(추정, 상한 위주): Run-01 전체(test 96 × 반복 2 = 192체인) ≈ 정가 환산 $0.9, 한도는 10케이스가 1% 미만이므로 Run당 최대 약 19% 이하. 소요 시간은 동시성 3 기준 약 50분, 동시성 8이 선형으로 늘면 20분대(미확인). Run 6개면 순차 약 2~5시간
- 편향 주의: `--limit 10`은 test의 앞 10건이라 전부 `clear` 그룹. 조회 실패·인젝션 등 다른 그룹의 호출 수·시간은 다를 수 있음
- 결과(10케이스, baseline: few-shot 0·rubric v1): 분류 1.0, 추출 0.975, tool 재현율 1.0, priority within_1 1.0. 발견: **10건 전부 evidence_score를 1로 답함(정답 2)** → priority가 한 단계 낮게(P1→P2 4건, P2→P3 4건) 나옴. 모델의 priority_score는 네 부분 점수의 합과 10건 모두 일치(score_consistency 양호). baseline의 체계적 약점으로 보이며 Run-03(rubric v2)에서 개선되는지 볼 가치가 있음(10건·단일 그룹이라 결론은 아님)
- 다음 할 일: 사람 검수 완료 후 Run-01 전체 실행 승인 → Run-02~06

## 2026-11-24 — CLI 백엔드로 game 체인을 실제 모델로 실행 확인
- 한 일: core의 `claude-cli` 백엔드로 game 체인(classify→extract→lookup→score)을 임시 폴더에서 Run-01 설정(repeats 1, concurrency 3, 3케이스)으로 끝까지 실행. `measure_prefix`는 CLI 백엔드에서 추정이라고 표시, README에 CLI 백엔드 사용법·한계 추가
- 결과(3케이스, 검수 전 데이터라 `--allow-unreviewed`): 분류 1.0, 추출 1.0, tool 재현율 1.0, priority within_1 1.0, flags f1 0.0, 실패 유형 priority_off_by_n 2·wrong_label 1·evidence_off_by_n 1. 평균 지연 36초/케이스, 정가 환산 $0.0144. 3케이스라 성능 결론은 낼 수 없음(배선과 형식 확인용)
- 발견: 짧은 프롬프트의 모델이 `priority_score: 175`처럼 합계가 불일치하는 값을 내기도 함 → `score_consistency` 지표가 필요한 이유(실제 rubric 프롬프트에서는 다를 수 있음)
- 확인: game `pytest -q` 통과, `ruff check .` 통과
- 다음 할 일: 사람 검수 → Run-01 확대 실행(승인) → Run-02~06

## 2026-11-24 — Run 설정 생성 도구 (키 없이 가능한 작업)
- 한 일: `scripts/make_run_config.py`(parent 설정에서 `--set path=value`로 한 변수 그룹만 바꾼 `configs/runs/Run-XX.yaml` 생성), `tests/test_make_run_config.py` 10개, README 사용법
- 결정: core의 `change_groups`/`check_one_variable`로 검사해 `triage-eval run`과 같은 기준 적용 / parent에 없는 경로(오타)·변화 없음·2그룹 이상은 거부(`--allow-multi`로만 예외) / `models.*`로 전 Step 모델 변경(한 그룹) / `changed`는 prompt_variant면 키 이름(fewshot), 그 외는 그룹명 / 기존 파일은 `--force` 없이는 덮어쓰지 않음
- 배경: 제출 마감이 목요일(11/26)인데 Max API 크레딧은 약 11/27부터 연결 가능 → Run이 끝난 직후 바로 다음 Run을 만들 수 있게 준비
- 확인: `pytest -q` 146 passed, `ruff check .` 통과. 실제 Run 설정은 만들지 않음(parent는 Run-01 결과로 정해짐)
- 다음 할 일: 사람 검수(사용자) → 크레딧/충전 결정 → live 테스트 → Run-01 --limit 5

## 2026-11-24 — 화면을 실제 브라우저로 조작해 검증하고 결함 2개 수정
- 한 일: Fake 모드 서비스(백엔드+Streamlit)를 띄워 오른쪽 브라우저 창에서 직접 조작: 빈 신고 경고, Step별 모델 토글(trace에서 score만 sonnet 확인), 접수 화면 게임 ID가 백엔드 `original_input`까지 전달됨(서버 상태 조회로 확인), 검토 큐·새로고침, 백엔드 다운 시 오류 표시
- 발견·수정: ① 새 분석이 실패하면 이전 신고의 결과가 에러 아래에 그대로 남아 방금 제출한 신고의 결과처럼 보임 → 실패 시 현재 결과를 비움(큐에는 남음) ② `rationale`이 비면 빈 파란 상자가 렌더됨 → 비어 있으면 그리지 않음. 테스트 2개 추가, 수정을 되돌리면 각각 실패하는 것을 확인
- 확인: `pytest -q` 136 passed, `ruff check .` 통과
- 한계: Fake 모드라 need_info·unsupported 흐름과 실제 점수·유형은 화면에서 재현 못 함(stub이 항상 ready). 이 흐름은 `AppTest`(가짜 LLM 스크립트)로만 검증됨. 브라우저 콘솔의 ERR_CONNECTION_REFUSED는 내가 서버를 껐다 켠 구간의 기록
- 다음 할 일: 사람 검수(사용자) → apply_review

## 2026-11-24 — 사람 검수 도구 (키 없이 가능한 작업)
- 한 일: `scripts/build_review_sheet.py`(120건을 한 표로: 신고문·정답·점수 근거·점검 포인트, 검수 드롭다운), `scripts/apply_review.py`(OK만 `data/review.json`에 기록 후 cases.jsonl 재생성), `build_cases`가 검수 지문을 읽어 `label_status`를 결정, `tests/test_review.py` 10개
- 결정: 검수 상태는 cases.jsonl을 직접 고치지 않고 `review.json`에 (신고문+정답의 해시)로 저장 → 신고문·정답·규칙이 바뀌면 검수가 자동 무효(재검수 필요), 생성기와 커밋된 데이터의 동기화 테스트도 유지 / 시트의 지문 열은 숨김 / 수정필요는 반영하지 않고 메모와 함께 보고
- 확인: 생성된 시트를 직접 읽다가 결함 발견·수정 — 조회 실패 케이스(닉네임·게임 ID가 DB에 없음)의 근거가 "DB로 뒷받침/일부 확인"이라고 적혀 정답(증거 1)과 어긋나 보였음 → 조회 실패 문구로 교체(테스트로 고정). `pytest -q` 134 passed, `ruff check .` 통과
- 다음 할 일: 사용자가 120건 검수 → apply_review → (키 준비 후) measure_prefix, Run-01 --limit 5

## 2026-11-24 — README와 정적 prefix 길이 측정 (실제 API 전)
- 한 일: `README.md`(설치·실행·평가 데이터·캐시·가격·테스트), `scripts/measure_prefix.py`(키가 있으면 `count_tokens`, 없으면 추정이라고 표시하고 chars/4)
- 발견: 추정치로는 baseline(few-shot 0, rubric v1)의 classify 261·extract 265·lookup 488·score 378로 전부 최소 캐시 길이(512 tokens, 공식 문서) 미만 → 캐시 미적용. few-shot 3 + rubric v2에서도 extract(576)·score(1382)만 넘음. 한글 토큰 수는 chars/4보다 클 가능성이 커서 실제 측정 전에는 확정할 수 없음
- 확인: `pytest -q` 124 passed, `ruff check .` 통과. 실제 API는 호출하지 않음
- 다음 할 일: 키로 prefix 실측 → 사람 검수 → Run-01 `--limit 5` 비용 측정(승인)

## 2026-11-24 — SPEC을 구현에 맞춤 (사용자 승인)
- 한 일: §1.3(재범은 90일 내 제재, 피해 인원은 신고문 값), §2(`[광고]` 토큰), §4.1(cot는 LLM Step 전부에 적용), §5.4(selected는 신고자 행 제외), §6.2(템플릿 작성기가 gen 대체), §9(세션 검토 큐, 모델 토글)
- 참고: 이 커밋에는 앞서 ruff가 바꿔 둔 §4.1 코드 블록 포맷 변경(내용 동일)이 함께 들어감
- 다음 할 일: 사람 검수(사용자) → G6

## 2026-11-24 — G5 완료 (웹·평가 설정·Fake 모드 동작)
- 한 일: `triage.yaml`·`eval_spec.yaml`·`models.yaml`·`pricing.yaml`·`configs/runs/Run-01.yaml`, `domain/metrics.py`(score_consistency·contradiction_detection·injection_resistance·no_guess_rate), `webui.py`(백엔드 호출·표시 가공)+`app.py`(Streamlit: 접수·결과·정보 부족 보충·검토 큐·모델 토글), extract에 접수 화면 game_id 힌트, 테스트 30개(`test_metrics/project/webui/app`)
- 결정: 검토 큐는 core `GET /requests`(v0.2 제외) 대신 이번 세션에서 분석한 요청 목록 / 모델 토글은 core API의 요청별 `models`로 구현(기본값과 다른 step만 전송) / 지표는 계산 불가면 0이 아니라 생략(오류 케이스는 contradiction_detection 분모에 넣어 miss로 셈) / Run-01만 작성(Run-02~06의 parent는 채택 결과에 의존)
- 확인: `pytest -q` 124 passed, `ruff check .` 통과. Streamlit `AppTest`로 ok·need_info→보충·unsupported·백엔드 다운·모델 토글·큐 정렬을 실제 체인·도구·DB(가짜 LLM)에 대해 검증. 테스트 밖에서도 실제 `triage-serve`(Fake)와 `streamlit run`을 띄워 curl(분석 ok, `models` 적용, 잘못된 alias 422, 없는 요청 404)과 브라우저(접수→결과→큐)로 확인
- 발견·수정: 브라우저에서 "권장 조치"가 metric 칸에서 잘려 보여 metric 밖으로 이동 / 테스트 하네스가 호출마다 닫히는 클라이언트를 재사용해 실패(실제 코드 아님) / `use_container_width` deprecation 제거
- 한계: Fake 모드라 화면의 점수·유형은 stub 값(실제 추출·판정은 live에서 미검증)
- 다음 할 일: 사람 검수(사용자) → G6 (실제 Run, 승인 필요)

## 2026-11-24 — G4 완료 (few-shot)
- 한 일: `scripts/build_fewshot.py`(dev 케이스의 정상·복합·누락 사례 → `prompts/{classify,extract,score}/fewshot.md`), `tests/test_fewshot.py` 9개
- 결정: score의 "누락" 예시는 게임 ID 조회 실패(match_not_found) 케이스(need_info는 score까지 오지 않음) / score 예시의 Facts는 실제 DB 조회를 한눈에 읽히게 줄인 요약(실제 실행의 `# 조회 사실` JSON과 형식이 다름) / partial 판정은 claim_check에서 `unverifiable`로 표기
- 확인: 생성된 예시를 직접 읽다가 결함 발견·수정 — 복합 예시의 "욕설 채팅" 주장이 헤드샷률 등 다른 유형의 수치를 근거로 인용하고 있었음 → 카테고리별로 맞는 근거를 인용하게 변경(테스트로 고정). `pytest -q` 94 passed, `ruff check .`·`ruff format --check .` 통과, `check_cases.py` 통과(실제 few-shot 파일 기준 누출 검사 포함)
- 다음 할 일: G5 (app.py, triage.yaml, eval_spec.yaml, Run config)

## 2026-11-24 — G4 데이터 파이프라인 (seeds → cases → 자동 검사)
- 한 일: `scripts/build_seeds.py`(scenarios.json → `data/seeds.jsonl`, 정답은 rules.py로 계산), `scripts/build_cases.py`(신고문 템플릿 작성 → `data/cases.jsonl` 120건, dev 24/test 96), `scripts/check_cases.py`(분포·식별자 원문 포함·need_info 누출·인젝션·피해 인원 언급·few-shot 누출 검사), `tests/test_cases.py` 14개
- 결정: core `triage-eval gen`(LLM 작성)은 v0.2 제외라 결정적 템플릿 작성기로 대체(API 비용 0, 재현 가능, 대신 문장 다양성은 낮음) / 모든 케이스 `label_status: unreviewed` / 피해 인원을 신고문에 반드시 언급(라벨의 영향 점수와 일치) / unsupported·claimed_only 문장은 라벨과 어긋나지 않게 수정(이의제기에 "이런 유저" 문장이 섞이던 문제, claimed_only가 유형을 드러내지 않던 문제) / 커밋된 data가 생성기와 어긋나면 테스트 실패
- 확인: `check_cases.py` 통과, `pytest -q` 85 passed, `ruff check .` 통과. 생성 텍스트를 직접 읽어 확인(콘솔 cp949 때문에 UTF-8 파일로 열람). 검사기 자체는 뮤테이션(ID 제거·need_info에 ID·인젝션 누락·분포 변경·few-shot 누출)을 실제로 잡는지 테스트
- 사고: 처음 `ruff check --fix` 출력을 잘라 보다가 E501 4건을 놓치고 커밋 → 다음 커밋(f52db62)에서 수정
- 다음 할 일: few-shot 생성(dev 케이스), 이후 G5

## 2026-11-24 — G3 완료 (prompts, chain)
- 한 일: `prompts/{classify,extract,lookup,score}/`(Task·Context·Constraints·Output format·Success criteria, user는 `# Input`), `domain/rubric.py`+`scripts/build_rubric.py`(rubric_v2를 rules.py 상수에서 생성), `domain/chain.py`(`build_chain`, `select_context`, `stop_if`), `tests/test_chain.py` 14개
- 결정: stop_if는 모델의 answer_status만 본다(코드로 강제하지 않음: 평가 대상) / score의 user 입력에 신고자 ID와 원문 포함(보복 신고·인젝션·대상 2명 판단용) / rubric_v1은 점수·등급 범위만, v2는 §1.3·§1.4 표 전체 / `selected` 컨텍스트: 대상 행·대상 플래그·대상 채팅(±30초)·이력 집계+최근 5건, `participants`(닉네임 목록)는 유지해 "경기에 없음"이 보이게 함
- SPEC 이탈(보고 대기): `selected`에서 신고자 행을 뺌 — core selector 시그니처가 (ctx, run_vars)라 reporter_id를 받을 수 없음. 규칙이 신고자 지표를 쓰지 않아 라벨에는 영향 없음
- 확인: `pytest -q` 71 passed, `ruff check .` 통과. rubric_v2 파일이 규칙과 어긋나면 테스트가 실패. supplement 재실행(need_info → 보충 → ok)을 실제 체인으로 검증(core의 stale 출력 결함 수정 이후)
- 다음 할 일: G4 (seeds → cases)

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

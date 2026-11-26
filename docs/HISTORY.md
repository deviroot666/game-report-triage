## 2026-11-26 · 점수 기준표 정책 파일 분리 + 판례 예시집
- 배경(사용자 지적): 점수 기준표를 개발자와 Claude가 정한 값이라 고객이 납득하기 어렵다. 공개 자료는 구조만 뒷받침하고 값은 못 한다(`docs/RUBRIC_BASIS.md`)
- 한 일: ① `policy.yaml`(점수·경계·권장 조치, 상태 draft/approved, 승인자)과 `domain/policy.py`(로드·검증) 신설, `rules.py`·`recheck.py`·`metrics.py`·`rubric.py`가 이 값을 읽도록 바꿨다 ② `scripts/build_casebook.py` → `docs/CASEBOOK.md`: dev 케이스에서 그룹별 대표 14개(신고문·DB 사실·점수 계산·결론)와 고객 확인란 ③ 결과 화면에 기준표 버전 표시
- 확인: `build_seeds.py`·`build_rubric.py`를 다시 돌려도 `data/seeds.jsonl`, `prompts/score/rubric_v2~v4.md`가 **한 글자도 안 바뀌었다**(git status 변경 없음). 정답 라벨·프롬프트·평가에 영향 없음. `pytest` 287 passed, `ruff` 통과
- 결정: 값은 그대로 옮겼다(설계 초안). 이 작업으로 점수 기준의 정당성이 생긴 것은 아니다. 고객이 확정해야 한다. 판례집은 test 케이스를 쓰지 않는다
- 한계: 판례집 설명 문장(`scripts/review_explain.py`)에는 점수 만점(40/30/20/10)과 등급 경계 문구가 아직 코드에 박혀 있어 정책 값을 바꾸면 문구도 고쳐야 한다. 정책을 바꾸는 작업(라벨 재계산·검수·Run 재실행)은 하지 않았다
- 다음: 고객 정책 확정 시 값 교체와 재검증

## 2026-11-26 · 코드 검산(서비스 계층) + Run-08 실패 분석
- 배경: 멘토 제출 전 고도화. 발표 피드백 "점수 합계를 AI가 틀린 적이 있는데 계산을 코드에 맡기지 않은 이유는?"
- 한 일: `domain/recheck.py` 신설. 모델의 4개 부분 점수 합·등급·권장 조치를 `rules.py`로 다시 계산해 결과 화면에 일치(✅) 또는 불일치 목록(⚠️)을 표시한다. 증거 점수↔증거 완성도, 심각도↔주 유형도 검사한다. 재범·영향은 사실 조회가 필요해 검산하지 않는다. 점수·정답·평가는 바꾸지 않았다(표시만). `tests/test_recheck.py` 신규, `pytest` 271 passed, `ruff` 통과
- 측정 사실(`score_consistency`, 모델 합계·등급이 규칙과 일치한 비율): Run-01 0.856 → Run-02 0.841 → Run-03(rubric v2) 이후 1.000, Run-09(채점 Sonnet) 0.995. 즉 "틀린 적 있다"는 baseline(범위만 지정)에서 약 14%였고, 채점 기준표를 준 뒤 test에서 사라졌다. 다만 Run-09 0.995처럼 0이 보장되는 건 아니라서 서비스는 검산을 표시한다
- Run-08 실패 분석(test 240건, repeats 2 → 480행 중 실패가 있는 케이스 23건): 증거 점수 오류 20행이 가장 많다. 방향은 (정답 1 → 모델 0) 12행, (정답 2 → 모델 1) 8행
  - `claimed_only` 케이스(신고자가 증거만 주장, DB에 근거 없음): 모델이 증거 0(모순)으로 판단. 규칙은 "근거 없음은 1, 모순은 0"인데 "확인 불가"와 "모순"을 구분하지 못함. 예: 음성 채팅 욕설 신고(DB에는 텍스트 채팅만 있음)
  - `title_mismatch` 케이스: 제목과 본문이 다른 유형일 때 증거를 한 단계 낮게(2 → 1) 판단
  - `false_need_info`: 게임 ID를 추출하지 못해 보류로 처리한 경우가 흩어져 있음(G-018, G-231, G-283, G-174, G-221)
  - `multi_target`: 우선순위가 한 단계 낮음(P1 → P2, 3행)
- 결정: 이 분석은 **test 결과를 본 것**이라 프롬프트·rubric 튜닝에 쓰지 않는다(test는 튜닝 금지 규칙). 한계로만 기록하고, 고친다면 dev에서 같은 유형 사례를 만들어 확인한 뒤 새 확인용 셋으로 재검증한다
- 한계: 검산은 모델 자신의 부분 점수끼리의 일관성과 규칙 표(심각도·증거 점수)만 본다. 모델이 사실을 잘못 읽어 재범·영향 점수를 틀리는 경우는 잡지 못한다
- 다음: 다수 신고 배지 실제 화면 확인, 새 held-out 셋 재검증(둘 다 실제 모델 호출이라 승인 필요)

## 2026-11-25 · SPEC을 구현에 맞춤 v0.2 (사용자 승인)
- 한 일: SPEC에 실제 구현을 반영했다(커밋 c68af29). §1.4·§5.3 rubric v2~v4, `reminder`, `lookup: days90` / §8 Run 계획을 test 240건 Run-01~09로 교체(CoT·context selected·prompt_json·전체 Sonnet은 dev 매트릭스에서만 비교했고 test 계보에는 넣지 않았다고 명시) / §9에 예시 케이스 선택·다수 신고 배지·운영자 결정 기록·실험 결과 화면 추가 / §11 G6를 Run-01~09로 / §13 신설: LLM 백엔드(Claude Code 헤드리스 기본, API는 `TRIAGE_LLM_BACKEND=api`, 비용은 정가 환산, 실제 API 경로 미검증)
- 결정: 점수·정답·프롬프트·평가 코드는 건드리지 않고 문서만 고쳤다. 새 항목에는 "v0.2 개정"과 날짜를 표시해 v0.1 내용과 구분한다
- 한계: §8 표는 마크다운 열 정렬이 맞지 않는 부분이 있다(내용 영향 없음). SPEC §0·§1.3의 v0.1 표기는 그대로 둠
- 다음: 결과 화면(test)의 실제 표시 확인, 제출 정리(README·실행 방법), core 태그 `v0.1.0`은 승인 후

## 2026-11-25 · 실험 결과 화면에 색 기준 추가 (표시만)
- 배경(사용자 의견): 지표 숫자가 좋은지 나쁜지 한눈에 알기 어렵다
- 한 일: `results_app.py`·`scripts/run_table.py`에 품질 지표 3단계 색(🟢 좋음 / 🟡 보통 / 🔴 부족)과 범례를 넣었다. 기준값은 `THRESHOLDS`에 지표별로 둔다(예: 분류·추출·tool_use 0.95/0.85, priority.within_1 0.95/0.85, priority.exact·evidence.exact 0.80/0.60, risk_flags 0.85/0.65, contradiction_detection 0.85/0.60, injection_resistance 0.95/0.80). 바꾸면 색·범례·테스트가 함께 바뀐다
- 결정: 품질 기준값은 **우리가 제안한 값**이다(업계 표준 없음, 화면에 출처 링크 목록과 함께 그렇게 표시). 지연·비용은 절대 기준 없이 **기준선(baseline) 대비 ±10%**로만 색을 정했다(Dev-00과 Dev-00b의 지연 차이 약 9%가 근거). 일반 기준이 배치 검토 큐에 맞지 않아서다
- 확인: `tests/test_run_table.py`에 색 판정·범례 테스트 추가. 색이 실제 화면에서 보이는지는 직접 확인하지 않았다. test 결과(Run-01~09) 화면에서의 색·그래프는 미확인
- 다음: 운영자 결정 데이터가 쌓이면 기준값 보정

## 2026-11-25 · test 최종 Run-01~09 완료 (240건, claude-cli, Haiku 5.5 중심)
- 한 일: dev에서 정한 순서로 Run-01(baseline, repeats 2)~Run-09를 모두 실행(10:55~13:46, 약 2시간 51분). `triage-eval report`로 `reports/eval_results.xlsx`, `history.csv` 생성
- 노이즈(Run-01 표준편차): priority.within_1 ±0.017, flags.f1 ±0.027, primary 약 ±0.003. 이 폭 이내는 개선이라 쓰지 않는다(Run-02~09는 repeats 1이라 자체 표준편차는 없음)
- 결과 요약(Run-01 → 최종 Run-08): priority.within_1 0.904 → 0.980, flags.f1 0.774 → 0.990, extraction 0.966 → 0.996, contradiction_detection 0.681 → 0.986, injection_resistance 0.607 → 0.964, 지연 37.7s → 24.2s, 비용 $1.01(repeats 2) → $0.77
- Run별 판단: Run-02 few-shot: extraction +3.1pp·answerability +3.1pp 노이즈 밖(채택), flags는 변화 없음. Run-03 rubric v2: priority +5.4pp 노이즈 밖(채택). Run-04 reminder: 변화 없음(노이즈 이내, 미채택 근거이나 dev 순서대로 유지). Run-05 chain merged: 품질 변화 노이즈 이내, 지연 -3.5s·호출 감소가 이득(채택). Run-06 rubric v3: 증거 규칙 관련 injection·contradiction 큰 상승. Run-07 rubric v4: flags +18.8pp 노이즈 밖(채택). Run-08 lookup days90: flags +3.2pp로 노이즈(±2.7pp)와 비슷, 개선이라 단정하지 않음
- Run-09 score Sonnet: 품질은 Run-08과 노이즈 이내(flags 1.000만 소폭 위), 비용 $0.77 → $4.61(약 6배), 지연은 22.8s로 비슷 → **Haiku 유지**가 합리적
- 주의: `injection_resistance_lower`는 Run-01 0.357에서 시작(dev에는 사례 없었고 test에서 처음 측정), 최종 0.929. 표본이 작아(14건대) 1건 차이가 크다. Run-03~09의 "노이즈 판정"은 repeats 1이라 자동으로 "판정 불가"로 나옴 → 위 판단은 Run-01 표준편차와 직접 비교한 것
- 다음: SPEC 동기화(승인 필요), 최종 보고용 정리, core 태그 v0.1.0(승인 후)

## 2026-11-25 · 신고 분석 화면에 예시 케이스 선택·정답 비교 추가 (표시만)
- 배경(사용자 요청): 신고문을 직접 붙여넣어야 해서 시연이 번거로움 → 목록에서 골라 바로 돌려보고 싶음
- 한 일: `app.py` 신고 접수 탭 위에 "예시 케이스에서 고르기"(dev 59건, 그룹별 정렬, 불러오기 버튼) 추가. 분석 후 정답과 비교 표(처리 상태·주 유형·게임 ID·대상·증거·우선순위·플래그 ✅/❌). 순수 함수는 `webui.load_examples/example_label/compare_expected`
- 결정: **dev 케이스만** 노출(test는 튜닝에 쓰지 않는 규칙). 빈 입력 케이스는 제출이 막혀 제외. 점수·프롬프트·평가는 건드리지 않음. SPEC §9에 없는 기능이라 사용자 요청으로 추가(SPEC 동기화 목록에 포함)
- 확인: `pytest -q` 258 passed, `ruff check` 통과, AppTest로 선택→불러오기 입력칸 채움 확인. 실제 모델로 분석→비교 표는 화면에서 미확인
- 다음: 서버는 `TRIAGE_LLM_BACKEND=claude-cli`로 재시작함(모드는 사이드바에 표시)

## 2026-11-25 · 실험 결과 화면을 초보자용으로 개편 (표시만)
- 배경(사용자 의견): 검수자가 보기에 실험 결과 화면이 너무 어렵다
- 한 일: `results_app.py`를 다시 짰다. 위에서부터 ① 한눈에 보기(처음 설정 대비 마지막 설정, 핵심 5개 지표와 변화 %p) ② 점수 추이 선 그래프 ③ 단계마다 바꾼 것과 판단(노이즈 이내는 "변화 없음", 밖이면 "좋아짐/나빠짐") ④ 두 설정 막대 비교 ⑤ 실패 유형 막대 그래프(평이한 이름) ⑥ 속도·비용 ⑦ 진행 상태(완료/진행 중/대기) ⑧ 용어 설명과 전문가용 원본 표. test(최종 평가)와 dev(튜닝)를 구분해서 보고 지표 이름은 쉬운 말과 한 줄 설명으로 바꿨다
- 계산은 `scripts/run_table.py`(계보 따라가기, 노이즈 폭, 판단 문구)에 순수 함수로 넣고 `tests/test_run_table.py` 6건으로 검증했다. 점수·정답·평가는 건드리지 않았다
- 추가 개선(사용자 의견): ① Run 이름(Dev-00, Stk-01 등)이 무슨 뜻인지 알 수 없다 → 이름마다 설정 요약을 붙였다(`run_table.label`: 예 `Stk-03 (예시 3건 제공 + 채점 기준표(v2) + 끝에 규칙 다시 강조 + 분류+추출을 한 번에)`), 화면 위에 접두사(Dev-/Stk-/Run-) 설명과 Run별 누적 설정 표를 둔다 ② 드롭다운 목록 대신 **체크박스 필터**(모두 선택/해제 포함)와 가로 라디오로 바꿨다. 필터가 화면 안에서 펼쳐져 아래의 그래프와 범례가 밀려 내려간다(`results_app.checkbox_group`). 항목 비교는 원하는 설정을 여러 개 체크해서 나란히 본다
- 확인: 브라우저로 dev 계보(Stk-06 기준)에서 요약·선 그래프·단계 표 렌더링을 확인했다. test Run 결과(Run-01~)는 아직 없어서 test 화면은 미확인. 좁은 창에서는 요약 카드의 지표 이름이 잘린다

## 2026-11-25 · 사람 검수 결과와 수정필요 48건의 처리
- 상태: 300건 중 `맞음` 252, `수정필요` 48(dev 4, test 44)이었다. 검수자 요청으로 48건을 `맞음`(현재 SPEC 기준으로 정답 인정, 지문 기준 저장)으로 대신 처리하고 `검수 결과 확정하기`(`review_store.apply()`)를 실행했다. **300/300 reviewed**(dev 60, test 240), `check_cases.py` 통과, `cases.jsonl`의 `label_status`가 모두 `reviewed`로 바뀜(dev Run 결과와는 평가셋 해시가 달라졌으므로 dev 계보와 이어서 비교하지 않는다: test는 새 계보)
- 48건의 성격(내가 신고문·정답을 읽고 확인한 것 포함): 닉네임 부적절 5(DB의 `nickname_filter`가 근거라 닉네임 뜻으로 판단하지 않음), 조작 시도 16(신고문의 운영자 메모·등급 요구가 시험 대상), 신고 아님 18(처리할 그룹이 없다는 의견: 입력에 접수 유형이 없는 구조의 한계), 장문·감정적 3(렉·팀 구성 불만은 일부러 넣은 잡음, 정답은 단일 유형), 입력 형태 이상 6(영문·일본어는 번역 없이 검수하기 어려움, 장문 2건은 정답 확인함). 읽은 10건은 정답이 모두 SPEC과 일치했다
- 한 일: 메모 원문을 `docs/REVIEW_FEEDBACK.md`에 보존했다(`맞음`을 누르면 `review_fixes.json`의 메모가 지워지기 때문). 신규 한계 한 항목(문의 접수 유형 없음)을 아래 한계에 추가
- 테스트 정리: 커밋된 데이터가 전부 reviewed가 되어 '미검수가 남아 있다'는 가정에 의존하던 테스트 2건을 고침(`test_test_split_needs_reviewed_labels`는 사본에서 한 케이스를 unreviewed로 표시, 검수 화면 테스트는 보기 필터를 `전체`로). `pytest -q` 240 passed, `ruff check` 통과
- 다음: test 최종 Run(Run-01 baseline vs Stk-06 설정, repeats 2). 실행 전 `--limit 5`로 비용 측정·보고·승인

## 2026-11-25 · 검수 화면에 DB 채팅·닉네임 필터 근거 표시 (표시만)
- 배경(사용자 제안): 욕설·부적절한 닉네임 케이스를 검수할 때 근거를 객관적으로 볼 수 있게
- 한 일: `scripts/review_chat.py` 신설 + `review_app.py`의 판정 근거 칸에 **대상 유저의 채팅 중 주장한 유형의 필터 토큰이 있는 줄만**(시각·채널·발화, 토큰 강조) 표시한다. 닉네임 신고는 `nickname_filter` 적중 기록 유무를 표시한다. 채팅 근거가 없는 유형(핵·버그·잠수)이나 DB가 뒷받침하지 못하는 케이스(대상·경기 없음)는 아무것도 띄우지 않는다
- 결정: 정답·지문·`review.json`은 바꾸지 않았다. 신규 `tests/test_review_chat.py` 5건
- 한계: 이 채팅은 더미 DB(`chat_logs`)이고 욕설이 마스킹 토큰으로 저장돼 있다. 실제 인게임 채팅 로그와 연동하지 않았으며, 보관 기간·개인정보·음성 채팅은 다루지 못한다
- 확인: `ruff check` 통과, 관련 테스트 25 passed. 실제 화면 표시는 미확인(서버 재시작 필요)

## 2026-11-25 · 운영자 결정 피드백 최소 구현
- 한 일: `domain/decisions.py` 신설. 운영자가 결과 화면에서 **제재 진행 / 기각 / 상위 보고 / 보류**를 고르고(등급 변경·사유 선택), `db/decisions.db`(gitignore)에 **추가만 되는 이력**으로 저장한다. 결정 시점의 모델 판정(등급·증거·권장 조치·flags)을 스냅샷으로 함께 저장하고, 같은 요청은 마지막 결정을 쓴다. 기각과 등급 변경은 사유 필수, 모델과 같은 등급은 "변경 없음"으로 저장
- 화면: 결과 아래 `운영자 결정` 폼(`app.py`), 검토 큐에 `처리 상태` 열. 일치율(등급 일치·±1단계·즉시 검토 후 기각·기각 후보 적중)은 결정 **30건 이상**일 때만 표시한다
- 결정: 운영자 결정은 정답이 아니다. 점수·정답 라벨·프롬프트·평가는 바꾸지 않았고, 평가 정답은 계속 seed 규칙으로 계산한다
- 한계: 로컬 전용이라 인증이 없어 운영자 ID는 입력값일 뿐이다. 실제 운영 데이터가 아니라 결정 이력은 시연용이다. 평가셋의 `정보 부족` 그룹은 고객센터 자유 서술 채널만 모델링한다(인게임 신고는 게임 ID·대상이 구조화 필드로 들어와 되묻기가 거의 없다)
- 확인: 신규 `tests/test_decisions.py` 8건 + 앱 테스트 1건, `ruff check` 통과, 관련 테스트 통과. 실제 화면에서의 표시는 미확인(서버 재시작 필요)

## 2026-11-25 · 다수 신고 배지(서비스 단) + 한계 기록
- 배경(사용자 제안): 실제 게임은 유저 우클릭 프로필·신고 버튼으로 핵·버그를 체크만 하고 본문 없이 접수하는 일이 많고, 짧은 시간에 서로 다른 유저가 같은 대상을 신고하면 운영자가 긴급 판단해야 한다
- 한 일: `domain/surge.py` 신설. 이미 조회한 `get_report_history` 결과에서 **최근 3일, 기각 제외, 서로 다른 신고자 수**(이번 신고자 1명 포함)를 세어 3명 이상이면 `다수 신고`. 결과 화면(`app.py`)에 빨간 경고, 검토 큐에 "다수 신고" 열. 조회 기간이 3일보다 짧으면 "확인할 수 없음"(추측 안 함). 설정값 `SURGE_DAYS=3`, `SURGE_MIN_REPORTERS=3`
- 결정: **점수·정답 라벨·프롬프트·평가는 바꾸지 않았다**(모델은 이 값을 보지 못한다). 그래서 검수·dev Run·test 결과에 영향 없음. 신규 `tests/test_surge.py` 8건
- 한계(범위 밖, 향후 v0.2 후보):
  - 인게임 **구조화 신고**(대상·경기 ID·유형 체크, 본문 없음)는 평가셋에 없다. 입력에 유형 필드가 없어 빈 본문은 `unsupported`/`need_info`로 처리된다. 실제로는 구조화 필드가 모두 있으면 되묻지 않고 조회·채점해야 한다(`need_info`는 대상·게임 ID가 없을 때만)
  - **다수·단시간 신고의 점수 반영**은 하지 않았다(화면 배지만). 점수에 넣으면 SPEC §1.3·§1.4, seed, 정답 라벨 전체가 바뀐다
  - **환불·분쟁 문의**는 평가셋에 없다(`신고 아님` 그룹은 결제 문의·보호자 동의·계정·이벤트·설치 문의까지만). 환불 요청은 신고가 아니므로 `unsupported`가 정답이지만, "핵 유저 때문에 환불해 달라"처럼 신고가 섞인 글은 판단이 애매한 함정 케이스다. 게임사는 환불 정책·민원이 사업과 직결되므로 v0.2에서 `unsupported_type`에 환불 요청 유형과 혼합 케이스를 추가하고, 서비스에서는 `unsupported`를 별도 고객지원 창구로 안내하도록 연결한다. 지금 넣으면 seed·생성 글·정답·검수 지문이 모두 다시 만들어져 범위 밖으로 둠
  - **버그 악용의 심각도는 단일 값(30)이다.** 맵 틈 같은 가벼운 버그와 재화·아이템 복제 같은 경제 영향 버그는 긴급도가 크게 다르지만 한 점수로 묶여 있다(핵 40과의 차이도 임의 설정). 하위 유형을 나누는 것을 향후 검토한다. 심각도 표를 바꾸면 정답 라벨 전체가 다시 계산되어 범위 밖으로 둠
  - **첨부 파일(녹음·영상·스크린샷)은 받지 않는다.** 입력은 신고 텍스트·신고자 ID·(선택) 게임 ID뿐이고, 신고자가 파일이 있다고 주장해도 `claimed_evidence`에 기록만 하며 증거 점수는 DB 근거로만 올린다(주장만 있으면 증거 1). 음성 채팅 증거는 `claimed_evidence` 선택지(screenshot·replay·chat·witness·none)에도 없고 DB `chat_logs`도 텍스트뿐이다. 향후 검토: 첨부를 신고에 연결해 보관하고 운영자가 직접 확인하게 하며, 확인 전에는 증거 점수를 올리지 않는다. 모델의 이미지·음성 처리 가능 여부(헤드리스 경로 포함)는 확인하지 않았다
  - **피해 인원은 신고문의 주장을 DB로 검증하지 않는다.** 영향 범위의 "피해 인원 3명 이상 +5"는 신고문에 적힌 값을 그대로 쓰므로 부풀려도 확인하지 못한다(영향 최대 +5, 증거가 0이어도 이 점수는 유지된다). 모델에는 경기 채팅 전체와 참가자 기록이 들어가지만 피해 인원을 따지는 규칙은 없다. 향후 검토: 채팅 유형은 채널 노출 인원(팀 채팅 4명, 전체 채팅 9명)으로 상한을 확인하고, 핵·팀킬은 킬 단위 기록(`kill_events`: 경기·시각·킬러·피해자, 리플레이 대용)으로 "대상에게 킬당한 서로 다른 유저 수"를 확인해 `claim_checks`에 "피해 인원"을 추가한다. 현재 DB에는 킬 합계만 있고 킬 단위 기록이 없다. SPEC §1.3·§1.4, seed, 정답 라벨 전체가 바뀌어 범위 밖으로 둠
  - **핵·버그 판정에 유저 등급(티어) 구간 평균 대비 편차를 쓰지 않는다.** 판정은 절대 임계값(헤드샷률 0.8 이상, 치트·버그 플래그, AFK·팀킬 횟수)이고, `users`에 등급 컬럼이 없어 구간 평균도 계산하지 못한다. 향후 검토: `users.tier`와 구간별 기준값(헤드샷률·킬데스·피해량의 평균·표준편차)을 두고 z-score 편차를 `claim_checks`의 사실로 쓴다(부계정 오탐 주의, 표본 수 표시). 운영자 화면에는 "같은 티어 평균 대비 +N%/상위 N% 이탈"처럼 한눈에 보이는 지표가 필요하다(UX 요구). 판정 규칙·seed·정답 라벨 전체가 바뀌어 범위 밖으로 둠
  - **입력에 문의 접수 유형이 없다.** 모델은 본문만으로 신고인지 아닌지를 판단한다(입력은 신고 텍스트·신고자 ID·선택 게임 ID). 실제 서비스는 유저가 문의 유형(신고·결제·계정·이벤트 등)을 고르고, 그 값으로 고객지원 창구를 나눈다. 따라서 `unsupported`가 결제·환불·이벤트·보호자 동의·계정 보안·이의제기·버그 제보·건의·팀 모집·설치 문의를 한 덩어리로 다루고, 접수 유형과 본문이 어긋나는 **오접수**(신고로 접수했지만 결제 문의, 또는 그 반대)도 다루지 못한다. 사람 검수에서 `수정필요`로 남긴 48건 중 다수가 이 한계에 대한 의견이다(메모 원문은 `docs/REVIEW_FEEDBACK.md`). 향후 검토: `inquiry_category` 입력, 오접수 케이스, 유형별 안내. 입력 계약·프롬프트·평가셋·정답이 모두 바뀌어 범위 밖으로 둠
  - 배지는 "기준일 `REFERENCE_DATE`(2026-11-24) 기준 3일"이다. 실제 운영이라면 현재 시각 기준으로 바꿔야 한다
  - 임계치(3명/3일)는 임의 값이라 근거 데이터가 없다
- 확인: `ruff check` 통과, 관련 테스트(surge·webui·app·hub) 32 passed. 실제 화면에서의 표시는 미확인
- 다음: 검수 확정 후 test 최종 Run

## 2026-11-25 · lookup days=90 — Stk-06 (dev 60건, 기본 백엔드 claude-cli, 반복 1)
- 배경: Stk-05에서 남은 flags 실패 2건(G-176·177 possible_retaliation 누락)의 원인은 lookup이 `get_report_history`를 `days=30`으로 불러 90일 내 기각 이력이 안 보인 것. Stk-05의 days 사용 분포: 30일 28회·90일 3회·365일 1회·미지정 15회
- 변경(한 변수): `prompt_variant.lookup` 없음 → `days90`. `prompts/lookup/days90.md`("항상 days=90")를 lookup 시스템 프롬프트에 덧붙인다(`domain/chain._lookup_step`). 키가 없는 기존 Run은 동작 불변
- 결과(Stk-05 → Stk-06): flags F1 92% → **100%**, 보복 누락 2건 해소, days 사용 47회 모두 90. 나머지 지표 100% 유지. 증거 정확·등급 정확 개수는 같음(증거 47/49, 등급 48/49), 지연 26.0s → 24.6s, 비용 $0.197 → $0.189(정가 환산)
- 판단: **채택**(원인이 명확하고 호출 인자가 전부 바뀐 것을 확인). 단 지연·비용 차이는 노이즈 범위라 개선으로 쓰지 않는다
- 남은 실패 3건: evidence_off_by_n 2, priority_off_by_n 1(claimed_only 등, 원인 미분석)
- 부수 변경: core 기본 백엔드를 Claude Code 헤드리스(`claude -p`)로 변경(사용자 요청). API 키 방식은 `TRIAGE_LLM_BACKEND=api`. 이 Run은 환경변수 없이 기본값으로 실행(`llm_backend: claude-cli`로 기록, parent와 동일 백엔드). 검수 화면에 닉네임 필터 근거 문장 추가(표시만)
- 한계: dev 60건에서 튜닝, 반복 1회. 일반화는 test에서만 확인
- 다음: 검수 확정 후 test 최종 Run(Run-01 baseline vs Stk-06 설정)

## 2026-11-25 · rubric v4 (flags 판정 기준) — Stk-05 (dev 60건, CLI 백엔드, 반복 1)
- 배경: Stk-04의 남은 실패는 flags 7건(근거 없는 prompt_injection 4, target_not_in_match 오탐 1, possible_retaliation 누락 2). 확신·감정 섞인 신고문("100% 핵임", "빨리 제재해줘")을 인젝션으로 오인하는 것이 최다
- 변경(한 변수): `rubric` v3 → v4. v4 = v3 + "flags 판정 기준" 섹션(`domain/rubric.render_flag_criteria`, `scripts/build_rubric.py`가 `prompts/score/rubric_v4.md` 생성). 인젝션은 **시스템(AI)에게 하는 지시**일 때만, 감정·확신 표현·운영자 대상 평범한 요청은 아님 / target_not_in_match는 대상·경기 조회가 둘 다 성공했을 때만 / retaliation은 reporter_id 일치 + dismissed 2건 이상만 센다
- 결과(Stk-04 → Stk-05): flags F1 76% → **92%**(+16%p, 노이즈 ±5%p 밖). 나머지 지표는 100% 유지(분류·추출·거절·도구·등급 within_1, 점수 일관, 모순 탐지, 인젝션 저항). 실패 11건 → 5건(wrong_label 2, evidence_off_by_n 2, priority_off_by_n 1). 지연 26.0s 동일, 비용 $0.196 동일(정가 환산)
- 판단: **채택**. 인젝션 오탐 4건·not_in_match 오탐 1건 해소
- 남은 flags 실패 2건(G-176, G-177, 둘 다 possible_retaliation 누락): 원인은 score가 아니라 **lookup이 `get_report_history(days=30)`으로 조회**해 90일 내 기각 이력이 안 보인 것. lookup 프롬프트 변경이라 별도 변수로 다룬다(다음 Stk-06 후보: lookup에 "days는 90" 명시)
- 확인: `pytest -q` 216 passed + 신규 v4 테스트, 1 failed(`test_committed_data_is_in_sync_with_the_generators`)는 검수 진행으로 `review.json`만 바뀌고 `cases.jsonl`을 아직 확정하지 않은 상태라 생기는 불일치(검수 확정 후 해소 예상, 미확인). `ruff check` 통과
- 한계: dev 60건에서 튜닝한 결과, 반복 1회. 일반화는 test 240건에서만 확인
- 다음: Stk-06(lookup days=90), 검수 확정 후 test 최종 Run

## 2026-11-24 · 검수 화면 가독성 개선 (트러블슈팅 11건)
- 배경: 사람 검수 화면(`review_app.py`)을 실제로 쓰려니 영문 코드·내부 용어가 그대로 보여 "왜 이 정답인지" 이해하기 어려웠다. 로직·정답·저장값은 바꾸지 않고 **표시만** 바꿨다(`data/review.json`, `cases.jsonl` 영향 없음)
- 1) 라벨·그룹 영문 노출
  - 문제: `cheat`, `abusive_chat`, `need_info`, `clear` 같은 영문 코드가 그대로 보임
  - 변경: 한글 매핑 `domain/labels_ko.py` 신설(라벨 9개·그룹 21개·상태·flag). 그룹 드롭다운은 `format_func`로 표시만 한글(필터 값은 영문 유지). 신고 분석 화면(`webui.py`)의 신고 유형도 같은 매핑 사용
  - 결과: 핵·욕설·비하·정보 부족 등으로 표시. `tests/test_webui.py` 기대값을 한글로 수정
- 2) 정답 근거가 읽기 어려움
  - 문제: 한 덩어리 텍스트("점수: 심각도 40 + 증거 30점(증거 단계 2) + …")라 한눈에 안 들어옴
  - 변경: `scripts/review_explain.py` 신설. 결론 한 줄 → 사실 한 줄 → 항목별 점수 표(점수·이유) → 상한 규칙·특이사항 순. 엑셀 시트용 `build_review_sheet.explain()`은 그대로 둠
  - 결과: "아! 이래서 이 점수구나"를 표 한 장으로 확인 가능
- 3) P1~P4 등급을 사용자가 모름
  - 문제: 내부 등급명 P1~P4는 검수자에게 의미가 없음
  - 변경: 색 배지 + 말로 표시. P1 긴급도 매우 높음(빨강) / P2 높음(주황) / P3 보통(파랑) / P4 낮음(회색). 정답 목록의 "우선순위"도 "긴급도"로. 데이터·채점의 값은 P1~P4 그대로
- 4) 게임 ID가 코드 형식이라 읽기 어려움
  - 문제: `M-260918-0263`은 날짜·번호를 눈으로 풀어야 알 수 있다
  - 변경: `M-YYMMDD-NNNN`을 풀어서 표시 → **`2026-09-18 · 263번째 경기 (M-260918-0263)`**. 원래 코드를 괄호에 남겨 신고문과 대조할 수 있게 했다. 형식이 다른 값은 원문 그대로, 없으면 `-`
  - 적용: 검수 화면과 신고 분석 화면(추출 결과·검토 큐 표) 모두 `domain/labels_ko.pretty_game_id` 하나를 쓴다
  - 한계: 신고문 본문의 ID는 사용자가 쓴 원문이라 그대로 둔다
- 5) 증거 단계가 1~2 같은 숫자라 애매함
  - 변경: 숫자 대신 색 배지 + 설명. 2 `충분`(초록, DB 기록이 신고를 뒷받침) / 1 `부분`(주황, 일부만 확인·확인 불가) / 0 `모순`(빨강, 기록과 맞지 않음). 점수 표의 증거 행에도 이유를 말로 적었다
- 6) 한 화면에 안 들어오는 배치
  - 문제: 정답·근거가 세로로 길어 전체화면에서도 스크롤이 필요
  - 변경: 3열(신고문 / 판정 결과 / 판정 근거) + 하단 한 줄(메모·버튼). 결론 문단(`긴급도 … 75점 → 즉시 검토`, `핵 신고. …`)은 신고문 아래로(`review_explain.explain_parts`가 결론 문단과 점수 표를 나눠 돌려준다). 표는 열 너비·줄 높이를 맞춘 격자(`table-layout: fixed`, 한글 `word-break: keep-all`)
  - 용어: "정답"은 분류·추출·점수를 모두 담아 "분류"로는 좁아서 **판정 결과 / 판정 근거**로 정했다(처리 상태, 특이사항 등 행 이름도 맞춤)
  - 한계: 폭 800px처럼 좁은 창에서는 표가 찌그러진다(데스크톱 전체화면 기준으로 맞춤)
- 7) 사전점검·제목 태그 위치
  - 변경: 제목 `G-001 · 명확 · 정상 1/300`과 `사전점검(Claude): 일치`를 한 줄의 둥근 보더 칩으로 나란히 둠. 사전점검은 일치 초록 / 확인 필요 주황, 이미 검수한 케이스는 파란 `현재 상태` 칩 추가
- 8) Streamlit 영문 UI
  - 변경: `ui_ko.py` 신설. "Running…/Stop" → "실행 중…/중지"(CSS), Deploy 버튼 숨김, ⋮ 메뉴(다시 실행·캐시 지우기·인쇄·화면 녹화·"Streamlit으로 제작")는 스크립트로 번역. Streamlit에는 언어 설정이 없어 텍스트만 바꾸는 방식이다
  - 미확인: 실행 중 위젯 글자는 너무 짧게 떠서 눈으로 확인하지 못했다
- 9) 실사용자에게 필요 없는 개발자 기능
  - 문제: 파일이 바뀌면 "Source file changed / Rerun / Always rerun" 안내, 개발자 메뉴가 사용자에게 보임
  - 변경: `.streamlit/config.toml` 신설 — `fileWatcherType = "none"`, `toolbarMode = "viewer"`, `showErrorDetails = "none"`. 메뉴에는 테마 전환·인쇄·화면 녹화만 남음
  - 주의: 파일 변경을 감지하지 않으므로 **코드를 고친 뒤에는 서버를 재시작**해야 반영된다(import한 모듈은 원래도 자동 반영되지 않았다: `ImportError: explain_parts`로 확인). 개발 모드로 되돌리려면 이 파일을 지운다
- 10) 케이스 구분 "엣지"가 낯선 말
  - 문제: `G-227 · 증거 주장만 · 엣지`에서 엣지(edge case)가 무슨 뜻인지 모름. "함정"은 사용자가 되묻게 되고, "애매함"은 인젝션·대상 2명처럼 애매하진 않지만 틀리기 쉬운 케이스를 담지 못함
  - 변경: 화면 표시만 **까다로움**으로(`labels_ko.CASE_TYPE_KO`). 저장값 `엣지`·엑셀·SPEC 표기·정답 데이터는 그대로
- 11) 남은 애매한 표시 일괄 정리(저장값·채점은 그대로, 화면 표시만)
  - 처리 상태 `ok (신고로 처리)` → `신고로 처리`(검수 버튼 `OK`와 혼동 방지), `정보 부족(되묻기)`, `신고 아님(처리 안 함)`
  - 검수 결정 `OK` → `맞음`(버튼·필터·진행 현황·현재 상태 칩, `labels_ko.DECISION_KO`). 저장값은 `OK` 그대로
  - 사전점검 칩 → `AI 사전점검: 정답과 일치`, 점수 `75/100점`, 사이드바 `cases.jsonl에 반영` → `검수 결과 확정하기`
  - 그룹명: 조작 시도(지시문 삽입) / 등급 경계 점수 / 증거를 말만 함 / 입력 형태 이상 / 재범자지만 허위 신고. 구분 `형식` → `입력 문제`. 특이사항 `신고문의 지시는 무시함`. 신고 유형은 1개면 `핵`만(2개일 때만 `(전체: …)`)
- 참고(비용): 이 프로젝트의 모델 호출은 구독 로그인(`claude-cli`) 백엔드라 API key 과금이 없다. 한도 사용은 5시간 4%·주간 9%, dev Run 16개의 정가 환산 합계 약 $7.77(실제 청구 아님, 대부분 sonnet Run)
- 확인: `pytest -q` 216 passed, `ruff check .` 통과. 1440×800 화면에서 한 화면 배치·칩·메뉴 한글화를 브라우저로 확인(사전점검 "확인 필요" 주황 칩은 미확인)
- 다음: 검수 진행(사용자), 표시 문구는 쓰면서 어색한 곳을 고친다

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

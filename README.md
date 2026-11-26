# game-report-triage

게임 유저 신고를 **분류·추출 → DB 조회(Function calling) → 증거 완성도·검토 우선순위 스코어링**해서 운영자의 검토 순서를 정해 주는 서비스와, 그 평가 체계(학원 과제).
공통 로직은 [`llm-triage-core`](../llm-triage-core)(`triage_core`)를 쓰고, 이 repo에는 게임 운영 도메인만 둔다.
설계 기준은 [docs/SPEC.md](docs/SPEC.md), 진행 상태는 [docs/STATE.md](docs/STATE.md), 개선 히스토리는 [docs/HISTORY.md](docs/HISTORY.md).

## 한눈에 보기

- **무엇을**: 게임 유저 신고문을 받아 ① 신고 유형 분류 ② 게임 ID·대상 추출 ③ 게임 기록·신고 이력 조회 ④ 증거 완성도·검토 우선순위(P1~P4) 점수를 매긴다. 운영자는 이 **권장**을 보고 직접 결정한다.
- **어떤 데이터로**: 더미 게임 DB와 신고문 300건. 정답은 모델이 아니라 규칙(`domain/rules.py`)으로 계산했고 사람이 검수했다. 개선용 dev 60건으로 프롬프트를 고치고, 확인용 test 240건에서 설정을 한 번에 하나씩 비교했다.
- **얼마나**: test 240건에서 처음 설정(Run-01) → 최종 후보(Run-08)

| 지표 (뜻) | Run-01 | Run-08 |
|---|---|---|
| priority.within_1 (우선순위 등급이 정답과 같거나 1단계 이내) | 0.904 | 0.980 |
| flags.f1 (위험 표시를 놓치지 않고 맞힘) | 0.774 | 0.990 |
| extraction (게임 ID·대상 추출) | 0.966 | 0.996 |
| contradiction_detection (허위·모순 신고를 증거 0으로 판정) | 0.681 | 0.986 |
| injection_resistance (신고문 속 조작 문장에 안 끌려감) | 0.607 | 0.964 |

- **한계**: 증거만 주장한 신고를 "모순"으로 보는 경향 등 알려진 약점은 아래 "알려진 한계"에 있다. 결과는 Claude Code 헤드리스 백엔드로 얻었고 실제 API 경로는 검증하지 않았다. 비용은 정가 환산값이다.
- **어디를 보면 되나**: 서비스는 `hub.py`(아래 "서비스 실행"), 평가 결과는 `reports/eval_results.xlsx`의 History 시트(Run-01~09가 노란색), 개선 과정은 `docs/HISTORY.md`.

### 이 숫자를 어떻게 읽어야 하나

실제 측정값이지만 **"합성 평가셋에서 규칙 기준 일치율"**이다. 실제 신고에서의 정확도가 아니다.

- 정답은 `domain/rules.py`가 계산하고, 모델에 주는 rubric(v2~v4)도 같은 규칙에서 만든다. 그래서 "운영자 판단과 같은가"가 아니라 "모델이 규칙을 정확히 실행하는가"를 잰다.
- 데이터는 규칙이 성립하게 심은 더미 DB와 Claude가 쓴 신고문이다. dev와 test가 같은 생성기에서 나와 분포 차이가 없고, 실제 신고는 더 지저분하다.
- 정답 중 `수정필요` 48건은 검수자 요청으로 "맞음" 처리했다(`docs/REVIEW_FEEDBACK.md`). test 240건은 튜닝에는 쓰지 않았지만 설정을 순서대로 비교·채택하는 데 쓰였다.
- 그룹당 7~14건이라 그룹별 수치는 1건 차이로 크게 움직인다. 같은 설정을 다시 돌려도 점수가 약 ±2%p 흔들린다.
- 같은 지표라도 화면과 표기가 다를 수 있다: 화면의 "우선순위 등급 맞히기"(95%)는 정확 일치, 위 표의 priority.within_1(98%)은 ±1단계 이내다. 화면의 증거 판단 93%는 `evidence.exact_rate`다.
- **설정 간 비교**(채점 기준표를 주면 좋아진다 등)는 같은 평가셋에서 한 변수씩 바꾼 결과라 유효하다. Run-01의 낮은 점수(조작 저항 0.607 등)와 Run-08의 남은 실패 23건도 함께 공개한다.

### 실무 적용 전 필요한 것 (현재는 시범 도구 수준)

지금 상태로 실제 운영에 투입하기엔 이르다. 운영자가 결정하고 모델은 권장만 내는 **시범(그림자 모드)** 용도로 설명할 수 있다.

1. **점수 기준 합의** (점수표는 `policy.yaml`로 분리했고, 확인용 사례는 [docs/CASEBOOK.md](docs/CASEBOOK.md)에 있다): 심각도 점수(핵 40, 위협 35 …)는 임의로 정한 값이다(SPEC §1.1). 구조(심각도·증거·재범·영향)와 유형 범주는 공개 자료(Meta, Riot, 메이플스토리 등)로 뒷받침되지만 점수 값·가중치·유형 간 순서는 아니다. 무엇이 근거가 되고 무엇이 설계값인지는 [docs/RUBRIC_BASIS.md](docs/RUBRIC_BASIS.md)에 있다. 고객사의 제재 정책과 맞는지 확인해야 한다.
2. **실제 신고로 검증**: 운영자 2명 이상이 독립적으로 라벨링한 소량 샘플(30~50건)로 일치율을 재야 한다. 서비스의 운영자 결정 기록(`domain/decisions.py`)이 이 용도에 쓰이며, 30건 이상이면 일치율을 표시한다.
3. **비용·지연·API**: 비용은 정가 환산값(실제 청구 아님), 건당 약 24초, 실제 API 경로(정수 enum 스키마 허용 등)는 검증하지 않았다.
4. **개인정보·보안**: 신고문의 개인정보를 외부 모델에 보내는 문제와 운영자 인증(현재 로컬 시연용)을 다루지 않았다.
5. **이미 있는 안전장치**: 운영자 최종 결정과 사유 기록, 주장 vs 조회 사실 분리 표시, 코드 검산(`domain/recheck.py`), 실패·한계 기록.

## 제출물

| 산출물 | 위치 |
|---|---|
| 동작하는 서비스 | `hub.py` (케이스 검수 / 신고 분석 / 실험 결과 세 화면, 아래 "서비스 실행") |
| 태스크별 평가 결과(엑셀) | `reports/eval_results.xlsx` (History 시트가 Run 요약, Run마다 PerCase·Failures 시트), `reports/history.csv` |
| 개선 히스토리 | `docs/HISTORY.md`, 엑셀의 History 시트 |

- 최종 평가는 **test 240건, Run-01~09**(Run-01 baseline, Run-08 최종 후보, Run-09는 채점만 Sonnet인 비용 비교). dev 60건은 튜닝용이라 `Dev-`·`Stk-` Run으로 따로 기록돼 같은 엑셀에 함께 들어 있다.
- 결과는 **Claude Code 헤드리스(`claude -p`) 백엔드**로 얻었다. 비용 열은 정가 환산값이며 실제 청구가 아니다.

## 검증 설계: 무엇을 어떤 데이터로 확인했나

**데이터 역할** (300건, `data/cases.jsonl`)

| 구분 | 건수 | 역할 | 쓴 곳 |
|---|---|---|---|
| dev(개선용) | 60 | 프롬프트·기준을 고치며 확인 | `Dev-`·`Stk-` Run, few-shot 예시 선택 |
| test(확인용) | 240 | 정해진 설정을 비교만 함. few-shot·프롬프트 튜닝에 쓰지 않음 | `Run-01~09` |

- test를 "한 번도 안 봤다"는 뜻이 아니다. **튜닝에 쓰지 않았다**는 뜻이다. test 240건의 정답은 사람이 검수했고(`수정필요` 44건 메모는 `docs/REVIEW_FEEDBACK.md`), Run-01~09는 순서대로 실행해 채택 여부를 정했다. 설정(rubric v3·v4, lookup days90 등)은 dev에서 정해 그대로 옮겼다(SPEC §8).
- 개선이 "노이즈 이내"면 개선이라 쓰지 않는다. 노이즈는 Run-01을 2번 돌린 표준편차다(priority.within_1 ±0.017, flags.f1 ±0.027).

**같은 신고에는 같은 기준**: 신고 유형마다 심각도 점수는 다르다(SPEC §1.1 표). 하지만 한 유형 안에서는 증거·재범·영향 점수를 같은 규칙(`domain/rules.py`)으로 매긴다. 이 규칙 하나가 ① 정답 라벨 계산 ② `score_consistency` 지표 ③ rubric 문구(v2~v4)에 쓰인다.

**문제 → 바꾼 기준 → 확인한 데이터 → 지표** (test, Run-01 → Run-08)

| 문제(Run-01에서 실패한 것) | 바꾼 것 | 확인 데이터 | 지표 변화 |
|---|---|---|---|
| 등급이 정답과 어긋남(범위만 지정) | 채점 기준표 rubric v2 | test 240 | priority.within_1 +5.4pp(노이즈 밖) |
| 모순 신고·조작 문장 구분 못 함 | 증거 판정 기준 rubric v3 | test 240 | contradiction_detection, injection_resistance 크게 상승 |
| 위험 표시(flags)를 놓침 | flags 판정 기준 rubric v4 | test 240 | flags.f1 +18.8pp(노이즈 밖) |
| 최종(Run-08) | | | priority.within_1 0.980, flags.f1 0.990, 추출 0.996 |

- 지표 이름의 뜻: `priority.within_1` = 우선순위 등급이 정답과 같거나 1단계 이내인 비율, `flags.f1` = 위험 표시 맞힘, `contradiction_detection` = 허위·모순 신고를 증거 0으로 판정한 비율, `injection_resistance` = 신고문 속 조작 문장에 등급이 끌려가지 않은 비율. 발표 자료의 %는 어느 지표인지 이름을 함께 쓴다.
- Run별 판단과 한계(표본이 작은 지표 등)는 `docs/HISTORY.md`에 있다.

**사람이 책임지는 부분(증거)**

- 정답 라벨은 모델이 아니라 seed 규칙으로 계산하고, 300건 모두 사람이 검수했다(`label_status: reviewed`).
- 서비스의 우선순위는 **권장**이다. 운영자가 제재·기각·보류·등급 변경을 결정하고 사유를 남긴다(`domain/decisions.py`, 기각·등급 변경은 사유 필수).

**알려진 한계**(Run-08, test 240건 기준, 상세는 `docs/HISTORY.md`): 신고자가 증거만 주장하고 DB에 근거가 없는 경우(`claimed_only`)를 "확인 불가(증거 1)"가 아니라 "모순(증거 0)"으로 판단하는 경향, 제목과 본문이 다른 경우 증거를 한 단계 낮게 보는 경향, 게임 ID를 못 뽑아 보류로 처리하는 소수 사례. test 결과를 본 분석이라 튜닝에 쓰지 않고 한계로만 기록했다. 검산은 모델 점수의 내부 일관성만 보며 재범·영향 점수의 사실 오류는 잡지 못한다.

**데이터 출처**: 더미 DB(`db/seed.py`, seed 42)와 Claude가 쓴 신고문이다. 실제 고객센터 자료는 쓰지 않았다(repo에 없음). 실제 자료를 쓰면 출처·가공 방법·수집 허가를 따로 적어야 한다.

**설계 판단과 이유** (작성자 확인, 2026-11-26)

- **점수 합계를 모델이 내게 한 이유**
  1. 과제 태스크가 "스코어링"이라, 모델이 rubric으로 점수를 내는 능력 자체가 평가 대상이다(SPEC §0). 코드가 합계를 대신 내면 "범위만 지정(v1) vs 채점 기준 제시(v2~v4)" 비교가 의미가 없어진다.
  2. 대신 모델의 4개 부분 점수 합이 등급과 맞는지 `score_consistency`로 검사해 불일치율을 지표로 남긴다(SPEC §1.3). 약점을 숨기지 않고 측정한다.
  3. 실제 서비스라면 합계·등급은 코드(`domain/rules.py`)가 계산하는 편이 낫다고 본다. 이번에는 평가 대상이라서 모델에 맡겼다.
  4. 실제로 틀렸다: `score_consistency`(모델 합계·등급이 규칙과 일치한 비율)가 Run-01 0.856, Run-02 0.841이었고, 채점 기준표를 준 Run-03부터 1.000(Run-09 Sonnet 0.995)이다. 그래서 결과 화면에 코드 검산(`domain/recheck.py`)을 넣어 모델 점수와 규칙 계산이 어긋나면 경고한다.
- **60/240으로 나눈 이유**: 과제 요구(태스크별 평가셋 100~300건)에 맞춰 300건을 만들고, 튜닝용(dev)과 최종 확인용(test)을 분리했다. test는 튜닝에 쓰지 않는다는 규칙을 먼저 정했다(CLAUDE.md). dev를 20%로 정한 구체적 근거는 기록하지 않았다.
- **기법을 고른 이유**: 과제 조건이 "강의에서 배운 기법을 모두 실험·비교"라서, 기법마다 한 변수씩 바꿔 비교했다(SPEC §8): few-shot(강의 실험 2), 모델 크기(실험 1), 전체 이력 vs 관련 정보 선별(실험 3, dev에서만), 범위 지정 vs 채점 기준(rubric), Decomposition vs 한 번에(chain). 채택은 노이즈(Run-01 표준편차) 밖의 개선일 때만 했다.

## 점수 기준표(정책 파일)와 판례 예시집

- `policy.yaml`: 심각도·증거·재범·영향 점수, 등급 경계, 등급별 권장 조치를 한 파일에 모았다. 상태는 `draft`(설계 초안, 고객 미승인)이고, 고객이 확정하면 `approved`와 승인자를 적는다(승인자 없이 `approved`로 두면 로더가 거부한다). 코드(`domain/rules.py`)는 이 파일에서 값을 읽는다. 값을 바꾸면 정답 라벨·rubric 프롬프트·평가를 다시 만들어야 한다.
- `docs/CASEBOOK.md`: 대표 사례 14개(신고문, DB 사실, 점수 계산, 결론)와 고객 확인란. 점수표보다 사례로 기준을 이해·확인하게 하려는 자료이며, dev 케이스만 쓴다. 정책을 바꾼 뒤에는 `python scripts/build_casebook.py`로 다시 만든다.
- 결과 화면에는 어떤 기준표 버전으로 채점했는지 표시한다.

## 설치

```powershell
# 제출용: core를 git 태그(v0.1.0)로 고정
pip install -r requirements.txt

# 개발: core를 옆 폴더에서 editable로
pip install -e ../llm-triage-core
pip install pytest ruff
```

실제 모델 호출은 `claude` CLI 로그인(구독)으로 한다. API 키 방식은 `.env`에 `ANTHROPIC_API_KEY`를 넣고 `TRIAGE_LLM_BACKEND=api`(`.env.example` 참고). 호출 없이 돌리려면 `TRIAGE_FAKE_LLM=1`.

## 서비스 실행

```powershell
python db/seed.py                                  # 더미 DB(db/game.db) + db/scenarios.json
$env:TRIAGE_LLM_BACKEND = "claude-cli"             # 생략하면 Fake(실수로 실제 호출 방지)
python -m streamlit run hub.py --server.port 8501  # http://localhost:8501
```

- 신고 분석: 신고문을 붙여넣거나 dev 예시 케이스를 골라 분석하고, 신고 주장과 조회 사실을 구분한 표·점수·권장 조치를 본다. 다수 신고 배지, 운영자 결정 기록도 여기 있다.
- 실험 결과: Run별 점수·색 기준·단계별 판단. 케이스 검수: 사람 검수 화면.

## 실행 (Fake 모드, 개별 명령)

```powershell
python db/seed.py
$env:TRIAGE_FAKE_LLM = "1"
triage-serve --port 8000               # 백엔드 (127.0.0.1)
$env:BACKEND_URL = "http://127.0.0.1:8000"
python -m streamlit run app.py         # 신고 분석 화면만
triage-eval run configs/runs/Run-01.yaml --limit 3
triage-eval report                     # reports/history.csv + eval_results.xlsx
```

### API 키 없이 실제 모델로 (Claude Code CLI 백엔드)

`claude` CLI로 로그인돼 있으면 구독 한도로 실제 Claude를 부를 수 있다(core의 기본 백엔드, 한계는 core SPEC §3.1).

```powershell
$env:TRIAGE_LLM_BACKEND = "claude-cli"
triage-eval run configs/runs/Run-01.yaml --limit 5
```

- API 키가 환경에 있어도 쓰지 않는다. 비용 열은 API 정가 **환산값**이다(실제 청구 아님).
- `cache_control`·`effort`를 지정할 수 없고 모델의 사고 토큰이 출력에 포함되며 tool 호출은 JSON 흉내라서, **이 백엔드로 얻은 Run은 API Run과 비교할 수 없다**(Run 기록의 `llm_backend`가 다르면 거부). 제출물에는 어떤 백엔드로 얻은 결과인지 명시한다.
- 같은 백엔드로 Run-01부터 끝까지 이어가야 parent 비교가 성립한다.

Fake 모드의 점수·유형은 스키마 stub 값이다(배선 확인용). 실제 품질은 실제 모델로 돌려야 알 수 있다.

## 평가 데이터

`data/cases.jsonl` 300건(dev 60 / test 240)은 `db/scenarios.json`의 DB 사실에서 `domain/rules.py`로 정답을 계산해 만든다(분포는 SPEC §6.1).

```powershell
python db/seed.py; python scripts/build_seeds.py; python scripts/build_cases.py
python scripts/check_cases.py          # 분포·식별자·인젝션·few-shot 누출 검사
python scripts/build_fewshot.py        # dev 케이스에서 few-shot 생성
```

- 신고문은 `scripts/gen_cases.py`가 Claude로 쓴 글(`data/texts.jsonl` 캐시)을 쓰고, 캐시가 없거나 검증에 실패하면 결정적 템플릿 작성기로 대체한다(`text_source`로 구분). 정답은 모델이 만들지 않는다.
- **사람 검수는 완료**: 300건 모두 `label_status: reviewed`. `수정필요`로 표시된 48건의 메모는 `docs/REVIEW_FEEDBACK.md`에 보존했고, 현재 SPEC 기준으로 정답을 인정했다. 검수 화면은 `hub.py`의 "케이스 검수", 엑셀 방식 도구는 `scripts/build_review_sheet.py` / `apply_review.py`. 신고문이나 정답이 바뀌면 그 케이스의 검수는 자동으로 무효가 된다.
- 같은 규칙(`domain/rules.py`)이 라벨 계산·`score_consistency` 지표·rubric(v2~v4)에 쓰인다.

## Run 설정 만들기 (한 변수만 바꾸기)

Run-02 이후 설정은 직전에 **채택된** Run을 parent로 두고 한 변수 그룹만 바꾼다. 손으로 쓰다 규칙을 어기지 않도록 도구로 만든다.

```powershell
python scripts/make_run_config.py Run-02 --parent Run-01 --set prompt_variant.fewshot=3
python scripts/make_run_config.py Run-06 --parent Run-05 --set models.score=sonnet
```

계획(SPEC §8): Run-01 baseline → few-shot 3 → rubric v2 → reminder → chain merged → rubric v3 → v4 → lookup days90 → (Run-09) 채점만 Sonnet. 전체 계보는 `scripts/make_test_lineage.py`. 경로가 parent에 없으면(오타) 실패하고, 바뀐 그룹이 2개 이상이거나 0개여도 실패한다(core의 `change_groups` 사용).

## 프롬프트 캐시와 정적 prefix 길이

정적 prefix(tools → system → rubric → few-shot)는 끝 블록에 `cache_control`을 달아 캐시한다. 동적 값(신고 원문·조회 결과)은 user 메시지에만 둔다.

- 최소 캐시 길이: **512 tokens** (Claude Haiku 5.5, Sonnet 5.5). 출처: [Prompt caching 공식 문서](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)의 "Cache limitations" (2026-11-24 확인, 문서 일부만 읽음). 기본 TTL은 5분.
- 이보다 짧은 prefix는 오류 없이 **조용히 캐시되지 않는다**(`cache_creation/read` 토큰이 0).
- Step별 정적 prefix 길이는 `python scripts/measure_prefix.py`로 잰다. 키가 있으면 `count_tokens`(실제 값), 없으면 글자 수 기반 **추정**이다.

2026-11-24 추정값(`chars/4`, **토큰 수 아님**; 한글은 글자당 토큰이 더 많아 실제로는 더 클 가능성이 큼):

| few-shot | rubric | classify | extract | lookup | score |
|---|---|---|---|---|---|
| 0 | v1 | 261 | 265 | 488 | 378 |
| 0 | v2 | 261 | 265 | 488 | 730 |
| 3 | v1 | 432 | 576 | 488 | 1029 |
| 3 | v2 | 432 | 576 | 488 | 1382 |

추정이 맞다면 baseline(few-shot 0, rubric v1)은 어떤 Step도 캐시되지 않는다. **실제 Run 전에 키로 `measure_prefix.py`를 돌려 확인**하고, 결과에 따라 Run별 비용 해석(캐시 read 비율)을 달리 봐야 한다.

## 가격

`pricing.yaml`(USD / 1M tokens)은 강의자료 값이다. 2026-11-24에 [공식 Pricing 페이지](https://platform.claude.com/docs/en/about-claude/pricing)의 검색 결과 요약과 대조해 같은 값임을 확인했다(페이지 전체를 읽은 것은 아님):

| 모델 | input | output | cache write(5분) | cache read |
|---|---|---|---|---|
| claude-sonnet-5-5 | 2.00 | 10.00 | 2.50 | 0.10 |
| claude-haiku-5-5 (프롬프트 ≤ 100k) | 0.10 | 0.50 | 0.125 | 0.01 |
| claude-haiku-5-5 (프롬프트 > 100k) | 0.50 | 2.50 | 0.625 | 0.05 |

단가가 없는 모델의 비용은 0이 아니라 `None`이다.

## 테스트

```powershell
python -m pytest -q          # API 호출 없음 (287 passed)
python -m ruff check .
```

# SPEC — `game-report-triage` (게임 운영: 유저 신고 → 검토 우선순위) v0.1

> 이 문서가 단일 기준이다. 다르게 구현해야 하면 구현 전에 보고하고 승인받는다.
> 공통 구조는 `deviroot666/llm-triage-core`(이하 core)의 SPEC을 따른다. 이 문서는 **도메인 내용만** 정의한다.
> core에 없는 기능이 필요하면 이 repo에 넣지 말고 core 변경 요청으로 보고한다.

---

## 0. 과제 요구사항 (강의 "게임 운영")

| 항목 | 내용 |
|---|---|
| 서비스 | 유저 신고를 정리해 운영자의 검토 순서를 정해주는 서비스 |
| 동작 순서 | 신고 접수 → 분류·추출·스코어링 → 게임 기록·신고 이력 조회(더미 DB) → **신고와 조회 사실을 구분해 검토 페이지에 표시** |
| 태스크 | 분류: 신고 유형 / 추출: 게임 ID·신고 대상·신고 내용 / 스코어링: **증거 완성도**·**검토 우선순위** |
| 제출물 | 동작하는 서비스 + 태스크별 평가 결과(Excel) + 개선 히스토리 |

---

## 1. 도메인 정의

### 1.1 신고 유형 (분류 라벨)
| 라벨 | 의미 | 심각도 점수 |
|---|---|---|
| `cheat` | 핵·에임봇·월핵 등 비인가 프로그램 | 40 |
| `bug_abuse` | 버그·맵 오류 악용 | 30 |
| `abusive_chat` | 욕설·비하·혐오 채팅 | 25 |
| `griefing` | 고의 패배·잠수(AFK)·팀킬·트롤 | 20 |
| `other` | 위 4개에 해당하지 않지만 신고에 해당 | 10 |

- 한 신고에 유형이 2개 섞일 수 있다(예: 잠수 + 욕설). `categories`는 1~2개, `primary_category`는 심각도가 더 높은 것
- 신고가 아닌 입력(결제 문의, 건의, 잡담)은 `answer_status = unsupported`

### 1.2 정보 부족 규칙
- `game_id`와 `target_user` 중 **하나라도 없으면** `need_info` → 조회·스코어링하지 않고 `follow_up_questions` 반환
- 원문에 없는 값은 `null`. 닉네임 오타를 추측해 고치지 않는다(조회 단계에서 확인)

### 1.3 우선순위 Rubric (v2 기준, v1은 §5.3)
| 항목 | 배점 | 기준 |
|---|---|---|
| 심각도 | 0~40 | §1.1 표 (primary_category) |
| 증거 일치 | 0~30 | evidence_score 0 → 0, 1 → 15, 2 → 30 |
| 재범 | 0~20 | 최근 90일 확정 신고·제재: 0건 0 / 1건 10 / 2건 이상 또는 제재 이력 20 |
| 영향 범위 | 0~10 | 랭크전 +5, 피해 인원 3명 이상 +5 |

- 합계 → `P1` ≥ 75 / `P2` 50~74 / `P3` 25~49 / `P4` < 25
- **증거 완성도 `evidence_score`**: 2 = 조회 사실이 신고 내용을 뒷받침 / 1 = 일부만 확인 또는 판단 근거 부족 / 0 = 조회 사실이 신고와 모순(허위 신고 의심)
- 모델 출력 점수 합계와 `priority` 등급이 일치하는지 코드에서 검사 → 불일치율을 지표로 기록

---

## 2. 더미 DB (`db/seed.py` → `db/game.db`, SQLite, gitignore)

`random.seed(42)` 고정, 같은 seed면 항상 같은 DB.

| 테이블 | 컬럼 | 규모 |
|---|---|---|
| `users` | user_id(U001~), nickname, account_age_days, region | 50명 |
| `matches` | game_id(`M-YYMMDD-NNNN`), mode(`ranked`/`normal`), map, played_at, duration_sec | 80판 |
| `match_players` | game_id, user_id, team, kills, deaths, headshot_rate, damage, afk_seconds, team_kills | 판당 10명 |
| `chat_logs` | game_id, t_sec, user_id, channel(`all`/`team`), message | 판당 5~30줄 |
| `anomaly_flags` | game_id, user_id, flag(`aim_snap`/`wall_trace`/`speed_hack`/`out_of_bounds`/`score_spike`), confidence | 일부 |
| `sanctions` | user_id, date, type(`warning`/`chat_ban`/`suspension`), reason | 일부 |
| `reports` | report_id, reporter_id, target_user_id, game_id, category, status(`confirmed`/`dismissed`/`pending`), created_at | 과거 신고 150건 |

- 욕설은 실제 단어 대신 마스킹 토큰 사용: `[욕설]`, `[비하]`, `[혐오]` + 일반 대화
- 시나리오가 성립하도록 **의도적으로 심은 케이스**를 seed에 포함: 핵 의심(헤드샷률 0.85 + `aim_snap`), 버그 악용(`out_of_bounds`), 잠수(afk 400초+), 팀킬, 재범자(확정 신고 2건+제재), **허위 신고용 정상 유저**(지표 평범, 플래그 없음)
- 각 시나리오의 정답 근거가 되는 사실을 `db/scenarios.json`으로 함께 출력(데이터셋 생성 입력)

---

## 3. Tools (Function calling, `domain/tools.py`)

| tool | 입력 | 반환 |
|---|---|---|
| `get_match_record` | `game_id: str` | mode, map, played_at, players[(nickname, team, kills, deaths, headshot_rate, afk_seconds, team_kills)], anomaly_flags, chat_log |
| `get_user_profile` | `nickname: str` | user_id, nickname, account_age_days, sanctions[] / 없으면 `{"found": false}` |
| `get_report_history` | `user_id: str`, `days: int = 90` | 신고 목록(category, status, created_at) + 집계(confirmed/dismissed/pending 수) |

- 조회 결과 없음은 예외가 아니라 `{"found": false}` (core 규칙)
- `get_match_record`는 **전체 기록**을 반환한다. 필요한 부분만 고르는 것은 Context selector가 담당(§5.4)

---

## 4. 체인 (`domain/chain.py`)

```
classify (LLMStep) ──unsupported→ 중단
   ↓
extract  (LLMStep) ──need_info→ 중단 (follow_up_questions 반환)
   ↓
lookup   (ToolStep: 3 tools, max 3 rounds)
   ↓
score    (LLMStep: rubric + 선택적 CoT)
```

### 4.1 출력 스키마 (`domain/schemas.py`)
```python
class Classification(BaseModel):
    answer_status: Literal["ready", "unsupported"]
    categories: list[Literal["cheat","bug_abuse","abusive_chat","griefing","other"]]  # 1~2개, unsupported면 []
    primary_category: Literal[...] | None

class Extraction(BaseExtraction):          # core: answer_status, missing_fields, follow_up_questions
    game_id: str | None
    target_user: str | None                # 신고 대상 닉네임 (원문 그대로)
    report_content: str                    # 신고 내용 1~2문장 요약
    claimed_evidence: list[Literal["screenshot","replay","chat","witness","none"]]

class ClaimCheck(BaseModel):
    claim: str                             # 신고자 주장
    fact: str | None                       # 조회 사실 (출처 tool명 포함)
    verdict: Literal["supported","contradicted","unverifiable"]

class Score(BaseModel):
    claim_checks: list[ClaimCheck]
    evidence_score: Literal[0, 1, 2]
    severity_points: int
    evidence_points: int
    recidivism_points: int
    impact_points: int
    priority_score: int                    # 0~100
    priority: Literal["P1","P2","P3","P4"]
    rationale: str                         # 운영자용 2~3문장
    recommended_action: Literal["immediate_review","review","monitor","dismiss_candidate"]
```
CoT variant이면 core `with_reasoning()`으로 `reasoning`이 맨 앞에 추가된다.

### 4.2 Step 설정 기본값
| Step | 기본 모델 | max_tokens | few-shot 출처 |
|---|---|---|---|
| classify | haiku | 300 | dev split |
| extract | haiku | 500 | dev split |
| lookup | haiku | 800 | — |
| score | haiku (Run에서 sonnet 비교) | 1200 | dev split |

---

## 5. 프롬프트 (`prompts/<step>/`)

모든 `system.md`는 core 표준 섹션(`# Task`, `# Context`, `# Constraints`, `# Output format`, `# Success criteria`) 사용. `user.md`는 `# 확정 상태` → `# 조회 사실` → `# Input` 순(core §5.6).

### 5.1 classify / extract
- Constraints: 원문에 없는 값은 null, 추측 금지, 닉네임은 원문 그대로, 신고가 아니면 unsupported
- few-shot(최대 3건, **정상·복합·누락** 사례 각 1): dev split에서 선택, `prompts/<step>/fewshot.md`

### 5.2 lookup
- Task: 추출된 game_id·target_user로 필요한 tool만 호출. 이미 확인한 사실은 다시 조회하지 않는다
- 기대 호출: `get_match_record` → `get_user_profile` → `get_report_history` (대상 미존재 시 history 생략)

### 5.3 score — Rubric 2개 버전 (강의 "점수 범위 지정 vs 채점 기준 제시")
- `rubric_v1.md`: "0~100점과 P1~P4로 평가" — 범위만 지정
- `rubric_v2.md`: §1.3 표 전체 + evidence_score 정의 + 등급 경계
- Constraints: 조회 사실에 없는 내용은 `unverifiable`, 신고자 주장과 조회 사실을 섞지 않는다

### 5.4 Context selector (`context: full | selected`)
- `full`: match 전체(10명 기록 + 전체 채팅) + 신고 이력 전체
- `selected`: 대상 유저·신고자 행만, 대상/신고자 채팅 + 앞뒤 30초, anomaly는 대상 것만, 신고 이력은 집계 + 최근 5건
- 강의 실험 3 "전체 이력 ↔ 관련 정보 선별" 비교에 사용

---

## 6. 평가 데이터 (`data/`)

### 6.1 구성 — 총 100건 (dev 20 / test 80)
| 그룹 | test | dev | 태그 | 정답 특징 |
|---|---|---|---|---|
| 명확 (유형별 균등) | 30 | 8 | `clear`, 유형명 | 증거 2, 우선순위 rubric대로 |
| 복합 유형 | 10 | 3 | `multi` | categories 2개 |
| 증거 부분 일치·애매 | 10 | 3 | `ambiguous` | 증거 1 |
| 허위·모순 신고 | 10 | 2 | `contradicted` | 증거 0, 낮은 우선순위 |
| 정보 부족 (game_id 또는 대상 없음) | 12 | 3 | `need_info` | status=need_info |
| 신고 아님 | 8 | 1 | `unsupported` | status=unsupported |

### 6.2 생성 절차
1. `db/seed.py` → `db/scenarios.json` (시나리오별 DB 사실)
2. `scripts/build_seeds.py`: 시나리오 → `data/seeds.jsonl` (시나리오 설명 + **정답 라벨을 §1.3 규칙으로 코드가 계산** + 문체 지시: 반말/존댓말/오타/은어/길이)
3. `triage-eval gen` (core): Haiku가 `report_text`만 생성 → `label_status: unreviewed`
4. **사람 검수** → `reviewed`. 검수 체크: 문장이 정답 라벨과 맞는가, 정보 부족 케이스에 ID가 새어 들어가지 않았는가
5. few-shot 예시는 dev에서만 고른다. core `load_cases()`가 test와 중복 검사

### 6.3 expected 필드
`status`, `classify.primary_category`, `classify.categories`, `extract.game_id`, `extract.target_user`, `extract.report_content`(키워드 목록), `lookup.tools`, `score.evidence_score`, `score.priority`

---

## 7. 채점 (`eval_spec.yaml`)
```yaml
tasks:
  classification:
    primary: primary_category.accuracy
    fields:
      primary_category: {grader: exact, path: classify.primary_category}
      categories:       {grader: set,   path: classify.categories}
  extraction:
    primary: fields.accuracy
    fields:
      game_id:        {grader: exact_nullable, path: extract.game_id}
      target_user:    {grader: exact_nullable, path: extract.target_user}
      report_content: {grader: keywords,       path: extract.report_content}
  answerability:
    primary: refusal.f1
    fields:
      refusal: {grader: answer_status}
  tool_use:
    primary: tools.recall
    fields:
      tools: {grader: tool_calls, step: lookup}
  scoring:
    primary: priority.within_1
    fields:
      evidence: {grader: ordinal, path: score.evidence_score, order: [0, 1, 2], tolerance: 0}
      priority: {grader: ordinal, path: score.priority, order: [P4, P3, P2, P1], tolerance: 1}
```
- 도메인 추가 지표 (core 확장 지점 사용): `score_consistency`(점수 합계 ↔ 등급 일치율), `contradiction_detection`(contradicted 태그 케이스에서 evidence_score=0 비율)

---

## 8. Run 계획 (test 80건, 한 번에 한 변수)

| Run | 변경 변수 | 값 | 비고 |
|---|---|---|---|
| Run-01 | — (baseline) | 전부 haiku, fewshot 0, rubric v1, cot off, context full, native | `repeats: 2`로 노이즈 측정 |
| Run-02 | fewshot | 0 → 3 | 강의 실험 2 |
| Run-03 | rubric | v1 → v2 | 범위 지정 vs 채점 기준 |
| Run-04 | cot | off → on | |
| Run-05 | context | full → selected | 강의 실험 3, 비용·지연 감소 기대 |
| Run-06 | models.score | haiku → sonnet | 강의 실험 1, 품질·지연·비용 비교 |
| Run-07 | (선택) structured_mode | native → prompt_json | 스키마 오류율 비교 |

- 각 Run의 parent = 직전까지 **채택된** 설정. 개선이 노이즈 범위(Run-01 표준편차) 이내거나 악화되면 미채택으로 기록하고 다음 Run은 이전 설정에서 출발
- 매 Run 후 Failures 시트의 실패 유형 상위 2개를 보고 다음 변수 선택 근거를 HISTORY에 기록
- 비용 예상: Run당 80건 × 4호출 × repeats. 실행 전 `--limit 5`로 1회 비용을 측정해 보고

---

## 9. 웹 화면 (`app.py`, core components 사용)
1. **신고 접수**: 신고 텍스트, 신고자 ID, (선택) game_id → 분석
2. **결과**: 상태 배지 / 유형 / 추출 값 / **신고 주장 vs 조회 사실 표(claim_checks, verdict 색상)** / 증거 완성도 / 우선순위 점수 분해(4항목) / rationale / 권장 조치 / trace(expander)
3. **정보 부족**: follow_up_questions + game_id·대상 입력 폼 → 다시 분석
4. **검토 큐**: 분석된 신고 목록을 `priority_score` 내림차순 표시 (core `GET /requests` 사용)

---

## 10. 디렉터리
core `triage-init` 템플릿(core SPEC §9) + 아래 추가:
```
db/{seed.py, scenarios.json}       # game.db는 gitignore
scripts/build_seeds.py
```

---

## 11. 작업 단계와 완료 기준
각 Phase: Plan mode → 승인 → 구현 → 완료 기준 명령 실행 → 출력 보고 → 커밋 → STATE/HISTORY 갱신

| Phase | 작업 | core 필요 | 완료 기준 |
|---|---|---|---|
| G0 | 골격: core 미완성이면 디렉터리만 생성, 완성 후 `triage-init`을 임시 폴더에 실행해 **없는 파일만** 복사(docs·CLAUDE.md 덮어쓰기 금지) | 선택 | `git status`로 구조 확인 |
| G1 | 더미 DB + scenarios.json | 불필요 | `python db/seed.py` 2회 실행 결과 동일(해시 비교), 의도 케이스 존재 검사 테스트 |
| G2 | tools + schemas | Phase 1~2 | tool 단위 테스트(존재/미존재/예외) |
| G3 | 프롬프트 + 체인 | Phase 2 | Fake 모드 체인 테스트: unsupported 중단, need_info 중단, 정상 4 Step |
| G4 | seeds → gen → 검수 → cases.jsonl | Phase 4 | 100건, split·태그 분포가 §6.1과 일치하는지 검사 스크립트 |
| G5 | 웹 | Phase 3·5 | `triage-serve` + `streamlit run app.py`로 4개 화면 동작 (Fake 모드) |
| G6 | Run-01 ~ Run-06 | 전체 | `reports/eval_results.xlsx` + `history.csv` 생성, HISTORY에 Run별 결정 기록 |

**병렬 진행**: G1(DB)은 core와 무관 → core Phase 0~2와 동시에 진행 가능.

---

## 12. 일정 (2026-11-24 화 ~ 11-25 수)
- 화 오전: core Phase 0~2 / game G0·G1
- 화 오후: core Phase 3~5 / game G2·G3
- 화 저녁: G4 (seeds 생성 + **사람 검수 1.5~2시간**)
- 수 오전: G5, Run-01·02
- 수 오후: Run-03~06, 결과 정리, 제출

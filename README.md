# game-report-triage

게임 유저 신고를 **분류·추출 → DB 조회(Function calling) → 증거 완성도·검토 우선순위 스코어링**해서 운영자의 검토 순서를 정해 주는 서비스와, 그 평가 체계(학원 과제).
공통 로직은 [`llm-triage-core`](../llm-triage-core)(`triage_core`)를 쓰고, 이 repo에는 게임 운영 도메인만 둔다.
설계 기준은 [docs/SPEC.md](docs/SPEC.md), 진행 상태는 [docs/STATE.md](docs/STATE.md), 개선 히스토리는 [docs/HISTORY.md](docs/HISTORY.md).

## 제출물

| 산출물 | 위치 |
|---|---|
| 동작하는 서비스 | `hub.py` (케이스 검수 / 신고 분석 / 실험 결과 세 화면, 아래 "서비스 실행") |
| 태스크별 평가 결과(엑셀) | `reports/eval_results.xlsx` (History 시트가 Run 요약, Run마다 PerCase·Failures 시트), `reports/history.csv` |
| 개선 히스토리 | `docs/HISTORY.md`, 엑셀의 History 시트 |

- 최종 평가는 **test 240건, Run-01~09**(Run-01 baseline, Run-08 최종 후보, Run-09는 채점만 Sonnet인 비용 비교). dev 60건은 튜닝용이라 `Dev-`·`Stk-` Run으로 따로 기록돼 같은 엑셀에 함께 들어 있다.
- 결과는 **Claude Code 헤드리스(`claude -p`) 백엔드**로 얻었다. 비용 열은 정가 환산값이며 실제 청구가 아니다.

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
python -m pytest -q          # API 호출 없음 (259 passed)
python -m ruff check .
```

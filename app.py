"""Streamlit review screen: intake -> processing -> result -> (missing info) supplement -> queue.

Run the backend first (`triage-serve`), then `streamlit run app.py`. BACKEND_URL points the UI at
the backend; the UI never calls the model itself.
"""

import streamlit as st

import webui
from domain import policy
from domain.decisions import ACTION_KO, GRADES, MIN_SAMPLE, DecisionError, DecisionStore, agreement
from domain.recheck import recheck
from domain.surge import surge_signal

try:  # the hub (hub.py) already set the page config
    st.set_page_config(page_title="게임 신고 검토", layout="wide")
except st.errors.StreamlitAPIException:
    pass
st.session_state.setdefault("current", None)  # the response shown in the result area
st.session_state.setdefault("queue", {})  # request_id -> response (this browser session)
st.session_state.setdefault("f_reporter", "U001")  # intake form default


def render_status(response: dict) -> None:
    label, color = webui.status_label(response["status"])
    st.markdown(f":{color}-badge[{label}]")


def render_model_toggle() -> dict | None:
    st.sidebar.header("모델 선택")
    st.sidebar.caption("Step별로 모델을 바꿔 비교할 수 있습니다 (이 요청에만 적용).")
    selected = {
        step: st.sidebar.selectbox(
            step, webui.MODELS, index=webui.MODELS.index(webui.DEFAULT_MODEL), key=f"model_{step}"
        )
        for step in webui.STEPS
    }
    return webui.model_choices(selected)


def remember(response: dict, reporter_id: str | None = None) -> None:
    previous = st.session_state["queue"].get(response["request_id"]) or {}
    response["reporter_id"] = reporter_id or previous.get("reporter_id")
    st.session_state["current"] = response
    st.session_state["queue"][response["request_id"]] = response


def render_need_info(response: dict, models: dict | None) -> None:
    ctx = webui.ctx_of(response)
    missing = (ctx.get("extract") or {}).get("missing_fields") or []
    st.subheader("정보가 더 필요합니다")
    for question in response["result"]["follow_up_questions"]:
        st.write(f"- {question}")
    with st.form("supplement_form"):
        fields = {}
        if "game_id" in missing:
            fields["game_id"] = st.text_input("게임 ID (M-YYMMDD-NNNN)")
        if "target_user" in missing:
            fields["target_user"] = st.text_input("신고 대상 닉네임")
        again = st.form_submit_button("추가 정보로 다시 분석")
    if again:
        given = {k: v.strip() for k, v in fields.items() if v.strip()}
        if not given:
            st.warning("입력한 값이 없습니다.")
            return
        try:
            with st.spinner("다시 분석하는 중..."):
                remember(
                    webui.supplement(response["request_id"], given, models),
                    response.get("reporter_id"),
                )
        except webui.BackendError as exc:
            st.error(str(exc))
            return
        st.rerun()


def render_claims_vs_facts(response: dict) -> None:
    """The report's claims and the database's facts side by side, never mixed."""
    ctx = webui.ctx_of(response)
    left, right = st.columns(2)
    with left:
        st.markdown("#### 신고 내용 (신고자 주장)")
        for key, value in webui.extracted_view(ctx).items():
            st.write(f"**{key}**: {value}")
    with right:
        st.markdown("#### 조회 사실 (DB 도구 결과)")
        rows = webui.facts_rows(ctx)
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
        else:
            st.write("조회한 사실이 없습니다.")
    checks = webui.claims_rows(ctx)
    if checks:
        st.markdown("#### 주장 vs 사실")
        st.dataframe(checks, hide_index=True, width="stretch")


def render_surge(ctx: dict, reporter_id: str | None) -> None:
    """Many different reporters on one target in a short time: an urgent-review hint for operators.
    Computed by the service from the report history; it does not change the score."""
    signal = surge_signal(ctx, reporter_id)
    text = webui.surge_text(signal)
    if not text:
        return
    if signal["surge"]:
        st.error(f"🔴 **다수 신고** — {text}. 점수와 별개로 긴급 검토 대상입니다.")
    else:
        st.caption(f"다수 신고 확인: {text}")


def render_score(ctx: dict, reporter_id: str | None = None) -> None:
    score = ctx.get("score")
    if not score:
        return
    render_surge(ctx, reporter_id)
    top = st.columns(3)
    top[0].metric("검토 우선순위", score["priority"])
    top[1].metric("점수", score["priority_score"])
    top[2].metric("증거 완성도", f"{score['evidence_score']} / 2")
    st.markdown(f"**권장 조치**: {webui.ACTION.get(score['recommended_action'], '-')}")
    for part in webui.score_breakdown(score):
        st.progress(
            min(part["점수"] / part["만점"], 1.0),
            text=f"{part['항목']} {part['점수']} / {part['만점']}",
        )
    for message in webui.flag_messages(score):
        st.warning(message)
    st.caption(f"📋 {policy.summary()} (점수표 근거: docs/RUBRIC_BASIS.md)")
    check = recheck(score, (ctx.get("classify") or {}).get("primary_category"))
    if check["ok"]:
        st.caption("✅ 코드 검산: 부분 점수 합계·등급·권장 조치가 규칙(`rules.py`)과 일치합니다.")
    else:
        st.warning(
            "⚠️ 코드 검산 불일치 — 모델 점수를 그대로 믿지 말고 확인하세요.\n\n"
            + "\n".join(f"- {p}" for p in check["problems"])
            + f"\n\n규칙대로 계산하면 {check['code_score']}점 · {check['code_priority']}입니다."
        )
    if score["rationale"].strip():
        st.info(score["rationale"])


@st.cache_resource
def decision_store() -> DecisionStore:
    return DecisionStore()


def render_decision(response: dict) -> None:
    """Operator decision under the model's verdict. Append-only; does not change the score."""
    score = webui.ctx_of(response).get("score") or {}
    rid = response["request_id"]
    store = decision_store()
    st.markdown("#### 운영자 결정")
    history = store.history(rid)
    if history:
        last = history[-1]
        grade = f" · 등급 {last['final_priority']}" if last["final_priority"] else ""
        st.caption(
            f"최근 결정: {ACTION_KO[last['action']]}{grade} ({last['operator_id']}, "
            f"{last['decided_at']}) · 이력 {len(history)}건"
        )
    with st.form(f"decision_{rid}"):
        action = st.radio(
            "결정", list(ACTION_KO), format_func=ACTION_KO.get, horizontal=True, key=f"act_{rid}"
        )
        cols = st.columns([1, 1, 3])
        grade = cols[0].selectbox("등급", ["모델과 같음", *GRADES], key=f"grade_{rid}")
        operator = cols[1].text_input("운영자 ID", value="op-01", key=f"op_{rid}")
        reason = cols[2].text_input("사유 (기각·등급 변경 시 필수)", key=f"reason_{rid}")
        saved = st.form_submit_button("결정 저장")
    if saved:
        try:
            store.add(
                rid,
                operator,
                action,
                score,
                final_priority=None if grade == "모델과 같음" else grade,
                reason=reason,
            )
        except DecisionError as exc:
            st.error(str(exc))
        else:
            st.success("저장했습니다.")
            st.rerun()


def render_agreement() -> None:
    result = agreement(decision_store().latest())
    if not result["enough"]:
        st.caption(
            f"운영자 결정 {result['n']}건 — {MIN_SAMPLE}건 미만이라 일치율은 표시하지 않습니다."
        )
        return

    def pct(value):
        return "-" if value is None else f"{value:.0%}"

    cols = st.columns(4)
    cols[0].metric("등급 일치율", pct(result["grade_exact"]))
    cols[1].metric("±1단계 이내", pct(result["grade_within_1"]))
    cols[2].metric("즉시 검토 후 기각(오탐)", pct(result["false_alarm"]))
    cols[3].metric("기각 후보 적중", pct(result["dismiss_hit"]))
    st.caption(f"표본 {result['n']}건. 운영자 결정은 정답이 아니라 참고 신호입니다.")


def render_traces(response: dict) -> None:
    with st.expander("처리 과정 (trace)"):
        st.dataframe(webui.trace_rows(response), hide_index=True, width="stretch")
        st.json(webui.ctx_of(response), expanded=False)


def render_result(models: dict | None) -> None:
    response = st.session_state["current"]
    if response is None:
        st.caption("분석 결과가 여기에 표시됩니다.")
        return
    render_status(response)
    render_comparison(response)
    status, ctx = response["status"], webui.ctx_of(response)
    if status == "need_info":
        render_claims_vs_facts(response)
        render_need_info(response, models)
    elif status == "unsupported":
        st.info("신고로 보기 어려운 글입니다 (결제 문의·건의·이의제기·버그 제보 등).")
    elif status == "error":
        st.error(f"분석 중 오류가 났습니다: {response['result']['stop_reason']}")
    else:
        render_score(ctx, response.get("reporter_id"))
        render_claims_vs_facts(response)
        render_decision(response)
    render_traces(response)


def render_queue() -> None:
    decisions = decision_store().latest()
    entries = [
        {**webui.queue_entry(r), "decision": decisions.get(r["request_id"])}
        for r in st.session_state["queue"].values()
    ]
    if not entries:
        st.caption("이번 세션에서 분석한 신고가 없습니다.")
        return
    st.caption("이번 세션에서 분석한 신고를 우선순위 점수 순으로 보여줍니다.")
    st.dataframe(webui.queue_rows(entries), hide_index=True, width="stretch")
    render_agreement()
    if st.button("서버 상태로 새로고침"):
        for rid in list(st.session_state["queue"]):
            try:
                state = webui.fetch(rid)
            except webui.BackendError as exc:
                st.error(str(exc))
                break
            st.session_state["queue"][rid]["status"] = state["status"]
        st.rerun()


st.title("게임 신고 검토 우선순위")
models = render_model_toggle()
intake_tab, queue_tab = st.tabs(["신고 접수·결과", "검토 큐"])


@st.cache_data
def example_cases() -> list[dict]:
    return webui.load_examples()


def load_example() -> None:
    """Fill the intake form from the picked example (runs before the next rerun draws widgets)."""
    case = st.session_state.get("example_pick")
    if case:
        st.session_state["f_text"] = case["input"]["report_text"]
        st.session_state["f_reporter"] = case["input"]["reporter_id"]
        st.session_state["f_game"] = ""
        st.session_state["example"] = case


def render_example_picker() -> None:
    cases = example_cases()
    if not cases:
        return
    with st.expander(f"예시 케이스에서 고르기 (dev {len(cases)}건)"):
        st.caption(
            "튜닝용 dev 케이스만 보여줍니다(test는 최종 평가용이라 제외). "
            "고르면 아래 입력칸이 채워지고, 분석 후 정답과 비교해 줍니다."
        )
        cols = st.columns([4, 1])
        cols[0].selectbox(
            "케이스",
            cases,
            index=None,
            placeholder="그룹별로 정렬된 목록에서 선택",
            format_func=webui.example_label,
            key="example_pick",
            label_visibility="collapsed",
        )
        cols[1].button("불러오기", on_click=load_example, width="stretch")


def render_comparison(response: dict) -> None:
    expected = st.session_state.get("expected")
    if not expected or st.session_state.get("expected_rid") != response["request_id"]:
        return
    rows = webui.compare_expected(response, expected)
    hit = sum(r["결과"] == "✅" for r in rows)
    with st.expander(f"정답과 비교 ({hit}/{len(rows)} 일치)", expanded=True):
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption("정답은 DB 사실에서 규칙으로 계산한 값이고, 케이스 구성은 사람이 검수했습니다.")


with intake_tab:
    render_example_picker()
    with st.form("intake_form"):
        report_text = st.text_area("신고 내용", height=160, key="f_text")
        cols = st.columns(2)
        reporter_id = cols[0].text_input("신고자 ID", key="f_reporter")
        game_id = cols[1].text_input("게임 ID (선택)", key="f_game")
        submitted = st.form_submit_button("분석")
    if submitted:
        if not report_text.strip():
            st.warning("신고 내용을 입력하세요.")
        else:
            try:
                with st.spinner("분석하는 중..."):
                    response = webui.analyze(
                        report_text, reporter_id, game_id.strip() or None, models
                    )
                    remember(response, reporter_id)
                example = st.session_state.get("example")
                same = example and example["input"]["report_text"] == report_text
                st.session_state["expected"] = example["expected"] if same else None
                st.session_state["expected_rid"] = response["request_id"]
            except webui.BackendError as exc:
                # drop the previous report's result so it is not mistaken for this submission's
                st.session_state["current"] = None
                st.error(str(exc))
    render_result(models)

with queue_tab:
    render_queue()

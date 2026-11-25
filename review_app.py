# ruff: noqa: E501  (Korean UI strings)
"""Browser screen to review the 300 cases one by one (no Excel needed).

    streamlit run review_app.py

Shows the report text next to its answer label and the reason, with the Claude pre-check result.
Press 맞음 or 수정필요; every press is saved at once (data/review.json, data/review_fixes.json).
"""

import json
import sys
from html import escape
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain.labels_ko import (  # noqa: E402
    CASE_TYPE_KO,
    DECISION_KO,
    FLAG_KO,
    GROUP_KO,
    LABEL_KO,
    STATUS_KO,
    pretty_game_id,
)
from scripts import build_cases, review_store  # noqa: E402
from scripts.precheck_cases import load_precheck, summary_for  # noqa: E402
from scripts.review_chat import chat_evidence, clock  # noqa: E402
from scripts.review_explain import URGENCY, explain_parts  # noqa: E402
from ui_ko import inject_ko_chrome  # noqa: E402

PRE_TEXT = {"일치": "정답과 일치"}
FILTERS = ["전체", "미검수", "OK", "수정필요"]
# 증거 단계(0~2)를 숫자 대신 색 배지 + 말로
EVIDENCE_BADGE = {
    2: ":green-badge[충분] DB 기록이 신고를 뒷받침",
    1: ":orange-badge[부분] 일부만 확인되거나 확인 불가",
    0: ":red-badge[모순] 기록과 맞지 않음(허위 의심)",
}
URGENCY_BADGE = {k: f":{c}-badge[{t}]" for k, (c, t) in URGENCY.items()}
CSS = """<style>
.block-container{padding-top:3rem;padding-bottom:.5rem;max-width:100%}
h4{margin:0;padding:.1rem 0 .3rem}
[data-testid="stVerticalBlock"]{gap:.5rem}
table{width:100% !important;table-layout:fixed}
table td,table th{word-break:keep-all !important;vertical-align:middle !important;height:2.6rem}
table th{text-align:center !important}
table th:first-child{width:6.5rem}
table:has(th:nth-child(3)) th:nth-child(2){width:5.5rem}
table:has(th:nth-child(3)) td:nth-child(2){text-align:center;white-space:nowrap}
table td:first-child,table th:first-child{white-space:nowrap !important}
.chatline{padding:.3rem .6rem;margin:.2rem 0;border:1px solid rgba(128,128,128,.35);border-radius:8px;font-size:.92rem}.chatline span{opacity:.65;font-size:.8rem;margin-right:.4rem}.chatline mark{background:rgba(226,75,74,.35);color:inherit;padding:0 .2rem;border-radius:4px}
.chips{margin-bottom:.6rem;display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
.chip{display:inline-block;padding:.25rem .85rem;border-radius:999px;border:1.5px solid;font-size:.9rem;line-height:1.4}
.chip.main{border-color:rgba(128,128,128,.6);font-weight:600}
.chip.ok{border-color:#2e9e5b;background:rgba(46,158,91,.15);color:#3ccf7a}
.chip.warn{border-color:#d9822b;background:rgba(217,130,43,.15);color:#f0a04b}
.chip.state{border-color:#3b82f6;background:rgba(59,130,246,.15);color:#7ab0ff}
</style>"""


def _load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


@st.cache_data
def _seeds() -> dict:
    return {s["case_id"]: s for s in _load(build_cases.SEEDS)}


def _answer_rows(case: dict) -> list[tuple[str, str]]:
    exp = case["expected"]
    if exp["status"] != "ok":
        return [("처리 상태", STATUS_KO.get(exp["status"], exp["status"]))]
    others = exp["extract.other_targets"]
    cats = ", ".join(LABEL_KO.get(c, c) for c in exp["classify.categories"])
    primary = exp["classify.primary_category"]
    return [
        ("처리 상태", STATUS_KO["ok"]),
        (
            "신고 유형",
            LABEL_KO.get(primary, primary)
            + (f" (전체: {cats})" if len(exp["classify.categories"]) > 1 else ""),
        ),
        ("게임 ID", pretty_game_id(exp["extract.game_id"])),
        (
            "신고 대상",
            exp["extract.target_user"] + (f" / 다른 대상: {', '.join(others)}" if others else ""),
        ),
        ("증거", EVIDENCE_BADGE[exp["score.evidence_score"]]),
        ("긴급도", URGENCY_BADGE[exp["score.priority"]]),
        ("특이사항", ", ".join(FLAG_KO.get(f, f) for f in exp["score.flags"]) or "-"),
    ]


def render_evidence(seed: dict) -> None:
    """Target's own chat lines that hit the claimed type's filter tokens (or the nickname flag).

    Display only: the label and the fingerprints are untouched."""
    from domain import queries

    try:
        conn = queries.connect()
        items = chat_evidence(conn, seed["scenario"])
        conn.close()
    except Exception:  # no db/game.db yet: the review itself still works
        return
    for item in items:
        if item["kind"] == "name":
            state = "**적중 기록 있음**" if item["hit"] else "**적중 기록 없음**"
            st.markdown("##### DB 근거: 닉네임 필터")
            st.markdown(
                f"`{item['nickname']}` — 닉네임 자동 필터 {state}"
                + (f" (신뢰도 {item['confidence']})" if item["hit"] else "")
                + ". 닉네임의 뜻이 아니라 이 기록으로 판단한다."
            )
            continue
        st.markdown("##### DB 근거: 대상 채팅 (필터 적중 줄만)")
        st.caption(
            f"{item['nickname']}의 발화 {item['total']}줄 중 필터 토큰 "
            f"{' '.join(item['tokens'])} 포함 {len(item['hits'])}줄"
        )
        if not item["hits"]:
            st.markdown("_적중한 줄이 없다. 이 신고는 채팅 기록으로 뒷받침되지 않는다._")
            continue
        rows = []
        for line in item["hits"]:
            message = escape(line["message"])
            for token in item["tokens"]:
                message = message.replace(escape(token), f"<mark>{escape(token)}</mark>")
            channel = "전체" if line["channel"] == "all" else "팀"
            rows.append(
                f"<div class='chatline'><span>{clock(line['t_sec'])} · {channel}</span> "
                f"<b>{escape(item['nickname'] or '')}</b> : {message}</div>"
            )
        st.markdown("".join(rows), unsafe_allow_html=True)


def main() -> None:
    try:  # the hub (hub.py) already set the page config
        st.set_page_config(page_title="케이스 검수", layout="wide")
    except st.errors.StreamlitAPIException:
        pass
    cases = _load(build_cases.CASES)
    seeds = _seeds()
    precheck = load_precheck()
    review, fixes = review_store.load_state()
    counts = review_store.progress(cases, review, fixes)

    st.sidebar.title("검수 진행")
    done = counts[review_store.OK] + counts[review_store.FIX]
    st.sidebar.progress(done / len(cases), text=f"{done} / {len(cases)} 건 처리")
    st.sidebar.write(
        f"맞음 {counts[review_store.OK]} · 수정필요 {counts[review_store.FIX]} · 미검수 {counts['미검수']}"
    )
    st.sidebar.caption(
        "결정은 누르는 즉시 저장된다. 결과 확정은 실험(Dev Run)이 모두 끝난 뒤에 한다 "
        "(도중에 바꾸면 Run끼리 비교가 거부된다)."
    )
    if st.sidebar.button("검수 결과 확정하기 (실험 끝난 뒤)"):
        st.sidebar.success(f"reviewed {review_store.apply()}건으로 반영했다.")
    wanted = st.sidebar.radio("보기", FILTERS, index=1, format_func=lambda v: DECISION_KO.get(v, v))
    groups = sorted({c["tags"][0] for c in cases})
    group = st.sidebar.selectbox(
        "그룹", ["전체", *groups], format_func=lambda g: GROUP_KO.get(g, g)
    )
    only_flagged = st.sidebar.checkbox("AI 사전점검 '확인 필요'만")

    def keep(case: dict) -> bool:
        state = review_store.decision_of(case, review, fixes) or "미검수"
        if wanted != "전체" and state != wanted:
            return False
        if group != "전체" and case["tags"][0] != group:
            return False
        return not (only_flagged and "확인 필요" not in summary_for(case, precheck.get(case["id"])))

    shown = [c for c in cases if keep(c)]
    if not shown:
        st.success("이 조건에 해당하는 케이스가 없다.")
        return
    pos = st.session_state.get("pos", 0) % len(shown)
    case = shown[pos]
    seed = seeds[case["id"]]
    state = review_store.decision_of(case, review, fixes)

    st.markdown(CSS, unsafe_allow_html=True)
    inject_ko_chrome()
    title = f"{case['id']} · {GROUP_KO.get(case['tags'][0], case['tags'][0])} · {CASE_TYPE_KO.get(case.get('case_type', ''), case.get('case_type', ''))}"
    pre = summary_for(case, precheck.get(case["id"]))
    pre_kind = "warn" if "확인 필요" in pre else "ok"
    chips = [
        f'<span class="chip main">{escape(title)} <b>{pos + 1}/{len(shown)}</b></span>',
        f'<span class="chip {pre_kind}">AI 사전점검: {escape(PRE_TEXT.get(pre, pre))}</span>',
    ]
    if state:
        chips.append(
            f'<span class="chip state">현재 상태: {escape(DECISION_KO.get(state, state))}</span>'
        )
    st.markdown(f'<div class="chips">{"".join(chips)}</div>', unsafe_allow_html=True)
    summary, detail = explain_parts(seed)
    text_col, answer_col, why_col = st.columns([5, 4, 5])
    with text_col:
        st.markdown("#### 신고문")
        text = case["input"]["report_text"]
        st.text_area(
            "신고문",
            text if text else "(빈 입력)",
            height=230,
            disabled=True,
            label_visibility="collapsed",
        )
        st.markdown(summary)
    with answer_col:
        st.markdown("#### 판정 결과")
        table = ["| 항목 | 판정 |", "|---|---|"]
        table += [f"| {k} | {v} |" for k, v in _answer_rows(case)]
        st.markdown(chr(10).join(table))
    with why_col:
        st.markdown("#### 판정 근거")
        st.markdown(detail or "_점수를 매기지 않는 케이스_")
        render_evidence(seed)

    memo_col, *buttons = st.columns([4, 1.2, 1.4, 1.2, 1, 1])
    memo = memo_col.text_input(
        "메모",
        value=(fixes.get(case["id"]) or {}).get("memo", ""),
        key=f"memo-{case['id']}",
        placeholder="메모 (수정필요일 때 이유를 적는다)",
        label_visibility="collapsed",
    )
    a, b, c, d, e = buttons

    def go(step: int) -> None:
        st.session_state["pos"] = pos + step

    if a.button("✅ 맞음", type="primary", use_container_width=True):
        review_store.record(case, review_store.OK)
        st.session_state["pos"] = pos if wanted != "전체" else pos + 1  # the list shrinks itself
        st.rerun()
    if b.button("⚠️ 수정필요", use_container_width=True):
        if not memo.strip():
            st.error("수정필요는 메모에 이유를 적어야 한다.")
        else:
            review_store.record(case, review_store.FIX, memo)
            st.session_state["pos"] = pos if wanted != "전체" else pos + 1
            st.rerun()
    if c.button("↩ 결정 취소", use_container_width=True):
        review_store.record(case, None)
        st.rerun()
    if d.button("◀ 이전", use_container_width=True):
        go(-1)
        st.rerun()
    if e.button("다음 ▶", use_container_width=True):
        go(1)
        st.rerun()


main()

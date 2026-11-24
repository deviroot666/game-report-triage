# ruff: noqa: E501  (Korean UI strings)
"""Browser screen to review the 300 cases one by one (no Excel needed).

    streamlit run review_app.py

Shows the report text next to its answer label and the reason, with the Claude pre-check result.
Press OK or 수정필요; every press is saved at once (data/review.json, data/review_fixes.json).
"""

import json
import re
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain.labels_ko import FLAG_KO, GROUP_KO, LABEL_KO, STATUS_KO  # noqa: E402
from scripts import build_cases, review_store  # noqa: E402
from scripts.precheck_cases import load_precheck, summary_for  # noqa: E402
from scripts.review_explain import URGENCY, explain_md  # noqa: E402

FILTERS = ["전체", "미검수", "OK", "수정필요"]



def _load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


@st.cache_data
def _seeds() -> dict:
    return {s["case_id"]: s for s in _load(build_cases.SEEDS)}


def _pretty_game_id(game_id: str | None) -> str:
    """M-261120-0042 -> '2026-11-20 · 42번째 경기 (M-261120-0042)'."""
    m = re.fullmatch(r"M-(\d{2})(\d{2})(\d{2})-(\d{4})", game_id or "")
    if not m:
        return game_id or "-"
    yy, mm, dd, no = m.groups()
    return f"20{yy}-{mm}-{dd} · {int(no)}번째 경기 (`{game_id}`)"


def _answer_rows(case: dict) -> list[tuple[str, str]]:
    exp = case["expected"]
    if exp["status"] != "ok":
        return [("정답 상태", STATUS_KO.get(exp["status"], exp["status"]))]
    others = exp["extract.other_targets"]
    cats = ", ".join(LABEL_KO.get(c, c) for c in exp["classify.categories"])
    primary = exp["classify.primary_category"]
    return [
        ("정답 상태", STATUS_KO["ok"]),
        ("신고 유형", f"{LABEL_KO.get(primary, primary)} (전체: {cats})"),
        ("게임 ID", _pretty_game_id(exp["extract.game_id"])),
        (
            "신고 대상",
            exp["extract.target_user"] + (f" / 다른 대상: {', '.join(others)}" if others else ""),
        ),
        ("증거 단계", str(exp["score.evidence_score"])),
        ("긴급도", URGENCY[exp["score.priority"]][1]),
        ("특이사항", ", ".join(FLAG_KO.get(f, f) for f in exp["score.flags"]) or "-"),
    ]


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
        f"OK {counts[review_store.OK]} · 수정필요 {counts[review_store.FIX]} · 미검수 {counts['미검수']}"
    )
    st.sidebar.caption(
        "결정은 누르는 즉시 저장된다. cases.jsonl 반영은 실험(Dev Run)이 모두 끝난 뒤에 한다 "
        "(도중에 바꾸면 Run끼리 비교가 거부된다)."
    )
    if st.sidebar.button("cases.jsonl에 반영 (실험 끝난 뒤)"):
        st.sidebar.success(f"reviewed {review_store.apply()}건으로 반영했다.")
    wanted = st.sidebar.radio("보기", FILTERS, index=1)
    groups = sorted({c["tags"][0] for c in cases})
    group = st.sidebar.selectbox(
        "그룹", ["전체", *groups], format_func=lambda g: GROUP_KO.get(g, g)
    )
    only_flagged = st.sidebar.checkbox("사전점검 '확인 필요'만")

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

    st.subheader(
        f"{case['id']}  ·  {GROUP_KO.get(case['tags'][0], case['tags'][0])}  ·  {case.get('case_type', '')}  ({pos + 1}/{len(shown)})"
    )
    if state:
        st.info(f"현재 상태: {state}")
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**신고문**")
        text = case["input"]["report_text"]
        st.text_area(
            "신고문",
            text if text else "(빈 입력)",
            height=360,
            disabled=True,
            label_visibility="collapsed",
        )
    with right:
        st.markdown("**정답**")
        st.markdown(chr(10).join(f"- **{k}**: {v}" for k, v in _answer_rows(case)))
        st.markdown("**정답 근거**")
        st.markdown(explain_md(seed))
        pre = summary_for(case, precheck.get(case["id"]))
        (st.warning if "확인 필요" in pre else st.success)(f"사전점검(Claude): {pre}")

    memo = st.text_input(
        "메모 (수정필요일 때 이유)",
        value=(fixes.get(case["id"]) or {}).get("memo", ""),
        key=f"memo-{case['id']}",
    )
    a, b, c, d, e = st.columns(5)

    def go(step: int) -> None:
        st.session_state["pos"] = pos + step

    if a.button("✅ OK", type="primary", use_container_width=True):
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

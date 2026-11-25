# ruff: noqa: E501  (Korean UI strings)
"""Experiment results page, written for someone who has not seen the numbers before.

Reads runs/*/summary.json. Top to bottom: the headline (first setting vs last setting), a chart of
how the scores moved, what changed at each step and whether it beat the noise, a side by side
comparison of two settings, where the model went wrong, speed and cost, then the raw tables.
"""

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from scripts import dev_matrix, run_table

ROOT = Path(__file__).resolve().parent
KEY_NAMES = [name for name, _, _ in run_table.KEY_METRICS]
KEY_OF = {name: key for name, key, _ in run_table.KEY_METRICS}
MEANING = {name: meaning for name, _, meaning in run_table.KEY_METRICS}
HEADLINE = [
    "우선순위 등급 맞히기",
    "증거 판단",
    "위험 신호 찾기",
    "허위 신고 잡아내기",
    "조작 문장에 안 속기",
]


BAND_CSS = {
    "good": "background-color: rgba(46, 160, 67, 0.38)",
    "mid": "background-color: rgba(250, 190, 40, 0.32)",
    "bad": "background-color: rgba(226, 75, 74, 0.42)",
}


def css_for(key: str, value) -> str:
    """Cell color for one value: green good, yellow in between, red poor ('' when no band)."""
    return BAND_CSS.get(run_table.grade(key, value) or "", "")


def render_legend() -> None:
    with st.expander("색깔 기준 (초록 = 좋음 / 노랑 = 보통 / 빨강 = 부족)"):
        st.dataframe(run_table.legend_rows(), hide_index=True, use_container_width=True)
        st.markdown(
            "**이 기준의 근거** — 업계에 단일 표준은 없습니다. 평가 도구의 흔한 합격선(0.5~0.8)과 "
            "신고·콘텐츠 검수 분류기가 정밀도를 높게 잡는 관행을 참고해, 이 서비스의 오류 비용을 가정해 "
            "정한 **제안값**입니다. 점수가 기준에 가까워도 노이즈(같은 설정을 다시 돌릴 때의 흔들림) 안의 "
            "차이는 의미가 작습니다."
        )
        st.markdown(
            "**지연·비용**은 실시간 채팅이 아니라 검토 큐에 쌓는 비동기 처리라 맞는 절대 기준이 없어, "
            "**기준선(dev는 Dev-00, test는 Run-01)과 비교**해서만 색을 냅니다."
        )
        st.markdown(
            "기준값은 `scripts/run_table.py`의 THRESHOLDS를 고치면 색과 이 표가 함께 바뀝니다. "
            "운영자 결정 데이터가 쌓이면 기준을 사람의 허용 범위에 맞춰 보정할 계획입니다."
        )
        st.markdown(
            "참고한 자료(검색으로 찾은 것이며 각 문서의 기본값을 직접 검증하지는 않았습니다):"
        )
        for title, url in run_table.SOURCES:
            st.markdown(f"- [{title}]({url})")


def pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.0f}%"


def final_run_states() -> list[tuple[str, str]]:
    """Run-NN configs with done / running / waiting, for the final evaluation."""
    out = []
    for path in sorted((ROOT / "configs" / "runs").glob("Run-*.yaml")):
        run_dir = ROOT / "runs" / path.stem
        if (run_dir / "summary.json").is_file():
            state = "✅ 완료"
        elif run_dir.is_dir():
            state = "⏳ 진행 중"
        else:
            state = "⌛ 대기"
        out.append((path.stem, state))
    return out


def checkbox_group(title, options, default, prefix, cols=3, labels=None):
    """A visible checkbox filter (no dropdown), so what is below simply moves down when it grows.

    Returns the checked options in their original order. 모두 선택/모두 해제 buttons included."""
    st.markdown(f"**{title}**")
    for opt in options:
        st.session_state.setdefault(f"{prefix}:{opt}", opt in default)

    def set_all(value: bool) -> None:
        for opt in options:
            st.session_state[f"{prefix}:{opt}"] = value

    left, middle, _ = st.columns([2, 2, 6])
    left.button(
        "모두 선택", key=f"{prefix}:all", on_click=set_all, args=(True,), use_container_width=True
    )
    middle.button(
        "모두 해제", key=f"{prefix}:none", on_click=set_all, args=(False,), use_container_width=True
    )
    grid = st.columns(cols)
    for i, opt in enumerate(options):
        grid[i % cols].checkbox((labels or {}).get(opt, opt), key=f"{prefix}:{opt}")
    return [opt for opt in options if st.session_state[f"{prefix}:{opt}"]]


def render_names(chain: list[dict]) -> None:
    """What each Run id means: the prefix legend and one line per Run (its full setting)."""
    with st.expander("Run 이름이 무슨 뜻인가요?", expanded=True):
        for prefix, meaning in run_table.PREFIX_HELP:
            st.markdown(f"- **{prefix}숫자**: {meaning}")
        st.dataframe(
            [
                {"Run": r["run"], "이 Run의 설정": run_table.label(r).split(" ", 1)[1].strip("()")}
                for r in chain
            ],
            hide_index=True,
            use_container_width=True,
        )
        st.caption(
            "설정은 위에서부터 누적입니다. 한 줄 아래 Run은 바로 윗줄 설정에 한 가지를 더한 것입니다."
        )


def render_headline(chain: list[dict], runs: list[dict]) -> None:
    first, last = chain[0], chain[-1]
    st.subheader("한눈에 보기")
    st.caption(
        f"처음 설정(**{first['run']}**)에서 마지막 설정(**{last['run']}**)까지 {len(chain) - 1}번 바꾼 결과입니다."
    )
    cols = st.columns(len(HEADLINE))
    for col, name in zip(cols, HEADLINE, strict=True):
        key = KEY_OF[name]
        a, b = first["flat"].get(key), last["flat"].get(key)
        delta = None if a is None or b is None else f"{(b - a) * 100:+.0f}%p"
        col.metric(name, pct(b), delta, help=MEANING[name])
    spread = run_table.noise(runs, KEY_OF["우선순위 등급 맞히기"], first["run"])
    if spread is None:
        st.caption("같은 설정을 다시 돌린 노이즈는 아직 재지 못했습니다.")
    else:
        st.caption(
            f"참고: 같은 설정을 다시 돌려도 점수가 약 ±{spread * 100:.0f}%p 흔들립니다. 이보다 작은 변화는 우연일 수 있습니다."
        )


def render_trend(chain: list[dict]) -> None:
    st.subheader("점수가 어떻게 달라졌나")
    picked = checkbox_group(
        "보고 싶은 항목 (체크하면 그래프에 나타납니다)", KEY_NAMES, HEADLINE[:3], "trend", cols=3
    )
    if not picked:
        st.info("항목을 하나 이상 고르세요.")
        return
    rows = [
        {
            "Run": r["run"],
            "설정": run_table.label(r).split(" ", 1)[1].strip("()"),
            "항목": name,
            "점수(%)": r["flat"].get(KEY_OF[name]) * 100,
        }
        for r in chain
        for name in picked
        if r["flat"].get(KEY_OF[name]) is not None
    ]
    order = [r["run"] for r in chain]
    chart = (
        alt.Chart(pd.DataFrame(rows))
        .mark_line(point=True)
        .encode(
            x=alt.X("Run:N", sort=order, title="설정을 바꾼 순서"),
            y=alt.Y("점수(%):Q", scale=alt.Scale(domain=[0, 100])),
            color=alt.Color("항목:N", legend=alt.Legend(orient="bottom")),
            tooltip=["Run", "설정", "항목", alt.Tooltip("점수(%):Q", format=".0f")],
        )
        .properties(height=320)
    )
    st.altair_chart(chart, use_container_width=True)


def render_steps(chain: list[dict], runs: list[dict]) -> None:
    st.subheader("단계마다 무엇을 바꿨고, 나아졌나")
    name = st.radio(
        "어느 항목으로 판단할까요",
        KEY_NAMES,
        index=KEY_NAMES.index("우선순위 등급 맞히기"),
        key="steps_pick",
        horizontal=True,
    )
    st.caption(MEANING[name])
    key = KEY_OF[name]
    spread = run_table.noise(runs, key, chain[0]["run"])
    rows = run_table.steps(chain, key, spread)
    table = pd.DataFrame(
        [
            {
                "Run": r["run"],
                "바꾼 것": r["what"],
                "점수": pct(r["value"]),
                "이전보다": "-" if r["delta"] is None else f"{r['delta'] * 100:+.0f}%p",
                "판단": r["verdict"],
            }
            for r in rows
        ]
    )
    colors = pd.DataFrame("", index=table.index, columns=table.columns)
    colors["점수"] = [css_for(key, r["value"]) for r in rows]
    st.dataframe(
        table.style.apply(lambda _: colors, axis=None), hide_index=True, use_container_width=True
    )
    st.caption("점수 칸 색: 초록 = 좋음, 노랑 = 보통, 빨강 = 부족 (기준은 아래 표)")
    render_legend()


def render_compare(chain: list[dict]) -> None:
    st.subheader("두 설정을 나란히 비교")
    ids = [r["run"] for r in chain]
    names = {r["run"]: run_table.label(r) for r in chain}
    chosen = checkbox_group(
        "비교할 설정 (원하는 만큼 체크하세요)",
        ids,
        [ids[0], ids[-1]],
        "cmp",
        cols=1,
        labels=names,
    )
    if not chosen:
        st.info("설정을 하나 이상 체크하세요.")
        return
    by_id = {r["run"]: r for r in chain}
    rows = [
        {"항목": name, "설정": run_id, "점수(%)": by_id[run_id]["flat"].get(KEY_OF[name], 0) * 100}
        for name in KEY_NAMES
        for run_id in chosen
        if by_id[run_id]["flat"].get(KEY_OF[name]) is not None
    ]
    chart = (
        alt.Chart(pd.DataFrame(rows))
        .mark_bar()
        .encode(
            y=alt.Y("항목:N", sort=KEY_NAMES, title=None),
            x=alt.X("점수(%):Q", scale=alt.Scale(domain=[0, 100])),
            yOffset="설정:N",
            color=alt.Color("설정:N", legend=alt.Legend(orient="bottom")),
            tooltip=["항목", "설정", alt.Tooltip("점수(%):Q", format=".0f")],
        )
        .properties(height=380)
    )
    st.altair_chart(chart, use_container_width=True)


def render_failures(chain: list[dict]) -> None:
    st.subheader("어디서 틀렸나")
    pick = st.radio(
        "어느 설정의 실패를 볼까요",
        [r["run"] for r in chain],
        index=len(chain) - 1,
        key="fail_pick",
        horizontal=True,
    )
    st.caption(run_table.label(next(r for r in chain if r["run"] == pick)))
    run = next(r for r in chain if r["run"] == pick)
    failures = run["summary"].get("failures") or {}
    if not failures:
        st.success("기록된 실패가 없습니다.")
        return
    rows = [{"유형": run_table.FAILURE_KO.get(k, k), "건수": v} for k, v in failures.items()]
    chart = (
        alt.Chart(pd.DataFrame(rows))
        .mark_bar()
        .encode(
            y=alt.Y("유형:N", sort="-x", title=None),
            x=alt.X("건수:Q"),
            tooltip=["유형", "건수"],
        )
        .properties(height=max(120, 40 * len(rows)))
    )
    st.altair_chart(chart, use_container_width=True)
    st.caption("건수는 틀린 항목의 수입니다(한 신고에서 여러 항목이 틀릴 수 있습니다).")


def render_speed_cost(chain: list[dict]) -> None:
    st.subheader("속도와 비용")
    cols = st.columns(len(run_table.SPEED_COST))
    for col, (label, key) in zip(cols, run_table.SPEED_COST, strict=True):
        rows = [
            {"Run": r["run"], label: r["flat"].get(key)}
            for r in chain
            if r["flat"].get(key) is not None
        ]
        if not rows:
            continue
        col.markdown(f"**{label}**")
        col.altair_chart(
            alt.Chart(pd.DataFrame(rows))
            .mark_bar()
            .encode(
                x=alt.X("Run:N", sort=[r["run"] for r in chain]),
                y=alt.Y(f"{label}:Q"),
                tooltip=["Run", alt.Tooltip(f"{label}:Q", format=".3f")],
            )
            .properties(height=200),
            use_container_width=True,
        )
    st.caption(
        "비용은 API 정가로 환산한 참고값입니다. 실제로는 구독 한도에서 차감되어 청구되지 않습니다."
    )


def render_progress(split: str) -> None:
    st.subheader("진행 상태")
    states = final_run_states() if split == "test" else dev_matrix.status()
    st.dataframe(
        [{"Run": rid, "상태": state} for rid, state in states],
        hide_index=True,
        use_container_width=True,
    )


def render_raw(runs: list[dict]) -> None:
    with st.expander("전문가용: 원본 표와 요약 JSON"):
        render_legend()
        names = {r["run"]: run_table.label(r) for r in runs}
        rows = [
            {
                "Run": r["run"],
                "변경": r["changed"] or "(baseline)",
                **{name: r["flat"].get(key) for name, key, _ in run_table.COLUMNS},
            }
            for r in runs
        ]
        table = pd.DataFrame(rows)
        colors = pd.DataFrame("", index=table.index, columns=table.columns)
        for name, key, _ in run_table.COLUMNS:
            colors[name] = [css_for(key, v) for v in table[name].tolist()]
        formats = {
            name: (lambda v: "-" if pd.isna(v) else f"{v * 100:.0f}%") if pct else None
            for name, _, pct in run_table.COLUMNS
        }
        formats["지연(초)"] = lambda v: "-" if pd.isna(v) else f"{v:.1f}"
        formats["비용($)"] = lambda v: "-" if pd.isna(v) else f"{v:.3f}"
        # speed and cost are read against the baseline (cost per case, so repeats do not skew it)
        by_id = {r["run"]: r for r in runs}

        def relative(run: dict, key: str) -> str:
            base = by_id.get(run_table.baseline_id(run["run"]))
            if base is None or base["run"] == run["run"]:
                return ""
            level = run_table.grade_relative(run["flat"].get(key), base["flat"].get(key))
            return BAND_CSS.get(level or "", "")

        colors["지연(초)"] = [relative(r, run_table.LATENCY_KEY) for r in runs]
        colors["비용($)"] = [relative(r, run_table.COST_PER_CASE_KEY) for r in runs]
        styled = table.style.apply(lambda _: colors, axis=None).format(
            {k: v for k, v in formats.items() if v is not None}
        )
        st.dataframe(styled, use_container_width=True, hide_index=True)
        st.caption(
            "색: 초록 = 좋음, 노랑 = 보통, 빨강 = 부족. 지연·비용 색은 기준선(dev는 Dev-00, test는 Run-01) 대비이며 기준선 자체는 색이 없습니다."
        )
        st.dataframe(run_table.failures(runs), use_container_width=True, hide_index=True)
        pick = st.selectbox(
            "자세히 볼 Run",
            [r["run"] for r in runs],
            key="raw_pick",
            format_func=names.get,
        )
        st.json(next(r for r in runs if r["run"] == pick)["summary"], expanded=False)


def main() -> None:
    st.title("실험 결과")
    st.write(
        "설정을 **한 번에 하나씩** 바꿔 가며 점수가 어떻게 달라지는지 보여줍니다. "
        "위에서부터 차례로 보면 됩니다."
    )
    runs = run_table.load_runs()
    if not runs:
        st.info("끝난 Run이 아직 없다.")
        render_progress("dev")
        return
    has_test = any(run_table.split_of(r["run"]) == "test" for r in runs)
    options = ["최종 평가 (test 240건)", "튜닝 과정 (dev 60건)"]
    choice = st.radio("무엇을 볼까요", options, index=0 if has_test else 1, horizontal=True)
    split = "test" if choice == options[0] else "dev"
    pool = [r for r in runs if run_table.split_of(r["run"]) == split]
    if split == "dev":
        st.caption(
            "dev는 설정을 고르려고 연습한 결과입니다. 최종 점수로 쓰지 않습니다. 1건 차이는 약 1.7%p입니다."
        )
    else:
        st.caption(
            "test는 설정을 다 고른 뒤 한 번 재는 시험입니다. 같은 baseline을 2번 돌려 노이즈를 쟀습니다."
        )
    if not pool:
        st.info("이 구분의 Run이 아직 끝나지 않았습니다.")
        render_progress(split)
        return
    ids = [r["run"] for r in pool]
    names = {r["run"]: run_table.label(r) for r in runs}
    # Final candidate: Stk-06 (dev) / Run-08 (test, Haiku). Run-09 (Sonnet score) is only a cost comparison.
    default_last = next((i for i in ("Stk-06", "Run-08") if i in ids), ids[-1])
    last = st.radio(
        "어디까지의 변화를 볼까요 (마지막 설정)",
        ids,
        index=ids.index(default_last),
        horizontal=True,
    )
    st.caption(names[last])
    chain = run_table.lineage(runs, last)
    if len(chain) < 2:
        st.info(f"{last}는 비교할 이전 설정이 없는 기준선입니다. 첫 점수만 보여줍니다.")
    render_names(chain)
    render_headline(chain, runs)
    render_trend(chain)
    render_steps(chain, runs)
    render_compare(chain)
    render_failures(chain)
    render_speed_cost(chain)
    render_progress(split)
    with st.expander("용어 설명"):
        for term, meaning in run_table.GLOSSARY:
            st.markdown(f"- **{term}**: {meaning}")
    render_raw(runs)


main()

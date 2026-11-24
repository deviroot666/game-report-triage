# ruff: noqa: E501  (Korean UI strings)
"""Experiment results page: every finished Run side by side, plus what is still to run."""

import streamlit as st

from scripts import dev_matrix, run_table


def main() -> None:
    st.title("실험 결과")
    st.caption(
        "dev 60건에서 한 번에 한 변수만 바꾼 Run들. 1건 차이는 약 1.7%p이고 반복이 1회라 작은 차이는 노이즈일 수 있다."
    )
    runs = run_table.load_runs()
    if not runs:
        st.info("끝난 Run이 아직 없다.")
    else:
        st.subheader("지표 비교")
        st.dataframe(run_table.table(runs), use_container_width=True, hide_index=True)
        st.subheader("실패 유형 (건수)")
        st.dataframe(run_table.failures(runs), use_container_width=True, hide_index=True)
        pick = st.selectbox("자세히 볼 Run", [r["run"] for r in runs])
        chosen = next(r for r in runs if r["run"] == pick)
        st.json(chosen["summary"], expanded=False)
    st.subheader("진행 상태")
    states = dev_matrix.status()
    st.dataframe(
        [{"Run": run_id, "상태": state} for run_id, state in states],
        use_container_width=True,
        hide_index=True,
    )
    st.caption("실제 모델을 쓰는 Run은 터미널에서 `python scripts\dev_matrix.py run`으로 돌린다.")


main()

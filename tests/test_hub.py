import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from scripts import run_table

ROOT = Path(__file__).resolve().parent.parent


def fake_run(runs, run_id, changed, accuracy):
    d = runs / run_id
    d.mkdir(parents=True)
    summary = {
        "primary": {"extraction": {"mean": accuracy}},
        "metrics": {"latency": {"mean_s": {"mean": 38.12}}, "cost": {"total_usd": {"mean": 0.245}}},
        "failures": {"evidence_off_by_n": 3},
    }
    (d / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    cfg = (
        f"run_id: {run_id}\nchanged: {changed}\n"
        if changed
        else f"run_id: {run_id}\nchanged: null\n"
    )
    (d / "config.yaml").write_text(cfg, encoding="utf-8")


def test_run_table_flattens_summaries_and_formats_numbers(tmp_path):
    runs = tmp_path / "runs"
    fake_run(runs, "Dev-00", None, 0.97)
    fake_run(runs, "Dev-03", "rubric", 1.0)
    (runs / "Dev-09").mkdir()  # a Run without summary.json is not finished
    loaded = run_table.load_runs(runs)
    assert [r["run"] for r in loaded] == ["Dev-00", "Dev-03"]
    rows = run_table.table(loaded)
    assert rows[0]["변경"] == "(baseline)" and rows[1]["변경"] == "rubric"
    assert rows[0]["추출"] == "97%" and rows[1]["추출"] == "100%"
    assert rows[0]["지연(초)"] == "38.1" and rows[0]["비용($)"] == "0.245"
    assert rows[0]["분류"] == "-"  # missing metrics show a dash, never 0
    assert run_table.failures(loaded)[0] == {"Run": "Dev-00", "evidence_off_by_n": 3}


def test_the_hub_has_three_pages_and_starts_on_the_review_screen(monkeypatch):
    monkeypatch.setenv("TRIAGE_FAKE_LLM", "1")
    app = AppTest.from_file(str(ROOT / "hub.py"), default_timeout=60).run()
    assert not app.exception
    assert any("검수 진행" in t.value for t in app.sidebar.title)  # default page = review
    assert any("Fake" in c.value for c in app.sidebar.caption)


def test_the_results_page_renders_the_real_runs_and_the_status_table():
    app = AppTest.from_file(str(ROOT / "results_app.py"), default_timeout=30).run()
    assert not app.exception
    assert any("실험 결과" in t.value for t in app.title)
    assert len(app.dataframe) >= 1


def test_results_filters_are_checkboxes_and_clear_all_shows_a_hint():
    app = AppTest.from_file(str(ROOT / "results_app.py"), default_timeout=30).run()
    assert not app.exception
    keys = {c.key for c in app.checkbox}
    assert any(k.startswith("trend:") for k in keys) and any(k.startswith("cmp:") for k in keys)
    assert not app.multiselect  # the filters are checkboxes, not a dropdown list
    next(b for b in app.button if b.key == "trend:none").click()
    app.run()
    assert not app.exception
    assert any("하나 이상" in i.value for i in app.info)

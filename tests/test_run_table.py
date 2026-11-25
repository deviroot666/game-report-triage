from scripts import run_table


def run(run_id, parent, **flat):
    return {
        "run": run_id,
        "parent": parent,
        "changed": "x",
        "description": f"{run_id} change",
        "flat": flat,
        "summary": {},
    }


KEY = "primary.risk_flags.mean"


def test_lineage_follows_parents_oldest_first_and_stops_on_a_cycle():
    runs = [run("C", "B"), run("A", None), run("B", "A"), run("X", None)]
    assert [r["run"] for r in run_table.lineage(runs, "C")] == ["A", "B", "C"]
    assert [r["run"] for r in run_table.lineage(runs, "A")] == ["A"]
    looped = [run("A", "B"), run("B", "A")]
    assert len(run_table.lineage(looped, "A")) == 2


def test_split_of_separates_the_final_runs_from_tuning_runs():
    assert run_table.split_of("Run-03") == "test"
    assert run_table.split_of("Stk-04") == "dev" and run_table.split_of("Dev-00b") == "dev"


def test_noise_uses_the_baseline_std_or_the_dev_pair_gap_or_nothing():
    with_std = run("Run-01", None, **{KEY: 0.5, "primary.risk_flags.std": 0.04})
    assert run_table.noise([with_std], KEY, "Run-01") == 0.04
    pair = [run("Dev-00", None, **{KEY: 0.70}), run("Dev-00b", None, **{KEY: 0.65})]
    assert abs(run_table.noise(pair, KEY, "Dev-00") - 0.05) < 1e-9
    assert run_table.noise([run("Run-01", None, **{KEY: 0.5})], KEY, "Run-01") is None


def test_verdict_reads_a_change_against_the_noise():
    assert run_table.verdict(0.02, 0.05).startswith("⚪")
    assert run_table.verdict(0.2, 0.05).startswith("🟢")
    assert run_table.verdict(-0.2, 0.05).startswith("🔴")
    assert "못 쟀음" in run_table.verdict(0.2, None)
    assert run_table.verdict(None, 0.05) == "-"


def test_steps_gives_one_row_per_run_with_the_change_and_a_verdict():
    chain = [
        run("A", None, **{KEY: 0.4}),
        run("B", "A", **{KEY: 0.43}),
        run("C", "B", **{KEY: 0.9}),
    ]
    rows = run_table.steps(chain, KEY, 0.05)
    assert [r["verdict"][0] for r in rows] == ["기", "⚪", "🟢"]
    assert rows[0]["delta"] is None and abs(rows[2]["delta"] - 0.47) < 1e-9
    assert rows[1]["what"] == "B change"


def test_every_friendly_metric_points_at_a_real_summary_key():
    flat_keys = {key for _, key, _ in run_table.COLUMNS}
    for _, key, _ in run_table.KEY_METRICS:
        assert key in flat_keys or key.endswith(".mean"), key

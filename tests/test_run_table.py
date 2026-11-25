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


def cfg(**variant):
    return {"prompt_variant": variant, "models": {"score": "haiku", "classify": "haiku"}}


def test_label_explains_each_run_in_plain_korean():
    base = {"run": "Dev-00", "config": cfg(fewshot=0, rubric="v1"), "description": "dev baseline"}
    again = {
        "run": "Dev-00b",
        "config": cfg(),
        "description": "Dev-00과 같은 설정을 한 번 더(노이즈 측정)",
    }
    assert run_table.label(base) == "Dev-00 (기준선)"
    assert "노이즈 측정" in run_table.label(again)
    stacked = {
        "run": "Stk-03",
        "config": cfg(fewshot=3, rubric="v2", reminder=True, chain="merged"),
    }
    text = run_table.label(stacked)
    assert text.startswith("Stk-03 (") and "예시 3건 제공" in text and "끝에 규칙 다시 강조" in text
    assert "분류+추출을 한 번에" in text and "채점 기준표(v2)" in text


def test_label_names_model_and_lookup_changes():
    sonnet = {
        "run": "Run-09",
        "config": {"prompt_variant": {"lookup": "days90"}, "models": {"score": "sonnet"}},
    }
    text = run_table.label(sonnet)
    assert "신고 이력 90일 조회" in text and "채점만 Sonnet" in text
    allson = {
        "run": "X",
        "config": {"models": dict.fromkeys(("classify", "extract", "lookup", "score"), "sonnet")},
    }
    assert "모든 단계 Sonnet" in run_table.label(allson)


def test_prefix_help_covers_every_run_family():
    assert [p for p, _ in run_table.PREFIX_HELP] == ["Dev-", "Stk-", "Run-"]


def test_grade_bands_for_higher_and_lower_is_better_metrics():
    acc = "metrics.tasks.scoring.priority.exact_rate.mean"  # good >= 0.80, bad < 0.60
    assert run_table.grade(acc, 0.80) == "good" and run_table.grade(acc, 0.79) == "mid"
    assert run_table.grade(acc, 0.60) == "mid" and run_table.grade(acc, 0.59) == "bad"
    lat = "metrics.latency.mean_s.mean"  # good <= 30, bad > 45
    assert run_table.grade(lat, 30) == "good" and run_table.grade(lat, 31) == "mid"
    assert run_table.grade(lat, 45) == "mid" and run_table.grade(lat, 46) == "bad"
    assert run_table.grade(acc, None) is None and run_table.grade("unknown.key", 1) is None


def test_cost_total_is_graded_per_case():
    assert run_table.grade(run_table.COST_TOTAL_KEY, 0.003) == "good"
    assert run_table.grade(run_table.COST_TOTAL_KEY, 0.02) == "bad"


def test_every_table_column_has_a_band_and_the_legend_lists_them_all():
    keys = {key for _, key, _ in run_table.COLUMNS}
    missing = {k for k in keys if k != run_table.COST_TOTAL_KEY} - set(run_table.THRESHOLDS)
    assert not missing, missing
    rows = run_table.legend_rows()
    assert len(rows) == len(run_table.THRESHOLDS)
    first = next(r for r in rows if r["항목"] == "등급 정확")
    assert first["🟢 초록(좋음)"] == "80% 이상" and first["🔴 빨강(부족)"] == "60% 미만"

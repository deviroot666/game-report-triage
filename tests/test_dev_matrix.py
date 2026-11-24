import json
import shutil
from pathlib import Path

import yaml
from triage_core import cli
from triage_core.eval.runlog import change_groups

from scripts import dev_matrix

ROOT = Path(__file__).resolve().parent.parent


def load(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def planned(tmp_path):
    configs = tmp_path / "configs"
    configs.mkdir()
    shutil.copy(ROOT / "configs" / "runs" / "Run-01.yaml", configs / "Run-01.yaml")
    dev_matrix.plan(configs)
    return configs


def test_plan_writes_the_baseline_and_every_experiment(tmp_path):
    configs = planned(tmp_path)
    names = sorted(p.stem for p in configs.glob("*.yaml") if not p.stem.startswith("Run-"))
    assert names == sorted(dev_matrix.run_ids())
    base = load(configs / "Dev-00.yaml")
    assert base["dataset"] == {"split": "dev"} and base["parent"] is None
    assert base["repeats"] == 1 and base["concurrency"] == dev_matrix.DEV_CONCURRENCY


def test_every_experiment_changes_exactly_one_variable_group_against_the_baseline(tmp_path):
    configs = planned(tmp_path)
    base = load(configs / "Dev-00.yaml")
    seen = set()
    for run_id, _, _ in dev_matrix.EXPERIMENTS:
        config = load(configs / f"{run_id}.yaml")
        groups = change_groups(base, config)
        assert len(groups) == 1, (run_id, groups)
        assert config["parent"] == "Dev-00" and config["dataset"] == {"split": "dev"}
        seen.add(groups[0])
    assert {
        "prompt_variant.fewshot",
        "prompt_variant.rubric",
        "prompt_variant.cot",
        "prompt_variant.context",
        "prompt_variant.reminder",
        "prompt_variant.structured_mode",
        "prompt_variant.chain",
        "models",
    } <= seen


def test_baseline_is_run_01_settings_on_the_dev_split(tmp_path):
    configs = planned(tmp_path)
    run01, base = load(configs / "Run-01.yaml"), load(configs / "Dev-00.yaml")
    for key in ("models", "params", "prompt_variant", "prompt_version"):
        assert base[key] == run01[key], key
    assert run01["dataset"] == {"split": "test"}  # the final comparison stays on test


def test_plan_keeps_existing_configs_unless_forced(tmp_path):
    configs = planned(tmp_path)
    edited = configs / "Dev-03.yaml"
    edited.write_text(edited.read_text(encoding="utf-8") + "# mine\n", encoding="utf-8")
    assert dev_matrix.plan(configs) == []
    assert "# mine" in edited.read_text(encoding="utf-8")
    assert len(dev_matrix.plan(configs, force=True)) == len(dev_matrix.run_ids())


def test_status_follows_the_summary_files(tmp_path):
    configs, runs = planned(tmp_path), tmp_path / "runs"
    (runs / "Dev-00").mkdir(parents=True)
    (runs / "Dev-00" / "summary.json").write_text("{}", encoding="utf-8")
    states = dict(dev_matrix.status(configs, runs))
    assert states["Dev-00"] == "done" and states["Dev-01"] == "todo"
    assert dict(dev_matrix.status(tmp_path / "none", runs))["Dev-02"].startswith("no config")


def test_committed_dev_configs_match_the_plan(tmp_path):
    configs = planned(tmp_path)
    for run_id in dev_matrix.run_ids():
        committed = load(ROOT / "configs" / "runs" / f"{run_id}.yaml")
        assert committed == load(configs / f"{run_id}.yaml"), run_id


def test_dev_runs_work_in_fake_mode_for_both_chain_shapes(project_dir):
    for run_id in ("Dev-00", "Dev-10"):
        code = cli.eval_main(["run", f"configs/runs/{run_id}.yaml", "--limit", "3"])
        assert code == 0, run_id
        path = project_dir / "runs" / run_id / "results.jsonl"
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        assert len(rows) == 3 and all(r["split"] == "dev" for r in rows if "split" in r)
        for row in rows:
            ctx = row["predicted"].get("ctx") or {}
            assert "classify" in ctx and "extract" in ctx  # merged still fills both


def test_stacked_runs_each_add_one_variable_to_the_previous_run(tmp_path):
    configs = planned(tmp_path)
    for run_id, parent, _, _ in dev_matrix.STACK:
        config, parent_config = load(configs / f"{run_id}.yaml"), load(configs / f"{parent}.yaml")
        assert config["parent"] == parent
        assert len(change_groups(parent_config, config)) == 1, run_id
    final = load(configs / "Stk-04.yaml")["prompt_variant"]
    assert (final["fewshot"], final["rubric"], final["reminder"], final["chain"]) == (
        3,
        "v3",
        True,
        "merged",
    )


def test_the_noise_run_is_the_baseline_repeated(tmp_path):
    configs = planned(tmp_path)
    base, again = load(configs / "Dev-00.yaml"), load(configs / "Dev-00b.yaml")
    assert change_groups(base, again) == []
    assert again["run_id"] == "Dev-00b" and again["parent"] is None

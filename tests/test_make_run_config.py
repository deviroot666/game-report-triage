import shutil
from pathlib import Path

import pytest
import yaml
from triage_core.eval.runlog import change_groups

from scripts import make_run_config as mk

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def configs(tmp_path):
    shutil.copy(ROOT / "configs" / "runs" / "Run-01.yaml", tmp_path / "Run-01.yaml")
    return tmp_path


def load(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def test_one_prompt_variant_change_matches_the_planned_run_02(configs):
    path, config = mk.make("Run-02", "Run-01", ["prompt_variant.fewshot=3"], configs_dir=configs)
    saved = load(path)
    assert saved == config
    assert (saved["run_id"], saved["parent"], saved["changed"]) == ("Run-02", "Run-01", "fewshot")
    assert saved["prompt_variant"]["fewshot"] == 3 and saved["prompt_variant"]["rubric"] == "v1"
    assert change_groups(load(configs / "Run-01.yaml"), saved) == ["prompt_variant.fewshot"]
    assert "fewshot" in saved["description"] and "0 -> 3" in saved["description"]
    assert saved["repeats"] == 2 and saved["dataset"] == {"split": "test"}  # everything else kept


def test_yaml_values_keep_their_types(configs):
    _, cot = mk.make("Run-04", "Run-01", ["prompt_variant.cot=true"], configs_dir=configs)
    assert cot["prompt_variant"]["cot"] is True
    _, rubric = mk.make("Run-03", "Run-01", ["prompt_variant.rubric=v2"], configs_dir=configs)
    assert rubric["prompt_variant"]["rubric"] == "v2" and rubric["changed"] == "rubric"
    _, context = mk.make(
        "Run-05", "Run-01", ["prompt_variant.context=selected"], configs_dir=configs
    )
    assert context["prompt_variant"]["context"] == "selected"


def test_a_model_change_is_one_group_even_for_every_step(configs):
    _, one = mk.make("Run-06", "Run-01", ["models.score=sonnet"], configs_dir=configs)
    assert one["models"]["score"] == "sonnet" and one["models"]["extract"] == "haiku"
    assert one["changed"] == "models"
    _, every = mk.make("Run-07", "Run-01", ["models.*=sonnet"], configs_dir=configs)
    assert set(every["models"].values()) == {"sonnet"} and every["changed"] == "models"


def test_two_groups_are_refused_unless_allowed(configs):
    sets = ["prompt_variant.fewshot=3", "prompt_variant.rubric=v2"]
    with pytest.raises(mk.MakeConfigError, match="2 variable groups"):
        mk.make("Run-02", "Run-01", sets, configs_dir=configs)
    assert not (configs / "Run-02.yaml").exists()
    _, config = mk.make("Run-02", "Run-01", sets, configs_dir=configs, allow_multi=True)
    assert config["prompt_variant"]["fewshot"] == 3 and config["prompt_variant"]["rubric"] == "v2"


def test_two_leaves_of_one_group_count_once(configs):
    _, config = mk.make(
        "Run-02", "Run-01", ["models.score=sonnet", "models.extract=sonnet"], configs_dir=configs
    )
    assert config["changed"] == "models"


def test_typos_and_no_ops_are_refused(configs):
    for bad, message in [
        (["prompt_variant.fewshots=3"], "unknown path"),
        (["promptvariant.fewshot=3"], "unknown path"),
        (["models.scorer=sonnet"], "unknown path"),
        (["prompt_variant.fewshot=0"], "identical to the parent"),
        (["fewshot"], "path=value"),
        ([], "nothing to change"),
    ]:
        with pytest.raises(mk.MakeConfigError, match=message):
            mk.make("Run-09", "Run-01", bad, configs_dir=configs)
    assert not (configs / "Run-09.yaml").exists()


def test_existing_target_and_missing_parent(configs):
    mk.make("Run-02", "Run-01", ["prompt_variant.fewshot=3"], configs_dir=configs)
    with pytest.raises(mk.MakeConfigError, match="already exists"):
        mk.make("Run-02", "Run-01", ["prompt_variant.fewshot=1"], configs_dir=configs)
    _, forced = mk.make(
        "Run-02", "Run-01", ["prompt_variant.fewshot=1"], configs_dir=configs, force=True
    )
    assert forced["prompt_variant"]["fewshot"] == 1
    with pytest.raises(mk.MakeConfigError, match="parent config not found"):
        mk.make("Run-03", "Run-99", ["prompt_variant.fewshot=3"], configs_dir=configs)


def test_chaining_from_an_adopted_run_keeps_earlier_changes(configs):
    mk.make("Run-02", "Run-01", ["prompt_variant.fewshot=3"], configs_dir=configs)
    _, third = mk.make("Run-03", "Run-02", ["prompt_variant.rubric=v2"], configs_dir=configs)
    assert third["prompt_variant"]["fewshot"] == 3 and third["parent"] == "Run-02"
    assert change_groups(load(configs / "Run-02.yaml"), third) == ["prompt_variant.rubric"]


def test_generated_config_passes_the_check_triage_eval_applies(configs):
    """The file is what `triage-eval run` reads: the parent check there must accept it."""
    path, config = mk.make("Run-02", "Run-01", ["prompt_variant.fewshot=3"], configs_dir=configs)
    parent = load(configs / "Run-01.yaml")
    from triage_core.eval.runlog import check_one_variable

    actual, warnings = check_one_variable(parent, load(path))
    assert actual == ["prompt_variant.fewshot"] and warnings == []
    assert config["changed"] == "fewshot"


def test_cli_prints_the_result_and_exit_codes(configs, monkeypatch, capsys):
    monkeypatch.setattr(mk, "CONFIGS", configs)
    monkeypatch.setattr(mk, "make", _bound_make(configs))
    assert mk.main(["Run-02", "--parent", "Run-01", "--set", "prompt_variant.fewshot=3"]) == 0
    out = capsys.readouterr().out
    assert "wrote" in out and "changed: fewshot" in out
    assert mk.main(["Run-03", "--parent", "Run-01", "--set", "bogus.path=1"]) == 2
    assert "unknown path" in capsys.readouterr().err


def _bound_make(configs):
    real = mk.make

    def make(run_id, parent_id, sets, **kwargs):
        return real(run_id, parent_id, sets, configs_dir=configs, **kwargs)

    return make

import json
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from triage_core import cli
from triage_core.api import create_project_app
from triage_core.llm.client import FakeLLMClient
from triage_core.pipeline import build_request
from triage_core.project import load_project

from domain.chain import build_chain

ROOT = Path(__file__).resolve().parent.parent
RUN_VARS = {"fewshot": 0, "cot": False, "rubric": "v1", "context": "full", "reminder": False}


@pytest.fixture
def project_dir(tmp_path, monkeypatch):
    """The repo's config files as the current directory, in fake mode (no API calls)."""
    root = tmp_path / "game"
    root.mkdir()
    for name in ("triage.yaml", "eval_spec.yaml", "models.yaml", "pricing.yaml"):
        shutil.copy(ROOT / name, root / name)
    shutil.copytree(ROOT / "configs", root / "configs")
    shutil.copytree(ROOT / "data", root / "data")
    monkeypatch.chdir(root)
    monkeypatch.setenv("TRIAGE_FAKE_LLM", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    yield root
    sys.path[:] = [p for p in sys.path if p != str(root.resolve())]


def test_triage_yaml_loads_the_chain_and_domain_metrics(project_dir):
    project = load_project()
    assert project.name == "game-report-triage" and project.dataset_version == "eval-v1"
    assert project.chain_factory is build_chain
    assert project.custom_metrics.__module__ == "domain.metrics"
    assert project.default_run_vars["context"] == "selected"
    assert project.dataset == project_dir.resolve() / "data" / "cases.jsonl"


def test_run_01_is_a_baseline_with_the_planned_settings():
    import yaml

    config = yaml.safe_load((ROOT / "configs" / "runs" / "Run-01.yaml").read_text(encoding="utf-8"))
    assert config["parent"] is None and config["repeats"] == 2
    assert set(config["models"].values()) == {"haiku"}
    assert set(config["models"]) == {"classify", "extract", "lookup", "score"}
    variant = config["prompt_variant"]
    assert (variant["fewshot"], variant["cot"], variant["rubric"], variant["context"]) == (
        0,
        False,
        "v1",
        "full",
    )
    assert config["params"]["max_tokens"] == {
        "classify": 300,
        "extract": 500,
        "lookup": 800,
        "score": 1200,
    }


def test_test_split_needs_reviewed_labels(project_dir, capsys):
    assert cli.eval_main(["run", "configs/runs/Run-01.yaml", "--limit", "2"]) == 2
    err = capsys.readouterr().err
    assert "unreviewed" in err and "allow_unreviewed" in err
    assert not (project_dir / "runs" / "Run-01").exists()


def test_fake_mode_run_and_report_work_end_to_end(project_dir, capsys):
    argv = ["run", "configs/runs/Run-01.yaml", "--limit", "3", "--allow-unreviewed"]
    assert cli.eval_main(argv) == 0
    out = capsys.readouterr().out
    assert "Run Run-01: 3 cases x 2 repeat(s)" in out and "debug run" in out
    run_dir = project_dir / "runs" / "Run-01"
    assert sorted(p.name for p in run_dir.iterdir()) == [
        "config.yaml",
        "results.jsonl",
        "summary.json",
    ]
    results = [
        json.loads(x) for x in (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(results) == 6 and {r["predicted"]["status"] for r in results} <= {"ok", "error"}
    assert cli.eval_main(["report"]) == 0
    wb = load_workbook(project_dir / "reports" / "eval_results.xlsx")
    assert wb.sheetnames[:2] == ["History", "ModelCompare"]
    header = [c.value for c in wb["History"][1]]
    assert "scoring.priority.within_1" in header and "risk_flags.flags.f1" in header


def test_backend_runs_the_chain_and_applies_per_request_models(project_dir):
    app = create_project_app(load_project(), client=FakeLLMClient())
    client = TestClient(app)
    body = {"input": {"report_text": "신고합니다. 테스트", "reporter_id": "U001"}}
    first = client.post("/analyze", json=body)
    assert first.status_code == 200 and first.json()["status"] == "ok"
    steps = first.json()["traces_summary"]
    assert [t["step"] for t in steps] == ["classify", "extract", "lookup", "score"]
    assert {t["model"] for t in steps} == {"haiku"}
    swapped = client.post("/analyze", json={**body, "models": {"score": "sonnet"}}).json()
    assert [t["model"] for t in swapped["traces_summary"]][-1] == "sonnet"
    assert client.post("/analyze", json={**body, "models": {"score": "gpt-9"}}).status_code == 422
    rid = first.json()["request_id"]
    assert client.get(f"/requests/{rid}").json()["status"] == "ok"
    assert (project_dir / "state.db").is_file()


def test_the_intake_game_id_reaches_the_extract_user_message_only():
    step = build_chain(RUN_VARS).steps[1]
    with_id = build_request(
        step,
        {},
        {"report_text": "핵 신고", "reporter_id": "U1", "game_id": "M-261101-0001"},
        RUN_VARS,
    )
    without = build_request(step, {}, {"report_text": "핵 신고", "reporter_id": "U1"}, RUN_VARS)
    assert "M-261101-0001" in with_id.user_text and "M-261101-0001" not in without.user_text
    assert "M-261101-0001" not in "".join(b["text"] for b in with_id.system_blocks)
    blank = build_request(
        step, {}, {"report_text": "핵 신고", "reporter_id": "U1", "game_id": ""}, RUN_VARS
    )
    assert blank.user_text == without.user_text

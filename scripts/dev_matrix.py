"""Experiment matrix on the DEV split (tuning only; test is kept for the final comparison).

    python scripts/dev_matrix.py plan                 # write configs/runs/Dev-*.yaml
    python scripts/dev_matrix.py status               # which Runs exist / are done
    python scripts/dev_matrix.py run [--only Dev-03,Dev-04] [--limit N]

`Dev-00` is the baseline (everything simple). Every other Run changes exactly ONE variable group
against `Dev-00`, so each difference is attributable (SPEC §8, one variable per Run). Combining
the winners is a second, stacked lineage made by hand with scripts/make_run_config.py once the
results are in. Results of dev Runs are never reported as the final numbers.

`run` executes in order through core's own `triage-eval run` entry point and skips Runs whose
summary.json already exists. Real model calls need the user's go-ahead (CLAUDE.md): measure with
`--limit 5` first.
"""

import argparse
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.make_run_config import MakeConfigError, make  # noqa: E402

CONFIGS = ROOT / "configs" / "runs"
RUNS = ROOT / "runs"
BASELINE = "Dev-00"
DEV_CONCURRENCY = 6  # the CLI backend starts a process per call; 6 keeps the machine responsive

# (run id, --set values, description). One variable group each, all against the baseline.
EXPERIMENTS = [
    ("Dev-01", ["prompt_variant.fewshot=1"], "few-shot 0 → 1 (정상 예시 1건)"),
    ("Dev-02", ["prompt_variant.fewshot=3"], "few-shot 0 → 3 (정상·복합·누락)"),
    ("Dev-03", ["prompt_variant.rubric=v2"], "rubric v1(범위만) → v2(채점 기준)"),
    ("Dev-04", ["prompt_variant.cot=true"], "CoT off → on (reasoning 필드)"),
    ("Dev-05", ["prompt_variant.context=selected"], "context full → selected"),
    ("Dev-06", ["prompt_variant.reminder=true"], "reminder off → on (끝에 핵심 규칙 재강조)"),
    ("Dev-07", ["prompt_variant.structured_mode=prompt_json"], "Structured Outputs → Prompt JSON"),
    ("Dev-08", ["models.score=sonnet"], "score 모델 haiku → sonnet"),
    ("Dev-09", ["models.*=sonnet"], "모든 Step haiku → sonnet"),
    ("Dev-10", ["prompt_variant.chain=merged"], "체인 split → merged (classify+extract 한 번에)"),
]

# Noise: the baseline once more (same config, new id) so the run-to-run spread is known.
NOISE_ID = "Dev-00b"
# Stacked lineage: each Run adds ONE adopted variable on top of the previous Run (a chain of
# parents), starting from Dev-02 (few-shot 3). (run id, parent, --set values, description)
STACK = [
    ("Stk-01", "Dev-02", ["prompt_variant.rubric=v2"], "few-shot 3 위에 rubric v1 → v2"),
    ("Stk-02", "Stk-01", ["prompt_variant.reminder=true"], "+ reminder"),
    ("Stk-03", "Stk-02", ["prompt_variant.chain=merged"], "+ 체인 merged"),
    ("Stk-04", "Stk-03", ["prompt_variant.rubric=v3"], "rubric v2 → v3 (증거 판정 기준 추가)"),
]


def baseline_config(parent_id: str = "Run-01", configs_dir: Path = CONFIGS) -> dict:
    """Run-01's settings on the dev split, 1 repeat (dev is small: noise comes from the matrix)."""
    config = yaml.safe_load((Path(configs_dir) / f"{parent_id}.yaml").read_text(encoding="utf-8"))
    config.update(
        run_id=BASELINE,
        parent=None,
        changed=None,
        description="dev baseline: haiku, fewshot 0, rubric v1, no CoT, full context, split",
        dataset={"split": "dev"},
        concurrency=DEV_CONCURRENCY,
        repeats=1,
    )
    return config


def plan(configs_dir: Path = CONFIGS, *, force: bool = False) -> list[Path]:
    """Write Dev-00 and every experiment config. Existing files are kept unless `force`."""
    configs_dir = Path(configs_dir)
    written = []
    target = configs_dir / f"{BASELINE}.yaml"
    if force or not target.exists():
        header = "# Dev-00: baseline of the dev-split experiment matrix (scripts/dev_matrix.py)\n"
        body = yaml.safe_dump(
            baseline_config(configs_dir=configs_dir), allow_unicode=True, sort_keys=False
        )
        target.write_text(header + body, encoding="utf-8")
        written.append(target)
    noise = configs_dir / f"{NOISE_ID}.yaml"
    if force or not noise.exists():
        config = baseline_config(configs_dir=configs_dir)
        config.update(run_id=NOISE_ID, description="Dev-00과 같은 설정을 한 번 더(노이즈 측정)")
        header = f"# {NOISE_ID}: the baseline repeated to measure run-to-run noise" + chr(10)
        body = yaml.safe_dump(config, allow_unicode=True, sort_keys=False)
        noise.write_text(header + body, encoding="utf-8")
        written.append(noise)
    todo = [(r, BASELINE, s, d) for r, s, d in EXPERIMENTS] + STACK
    for run_id, parent, sets, description in todo:
        if (configs_dir / f"{run_id}.yaml").exists() and not force:
            continue
        try:
            path, _ = make(
                run_id,
                parent,
                sets,
                description=description,
                configs_dir=configs_dir,
                force=force,
            )
        except MakeConfigError as exc:
            raise SystemExit(f"error: {run_id}: {exc}") from exc
        written.append(path)
    return written


def run_ids() -> list[str]:
    return [BASELINE, *[r for r, _, _ in EXPERIMENTS], NOISE_ID, *[r for r, _, _, _ in STACK]]


def status(configs_dir: Path = CONFIGS, runs_dir: Path = RUNS) -> list[tuple[str, str]]:
    rows = []
    for run_id in run_ids():
        if not (Path(configs_dir) / f"{run_id}.yaml").exists():
            state = "no config (run `plan`)"
        elif (Path(runs_dir) / run_id / "summary.json").exists():
            state = "done"
        else:
            state = "todo"
        rows.append((run_id, state))
    return rows


def run(only: list[str] | None = None, limit: int | None = None) -> int:
    from triage_core import cli

    os.chdir(ROOT)  # triage-eval reads triage.yaml from the current directory
    pending = [
        run_id for run_id, state in status() if state == "todo" and (not only or run_id in only)
    ]
    if limit:  # a debug run leaves no summary of its own, so do not skip on it
        pending = [
            r for r, _ in status() if (not only or r in only) and (CONFIGS / f"{r}.yaml").exists()
        ]
    for run_id in pending:
        argv = ["run", str(CONFIGS / f"{run_id}.yaml")]
        if limit:
            argv += ["--limit", str(limit)]
        print(f"=== {run_id}", flush=True)
        code = cli.eval_main(argv)
        if code != 0:
            print(f"error: {run_id} failed with exit code {code}", file=sys.stderr)
            return code
    if not limit:
        cli.eval_main(["report"])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--force", action="store_true")
    sub.add_parser("status")
    p_run = sub.add_parser("run")
    p_run.add_argument("--only")
    p_run.add_argument("--limit", type=int)
    args = parser.parse_args(argv)
    if args.cmd == "plan":
        for path in plan(force=args.force):
            print(f"wrote {path}")
        return 0
    if args.cmd == "status":
        for run_id, state in status():
            print(f"{run_id}: {state}")
        return 0
    only = args.only.split(",") if args.only else None
    return run(only, args.limit)


if __name__ == "__main__":
    raise SystemExit(main())

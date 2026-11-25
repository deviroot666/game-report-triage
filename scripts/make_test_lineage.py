"""Write the test-split Run lineage (Run-02 .. Run-09) on top of Run-01.

The order is the one chosen on the DEV split (Dev-02 -> Stk-01 .. Stk-06), so the test split is
never used to pick settings: every Run changes ONE variable group against the previous Run.

    Run-01  baseline (haiku everywhere, few-shot 0, rubric v1, full context, split chain), repeats 2
    Run-02  few-shot 0 -> 3
    Run-03  rubric v1 -> v2
    Run-04  + reminder
    Run-05  chain split -> merged
    Run-06  rubric v2 -> v3
    Run-07  rubric v3 -> v4
    Run-08  + lookup days=90 (final candidate; repeats 2 so it has its own spread)
    Run-09  models.score haiku -> sonnet (the one model comparison; everything else stays haiku)

repeats and concurrency are not variable groups (core `EXCLUDED_KEYS`).
"""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from triage_core.eval.runlog import check_one_variable  # noqa: E402

CONFIGS = ROOT / "configs" / "runs"

LINEAGE = [
    ("Run-02", "Run-01", ("prompt_variant", "fewshot", 3), 1, "few-shot 0 → 3 (정상·복합·누락)"),
    (
        "Run-03",
        "Run-02",
        ("prompt_variant", "rubric", "v2"),
        1,
        "rubric v1(범위만) → v2(채점 기준)",
    ),
    ("Run-04", "Run-03", ("prompt_variant", "reminder", True), 1, "+ reminder"),
    ("Run-05", "Run-04", ("prompt_variant", "chain", "merged"), 1, "체인 split → merged"),
    ("Run-06", "Run-05", ("prompt_variant", "rubric", "v3"), 1, "rubric v2 → v3 (증거 판정 기준)"),
    ("Run-07", "Run-06", ("prompt_variant", "rubric", "v4"), 1, "rubric v3 → v4 (flags 판정 기준)"),
    ("Run-08", "Run-07", ("prompt_variant", "lookup", "days90"), 2, "+ lookup days=90 (최종 후보)"),
    ("Run-09", "Run-08", ("models", "score", "sonnet"), 1, "score 모델 haiku → sonnet"),
]


def load(run_id: str) -> dict:
    return yaml.safe_load((CONFIGS / f"{run_id}.yaml").read_text(encoding="utf-8"))


def main() -> int:
    for run_id, parent_id, (group, key, value), repeats, description in LINEAGE:
        parent = load(parent_id)
        config = {**parent, group: dict(parent[group])}
        config[group][key] = value
        config.update(
            run_id=run_id,
            parent=parent_id,
            changed=f"{group}.{key}",
            description=description,
            repeats=repeats,
        )
        check_one_variable(parent, config)  # raises when more than one group changed
        header = f"# {run_id}: parent {parent_id}, one variable group changed ({group}.{key})\n"
        body = yaml.safe_dump(config, allow_unicode=True, sort_keys=False)
        (CONFIGS / f"{run_id}.yaml").write_text(header + body, encoding="utf-8")
        print(f"{run_id}: {parent_id} -> {group}.{key}={value} (repeats {repeats})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

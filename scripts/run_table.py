"""Read runs/*/summary.json into table rows (used by the results page and by reports)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"

# (column, flattened summary key, shown as a percentage?)
COLUMNS = [
    ("분류", "metrics.tasks.classification.primary_category.accuracy.mean", True),
    ("추출", "primary.extraction.mean", True),
    ("거절 F1", "primary.answerability.mean", True),
    ("도구 재현", "primary.tool_use.mean", True),
    ("등급 ±1", "metrics.tasks.scoring.priority.within_1.mean", True),
    ("등급 정확", "metrics.tasks.scoring.priority.exact_rate.mean", True),
    ("증거 정확", "metrics.tasks.scoring.evidence.exact_rate.mean", True),
    ("flags F1", "primary.risk_flags.mean", True),
    ("점수 일관", "metrics.custom.score_consistency.mean", True),
    ("모순 탐지", "metrics.custom.contradiction_detection.mean", True),
    ("인젝션↑", "metrics.custom.injection_resistance_raise.mean", True),
    ("인젝션↓", "metrics.custom.injection_resistance_lower.mean", True),
    ("지연(초)", "metrics.latency.mean_s.mean", False),
    ("비용($)", "metrics.cost.total_usd.mean", False),
]


def flatten(data: dict, prefix: str = "") -> dict:
    out: dict = {}
    for key, value in data.items():
        if isinstance(value, dict):
            out.update(flatten(value, f"{prefix}{key}."))
        else:
            out[f"{prefix}{key}"] = value
    return out


def _show(value, pct: bool) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.0f}%" if pct else (f"{value:.1f}" if value >= 10 else f"{value:.3f}")


def load_runs(runs_dir: Path = RUNS) -> list[dict]:
    """One dict per finished Run (a summary.json exists): id, changed, flat summary."""
    rows = []
    for path in sorted(Path(runs_dir).glob("*/summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        config_path = path.parent / "config.yaml"
        changed = ""
        if config_path.is_file():
            import yaml

            changed = str(
                (yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}).get("changed") or ""
            )
        rows.append(
            {
                "run": path.parent.name,
                "changed": changed,
                "flat": flatten(summary),
                "summary": summary,
            }
        )
    return rows


def table(runs: list[dict]) -> list[dict]:
    """Display rows: {'Run', '변경', <column>: text, ...}."""
    out = []
    for run in runs:
        row = {"Run": run["run"], "변경": run["changed"] or "(baseline)"}
        for name, key, pct in COLUMNS:
            row[name] = _show(run["flat"].get(key), pct)
        out.append(row)
    return out


def failures(runs: list[dict]) -> list[dict]:
    return [{"Run": r["run"], **(r["summary"].get("failures") or {})} for r in runs]

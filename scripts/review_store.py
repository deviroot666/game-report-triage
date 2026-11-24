"""Storage behind the browser review screen (review_app.py): the same decisions as the sheet.

OK -> `data/review.json` gets the fingerprint of (text, label), exactly what apply_review.py writes,
so a case approved here is `reviewed` for core. 수정필요 -> the approval is removed and the memo is
kept in `data/review_fixes.json` with the fingerprint it was written against (an edited text makes
an old memo and an old approval stale automatically).

A decision does NOT rewrite data/cases.jsonl. core hashes that whole file to decide whether two
Runs are comparable, so rewriting it (label_status changes) in the middle of an experiment matrix
would make the later Runs refuse their parent. `apply()` rebuilds it once, when the experiments
are done.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import build_cases  # noqa: E402

FIXES = ROOT / "data" / "review_fixes.json"
OK, FIX = "OK", "수정필요"


def _read(path: Path) -> dict:
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _write(path: Path, data: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(dict(sorted(data.items())), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def case_fingerprint(case: dict) -> str:
    return build_cases.fingerprint(case["input"]["report_text"], case["expected"])


def decision_of(case: dict, review: dict, fixes: dict) -> str | None:
    """OK / 수정필요 / None (not reviewed, or reviewed against an older text or label)."""
    fp = case_fingerprint(case)
    if review.get(case["id"]) == fp:
        return OK
    note = fixes.get(case["id"])
    if note and note.get("fingerprint") == fp:
        return FIX
    return None


def load_state(review_path: Path = build_cases.REVIEW, fixes_path: Path = FIXES):
    return _read(review_path), _read(fixes_path)


def record(
    case: dict,
    decision: str | None,
    memo: str = "",
    *,
    review_path: Path = build_cases.REVIEW,
    fixes_path: Path = FIXES,
) -> None:
    """Save one decision (None clears it) in review.json / review_fixes.json only."""
    if decision not in (OK, FIX, None):
        raise ValueError(f"unknown decision {decision!r}")
    review, fixes = load_state(review_path, fixes_path)
    fp = case_fingerprint(case)
    review.pop(case["id"], None)
    fixes.pop(case["id"], None)
    if decision == OK:
        review[case["id"]] = fp
    elif decision == FIX:
        fixes[case["id"]] = {"memo": memo.strip(), "fingerprint": fp}
    _write(review_path, review)
    _write(fixes_path, fixes)


def apply(
    review_path: Path = build_cases.REVIEW,
    seeds_path: Path = build_cases.SEEDS,
    cases_path: Path = build_cases.CASES,
    texts_path: Path = build_cases.TEXTS,
) -> int:
    """Rebuild cases.jsonl from review.json; returns how many cases are `reviewed` now."""
    cases = build_cases.build(seeds_path, cases_path, review_path, texts_path)
    return sum(c["label_status"] == "reviewed" for c in cases)


def progress(cases: list[dict], review: dict, fixes: dict) -> dict:
    counts = {OK: 0, FIX: 0, "미검수": 0}
    for case in cases:
        counts[decision_of(case, review, fixes) or "미검수"] += 1
    return counts

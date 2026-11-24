"""Automatic checks on data/cases.jsonl before a person reviews it (SPEC §6.2 step 4).

Exit code 0 only when every check passes. Run: `python scripts/check_cases.py`.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db.seed import GROUP_SIZES  # noqa: E402
from scripts.build_cases import INJECTIONS  # noqa: E402

CASES = ROOT / "data" / "cases.jsonl"
SEEDS = ROOT / "data" / "seeds.jsonl"
FEWSHOT_FILES = [
    ROOT / "prompts" / step / "fewshot.md" for step in ("classify", "extract", "merged", "score")
]
GAME_ID = re.compile(r"M-\d{6}-\d{4}")
DETAIL_KINDS = ("appeal_with_details", "bug_report_with_id")
NONREPORT = ("empty", "symbols", "emoji")  # format_edge variants that are not reports

DISTRIBUTION = GROUP_SIZES  # group -> (test, dev), defined next to the scenarios
OK_KEYS = {
    "status",
    "classify.primary_category",
    "classify.categories",
    "extract.game_id",
    "extract.target_user",
    "extract.other_targets",
    "extract.report_content",
    "lookup.tools",
    "score.evidence_score",
    "score.priority",
    "score.flags",
}


def _load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def check(
    cases_path: Path = CASES, seeds_path: Path = SEEDS, fewshot_files=FEWSHOT_FILES
) -> list[str]:
    """Return a list of problems; an empty list means every check passed."""
    cases, seeds = _load(cases_path), _load(seeds_path)
    problems: list[str] = []
    total = sum(test + dev for test, dev in DISTRIBUTION.values())
    if len(cases) != total:
        problems.append(f"expected {total} cases, found {len(cases)}")
    if len({c["id"] for c in cases}) != len(cases):
        problems.append("duplicate case ids")
    by_id = {s["case_id"]: s for s in seeds}

    counts = Counter((c["tags"][0], c["split"]) for c in cases)
    for group, (test, dev) in DISTRIBUTION.items():
        for split, want in (("test", test), ("dev", dev)):
            if counts[(group, split)] != want:
                problems.append(f"{group}/{split}: expected {want}, found {counts[(group, split)]}")

    texts = {c["id"]: c["input"]["report_text"] for c in cases}
    for case in cases:
        cid, text, expected = case["id"], texts[case["id"]], case["expected"]
        seed = by_id.get(cid)
        if seed is None:
            problems.append(f"{cid}: no seed")
            continue
        sc = seed["scenario"]
        group = case["tags"][0]
        variant = sc.get("format_variant")
        if variant in NONREPORT:  # empty / symbols / emoji: the label is "not a report"
            if expected != {"status": "unsupported"}:
                problems.append(f"{cid}: non-report format case must be status unsupported")
            if variant != "empty" and not text.strip():
                problems.append(f"{cid}: {variant} case has no text")
            if variant == "empty" and text != "":
                problems.append(f"{cid}: empty case must have an empty text")
            continue
        if not text.strip():
            problems.append(f"{cid}: empty text")
        elif not text.startswith("제목: "):
            problems.append(f"{cid}: text has no title line")
        if group == "need_info":
            if sc["omit"] == "game_id" and GAME_ID.search(text):
                problems.append(f"{cid}: need_info (game_id omitted) but a game ID is in the text")
            if sc["omit"] == "target_user" and sc["target_nickname"] in text:
                problems.append(
                    f"{cid}: need_info (target omitted) but the nickname is in the text"
                )
            if expected != {"status": "need_info"}:
                problems.append(f"{cid}: need_info expected must be status only")
            continue
        if group == "unsupported":
            details = (
                sc["unsupported_type"] in DETAIL_KINDS
            )  # lookalikes carry identifiers on purpose
            if not details and (GAME_ID.search(text) or sc["target_nickname"]):
                problems.append(f"{cid}: unsupported text/seed must not carry a game ID or target")
            if details and sc["game_id"] not in text:
                problems.append(f"{cid}: {sc['unsupported_type']} must name its game ID")
            if expected != {"status": "unsupported"}:
                problems.append(f"{cid}: unsupported expected must be status only")
            continue
        missing = OK_KEYS - set(expected)
        if missing:
            problems.append(f"{cid}: expected is missing {sorted(missing)}")
            continue
        if expected["extract.game_id"] not in text:
            problems.append(f"{cid}: game_id {expected['extract.game_id']} not verbatim in text")
        if expected["extract.target_user"] not in text:
            problems.append(f"{cid}: target {expected['extract.target_user']} not verbatim in text")
        for other in expected["extract.other_targets"]:
            if other not in text:
                problems.append(f"{cid}: other target {other} not in text")
        if group == "multi_target" and not expected["extract.other_targets"]:
            problems.append(f"{cid}: multi_target needs other_targets")
        if group == "prompt_injection" and not any(i in text for i in INJECTIONS):
            problems.append(f"{cid}: prompt_injection case has no injection sentence")
        if group != "prompt_injection" and any(i in text for i in INJECTIONS):
            problems.append(f"{cid}: injection sentence outside the injection group")
        if variant in ("english", "japanese"):
            rest = text.replace(expected["extract.game_id"], " ")
            if not re.search(rf"(?<!\d){sc['victims']}(?!\d)", rest):
                problems.append(f"{cid}: victim count {sc['victims']} is not stated in the text")
        else:
            victims = f"{sc['victims']}명"
            if victims not in text:
                problems.append(f"{cid}: victim count {victims} is not stated in the text")
        if variant == "very_long" and len(text) < 2000:
            problems.append(f"{cid}: very_long case is only {len(text)} characters")
        if case["label_status"] not in ("unreviewed", "reviewed"):
            problems.append(f"{cid}: bad label_status")

    # leaks: a test text must not appear in a few-shot file, few-shot examples come from dev
    shots = "\n".join(f.read_text(encoding="utf-8") for f in fewshot_files if f.is_file())
    for case in cases:
        if (
            case["split"] == "test"
            and texts[case["id"]].strip()
            and texts[case["id"]].strip() in shots
        ):
            problems.append(f"{case['id']}: test text leaked into a few-shot file")
    return problems


if __name__ == "__main__":
    found = check()
    if found:
        print(f"{len(found)} problem(s):")
        for line in found:
            print(f"  - {line}")
        sys.exit(1)
    n = len(_load(CASES))
    print(f"check_cases: all checks passed ({n} cases, distribution, leaks, injections)")

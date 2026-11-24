"""review/cases_review.xlsx -> data/review.json, then rebuild data/cases.jsonl (label_status).

OK rows become `reviewed`; 수정필요 rows are reported and (re)set to unreviewed; blank rows keep
their previous state. A row whose fingerprint no longer matches the current case (the text or the
label changed after the sheet was made) is ignored with a warning.
"""

import json
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import build_cases  # noqa: E402

SHEET = ROOT / "review" / "cases_review.xlsx"


def read_decisions(sheet_path: Path) -> list[dict]:
    ws = load_workbook(sheet_path)["검수"]
    header = [c.value for c in ws[1]]
    col = {name: i for i, name in enumerate(header)}
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[col["번호"]] is None:
            continue
        rows.append(
            {
                "id": row[col["번호"]],
                "decision": (str(row[col["검수"]]).strip() if row[col["검수"]] else ""),
                "memo": row[col["메모"]] or "",
                "fingerprint": row[col["지문"]],
            }
        )
    return rows


def apply(
    sheet_path: Path = SHEET,
    review_path: Path = build_cases.REVIEW,
    seeds_path: Path = build_cases.SEEDS,
    cases_path: Path = build_cases.CASES,
) -> dict:
    """Record the decisions and rebuild the cases. Returns counts and the lists to act on."""
    current = {
        c["id"]: c for c in build_cases.build(seeds_path, Path(cases_path), Path(review_path))
    }
    # build() above reflects the OLD review file; fingerprints of the current texts are below
    review = build_cases.load_review(review_path)
    result = {"approved": [], "needs_fix": [], "stale": [], "unknown": [], "blank": 0}
    for d in read_decisions(sheet_path):
        case = current.get(d["id"])
        if case is None:
            result["unknown"].append(d["id"])
            continue
        now = build_cases.fingerprint(case["input"]["report_text"], case["expected"])
        if d["decision"] and d["fingerprint"] != now:
            result["stale"].append(d["id"])
        elif d["decision"] == "OK":
            review[d["id"]] = now
            result["approved"].append(d["id"])
        elif d["decision"] == "수정필요":
            review.pop(d["id"], None)
            result["needs_fix"].append((d["id"], d["memo"]))
        elif d["decision"]:
            result["unknown"].append(f"{d['id']} (검수 값 '{d['decision']}')")
        else:
            result["blank"] += 1
    Path(review_path).parent.mkdir(parents=True, exist_ok=True)
    Path(review_path).write_text(
        json.dumps(dict(sorted(review.items())), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    cases = build_cases.build(seeds_path, Path(cases_path), Path(review_path))
    result["reviewed_total"] = sum(c["label_status"] == "reviewed" for c in cases)
    result["total"] = len(cases)
    return result


def main() -> int:
    if not SHEET.is_file():
        print(f"no sheet at {SHEET}: run `python scripts/build_review_sheet.py` first")
        return 1
    r = apply()
    counts = f"OK로 승인: {len(r['approved'])}건, 수정필요: {len(r['needs_fix'])}건"
    print(f"{counts}, 비어 있음: {r['blank']}건")
    if r["stale"]:
        print(f"무시됨(시트를 만든 뒤 신고문/정답이 바뀜): {', '.join(r['stale'])}")
    if r["unknown"]:
        print(f"인식 못 함: {', '.join(r['unknown'])}")
    for case_id, memo in r["needs_fix"]:
        print(f"  수정필요 {case_id}: {memo}")
    print(f"현재 reviewed {r['reviewed_total']} / {r['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

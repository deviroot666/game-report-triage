import json

import pytest
from openpyxl import load_workbook
from triage_core.eval.dataset import DatasetError, load_cases

from db import seed
from domain import rules
from scripts import apply_review, build_cases, build_review_sheet, build_seeds


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    base = tmp_path_factory.mktemp("review_data")
    seed.build(base / "game.db", base / "scenarios.json")
    build_seeds.build(base / "scenarios.json", base / "seeds.jsonl")
    return base


@pytest.fixture
def workdir(data, tmp_path):
    """Fresh copies of seeds, cases (all unreviewed) and an empty review file."""
    seeds = tmp_path / "seeds.jsonl"
    seeds.write_bytes((data / "seeds.jsonl").read_bytes())
    paths = {
        "seeds": seeds,
        "cases": tmp_path / "cases.jsonl",
        "review": tmp_path / "review.json",
        "sheet": tmp_path / "review" / "cases_review.xlsx",
    }
    build_cases.build(paths["seeds"], paths["cases"], paths["review"])
    build_review_sheet.build(paths["cases"], paths["seeds"], paths["sheet"])
    return paths


def mark(paths, decisions: dict[str, str], memo: dict[str, str] | None = None):
    """Type decisions into the sheet like a reviewer would."""
    wb = load_workbook(paths["sheet"])
    ws = wb["검수"]
    header = [c.value for c in ws[1]]
    col = {n: i + 1 for i, n in enumerate(header)}
    for row in range(2, ws.max_row + 1):
        case_id = ws.cell(row=row, column=col["번호"]).value
        if case_id in decisions:
            ws.cell(row=row, column=col["검수"], value=decisions[case_id])
        if memo and case_id in memo:
            ws.cell(row=row, column=col["메모"], value=memo[case_id])
    wb.save(paths["sheet"])


def run_apply(paths):
    return apply_review.apply(paths["sheet"], paths["review"], paths["seeds"], paths["cases"])


def cases_of(paths):
    return [json.loads(x) for x in paths["cases"].read_text(encoding="utf-8").splitlines()]


def test_sheet_has_one_row_per_case_with_dropdown_and_hidden_fingerprint(workdir):
    wb = load_workbook(workdir["sheet"])
    assert wb.sheetnames == ["검수", "안내"]
    ws = wb["검수"]
    header = [c.value for c in ws[1]]
    for name in ("번호", "신고문", "정답 상태", "정답 근거", "점검 포인트", "검수", "메모", "지문"):
        assert name in header
    assert ws.max_row == 301 and ws.freeze_panes == "G2"
    validation = ws.data_validations.dataValidation[0]
    assert validation.formula1 == '"OK,수정필요"' and str(validation.sqref) == "Q2:Q301"
    assert ws.column_dimensions["S"].hidden


def test_rows_show_the_text_the_label_and_the_reason(workdir):
    ws = load_workbook(workdir["sheet"])["검수"]
    header = [c.value for c in ws[1]]
    rows = [dict(zip(header, r, strict=True)) for r in ws.iter_rows(min_row=2, values_only=True)]
    by_case = {r["번호"]: r for r in rows}
    cases = {c["id"]: c for c in cases_of(workdir)}
    for case_id, row in by_case.items():
        assert (row["신고문"] or "") == cases[case_id]["input"]["report_text"]
        assert row["정답 상태"] == cases[case_id]["expected"]["status"]
    seeds = {
        s["case_id"]: s
        for s in map(json.loads, workdir["seeds"].read_text(encoding="utf-8").splitlines())
    }
    for case_id, seed_row in seeds.items():
        facts = seed_row["scenario"]["facts"]
        if facts is None:
            continue
        judged = rules.judge(**facts)
        reason = by_case[case_id]["정답 근거"]
        assert f"= {judged.priority_score} → {judged.priority}" in reason
        assert by_case[case_id]["우선순위(점수)"] == f"{judged.priority} ({judged.priority_score})"


def test_failed_lookups_are_explained_as_failures_not_as_checked_claims(workdir):
    ws = load_workbook(workdir["sheet"])["검수"]
    header = [c.value for c in ws[1]]
    rows = [dict(zip(header, r, strict=True)) for r in ws.iter_rows(min_row=2, values_only=True)]
    for row in rows:
        reason = row["정답 근거"]
        if row["그룹"] == "target_not_found":
            assert "닉네임이 DB에 없음" in reason and "DB로 뒷받침" not in reason
        if row["그룹"] == "match_not_found":
            assert "경기가 DB에 없음" in reason and "DB로 일부만 확인" not in reason
        if row["그룹"] == "target_not_in_match":
            assert "참가자가 아님" in reason
        if row["그룹"] in ("need_info", "unsupported"):
            assert "need_info" in reason or "unsupported" in reason


def test_ok_rows_become_reviewed_and_unlock_test_runs(workdir):
    with pytest.raises(DatasetError, match="unreviewed"):
        load_cases(workdir["cases"], "test")
    ids = [c["id"] for c in cases_of(workdir)]
    mark(workdir, dict.fromkeys(ids, "OK"))
    result = run_apply(workdir)
    assert len(result["approved"]) == 300 and result["reviewed_total"] == 300
    assert all(c["label_status"] == "reviewed" for c in cases_of(workdir))
    assert len(load_cases(workdir["cases"], "test")) == 240  # no allow_unreviewed needed
    assert len(json.loads(workdir["review"].read_text(encoding="utf-8"))) == 300


def test_only_ok_rows_are_approved_and_blank_rows_keep_their_state(workdir):
    mark(workdir, {"G-001": "OK", "G-002": "OK"})
    first = run_apply(workdir)
    assert first["approved"] == ["G-001", "G-002"] and first["blank"] == 298
    state = {c["id"]: c["label_status"] for c in cases_of(workdir)}
    assert state["G-001"] == state["G-002"] == "reviewed" and state["G-003"] == "unreviewed"
    # a later sheet that leaves G-001 blank must not undo it
    build_review_sheet.build(workdir["cases"], workdir["seeds"], workdir["sheet"])
    mark(workdir, {"G-003": "OK"})
    second = run_apply(workdir)
    assert second["reviewed_total"] == 3


def test_needs_fix_clears_an_earlier_approval_and_reports_the_memo(workdir):
    mark(workdir, {"G-001": "OK"})
    run_apply(workdir)
    mark(workdir, {"G-001": "수정필요"}, {"G-001": "피해 인원이 문장에 없음"})
    result = run_apply(workdir)
    assert result["needs_fix"] == [("G-001", "피해 인원이 문장에 없음")]
    assert result["reviewed_total"] == 0
    assert "G-001" not in json.loads(workdir["review"].read_text(encoding="utf-8"))


def test_a_stale_sheet_row_is_ignored_when_the_case_changed_after_the_sheet(workdir):
    mark(workdir, {"G-001": "OK"})
    # the label of G-001 changes after the sheet was made (e.g. a rule edit)
    seeds = [json.loads(x) for x in workdir["seeds"].read_text(encoding="utf-8").splitlines()]
    seeds[0]["expected"]["score.priority"] = "P4"
    workdir["seeds"].write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in seeds) + "\n", encoding="utf-8"
    )
    result = run_apply(workdir)
    assert result["stale"] == ["G-001"] and result["approved"] == []
    assert result["reviewed_total"] == 0


def test_editing_a_reviewed_case_reverts_it_to_unreviewed(workdir):
    mark(workdir, {"G-001": "OK"})
    run_apply(workdir)
    assert cases_of(workdir)[0]["label_status"] == "reviewed"
    seeds = [json.loads(x) for x in workdir["seeds"].read_text(encoding="utf-8").splitlines()]
    seeds[0]["expected"]["extract.target_user"] = "SomeoneElse"
    workdir["seeds"].write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in seeds) + "\n", encoding="utf-8"
    )
    cases = build_cases.build(workdir["seeds"], workdir["cases"], workdir["review"])
    assert cases[0]["label_status"] == "unreviewed"


def test_unknown_values_are_reported_not_applied(workdir):
    mark(workdir, {"G-001": "ok?", "G-002": "OK"})
    result = run_apply(workdir)
    assert result["approved"] == ["G-002"]
    assert any("G-001" in u and "ok?" in u for u in result["unknown"])


def test_main_needs_a_sheet(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(apply_review, "SHEET", tmp_path / "missing.xlsx")
    assert apply_review.main() == 1
    assert "build_review_sheet.py" in capsys.readouterr().out

import json
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from scripts import build_cases, review_store

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def paths(tmp_path):
    for name in ("seeds.jsonl", "cases.jsonl", "texts.jsonl"):
        shutil.copy(ROOT / "data" / name, tmp_path / name)
    return {
        "review_path": tmp_path / "review.json",
        "fixes_path": tmp_path / "fixes.json",
        "tmp": tmp_path,
    }


def cases_of(paths):
    return [
        json.loads(x)
        for x in (paths["tmp"] / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    ]


def rec(case, decision, paths, memo=""):
    review_store.record(
        case,
        decision,
        memo,
        review_path=paths["review_path"],
        fixes_path=paths["fixes_path"],
    )


def test_ok_is_saved_with_the_fingerprint_that_apply_review_uses(paths):
    case = cases_of(paths)[0]
    rec(case, review_store.OK, paths)
    saved = json.loads(paths["review_path"].read_text(encoding="utf-8"))
    assert saved == {
        case["id"]: build_cases.fingerprint(case["input"]["report_text"], case["expected"])
    }
    review, fixes = review_store.load_state(paths["review_path"], paths["fixes_path"])
    assert review_store.decision_of(case, review, fixes) == review_store.OK


def test_a_decision_does_not_touch_cases_jsonl_until_apply(paths):
    before = (paths["tmp"] / "cases.jsonl").read_bytes()  # core hashes this whole file
    case = cases_of(paths)[0]
    rec(case, review_store.OK, paths)
    assert (paths["tmp"] / "cases.jsonl").read_bytes() == before
    count = review_store.apply(
        paths["review_path"],
        paths["tmp"] / "seeds.jsonl",
        paths["tmp"] / "cases.jsonl",
        paths["tmp"] / "texts.jsonl",
    )
    assert count == 1
    assert [c["label_status"] for c in cases_of(paths)].count("reviewed") == 1


def test_fix_removes_an_earlier_ok_and_keeps_the_memo(paths):
    case = cases_of(paths)[0]
    rec(case, review_store.OK, paths)
    rec(case, review_store.FIX, paths, memo="  피해 인원이 없음 ")
    review, fixes = review_store.load_state(paths["review_path"], paths["fixes_path"])
    assert case["id"] not in review and fixes[case["id"]]["memo"] == "피해 인원이 없음"
    assert review_store.decision_of(case, review, fixes) == review_store.FIX
    rec(case, None, paths)
    review, fixes = review_store.load_state(paths["review_path"], paths["fixes_path"])
    assert review == {} and fixes == {}
    assert review_store.decision_of(case, review, fixes) is None


def test_a_decision_goes_stale_when_the_text_or_label_changes(paths):
    case = cases_of(paths)[0]
    rec(case, review_store.OK, paths)
    review, fixes = review_store.load_state(paths["review_path"], paths["fixes_path"])
    edited = json.loads(json.dumps(case))
    edited["input"]["report_text"] += " (수정됨)"
    assert review_store.decision_of(edited, review, fixes) is None
    relabeled = json.loads(json.dumps(case))
    relabeled["expected"] = {**relabeled["expected"], "score.priority": "P4"}
    assert review_store.decision_of(relabeled, review, fixes) is None


def test_progress_counts_each_state(paths):
    cases = cases_of(paths)
    rec(cases[0], review_store.OK, paths)
    rec(cases[1], review_store.FIX, paths, memo="x")
    review, fixes = review_store.load_state(paths["review_path"], paths["fixes_path"])
    counts = review_store.progress(cases, review, fixes)
    assert counts == {"OK": 1, "수정필요": 1, "미검수": len(cases) - 2}


def test_unknown_decision_is_rejected(paths):
    with pytest.raises(ValueError, match="unknown decision"):
        rec(cases_of(paths)[0], "maybe", paths)


def test_the_review_screen_renders_a_case_with_its_answer_and_precheck():
    app = AppTest.from_file(str(ROOT / "review_app.py"), default_timeout=30).run()
    app.sidebar.radio[0].set_value("전체").run()  # the default filter shows only 미검수 cases
    assert not app.exception
    assert any("검수 진행" in t.value for t in app.sidebar.title)
    assert any("판정 근거" in m.value for m in app.markdown)
    assert any("AI 사전점검" in m.value for m in app.markdown)
    labels = {b.label for b in app.button}
    assert {"✅ 맞음", "⚠️ 수정필요", "↩ 결정 취소"} <= labels

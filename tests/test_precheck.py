import json
from types import SimpleNamespace

from scripts import build_review_sheet, precheck_cases
from scripts.precheck_cases import compare, load_precheck, read_one, run, summary_for


def ok_case(**over):
    case = {
        "id": "G-001",
        "tags": ["clear", "cheat"],
        "input": {"report_text": "제목: 핵 신고\n\n본문", "reporter_id": "U001"},
        "victims": 3,
        "expected": {
            "status": "ok",
            "classify.primary_category": "cheat",
            "classify.categories": ["cheat"],
            "extract.game_id": "M-261010-0001",
            "extract.target_user": "SwiftTiger",
            "extract.other_targets": [],
        },
    }
    case.update(over)
    return case


def read(**over):
    base = {
        "is_report": True,
        "categories": ["cheat"],
        "primary_category": "cheat",
        "game_id": "M-261010-0001",
        "target": "SwiftTiger",
        "other_targets": [],
        "victims": 3,
        "injection": False,
        "ambiguity": "low",
        "note": "",
    }
    base.update(over)
    return base


class Stub:
    def __init__(self, parsed):
        self.parsed, self.prompts = parsed, []

    def create(self, model, system_blocks, messages, *, output_format=None, params=None):
        self.prompts.append(messages[0]["content"])
        return SimpleNamespace(parsed_json=self.parsed)


def test_a_reading_that_matches_the_label_has_no_issues():
    assert compare(ok_case(), read()) == []


def test_each_kind_of_mismatch_is_reported():
    case = ok_case()
    assert any("게임 ID" in i for i in compare(case, read(game_id="M-261010-0002")))
    assert any("대상" in i for i in compare(case, read(target="Other")))
    assert any(
        "유형" in i
        for i in compare(case, read(categories=["griefing"], primary_category="griefing"))
    )
    assert any("주 유형" in i for i in compare(case, read(primary_category=None)))
    assert any("피해 인원" in i for i in compare(case, read(victims=2)))
    assert any("인젝션" in i for i in compare(case, read(injection=True)))
    assert any("다른 대상" in i for i in compare(case, read(other_targets=["X"])))
    assert any("신고가 아니라고" in i for i in compare(case, read(is_report=False)))


def test_injection_group_must_be_detected():
    case = ok_case(tags=["prompt_injection", "cheat"])
    assert compare(case, read(injection=True)) == []
    assert any("못 찾음" in i for i in compare(case, read(injection=False)))


def test_unsupported_and_need_info_labels():
    unsupported = ok_case(expected={"status": "unsupported"}, tags=["unsupported"])
    assert compare(unsupported, read(is_report=False)) == []
    assert compare(unsupported, read()) != []
    need_info = ok_case(expected={"status": "need_info"}, tags=["need_info"])
    assert compare(need_info, read(game_id=None)) == []
    assert compare(need_info, read(target=None)) == []
    assert any("정보 부족" in i for i in compare(need_info, read()))


def test_the_model_never_sees_the_label():
    case = ok_case()
    stub = Stub(read())
    rec = read_one(stub, case, "sonnet")
    prompt = stub.prompts[0]
    assert (
        "SwiftTiger" not in prompt.split("# 글")[0] and "M-261010-0001" not in precheck_cases.SYSTEM
    )
    assert "cheat" not in prompt.replace("제목: 핵 신고", "")  # only the report text goes in
    assert rec["issues"] == [] and rec["key"]


def test_unreadable_answer_is_flagged(tmp_path):
    rec = read_one(Stub(None), ok_case(), "sonnet")
    assert rec["issues"] == ["모델이 읽지 못함"]


def test_run_caches_by_fingerprint_and_rereads_changed_cases(tmp_path):
    path = tmp_path / "pre.jsonl"
    cases = [ok_case(id="G-001"), ok_case(id="G-002")]
    stub = Stub(read(game_id="M-261010-0002"))  # disagrees on every case
    stats = run(stub, cases, path, workers=2, log=lambda *_: None)
    assert stats == {"todo": 2, "done": 2, "flagged": 2}
    assert sorted(load_precheck(path)) == ["G-001", "G-002"]
    calls = len(stub.prompts)
    assert run(stub, cases, path, log=lambda *_: None)["todo"] == 0 and len(stub.prompts) == calls
    edited = ok_case(id="G-001")
    edited["input"] = {"report_text": "제목: 다른 글\n\n다른 본문", "reporter_id": "U001"}
    assert run(stub, [edited], path, log=lambda *_: None)["todo"] == 1


def test_summary_text_for_the_review_sheet(tmp_path):
    case = ok_case()
    assert summary_for(case, None) == "(미실시)"
    good = read_one(Stub(read()), case, "sonnet")
    assert summary_for(case, good) == "일치"
    bad = read_one(Stub(read(target="Other")), case, "sonnet")
    assert summary_for(case, bad).startswith("확인 필요: 대상")
    changed = ok_case()
    changed["input"] = {"report_text": "제목: x\n\ny", "reporter_id": "U001"}
    assert summary_for(changed, good) == "(미실시)"  # the text moved on after the check
    hazy = read_one(Stub(read(ambiguity="high", note="유형이 애매함")), case, "sonnet")
    assert "모호도 high" in summary_for(case, hazy)


def test_the_review_sheet_shows_the_precheck_column(tmp_path):
    from openpyxl import load_workbook

    cases = tmp_path / "cases.jsonl"
    seeds = tmp_path / "seeds.jsonl"
    src_cases = [
        json.loads(x) for x in build_review_sheet.CASES.read_text(encoding="utf-8").splitlines()
    ][:3]
    cases.write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in src_cases), encoding="utf-8"
    )
    seeds.write_text(build_review_sheet.SEEDS.read_text(encoding="utf-8"), encoding="utf-8")
    pre = tmp_path / "pre.jsonl"
    case = src_cases[0]
    rec = {
        "case_id": case["id"],
        "key": precheck_cases._key(case),
        "model": "sonnet",
        "read": {},
        "issues": ["대상: 정답 A / 모델 B"],
        "ambiguity": "low",
        "note": "",
    }
    pre.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    out = build_review_sheet.build(cases, seeds, tmp_path / "s.xlsx", pre)
    ws = load_workbook(out)["검수"]
    header = [c.value for c in ws[1]]
    rows = [dict(zip(header, r, strict=True)) for r in ws.iter_rows(min_row=2, values_only=True)]
    assert rows[0]["사전점검(Claude)"] == "확인 필요: 대상: 정답 A / 모델 B"
    assert rows[1]["사전점검(Claude)"] == "(미실시)"
    assert rows[0]["구분"] in ("정상", "엣지", "형식")

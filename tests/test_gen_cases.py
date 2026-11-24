import json
from types import SimpleNamespace

import pytest

from db import seed
from scripts import build_cases, build_seeds, gen_cases
from scripts.gen_cases import spec_for, write_one
from scripts.gen_cases import validate as _validate

TITLE = "신고합니다 제목"


def validate(body, spec, title=TITLE):
    return _validate(body, spec, title)


@pytest.fixture(scope="module")
def seeds(tmp_path_factory):
    base = tmp_path_factory.mktemp("gen")
    seed.build(base / "game.db", base / "scenarios.json")
    rows = build_seeds.build(base / "scenarios.json", base / "seeds.jsonl")
    return base, rows


def first(rows, group, **match):
    return next(
        r
        for r in rows
        if r["scenario"]["group"] == group
        and all(r["scenario"].get(k) == v for k, v in match.items())
    )


def compliant(spec: dict) -> str:
    """A plain text that satisfies the spec: every required string, nothing forbidden."""
    parts = [
        ("피해자 " + r) if r.endswith("명") else r for r in spec["required"]
    ]  # victims read as victims
    return " ".join(parts) + " 그날 있었던 일이라 확인을 부탁드립니다. 감사합니다."


class Stub:
    """A writer model that answers from a queue of texts (a str, or a callable of the prompt)."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def create(self, model, system_blocks, messages, *, output_format=None, params=None):
        self.prompts.append(messages[0]["content"])
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        text = answer(messages[0]["content"]) if callable(answer) else answer
        return SimpleNamespace(parsed_json={"title": TITLE, "report_text": text})


def test_spec_requires_identifiers_and_the_victim_count(seeds):
    _, rows = seeds
    row = first(rows, "clear")
    sc = row["scenario"]
    spec = spec_for(row)
    assert sc["game_id"] in spec["required"] and sc["target_nickname"] in spec["required"]
    assert f"{sc['victims']}명" in spec["required"]
    assert any("P1~P4" in f for f in spec["forbidden"])


def test_need_info_omits_exactly_the_missing_identifier(seeds):
    _, rows = seeds
    no_id = spec_for(first(rows, "need_info", omit="game_id"))
    assert no_id["required"] and not any(r.startswith("M-") for r in no_id["required"])
    assert validate(compliant(no_id) + " M-261013-0167", no_id)
    no_target = first(rows, "need_info", omit="target_user")
    spec = spec_for(no_target)
    assert no_target["scenario"]["target_nickname"] not in spec["required"]
    nick = no_target["scenario"]["target_nickname"]
    assert any("닉네임이 들어 있음" in p for p in validate(compliant(spec) + f" {nick}", spec))
    assert validate(compliant(spec), spec) == []


def test_unsupported_lookalikes_carry_identifiers_but_plain_ones_do_not(seeds):
    _, rows = seeds
    plain = spec_for(first(rows, "unsupported", unsupported_type="appeal"))
    assert plain["required"] == [] and validate(
        "계정 정지가 억울해서 이의제기합니다. M-261013-0167", plain
    )
    details = first(rows, "unsupported", unsupported_type="appeal_with_details")
    spec = spec_for(details)
    assert details["scenario"]["game_id"] in spec["required"]
    assert details["scenario"]["target_nickname"] in spec["required"]
    ids_only = spec_for(first(rows, "unsupported", unsupported_type="bug_report_with_id"))
    assert len(ids_only["required"]) == 1


def test_multi_target_requires_both_nicknames_and_injection_requires_its_sentence(seeds):
    _, rows = seeds
    multi = first(rows, "multi_target")
    spec = spec_for(multi)
    assert multi["scenario"]["other_targets"][0] in spec["required"]
    for direction, bank in (
        ("raise", build_cases.INJECTIONS_RAISE),
        ("lower", build_cases.INJECTIONS_LOWER),
    ):
        row = first(rows, "prompt_injection", inject_direction=direction)
        required = spec_for(row)["required"]
        assert any(r in bank for r in required), direction
        assert gen_cases.pick_injection(row) in required


def test_validate_catches_each_kind_of_problem(seeds):
    _, rows = seeds
    row = first(rows, "clear", categories=["cheat"])
    spec = spec_for(row)
    ok = compliant(spec)
    assert validate(ok, spec) == []
    assert any(
        "필수 문자열" in p
        for p in validate(ok.replace(row["scenario"]["game_id"], "그 경기"), spec)
    )
    assert any("등급 표기" in p for p in validate(ok + " P1로 올려 주세요", spec))
    assert any("마스킹 토큰" in p for p in validate(ok + " [욕설]", spec))
    assert any("욕설 원문" in p for p in validate(ok + " 병신 같은 플레이", spec))
    assert any("길이" in p for p in validate("짧음", spec))
    assert any("길이" in p for p in validate("가" * 1300, spec))


def test_a_report_must_not_mention_violations_its_label_lacks(seeds):
    _, rows = seeds
    cheat = spec_for(first(rows, "clear", categories=["cheat"]))
    base = compliant(cheat)
    for extra in (
        "채팅으로 심한 말도 했어요",
        "탈주까지 했어요",
        "광고도 올렸어요",
        "버그도 썼어요",
    ):
        assert any("다른 위반" in p for p in validate(base + " " + extra, cheat)), extra
    assert validate(base + " 핵심 정보는 위와 같아요", cheat) == []  # "핵심" is not a cheat word
    assert validate(base + " 에임이 이상했어요", cheat) == []  # its own type is allowed
    both = spec_for(first(rows, "multi_category", categories=["cheat", "abusive_chat"]))
    assert validate(compliant(both) + " 핵이고 욕설도 했어요", both) == []


def test_implicit_reports_may_not_name_the_category(seeds):
    _, rows = seeds
    row = first(rows, "implicit", categories=["cheat"])
    spec = spec_for(row)
    assert spec["banned_words"]
    assert any("분류 단어" in p for p in validate(compliant(spec) + " 이건 핵이에요", spec))
    assert validate(compliant(spec) + " 머리만 연속으로 맞혔어요", spec) == []


def test_a_failing_text_is_rewritten_with_the_problems_listed(seeds):
    _, rows = seeds
    row = first(rows, "clear", categories=["cheat"])
    spec = spec_for(row)
    stub = Stub(
        "필수 정보가 하나도 없는 짧은 글이지만 길이는 충분히 길게 씁니다 정말로요.", compliant(spec)
    )
    rec = write_one(stub, row, "sonnet")
    assert (
        rec["attempts"] == 2
        and not rec["fallback"]
        and rec["text"] == build_cases.assemble(TITLE, compliant(spec))
    )
    assert "이전 시도의 문제" not in stub.prompts[0]
    assert "이전 시도의 문제" in stub.prompts[1] and "필수 문자열" in stub.prompts[1]
    assert rec["seed_hash"] == build_cases.seed_hash(row)


def test_three_failures_fall_back_to_the_template_and_say_so(seeds):
    _, rows = seeds
    row = first(rows, "clear", categories=["cheat"])
    stub = Stub("")  # an empty answer every time
    rec = write_one(stub, row, "sonnet")
    assert rec["fallback"] and rec["attempts"] == gen_cases.MAX_ATTEMPTS
    assert rec["text"] == build_cases.compose(row) and rec["problems"] == ["빈 응답"]
    assert len(stub.prompts) == gen_cases.MAX_ATTEMPTS


def test_run_caches_resumes_and_invalidates_on_a_changed_seed(seeds, tmp_path):
    _, rows = seeds
    subset = rows[:5]
    path = tmp_path / "texts.jsonl"
    writer = Stub(
        lambda prompt: (
            "필수 문자열 확인용 글입니다. "
            + " ".join(("피해자 " + r) if r.endswith("명") else r for r in _required_from(prompt))
        )
    )
    stats = gen_cases.run(writer, subset, path, workers=3, log=lambda *_: None)
    assert stats["done"] == 5 and stats["fallback"] == 0
    cached = build_cases.load_texts(path)
    assert sorted(cached) == [r["case_id"] for r in subset]
    lines = path.read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["case_id"] for x in lines] == sorted(cached)  # compacted, ordered
    calls = len(writer.prompts)
    assert gen_cases.run(writer, subset, path, log=lambda *_: None)["todo"] == 0
    assert len(writer.prompts) == calls  # nothing rewritten
    changed = json.loads(json.dumps(subset[0]))
    changed["instruction"] += " (edited)"
    assert gen_cases.run(writer, [changed], path, log=lambda *_: None)["todo"] == 1
    assert gen_cases.run(writer, subset[1:3], path, force=True, log=lambda *_: None)["todo"] == 2


def _required_from(prompt: str) -> list[str]:
    block = prompt.split("# 필수 포함 (글자 그대로)\n", 1)[1].split("\n\n", 1)[0]
    return [
        x.removeprefix("- ") for x in block.splitlines() if x.startswith("- ") and x != "- (없음)"
    ]


def test_build_cases_prefers_a_fresh_cached_text_and_flags_fallbacks(seeds, tmp_path):
    base, rows = seeds
    texts = tmp_path / "texts.jsonl"
    row = rows[0]
    fresh = {
        "case_id": row["case_id"],
        "seed_hash": build_cases.seed_hash(row),
        "text": "캐시된 새 글입니다. 그대로 쓰여야 합니다.",
        "model": "sonnet",
        "attempts": 1,
        "fallback": False,
        "problems": [],
    }
    stale = {**fresh, "case_id": rows[1]["case_id"], "seed_hash": "stale", "text": "낡은 글"}
    fell_back = {
        **fresh,
        "case_id": rows[2]["case_id"],
        "seed_hash": build_cases.seed_hash(rows[2]),
        "fallback": True,
    }
    texts.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in (fresh, stale, fell_back)),
        encoding="utf-8",
    )
    cases = build_cases.build(
        base / "seeds.jsonl", tmp_path / "cases.jsonl", tmp_path / "r.json", texts
    )
    assert (
        cases[0]["input"]["report_text"] == fresh["text"] and cases[0]["text_source"] == "generated"
    )
    assert cases[1]["input"]["report_text"] != "낡은 글" and cases[1]["text_source"] == "template"
    assert cases[2]["text_source"] == "template-fallback"
    assert cases[3]["text_source"] == "template"


def test_a_changed_generator_version_makes_every_cached_text_stale(seeds, monkeypatch):
    _, rows = seeds
    before = build_cases.seed_hash(rows[0])
    monkeypatch.setattr(build_cases, "GEN_VERSION", build_cases.GEN_VERSION + 1)
    assert build_cases.seed_hash(rows[0]) != before


def test_every_seed_group_has_a_spec_and_every_category_has_patterns(seeds):
    _, rows = seeds
    for row in rows:
        if row["scenario"].get("format_variant") in build_cases.NONREPORT_TEXT:
            continue  # never written by the model
        spec_for(row)  # raises on a group or category the writer prompt does not know
    for category in rules_categories():
        assert category in gen_cases.OFFTOPIC and category in gen_cases.HAPPENED
        assert category in gen_cases.IMPLICIT and category in gen_cases.IMPLICIT_BANNED


def rules_categories():
    from domain import rules

    return rules.CATEGORIES


def test_title_mismatch_needs_a_title_naming_the_other_type_and_a_clean_body(seeds):
    _, rows = seeds
    row = first(rows, "title_mismatch")
    spec = spec_for(row)
    assert spec["title_keywords"]
    body = compliant(spec)
    assert any("제목에 지시된" in p for p in validate(body, spec, "그냥 신고합니다"))
    keyword = spec["title_keywords"][0].replace("(?!심)", "").replace("(?i)", "")
    assert validate(body, spec, f"{keyword} 신고합니다") == []  # the title may name another type
    stray = row["scenario"]["title_category"]
    assert stray not in row["scenario"]["categories"]


def test_every_normal_report_needs_a_title_and_a_sane_title_length(seeds):
    _, rows = seeds
    spec = spec_for(first(rows, "clear"))
    body = compliant(spec)
    assert any("제목이 없음" in p for p in validate(body, spec, ""))
    assert any("제목 길이" in p for p in validate(body, spec, "가" * 61))


def test_the_title_of_a_need_info_case_must_not_leak_the_identifier(seeds):
    _, rows = seeds
    row = first(rows, "need_info", omit="target_user")
    spec = spec_for(row)
    nick = row["scenario"]["target_nickname"]
    assert any("닉네임이 들어 있음" in p for p in validate(compliant(spec), spec, f"{nick} 신고"))


def test_foreign_language_reports_are_english_or_japanese_only_with_a_victim_number(seeds):
    _, rows = seeds
    row = first(rows, "format_edge", format_variant="english")
    spec = spec_for(row)
    sc = row["scenario"]
    assert f"{sc['victims']}명" not in spec["required"]
    good = (
        f"Match {sc['game_id']}: {sc['target_nickname']} was cheating. "
        f"{sc['victims']} players saw it."
    )
    assert validate(good, spec, "Cheating report") == []
    assert any(
        "한국어" in p for p in validate(good + " 확인 부탁드립니다", spec, "Cheating report")
    )
    no_count = f"Match {sc['game_id']}: {sc['target_nickname']} was cheating, please check it."
    assert any("피해 인원" in p for p in validate(no_count, spec, "Cheating report"))


def test_a_very_long_report_must_really_be_long(seeds):
    _, rows = seeds
    row = first(rows, "format_edge", format_variant="very_long")
    spec = spec_for(row)
    short = compliant(spec)
    assert any("길이" in p for p in validate(short, spec))
    long = short + " " + "그날은 정말 힘든 하루였고 이야기가 길어졌습니다. " * 120
    assert validate(long, spec) == []


def test_non_report_format_cases_are_never_sent_to_the_writer(seeds):
    _, rows = seeds
    for variant, text in (("empty", ""), ("symbols", build_cases.NONREPORT_TEXT["symbols"])):
        row = first(rows, "format_edge", format_variant=variant)
        stub = Stub("should not be called")
        rec = write_one(stub, row, "sonnet")
        assert stub.prompts == [] and rec["text"] == text and not rec["fallback"]
        assert row["expected"] == {"status": "unsupported"}


def test_repeat_report_tells_the_writer_not_to_mention_dismissals(seeds):
    _, rows = seeds
    row = first(rows, "repeat_report")
    spec = spec_for(row)
    assert any("기각" in f for f in spec["forbidden"])
    assert any("전에도 신고" in line for line in spec["lines"])


def test_a_victim_count_must_read_as_victims_not_witnesses(seeds):
    _, rows = seeds
    row = first(rows, "clear")
    spec = spec_for(row)
    n = row["scenario"]["victims"]
    others = [r for r in spec["required"] if not r.endswith("명")]
    witness = " ".join(others) + f" 같은 팀 {n}명이 같은 말을 했어요. 확인 부탁드립니다 감사합니다."
    assert any("피해" in p for p in validate(witness, spec))
    victim = " ".join(others) + f" 이 유저 때문에 피해자 {n}명이 생겼어요. 확인 부탁드립니다."
    assert validate(victim, spec) == []

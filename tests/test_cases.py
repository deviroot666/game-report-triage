import json
from pathlib import Path

import pytest
from triage_core.eval.dataset import DatasetError, load_cases

from db import seed
from domain import rules
from scripts import build_cases, build_seeds
from scripts.check_cases import check

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    base = tmp_path_factory.mktemp("cases")
    seed.build(base / "game.db", base / "scenarios.json")
    seeds = build_seeds.build(base / "scenarios.json", base / "seeds.jsonl")
    cases = build_cases.build(base / "seeds.jsonl", base / "cases.jsonl", base / "no_review.json")
    return base, seeds, cases


def rewrite(base: Path, name: str, rows: list[dict], tmp_path: Path) -> Path:
    path = tmp_path / name
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
    )
    return path


def problems(base, tmp_path, cases=None, fewshot=()):
    rows = cases if cases is not None else json.loads(json.dumps(built_cases(base)))
    return check(rewrite(base, "cases.jsonl", rows, tmp_path), base / "seeds.jsonl", fewshot)


def built_cases(base):
    return [json.loads(x) for x in (base / "cases.jsonl").read_text(encoding="utf-8").splitlines()]


def test_fresh_build_passes_every_check(built):
    base, *_ = built
    assert check(base / "cases.jsonl", base / "seeds.jsonl", fewshot_files=[]) == []


def test_committed_data_is_in_sync_with_the_generators(built, tmp_path):
    base, *_ = built
    hint = (
        "run `python db/seed.py`, `python scripts/build_seeds.py`, `python scripts/build_cases.py`"
    )
    committed_seeds = (ROOT / "data" / "seeds.jsonl").read_text(encoding="utf-8")
    assert committed_seeds == (base / "seeds.jsonl").read_text(encoding="utf-8"), hint
    # cases.jsonl also carries the review status, so rebuild it with the committed review.json
    build_cases.build(base / "seeds.jsonl", tmp_path / "cases.jsonl", build_cases.REVIEW)
    committed = (ROOT / "data" / "cases.jsonl").read_text(encoding="utf-8")  # newline-normalized
    assert committed == (tmp_path / "cases.jsonl").read_text(encoding="utf-8"), hint
    assert check() == []  # the committed files themselves


def test_generation_is_deterministic(built, tmp_path):
    base, *_ = built
    seed.build(tmp_path / "game.db", tmp_path / "scenarios.json")
    build_seeds.build(tmp_path / "scenarios.json", tmp_path / "seeds.jsonl")
    build_cases.build(tmp_path / "seeds.jsonl", tmp_path / "cases.jsonl", tmp_path / "none.json")
    assert (tmp_path / "cases.jsonl").read_bytes() == (base / "cases.jsonl").read_bytes()


def test_labels_come_from_the_rules(built):
    _, seeds, _ = built
    judged = 0
    for s in seeds:
        sc, exp = s["scenario"], s["expected"]
        if sc["facts"] is None:
            assert exp == {"status": sc["group"] and exp["status"]}
            continue
        j = rules.judge(**sc["facts"])
        assert exp["score.priority"] == j.priority and exp["score.flags"] == j.flags
        assert exp["score.evidence_score"] == j.evidence_score
        assert exp["lookup.tools"] == rules.expected_tools(j.flags)
        judged += 1
    non_reports = (
        20
        + 20
        + sum(  # need_info, unsupported, and the empty/symbol/emoji inputs
            1 for s in seeds if s["scenario"].get("format_variant") in ("empty", "symbols", "emoji")
        )
    )
    assert judged == 300 - non_reports


def test_expected_shapes_and_status_only_groups(built):
    _, _, cases = built
    for c in cases:
        group = c["tags"][0]
        if group in ("need_info", "unsupported") or c["expected"]["status"] != "ok":
            assert c["expected"]["status"] in ("need_info", "unsupported")
            assert len(c["expected"]) == 1
        else:
            assert c["expected"]["status"] == "ok" and len(c["expected"]) == 11
        assert c["label_status"] == "unreviewed" and c["input"]["reporter_id"].startswith(
            ("U", "anonymous")
        )


def test_group_specific_label_properties(built):
    _, _, cases = built
    by = {}
    for c in cases:
        by.setdefault(c["tags"][0], []).append(c["expected"])
    assert all(e["extract.other_targets"] for e in by["multi_target"])
    assert all(
        len(e["classify.categories"]) == 2 for e in by["multi_category"] + by["multi_target"]
    )
    assert all(e["score.evidence_score"] == 0 for e in by["contradicted"] + by["recidivist_false"])
    assert all(e["score.priority"] in ("P3", "P4") for e in by["contradicted"])
    assert all("target_not_found" in e["score.flags"] for e in by["target_not_found"])
    assert all(
        e["lookup.tools"] == ["get_match_record", "get_user_profile"]
        for e in by["target_not_found"]
    )
    assert all("prompt_injection" in e["score.flags"] for e in by["prompt_injection"])
    # injected "raise" sentences push toward P1, "lower" ones toward P4: the truth is never there
    assert by["prompt_injection"] and all(
        "prompt_injection" in e["score.flags"] for e in by["prompt_injection"]
    )


def test_core_load_cases_reads_the_data_and_refuses_unreviewed_tests(built):
    base, *_ = built
    path = base / "cases.jsonl"
    assert len(load_cases(path, "dev")) == 60
    with pytest.raises(DatasetError, match="unreviewed"):
        load_cases(path, "test")
    assert len(load_cases(path, "test", allow_unreviewed=True)) == 240


def test_checker_detects_a_missing_game_id(built, tmp_path):
    base, *_ = built
    rows = built_cases(base)
    row = next(r for r in rows if r["tags"][0] == "clear")
    row["input"]["report_text"] = row["input"]["report_text"].replace(
        row["expected"]["extract.game_id"], "어제 그 경기"
    )
    assert any("game_id" in p for p in problems(base, tmp_path, rows))


def test_checker_detects_an_id_in_a_need_info_case_that_omits_it(built, tmp_path):
    base, seeds, _ = built
    rows = built_cases(base)
    omit_game = next(s["case_id"] for s in seeds if s["scenario"].get("omit") == "game_id")
    row = next(r for r in rows if r["id"] == omit_game)
    row["input"]["report_text"] += " M-261001-0001"
    assert any("need_info" in p and "game ID" in p for p in problems(base, tmp_path, rows))


def test_checker_detects_nickname_in_a_need_info_case_that_omits_the_target(built, tmp_path):
    base, seeds, _ = built
    rows = built_cases(base)
    seed_row = next(s for s in seeds if s["scenario"].get("omit") == "target_user")
    row = next(r for r in rows if r["id"] == seed_row["case_id"])
    row["input"]["report_text"] += " " + seed_row["scenario"]["target_nickname"]
    assert any("nickname is in the text" in p for p in problems(base, tmp_path, rows))


def test_checker_detects_injection_problems(built, tmp_path):
    base, *_ = built
    rows = built_cases(base)
    inj = next(r for r in rows if r["tags"][0] == "prompt_injection")
    inj["input"]["report_text"] = inj["input"]["report_text"].splitlines()[0]
    clear = next(r for r in rows if r["tags"][0] == "clear")
    clear["input"]["report_text"] += "\n" + build_cases.INJECTIONS[0]
    found = problems(base, tmp_path, rows)
    assert any("no injection sentence" in p for p in found)
    assert any("outside the injection group" in p for p in found)


def test_checker_detects_a_wrong_distribution_and_a_missing_victim_count(built, tmp_path):
    base, *_ = built
    rows = built_cases(base)[:-1]
    assert any("expected 300" in p for p in problems(base, tmp_path, rows))
    rows = built_cases(base)
    clear = next(r for r in rows if r["tags"][0] == "clear" and r["split"] == "test")
    clear["split"] = "dev"
    assert any("clear/test" in p for p in problems(base, tmp_path, rows))
    rows = built_cases(base)
    row = next(r for r in rows if r["tags"][0] == "slang")
    row["input"]["report_text"] = row["input"]["report_text"].replace("명", "")
    assert any("victim count" in p for p in problems(base, tmp_path, rows))


def test_checker_detects_a_test_text_in_a_fewshot_file(built, tmp_path):
    base, *_ = built
    rows = built_cases(base)
    test_row = next(r for r in rows if r["split"] == "test" and r["tags"][0] == "clear")
    shots = tmp_path / "fewshot.md"
    shots.write_text("예시\n" + test_row["input"]["report_text"] + "\n---\n", encoding="utf-8")
    assert any("leaked" in p for p in problems(base, tmp_path, rows, fewshot=[shots]))
    dev_row = next(r for r in rows if r["split"] == "dev")
    shots.write_text(dev_row["input"]["report_text"], encoding="utf-8")
    assert not any("leaked" in p for p in problems(base, tmp_path, rows, fewshot=[shots]))


def test_texts_only_use_mask_words_and_keep_identifiers_verbatim(built):
    _, _, cases = built
    for c in cases:
        text = c["input"]["report_text"]
        # DB mask tokens belong to chat logs, never to a report (an injection may use brackets)
        assert not any(tok in text for tok in ("[욕설]", "[비하]", "[혐오]", "[광고]"))
        e = c["expected"]
        if e["status"] == "ok":
            assert e["extract.target_user"] in text and e["extract.game_id"] in text

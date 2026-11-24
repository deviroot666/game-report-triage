import json
import re
from pathlib import Path

import pytest
from triage_core.pipeline import build_request

from db import seed
from domain.chain import build_chain
from domain.schemas import Analysis, Classification, Extraction, Score
from scripts import build_fewshot
from scripts.check_cases import check

ROOT = Path(__file__).resolve().parent.parent
STEPS = {
    "classify": Classification,
    "extract": Extraction,
    "merged": Analysis,
    "score": Score,
}


def blocks(step: str) -> list[str]:
    text = (ROOT / "prompts" / step / "fewshot.md").read_text(encoding="utf-8")
    return [b.strip() for b in re.split(r"^---\s*$", text, flags=re.MULTILINE) if b.strip()]


def parts(block: str) -> tuple[str, dict]:
    head, _, tail = block.partition("\nOutput:\n")
    return head.removeprefix("Input:\n"), json.loads(tail)


def cases():
    path = ROOT / "data" / "cases.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


@pytest.mark.parametrize("step", STEPS)
def test_three_examples_per_step_and_outputs_match_the_schema(step):
    found = blocks(step)
    assert len(found) == 3
    for block in found:
        _, output = parts(block)
        STEPS[step].model_validate(output)


def test_examples_use_dev_texts_only():
    dev = {c["input"]["report_text"] for c in cases() if c["split"] == "dev"}
    test = {c["input"]["report_text"] for c in cases() if c["split"] == "test"}
    for step in STEPS:
        for block in blocks(step):
            text, _ = parts(block)
            if step == "score":  # "신고자 ID: ...\n신고 원문:\n<text>\nFacts:\n..."
                text = text.split("신고 원문:\n", 1)[1].split("\nFacts:\n", 1)[0]
            assert text in dev and text not in test, (step, text[:30])
    assert check() == []  # the repo's own leak check, with the real few-shot files


def test_normal_compound_and_missing_examples():
    classify = [parts(b)[1] for b in blocks("classify")]
    assert [len(o["categories"]) for o in classify] == [1, 2, 1]
    extract = [parts(b)[1] for b in blocks("extract")]
    assert [o["answer_status"] for o in extract] == ["ready", "ready", "need_info"]
    assert extract[2]["game_id"] is None and extract[2]["missing_fields"] == ["game_id"]
    assert extract[2]["follow_up_questions"]
    score = [parts(b)[1] for b in blocks("score")]
    assert score[2]["flags"] == ["match_not_found"] and score[2]["evidence_score"] == 1
    assert score[2]["claim_checks"][0]["fact"] is None


def test_score_claims_cite_facts_about_their_own_category():
    needles = {"핵(비인가 프로그램) 사용": "헤드샷률", "욕설·비하 채팅": "욕설·비하 채팅"}
    seen = set()
    for block in blocks("score"):
        for check_ in parts(block)[1]["claim_checks"]:
            if check_["fact"] is None:
                continue
            assert needles[check_["claim"]] in check_["fact"], check_
            seen.add(check_["claim"])
    assert seen == set(needles)  # both a cheat claim and a chat claim are shown


def test_score_example_points_add_up_to_the_priority_score():
    for block in blocks("score"):
        out = parts(block)[1]
        total = (
            out["severity_points"]
            + out["evidence_points"]
            + out["recidivism_points"]
            + out["impact_points"]
        )
        assert total == out["priority_score"]


def test_committed_fewshot_files_are_in_sync_with_the_generator(tmp_path):
    seed.build(tmp_path / "game.db", tmp_path / "scenarios.json")
    build_fewshot.build(tmp_path / "game.db", out=tmp_path / "prompts")
    for step in STEPS:
        committed = (ROOT / "prompts" / step / "fewshot.md").read_text(encoding="utf-8")
        generated = (tmp_path / "prompts" / step / "fewshot.md").read_text(encoding="utf-8")
        assert generated == committed, (
            f"prompts/{step}/fewshot.md is stale: run `python scripts/build_fewshot.py`"
        )


def test_fewshot_three_puts_all_examples_in_the_static_system_blocks():
    run_vars = {"fewshot": 3, "cot": False, "rubric": "v2", "context": "full", "reminder": False}
    chain = build_chain(run_vars)
    for step in chain.steps:
        if step.name not in STEPS:
            continue
        req = build_request(step, {}, {"report_text": "본문", "reporter_id": "U1"}, run_vars)
        examples = req.system_blocks[-1]["text"]
        assert examples.startswith("# Examples") and examples.count("Output:") == 3
        assert req.system_blocks[-1]["cache_control"] == {"type": "ephemeral"}
        assert "본문" not in examples
    one = build_request(
        chain.steps[0], {}, {"report_text": "본문"}, {**run_vars, "fewshot": 1}
    ).system_blocks[-1]["text"]
    assert one.count("Output:") == 1

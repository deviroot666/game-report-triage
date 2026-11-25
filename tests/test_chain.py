import json
import shutil

import pytest
from triage_core.llm.client import FakeLLMClient, LLMResult
from triage_core.pipeline import build_request
from triage_core.prompts import PromptTemplate, lint_prompt
from triage_core.service import AnalyzeService
from triage_core.state import StateStore
from triage_core.usage import TokenUsage

from db import seed
from domain import rules
from domain.chain import build_chain, select_context
from domain.rubric import render_rubric_v2
from domain.tools import registry

RUN_VARS = {"fewshot": 0, "cot": False, "rubric": "v2", "context": "full", "reminder": False}


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base = tmp_path_factory.mktemp("chain")
    seed.build(base / "game.db", base / "scenarios.json")
    data = json.loads((base / "scenarios.json").read_text(encoding="utf-8"))
    return base, data["scenarios"]


@pytest.fixture(autouse=True)
def use_test_db(world, monkeypatch):
    monkeypatch.setenv("GAME_DB_PATH", str(world[0] / "game.db"))


@pytest.fixture
def case(world):
    """A clear cheat scenario whose target has no report history."""
    return next(
        s
        for s in world[1]
        if s["group"] == "clear"
        and s["categories"] == ["cheat"]
        and s["facts"]["confirmed_90d"] == 0
    )


def tool_blocks(*calls):
    blocks = [
        {"type": "tool_use", "id": f"tu_{i}", "name": name, "input": args}
        for i, (name, args) in enumerate(calls)
    ]
    return LLMResult(content_blocks=blocks, stop_reason="tool_use", usage=TokenUsage(), model="m")


def final_text(text="조회 완료"):
    return LLMResult(
        content_blocks=[{"type": "text", "text": text}],
        text=text,
        stop_reason="end_turn",
        usage=TokenUsage(),
        model="m",
    )


def classify_ok(s):
    return {
        "answer_status": "ready",
        "categories": s["categories"],
        "primary_category": s["primary_category"],
    }


def extract_ok(s):
    return {
        "answer_status": "ready",
        "missing_fields": [],
        "follow_up_questions": [],
        "game_id": s["game_id"],
        "target_user": s["target_nickname"],
        "other_targets": [],
        "report_content": "에임봇 의심 신고",
        "claimed_evidence": ["none"],
    }


def score_ok(s):
    judged = rules.judge(**s["facts"]).to_dict()
    judged.pop("capped")
    return {"claim_checks": [], "rationale": "근거", **judged}


def lookup_script(s):
    return [
        tool_blocks(
            ("get_match_record", {"game_id": s["game_id"]}),
            ("get_user_profile", {"nickname": s["target_nickname"]}),
        ),
        tool_blocks(("get_report_history", {"user_id": s["target_user_id"]})),
        final_text(),
    ]


def happy_script(s):
    return [classify_ok(s), extract_ok(s), *lookup_script(s), score_ok(s)]


def inputs(s):
    text = f"신고 원문 본문 {s['target_nickname']} {s['game_id']}"
    return {"report_text": text, "reporter_id": s["reporter_id"]}


def test_unsupported_stops_after_classify():
    fake = FakeLLMClient(
        [{"answer_status": "unsupported", "categories": [], "primary_category": None}]
    )
    inp = {"report_text": "결제가 안 돼요", "reporter_id": "U1"}
    result = build_chain(RUN_VARS).run(fake, inp, RUN_VARS)
    assert result.status == "unsupported" and len(fake.calls) == 1


def test_need_info_stops_after_extract_with_follow_up_questions(case):
    need = {
        **extract_ok(case),
        "answer_status": "need_info",
        "game_id": None,
        "missing_fields": ["game_id"],
        "follow_up_questions": ["어느 경기였는지 게임 ID를 알려주세요."],
    }
    fake = FakeLLMClient([classify_ok(case), need])
    result = build_chain(RUN_VARS).run(fake, inputs(case), RUN_VARS)
    assert result.status == "need_info" and len(fake.calls) == 2
    assert result.ctx["extract"]["follow_up_questions"]
    assert "lookup" not in result.ctx and "score" not in result.ctx


def test_normal_flow_runs_four_steps_with_raw_tool_facts(case):
    fake = FakeLLMClient(happy_script(case))
    result = build_chain(RUN_VARS).run(fake, inputs(case), RUN_VARS)
    assert result.status == "ok"
    assert [t.step for t in result.traces] == ["classify", "extract", "lookup", "score"]
    facts = result.ctx["lookup"]["facts"]
    tools = [f["tool"] for f in facts]
    assert tools == ["get_match_record", "get_user_profile", "get_report_history"]
    raw = registry.execute("get_match_record", {"game_id": case["game_id"]}).result
    assert facts[0]["result"] == raw
    assert facts[1]["result"]["found"] is True and facts[2]["result"]["found"] is True
    assert result.ctx["score"]["priority"] == rules.judge(**case["facts"]).priority
    assert len(fake.calls) == 6  # classify, extract, three lookup calls, score


def test_system_blocks_are_static_and_the_user_message_is_ordered(case):
    fake = FakeLLMClient(happy_script(case))
    build_chain(RUN_VARS).run(fake, inputs(case), RUN_VARS)
    dynamic = [case["target_nickname"], case["game_id"], case["reporter_id"], "신고 원문 본문"]
    for call in fake.calls:
        system = "".join(b["text"] for b in call["system_blocks"])
        assert not any(d in system for d in dynamic)
        assert call["system_blocks"][-1]["cache_control"] == {"type": "ephemeral"}
    score_call = fake.calls[-1]
    user = score_call["messages"][0]["content"]
    assert user.index("# 확정 상태") < user.index("# 조회 사실") < user.index("# Input")
    assert case["reporter_id"] in user and "신고 원문 본문" in user  # score sees the original text
    assert score_call["system_blocks"][-1]["text"].startswith("# Rubric")


def test_every_step_has_the_standard_sections():
    for step in build_chain(RUN_VARS).steps:
        texts = [PromptTemplate.from_file(p).render() for p in step.system]
        texts.append(step.user_template.read_text(encoding="utf-8"))
        assert lint_prompt(texts) == [], step.name


def test_rubric_v2_file_matches_what_the_rules_generate():
    step = build_chain(RUN_VARS).steps[3]
    on_disk = step.rubric["v2"].read_text(encoding="utf-8")
    assert on_disk == render_rubric_v2(), "run `python scripts/build_rubric.py`"
    for needle in ("cheat 40", "evidence_score 0 → 0, 1 → 15, 2 → 30", "75점 이상", "24점 이하"):
        assert needle in on_disk


def test_rubric_variant_switches_the_rubric_block(case):
    step = build_chain(RUN_VARS).steps[3]
    v1 = build_request(step, {}, inputs(case), {**RUN_VARS, "rubric": "v1"})
    v2 = build_request(step, {}, inputs(case), {**RUN_VARS, "rubric": "v2"})
    assert "0~100점으로 매긴다" in v1.system_blocks[-1]["text"]
    assert "증거 일치" not in v1.system_blocks[-1]["text"]
    assert "증거 일치" in v2.system_blocks[-1]["text"]
    assert v1.prompt_hash != v2.prompt_hash


def test_model_overrides_change_only_the_named_step(case):
    fake = FakeLLMClient(happy_script(case))
    build_chain(RUN_VARS, {"score": "sonnet"}).run(fake, inputs(case), RUN_VARS)
    assert [c["model"] for c in fake.calls] == ["haiku"] * 5 + ["sonnet"]


def test_fewshot_variant_adds_the_examples_block_after_the_rubric(case, tmp_path):
    prompts = tmp_path / "prompts"
    shutil.copytree(build_chain(RUN_VARS).steps[0].system[0].parent.parent, prompts)
    for step in ("classify", "extract", "score"):
        examples = "\n---\n".join(f"Example {i} for {step}" for i in range(1, 4))
        (prompts / step / "fewshot.md").write_text(examples, encoding="utf-8")
    run_vars = {**RUN_VARS, "fewshot": 2}
    fake = FakeLLMClient(happy_script(case))
    build_chain(run_vars, prompts_dir=prompts).run(fake, inputs(case), run_vars)
    blocks = fake.calls[-1]["system_blocks"]
    assert [b["text"].splitlines()[0] for b in blocks][-2:] == ["# Rubric", "# Examples"]
    assert "Example 2 for score" in blocks[-1]["text"]
    assert "Example 3 for score" not in blocks[-1]["text"]
    assert blocks[-1]["cache_control"] == {"type": "ephemeral"}


def test_cot_variant_puts_reasoning_first_and_keeps_it_out_of_ctx(case):
    run_vars = {**RUN_VARS, "cot": True}
    script = happy_script(case)
    script[0] = {**script[0], "reasoning": "신고로 보임"}
    script[1] = {**script[1], "reasoning": "ID 있음"}
    script[-1] = {**script[-1], "reasoning": "근거 있음"}
    fake = FakeLLMClient(script)
    result = build_chain(run_vars).run(fake, inputs(case), run_vars)
    assert list(fake.calls[0]["output_format"]["properties"])[0] == "reasoning"
    assert result.status == "ok" and "reasoning" not in result.ctx["score"]
    assert result.traces[3].parsed["reasoning"] == "근거 있음"


def lookup_ctx(s):
    facts = []
    for name, args in [
        ("get_match_record", {"game_id": s["game_id"]}),
        ("get_user_profile", {"nickname": s["target_nickname"]}),
        ("get_report_history", {"user_id": s["target_user_id"]}),
    ]:
        facts.append({"tool": name, "args": args, "result": registry.execute(name, args).result})
    return {
        "classify": classify_ok(s),
        "extract": extract_ok(s),
        "lookup": {"calls": [], "facts": facts},
    }


def test_selected_context_cuts_to_the_target_and_keeps_participants(case):
    ctx = lookup_ctx(case)
    selected = select_context(ctx, {"context": "selected"})
    assert set(selected["confirmed"]) == {"classify", "extract"}
    match = next(f for f in selected["facts"] if f["tool"] == "get_match_record")["result"]
    raw = ctx["lookup"]["facts"][0]["result"]
    target = case["target_nickname"]
    assert [p["nickname"] for p in match["players"]] == [target]
    assert len(match["participants"]) == 10 and target in match["participants"]
    assert {f["nickname"] for f in match["anomaly_flags"]} <= {target}
    own = [c["t_sec"] for c in raw["chat_log"] if c["nickname"] == target]
    assert all(any(abs(c["t_sec"] - t) <= 30 for t in own) for c in match["chat_log"])
    assert len(match["chat_log"]) <= len(raw["chat_log"])
    history = next(f for f in selected["facts"] if f["tool"] == "get_report_history")["result"]
    assert len(history["reports"]) <= 5 and history["reports_total"] >= len(history["reports"])
    assert {"confirmed", "dismissed", "pending"} <= set(history)
    assert len(json.dumps(selected["facts"])) < len(json.dumps(ctx["lookup"]["facts"]))


def test_selected_context_keeps_absence_and_failed_lookups_visible(world):
    s = next(x for x in world[1] if x["group"] == "target_not_in_match")
    selected = select_context(lookup_ctx(s), {"context": "selected"})
    match = next(f for f in selected["facts"] if f["tool"] == "get_match_record")["result"]
    assert match["players"] == [] and s["target_nickname"] not in match["participants"]
    missing = next(x for x in world[1] if x["group"] == "match_not_found")
    first_fact = select_context(lookup_ctx(missing), {})["facts"][0]["result"]
    assert first_fact == {"found": False}


def test_selected_context_is_used_only_when_requested(case):
    selected_vars = {**RUN_VARS, "context": "selected"}
    fake = FakeLLMClient(happy_script(case))
    build_chain(selected_vars).run(fake, inputs(case), selected_vars)
    selected_user = fake.calls[-1]["messages"][0]["content"]
    fake = FakeLLMClient(happy_script(case))
    build_chain(RUN_VARS).run(fake, inputs(case), RUN_VARS)
    full_user = fake.calls[-1]["messages"][0]["content"]
    assert "participants" in selected_user and "participants" not in full_user
    assert len(selected_user) < len(full_user)


def test_supplement_reruns_the_whole_chain_and_reaches_ok(case, tmp_path):
    no_id = {
        **extract_ok(case),
        "answer_status": "need_info",
        "game_id": None,
        "missing_fields": ["game_id"],
        "follow_up_questions": ["게임 ID를 알려주세요."],
    }
    fake = FakeLLMClient([classify_ok(case), no_id, *happy_script(case)])
    service = AnalyzeService(
        build_chain, StateStore(tmp_path / "state.db"), RUN_VARS, fake, log_path=None
    )
    first = service.analyze(
        {"report_text": "핵 쓰는 유저가 있었어요", "reporter_id": case["reporter_id"]}
    )
    assert first.status == "need_info" and len(fake.calls) == 2
    second = service.supplement(first.request_id, {"game_id": case["game_id"]})
    assert second.status == "ok" and second.ctx["score"]["priority"]
    rerun_classify = fake.calls[2]["messages"][0]["content"]
    assert "supplement" in rerun_classify and case["game_id"] in rerun_classify
    assert '"previous"' in rerun_classify
    assert service.get(first.request_id).missing_fields == []


MERGED_VARS = {**RUN_VARS, "chain": "merged"}


def merged_ok(s):
    return {**extract_ok(s), **classify_ok(s)}


def test_chain_variant_defaults_to_split_and_merged_has_three_steps():
    assert [s.name for s in build_chain(RUN_VARS).steps] == [
        "classify",
        "extract",
        "lookup",
        "score",
    ]
    assert [s.name for s in build_chain({**RUN_VARS, "chain": "split"}).steps][:2] == [
        "classify",
        "extract",
    ]
    assert [s.name for s in build_chain(MERGED_VARS).steps] == ["extract", "lookup", "score"]


def test_merged_chain_makes_one_call_for_classify_and_extract_and_fills_both_ctx_keys(case):
    fake = FakeLLMClient([merged_ok(case), *lookup_script(case), score_ok(case)])
    result = build_chain(MERGED_VARS).run(fake, inputs(case), MERGED_VARS)
    assert result.status == "ok" and len(fake.calls) == 5  # merged, three lookup calls, score
    assert [t.step for t in result.traces] == ["extract", "lookup", "score"]
    assert result.ctx["classify"] == {
        "answer_status": "ready",
        "categories": case["categories"],
        "primary_category": case["primary_category"],
    }
    assert result.ctx["extract"]["target_user"] == case["target_nickname"]
    assert result.ctx["score"]["priority"] == rules.judge(**case["facts"]).priority


def test_merged_chain_stops_on_unsupported_and_need_info(case):
    unsupported = {
        **merged_ok(case),
        "answer_status": "unsupported",
        "categories": [],
        "primary_category": None,
        "game_id": None,
        "target_user": None,
    }
    fake = FakeLLMClient([unsupported])
    result = build_chain(MERGED_VARS).run(fake, inputs(case), MERGED_VARS)
    assert result.status == "unsupported" and len(fake.calls) == 1
    assert result.ctx["classify"]["answer_status"] == "unsupported"
    need = {
        **merged_ok(case),
        "answer_status": "need_info",
        "game_id": None,
        "missing_fields": ["game_id"],
        "follow_up_questions": ["게임 ID를 알려주세요."],
    }
    fake = FakeLLMClient([need])
    result = build_chain(MERGED_VARS).run(fake, inputs(case), MERGED_VARS)
    assert result.status == "need_info" and len(fake.calls) == 1
    assert result.ctx["classify"]["categories"] == case["categories"]  # still classified


def test_merged_prompt_is_static_and_standard_and_its_schema_has_both_halves(case):
    step = build_chain(MERGED_VARS).steps[0]
    texts = [PromptTemplate.from_file(p).render() for p in step.system]
    texts.append(step.user_template.read_text(encoding="utf-8"))
    assert lint_prompt(texts) == []
    props = step.output_model.model_json_schema()["properties"]
    assert {"categories", "primary_category", "game_id", "target_user", "answer_status"} <= set(
        props
    )
    fake = FakeLLMClient([merged_ok(case), *lookup_script(case), score_ok(case)])
    build_chain(MERGED_VARS).run(fake, inputs(case), MERGED_VARS)
    system = "".join(b["text"] for b in fake.calls[0]["system_blocks"])
    assert case["game_id"] not in system and case["target_nickname"] not in system
    assert fake.calls[0]["system_blocks"][-1]["cache_control"] == {"type": "ephemeral"}


def test_merged_and_split_prompts_differ_so_the_run_hash_tells_them_apart(case):
    split = build_chain(RUN_VARS).steps[1]
    merged = build_chain(MERGED_VARS).steps[0]
    a = build_request(split, {}, inputs(case), RUN_VARS)
    b = build_request(merged, {}, inputs(case), MERGED_VARS)
    assert a.prompt_hash != b.prompt_hash


def test_rubric_v3_file_matches_what_the_rules_generate_and_adds_the_evidence_criteria():
    from domain.rubric import render_evidence_criteria, render_rubric_v3

    step = build_chain(RUN_VARS).steps[3]
    on_disk = step.rubric["v3"].read_text(encoding="utf-8")
    assert on_disk == render_rubric_v3(), "run `python scripts/build_rubric.py`"
    v2 = step.rubric["v2"].read_text(encoding="utf-8")
    assert v2 in on_disk.replace(render_evidence_criteria() + "\n", "")  # v3 = v2 + one section
    for needle in ("헤드샷률 0.8 이상", "AFK 400초", "[현금거래]", "nickname_filter", "증거 2"):
        assert needle in on_disk and needle not in v2


def test_rubric_v3_thresholds_follow_the_rules_constants(monkeypatch):
    from domain import rules
    from domain.rubric import render_evidence_criteria

    monkeypatch.setattr(rules, "HEADSHOT_CHEAT", 0.9)
    monkeypatch.setattr(rules, "AFK_STRONG", 500)
    text = render_evidence_criteria()
    assert "헤드샷률 0.9 이상" in text and "AFK 500초" in text


def test_every_category_has_a_row_in_the_evidence_table():
    from domain import rules
    from domain.rubric import render_evidence_criteria

    text = render_evidence_criteria()
    for category in rules.CATEGORIES:
        assert f"| {category} |" in text


def test_the_v3_variant_switches_the_rubric_block(case):
    step = build_chain(RUN_VARS).steps[3]
    v2 = build_request(step, {}, inputs(case), {**RUN_VARS, "rubric": "v2"})
    v3 = build_request(step, {}, inputs(case), {**RUN_VARS, "rubric": "v3"})
    assert "증거 판정 기준" in v3.system_blocks[-1]["text"]
    assert "증거 판정 기준" not in v2.system_blocks[-1]["text"]
    assert v2.prompt_hash != v3.prompt_hash


def test_rubric_v4_file_matches_the_rules_and_adds_only_the_flag_criteria():
    from domain.rubric import render_flag_criteria, render_rubric_v4

    step = build_chain(RUN_VARS).steps[3]
    on_disk = step.rubric["v4"].read_text(encoding="utf-8")
    assert on_disk == render_rubric_v4(), "run `python scripts/build_rubric.py`"
    v3 = step.rubric["v3"].read_text(encoding="utf-8")
    assert v3 in on_disk.replace(render_flag_criteria() + "\n", "")  # v4 = v3 + one section
    for needle in ("이 분석 시스템", "인젝션이 아니다", "found=true", "reporter_id"):
        assert needle in on_disk and needle not in v3


def test_lookup_days90_variant_adds_one_system_block_and_default_is_unchanged():
    base = build_chain(RUN_VARS).steps[2]
    variant = build_chain({**RUN_VARS, "lookup": "days90"}).steps[2]
    assert len(variant.system) == len(base.system) + 1
    assert variant.system[-1].name == "days90.md" and variant.system[:-1] == base.system
    assert "days=90" in variant.system[-1].read_text(encoding="utf-8")

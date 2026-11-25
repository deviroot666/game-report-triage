"""classify -> extract -> lookup -> score (SPEC §4). Contract for triage.yaml `chain_factory`."""

from dataclasses import dataclass
from pathlib import Path

from triage_core.pipeline import Chain, LLMStep, ToolStep

from domain.schemas import Analysis, Classification, Extraction, Score
from domain.tools import registry

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
DEFAULT_MODELS = {"classify": "haiku", "extract": "haiku", "lookup": "haiku", "score": "haiku"}
CHAT_WINDOW_SEC = 30  # selected context: chat lines within this many seconds of the target's
RECENT_REPORTS = 5  # selected context: how many recent reports of the history to keep


def _is_tool_output(value) -> bool:
    return isinstance(value, dict) and "facts" in value and "calls" in value


def _trim_match(result: dict, target: str | None) -> dict:
    """Keep the target's row, flags and chat (+-30s). Everything else is cut."""
    if not result.get("found"):
        return result
    own = [p for p in result["players"] if p["nickname"] == target]
    own_times = [c["t_sec"] for c in result["chat_log"] if c["nickname"] == target]
    near = [
        c
        for c in result["chat_log"]
        if any(abs(c["t_sec"] - t) <= CHAT_WINDOW_SEC for t in own_times)
    ]
    return {
        "found": True,
        "game_id": result["game_id"],
        "mode": result["mode"],
        "map": result["map"],
        "played_at": result["played_at"],
        "participants": [p["nickname"] for p in result["players"]],
        "players": own,
        "anomaly_flags": [f for f in result["anomaly_flags"] if f["nickname"] == target],
        "chat_log": near,
    }


def _trim_history(result: dict) -> dict:
    if not result.get("found"):
        return result
    return {
        **{k: v for k, v in result.items() if k != "reports"},
        "reports_total": len(result["reports"]),
        "reports": result["reports"][-RECENT_REPORTS:],
    }


def select_context(ctx: dict, run_vars: dict) -> dict:
    """Context selector for `context: selected` (SPEC §5.4).

    Returns the reserved keys `confirmed` and `facts`. The match record is cut to the target
    (the list of participant nicknames stays so absence from the match is still visible); the
    history keeps its counts and the latest reports.

    Deviation to report: the SPEC also keeps the reporter's rows, but a selector only receives
    (ctx, run_vars) and the reporter id is in the chain inputs, not in ctx. The rules never use
    reporter stats, so nothing label-relevant is cut.
    """
    confirmed = {k: v for k, v in ctx.items() if not _is_tool_output(v)}
    target = (ctx.get("extract") or {}).get("target_user")
    facts: list[dict] = []
    for value in ctx.values():
        if not _is_tool_output(value):
            continue
        for fact in value["facts"]:
            if fact in facts:
                continue
            result = fact["result"]
            if fact["tool"] == "get_match_record":
                result = _trim_match(result, target)
            elif fact["tool"] == "get_report_history":
                result = _trim_history(result)
            facts.append({**fact, "result": result})
    return {"confirmed": confirmed, "facts": facts}


def stop_if(ctx: dict) -> str | None:
    """Stop on the model's own answer_status; nothing is enforced in code (it is evaluated)."""
    classify = ctx.get("classify")
    if classify and classify["answer_status"] == "unsupported":
        return "unsupported"
    extract = ctx.get("extract")
    if extract and extract["answer_status"] in ("need_info", "unsupported"):
        return extract["answer_status"]
    return None


@dataclass
class MergedStep(LLMStep):
    """classify + extract in ONE call (`chain: merged`).

    The step is named `extract` (it uses the extract model alias). It writes `ctx["classify"]`
    itself, so everything downstream (stop_if, the selector, grading paths `classify.*` and
    `extract.*`, the screen) works unchanged on both chain variants.
    """

    def run(self, client, ctx: dict, inputs: dict, run_vars: dict, params: dict | None = None):
        output, trace = super().run(client, ctx, inputs, run_vars, params=params)
        if output is not None:
            unsupported = output["answer_status"] == "unsupported"
            ctx["classify"] = {
                "answer_status": "unsupported" if unsupported else "ready",
                "categories": output["categories"],
                "primary_category": output["primary_category"],
            }
        return output, trace


def _lookup_step(p: Path, models: dict, run_vars: dict | None = None) -> ToolStep:
    system = [p / "lookup" / "system.md"]
    if (run_vars or {}).get("lookup") == "days90":  # prompt_variant.lookup (default: none)
        system.append(p / "lookup" / "days90.md")
    return ToolStep(
        name="lookup",
        model=models["lookup"],
        system=system,
        user_template=p / "lookup" / "user.md",
        tools=registry,
        max_tool_rounds=3,
        max_tokens=800,
    )


def _score_step(p: Path, models: dict) -> LLMStep:
    return LLMStep(
        name="score",
        model=models["score"],
        system=[p / "score" / "system.md"],
        rubric={
            "v1": p / "score" / "rubric_v1.md",
            "v2": p / "score" / "rubric_v2.md",
            "v3": p / "score" / "rubric_v3.md",
            "v4": p / "score" / "rubric_v4.md",
        },
        fewshot=p / "score" / "fewshot.md",
        reminder=p / "score" / "reminder.md",
        user_template=p / "score" / "user.md",
        output_model=Score,
        context_selector=select_context,
        max_tokens=1200,
    )


def build_chain(
    run_vars: dict, model_overrides: dict | None = None, *, prompts_dir: Path = PROMPTS
) -> Chain:
    """Build the chain. `run_vars` is applied per call by the steps (fewshot, cot, rubric, ...).

    `run_vars["chain"]` picks the shape: `split` (default: classify -> extract -> lookup -> score)
    or `merged` (classify+extract in one call -> lookup -> score).
    """
    models = {**DEFAULT_MODELS, **(model_overrides or {})}
    p = Path(prompts_dir)
    lookup, score = _lookup_step(p, models, run_vars), _score_step(p, models)
    if (run_vars or {}).get("chain", "split") == "merged":
        analyze = MergedStep(
            name="extract",
            model=models["extract"],
            system=[p / "merged" / "system.md"],
            fewshot=p / "merged" / "fewshot.md",
            reminder=p / "merged" / "reminder.md",
            user_template=p / "merged" / "user.md",
            output_model=Analysis,
            max_tokens=800,
        )
        return Chain([analyze, lookup, score], stop_if=stop_if)
    classify = LLMStep(
        name="classify",
        model=models["classify"],
        system=[p / "classify" / "system.md"],
        fewshot=p / "classify" / "fewshot.md",
        reminder=p / "classify" / "reminder.md",
        user_template=p / "classify" / "user.md",
        output_model=Classification,
        max_tokens=300,
    )
    extract = LLMStep(
        name="extract",
        model=models["extract"],
        system=[p / "extract" / "system.md"],
        fewshot=p / "extract" / "fewshot.md",
        reminder=p / "extract" / "reminder.md",
        user_template=p / "extract" / "user.md",
        output_model=Extraction,
        max_tokens=500,
    )
    return Chain([classify, extract, lookup, score], stop_if=stop_if)

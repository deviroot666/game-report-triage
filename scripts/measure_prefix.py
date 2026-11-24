"""Static-prefix size (tokens) of every chain step, per few-shot count (README, SPEC §5.6).

With an API key it asks `count_tokens` (real numbers); with TRIAGE_FAKE_LLM=1 or no key it prints
a rough character-based ESTIMATE and says so. Run: `python scripts/measure_prefix.py`.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from triage_core.config import MissingApiKeyError, load_models, load_pricing, load_settings  # noqa: E402
from triage_core.llm.client import FakeLLMClient, create_client  # noqa: E402

from domain.chain import build_chain  # noqa: E402

MIN_CACHEABLE = 512  # tokens, Claude Haiku 5.5 / Sonnet 5.5 (official docs, 2026-11-24)
BASE = {"cot": False, "rubric": "v2", "context": "full", "reminder": False}


def make_client():
    try:
        settings = load_settings(ROOT / ".env")
    except MissingApiKeyError:
        return FakeLLMClient(), False
    client = create_client(settings, models=load_models(ROOT), pricing=load_pricing(ROOT))
    # only the Messages API has a real count_tokens; fake mode and the CLI backend estimate
    return client, settings.backend == "api" and not settings.fake_llm


def main() -> int:
    client, real = make_client()
    print("source:", "count_tokens (API)" if real else "ESTIMATE (chars/4, not a token count)")
    print(f"minimum cacheable prefix: {MIN_CACHEABLE} tokens\n")
    print(
        f"{'fewshot':>7}  {'rubric':>6}  "
        + "  ".join(f"{s:>9}" for s in ("classify", "extract", "lookup", "score"))
    )
    for fewshot in (0, 1, 3):
        for rubric in ("v1", "v2"):
            run_vars = {**BASE, "fewshot": fewshot, "rubric": rubric}
            sizes = build_chain(run_vars).measure_prefixes(client, run_vars)
            cells = []
            for step in ("classify", "extract", "lookup", "score"):
                mark = "" if sizes[step] >= MIN_CACHEABLE else "*"
                cells.append(f"{sizes[step]:>8}{mark or ' '}")
            print(f"{fewshot:>7}  {rubric:>6}  " + "  ".join(cells))
    print("\n* below the minimum cacheable length: that step is not cached")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

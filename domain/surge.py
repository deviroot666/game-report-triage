"""Surge signal: many different reporters against the SAME target in a short window.

Service-layer only (shown on the result screen and the review queue). It does not change the
score, the labels or the evaluation: the model never sees it. It is computed from the
`get_report_history` fact the lookup step already fetched, so no extra DB access is needed.

Dismissed reports do not count. The reporter of the report being analysed is counted once, because
the new report is not in the history yet. "Now" is `rules.REFERENCE_DATE`, like every other window.
"""

from datetime import date, timedelta

from domain.rules import REFERENCE_DATE

SURGE_DAYS = 3
SURGE_MIN_REPORTERS = 3


def _history(ctx: dict) -> dict | None:
    for fact in (ctx.get("lookup") or {}).get("facts", []):
        if fact.get("tool") == "get_report_history" and fact["result"].get("found"):
            return fact["result"]
    return None


def surge_signal(ctx: dict, reporter_id: str | None = None) -> dict | None:
    """None when no report history was fetched (target or lookup missing), else a summary.

    `known` is False when the fetched history is shorter than the surge window, so the count
    would be a guess.
    """
    history = _history(ctx)
    if history is None:
        return None
    base = {"days": SURGE_DAYS, "min": SURGE_MIN_REPORTERS}
    if history.get("days", 0) < SURGE_DAYS:
        return {**base, "known": False, "reporters": None, "surge": False}
    since = (date.fromisoformat(REFERENCE_DATE) - timedelta(days=SURGE_DAYS)).isoformat()
    reporters = {
        r["reporter_id"]
        for r in history.get("reports", [])
        if r["created_at"] >= since and r["status"] != "dismissed"
    }
    if reporter_id:
        reporters.add(reporter_id)
    count = len(reporters)
    return {**base, "known": True, "reporters": count, "surge": count >= SURGE_MIN_REPORTERS}

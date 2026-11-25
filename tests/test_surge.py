from domain.rules import REFERENCE_DATE
from domain.surge import SURGE_DAYS, SURGE_MIN_REPORTERS, surge_signal
from webui import queue_entry, queue_rows, surge_text


def ctx_with(reports, days=90, found=True):
    result = {"found": found, "days": days, "reports": reports}
    return {"lookup": {"facts": [{"tool": "get_report_history", "args": {}, "result": result}]}}


def rep(reporter, created=REFERENCE_DATE, status="pending"):
    return {"reporter_id": reporter, "category": "cheat", "status": status, "created_at": created}


def test_three_different_reporters_in_the_window_is_a_surge_with_this_reporter_counted():
    ctx = ctx_with([rep("U1"), rep("U2")])
    signal = surge_signal(ctx, "U9")
    assert signal["reporters"] == 3 and signal["surge"] is True and signal["known"] is True


def test_the_same_reporter_many_times_is_one_reporter():
    ctx = ctx_with([rep("U1"), rep("U1"), rep("U1")])
    assert surge_signal(ctx, "U1")["reporters"] == 1


def test_dismissed_and_old_reports_do_not_count():
    old = "2026-11-01"
    ctx = ctx_with([rep("U1", status="dismissed"), rep("U2", old), rep("U3")])
    signal = surge_signal(ctx, "U9")
    assert signal["reporters"] == 2 and signal["surge"] is False


def test_window_edge_is_inclusive():
    from datetime import date, timedelta

    edge = (date.fromisoformat(REFERENCE_DATE) - timedelta(days=SURGE_DAYS)).isoformat()
    assert surge_signal(ctx_with([rep("U1", edge)]), None)["reporters"] == 1


def test_short_history_window_is_unknown_not_a_guess():
    signal = surge_signal(ctx_with([rep("U1")], days=SURGE_DAYS - 1), "U9")
    assert signal["known"] is False and signal["surge"] is False and signal["reporters"] is None
    assert "확인할 수 없음" in surge_text(signal)


def test_no_history_fact_means_no_signal():
    assert surge_signal({}, "U1") is None
    assert surge_signal(ctx_with([], found=False), "U1") is None
    assert surge_text(None) == ""


def test_threshold_constant_is_used():
    reports = [rep(f"U{i}") for i in range(SURGE_MIN_REPORTERS - 1)]
    assert surge_signal(ctx_with(reports), None)["surge"] is False
    assert surge_signal(ctx_with(reports), "X")["surge"] is True


def test_queue_shows_the_surge_column():
    ctx = {**ctx_with([rep("U1"), rep("U2")]), "score": {"priority": "P2", "priority_score": 60}}
    response = {"request_id": "r" * 8, "status": "ok", "result": {"ctx": ctx}, "reporter_id": "U9"}
    entry = queue_entry(response)
    assert entry["surge"]["surge"] is True
    assert queue_rows([entry])[0]["다수 신고"].startswith("🔴")

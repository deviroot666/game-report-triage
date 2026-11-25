import pytest

from domain.decisions import MIN_SAMPLE, DecisionError, DecisionStore, agreement

SCORE = {"priority": "P2", "evidence_score": 2, "recommended_action": "review", "flags": ["x"]}


@pytest.fixture
def store():
    return DecisionStore(":memory:")


def test_a_decision_keeps_a_snapshot_of_the_model_verdict(store):
    store.add("r1", "op-01", "confirmed", SCORE)
    (row,) = store.history("r1")
    assert row["action"] == "confirmed" and row["final_priority"] is None
    assert row["model_priority"] == "P2" and row["model_evidence"] == 2
    assert row["model_action"] == "review" and row["model_flags"] == '["x"]'


def test_dismiss_and_grade_change_need_a_reason(store):
    with pytest.raises(DecisionError, match="사유"):
        store.add("r1", "op", "dismissed", SCORE)
    with pytest.raises(DecisionError, match="사유"):
        store.add("r1", "op", "confirmed", SCORE, final_priority="P1")
    store.add("r1", "op", "dismissed", SCORE, reason="허위 신고")
    assert store.add("r1", "op", "confirmed", SCORE, final_priority="P1", reason="재범") > 0


def test_same_grade_as_the_model_is_stored_as_no_change(store):
    store.add("r1", "op", "confirmed", SCORE, final_priority="P2")
    assert store.history("r1")[0]["final_priority"] is None


def test_bad_inputs_are_rejected(store):
    with pytest.raises(DecisionError):
        store.add("r1", "op", "nope", SCORE)
    with pytest.raises(DecisionError, match="운영자"):
        store.add("r1", "  ", "confirmed", SCORE)
    with pytest.raises(DecisionError):
        store.add("r1", "op", "confirmed", SCORE, final_priority="P9", reason="x")


def test_history_is_append_only_and_latest_wins(store):
    store.add("r1", "op", "on_hold", SCORE)
    store.add("r1", "op", "confirmed", SCORE)
    assert [d["action"] for d in store.history("r1")] == ["on_hold", "confirmed"]
    assert store.latest()["r1"]["action"] == "confirmed"


def _decisions(n, **over):
    return {
        f"r{i}": {
            "model_priority": "P2",
            "model_action": "review",
            "action": "confirmed",
            "final_priority": None,
            **over,
        }
        for i in range(n)
    }


def test_agreement_hides_numbers_below_the_minimum_sample():
    result = agreement(_decisions(MIN_SAMPLE - 1))
    assert result["enough"] is False and result["grade_exact"] is None


def test_agreement_numbers():
    data = _decisions(MIN_SAMPLE)
    data["r0"] = {**data["r0"], "final_priority": "P4"}  # two steps away
    data["r1"] = {**data["r1"], "final_priority": "P1"}  # one step away
    data["r2"] = {**data["r2"], "model_action": "immediate_review", "action": "dismissed"}
    data["r3"] = {**data["r3"], "model_action": "dismiss_candidate", "action": "dismissed"}
    result = agreement(data)
    assert result["n"] == MIN_SAMPLE and result["enough"] is True
    assert result["grade_exact"] == pytest.approx((MIN_SAMPLE - 2) / MIN_SAMPLE)
    assert result["grade_within_1"] == pytest.approx((MIN_SAMPLE - 1) / MIN_SAMPLE)
    assert result["false_alarm"] == 1.0 and result["dismiss_hit"] == 1.0


def test_agreement_denominator_zero_is_none_not_a_guess():
    assert agreement(_decisions(MIN_SAMPLE))["dismiss_hit"] is None

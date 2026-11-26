import pytest

from domain.recheck import recheck


def score(**over):
    base = {
        "severity_points": 40,
        "evidence_points": 30,
        "recidivism_points": 10,
        "impact_points": 5,
        "priority_score": 85,
        "priority": "P1",
        "evidence_score": 2,
        "recommended_action": "immediate_review",
    }
    return {**base, **over}


def test_consistent_score_has_no_problems():
    result = recheck(score(), "cheat")
    assert result["ok"] and result["problems"] == []
    assert (result["code_score"], result["code_priority"]) == (85, "P1")


def test_wrong_sum_is_reported():
    result = recheck(score(priority_score=90), "cheat")
    assert not result["ok"]
    assert any("합계" in p and "85" in p for p in result["problems"])


def test_wrong_grade_for_the_sum_is_reported():
    result = recheck(score(priority="P2", recommended_action="review"), "cheat")
    assert result["code_priority"] == "P1"
    assert any("등급" in p for p in result["problems"])


@pytest.mark.parametrize(
    "total,grade", [(24, "P4"), (25, "P3"), (49, "P3"), (50, "P2"), (74, "P2"), (75, "P1")]
)
def test_grade_boundaries(total, grade):
    parts = {
        "severity_points": total,
        "evidence_points": 0,
        "recidivism_points": 0,
        "impact_points": 0,
        "priority_score": total,
        "evidence_score": 1,
    }
    result = recheck(score(**parts, priority=grade, recommended_action="monitor"), None)
    assert result["code_priority"] == grade


def test_evidence_zero_caps_at_p3_and_dismiss_candidate():
    s = score(
        evidence_score=0,
        evidence_points=0,
        priority_score=55,
        priority="P2",
        recommended_action="review",
    )
    result = recheck(s, "cheat")
    assert result["code_priority"] == "P3" and result["code_action"] == "dismiss_candidate"
    assert any("등급" in p for p in result["problems"])
    assert any("권장 조치" in p for p in result["problems"])


def test_evidence_points_must_follow_evidence_score():
    result = recheck(score(evidence_score=1), "cheat")
    assert any("증거 점수" in p for p in result["problems"])


def test_severity_is_checked_against_the_primary_category():
    result = recheck(score(severity_points=30, priority_score=75), "cheat")
    assert any("심각도" in p for p in result["problems"])
    assert not any("심각도" in p for p in recheck(score(), None)["problems"])

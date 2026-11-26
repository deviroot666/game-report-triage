import copy

import pytest

from domain import policy, rules


def test_policy_file_loads_and_is_a_draft_until_a_customer_approves():
    p = policy.load()
    assert p["status"] == "draft" and p["approved_by"] is None
    assert "설계 초안" in policy.summary()


def test_rules_use_the_values_in_policy_yaml_unchanged():
    """정책을 파일로 옮기기 전과 같은 값이어야 한다(정답 라벨이 바뀌면 안 됨)."""
    assert rules.SEVERITY == {
        "cheat": 40,
        "threat": 35,
        "bug_abuse": 30,
        "cash_trade": 28,
        "abusive_chat": 25,
        "griefing": 20,
        "inappropriate_name": 15,
        "ad_spam": 10,
        "other": 5,
    }
    assert rules.EVIDENCE_POINTS == {0: 0, 1: 15, 2: 30}
    assert rules.GRADES == (("P1", 75), ("P2", 50), ("P3", 25), ("P4", 0))
    assert rules.GRADE_ORDER == ("P4", "P3", "P2", "P1") and rules.GRADE_CAP == "P3"
    assert rules.ACTION_BY_GRADE["P1"] == "immediate_review"
    assert (rules.WINDOW_DAYS, rules.RETALIATION_DISMISSED) == (90, 2)
    assert [rules.recidivism_points(c, s) for c, s in [(0, 0), (1, 0), (2, 0), (0, 1)]] == [
        0,
        10,
        20,
        20,
    ]
    assert (rules.mode_points("ranked"), rules.mode_points("normal")) == (5, 0)
    assert (rules.victim_points(2), rules.victim_points(3)) == (0, 5)


@pytest.fixture
def base():
    return copy.deepcopy(policy.load())


def test_validation_accepts_the_shipped_policy(base):
    assert policy._validate(base) is base


@pytest.mark.parametrize(
    "mutate,message",
    [
        (lambda p: p.pop("severity"), "severity"),
        (lambda p: p.update(status="final"), "status"),
        (lambda p: p.update(status="approved", approved_by=None), "approved_by"),
        (lambda p: p["evidence_points"].pop(1), "evidence_points"),
        (lambda p: p.update(grades=[["P1", 50], ["P2", 75], ["P4", 0]]), "내림차순"),
        (lambda p: p.update(grades=[["P1", 75], ["P4", 10]]), "마지막이 0"),
        (lambda p: p["action_by_grade"].pop("P4"), "action_by_grade"),
        (lambda p: p.update(grade_cap_when_no_evidence="P9"), "grade_cap"),
    ],
)
def test_validation_rejects_broken_policies(base, mutate, message):
    mutate(base)
    with pytest.raises(policy.PolicyError, match=message):
        policy._validate(base)


def test_an_approved_policy_needs_an_approver(base):
    base.update(status="approved", approved_by="고객사 운영팀 홍길동 2026-12-01")
    assert policy._validate(base)["status"] == "approved"

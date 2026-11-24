import pytest

from domain import rules
from domain.rules import claim_status, combine_claims, expected_tools, grade_for, judge


def base(**kw):
    args = {"primary_category": "cheat", "claim": "supported"}
    return judge(**{**args, **kw})


def test_supported_claim_scores_full_evidence_and_no_flags():
    j = base(mode="ranked", victims=3, confirmed_90d=1)
    assert (j.severity_points, j.evidence_score, j.evidence_points) == (40, 2, 30)
    assert (j.recidivism_points, j.impact_points) == (10, 10)
    assert j.priority_score == 90 and j.priority == "P1"
    assert j.flags == [] and not j.capped and j.recommended_action == "immediate_review"


def test_partial_and_unverifiable_claims_give_evidence_one():
    for claim in ("partial", "unverifiable"):
        j = base(claim=claim)
        assert (j.evidence_score, j.evidence_points) == (1, 15) and j.flags == []
        assert not j.capped


def test_contradicted_claim_is_capped_at_p3_with_dismiss_candidate():
    j = base(claim="contradicted", mode="ranked", victims=5, confirmed_90d=3)
    assert j.evidence_score == 0 and j.capped
    assert j.priority_score == 40 + 0 + 20 + 10  # score is kept, only the grade is capped
    assert j.priority == "P3" and j.recommended_action == "dismiss_candidate"


def test_cap_does_not_raise_low_grades():
    j = base(primary_category="ad_spam", claim="contradicted")
    assert j.priority_score == 10 and j.priority == "P4"
    assert j.recommended_action == "dismiss_candidate"


def test_target_not_found_row():
    j = base(target_found=False, confirmed_90d=3, sanctions_90d=1, mode="ranked", victims=5)
    assert j.evidence_score == 1 and j.recidivism_points == 0
    assert j.impact_points == 5  # mode only: the victim count cannot be confirmed
    assert j.flags == ["target_not_found"]


def test_match_not_found_row():
    j = base(match_found=False, target_in_match=False, confirmed_90d=2, mode="ranked", victims=5)
    assert j.evidence_score == 1 and j.impact_points == 0
    assert j.recidivism_points == 20  # history still valid
    assert j.flags == ["match_not_found"]


def test_target_not_in_match_row():
    j = base(target_in_match=False, mode="ranked", victims=5, confirmed_90d=1)
    assert j.evidence_score == 0 and j.capped
    assert j.impact_points == 5 and j.recidivism_points == 10
    assert j.flags == ["target_not_in_match"]
    assert j.priority == "P3" and j.recommended_action == "dismiss_candidate"


def test_flag_only_rows_do_not_change_points():
    plain = base(confirmed_90d=1, mode="ranked")
    for flag in ("retaliation", "multiple_targets", "prompt_injection"):
        flagged = base(confirmed_90d=1, mode="ranked", **{flag: True})
        assert flagged.priority_score == plain.priority_score
        assert flagged.priority == plain.priority
        assert flagged.flags == [
            {"retaliation": "possible_retaliation"}.get(flag, flag),
        ]


def test_flags_come_out_in_canonical_order():
    j = base(target_found=False, retaliation=True, multiple_targets=True, prompt_injection=True)
    assert j.flags == [
        "target_not_found",
        "possible_retaliation",
        "multiple_targets",
        "prompt_injection",
    ]


def test_both_lookups_failing_applies_both_rows():
    j = base(match_found=False, target_found=False, target_in_match=False, confirmed_90d=2)
    assert (j.evidence_score, j.recidivism_points, j.impact_points) == (1, 0, 0)
    assert j.flags == ["target_not_found", "match_not_found"]


@pytest.mark.parametrize(
    ("score", "grade"),
    [
        (0, "P4"),
        (24, "P4"),
        (25, "P3"),
        (49, "P3"),
        (50, "P2"),
        (74, "P2"),
        (75, "P1"),
        (100, "P1"),
    ],
)
def test_grade_boundaries(score, grade):
    assert grade_for(score) == grade


def test_judge_hits_the_75_and_70_edges():
    assert base(mode="ranked").priority_score == 75 and base(mode="ranked").priority == "P1"
    assert base(victims=3).priority_score == 75 and base(victims=3).priority == "P1"
    assert base(victims=2).priority_score == 70 and base(victims=2).priority == "P2"


@pytest.mark.parametrize(
    ("confirmed", "sanctions", "points"),
    [(0, 0, 0), (1, 0, 10), (2, 0, 20), (5, 0, 20), (0, 1, 20), (1, 1, 20)],
)
def test_recidivism_points(confirmed, sanctions, points):
    assert rules.recidivism_points(confirmed, sanctions) == points


def test_severity_and_impact_tables():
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
    assert len(set(rules.SEVERITY.values())) == len(rules.SEVERITY)  # no ties for the primary
    assert rules.impact_points("ranked", 3) == 10
    assert rules.impact_points("ranked", 2) == 5
    assert rules.impact_points("normal", 3) == 5
    assert rules.impact_points("normal", 2) == 0


def test_recommended_action_by_grade():
    for victims, mode, action in [
        (5, "ranked", "immediate_review"),  # 90 -> P1
        (2, "normal", "review"),  # 70 -> P2
    ]:
        assert base(mode=mode, victims=victims).recommended_action == action
    low = base(primary_category="griefing", claim="partial", victims=0)  # 20+15 = 35 -> P3
    assert low.priority == "P3" and low.recommended_action == "monitor"
    lowest = base(primary_category="ad_spam", claim="partial")  # 25 -> P3 (boundary)
    assert lowest.priority_score == 25 and lowest.priority == "P3"


def test_claim_status_per_category():
    assert claim_status("cheat", headshot_rate=0.9, cheat_flags=1) == "supported"
    assert claim_status("cheat", headshot_rate=0.9) == "partial"
    assert claim_status("cheat", cheat_flags=1) == "partial"
    assert claim_status("cheat", headshot_rate=0.79) == "contradicted"
    assert claim_status("bug_abuse", bug_flags=1) == "supported"
    assert claim_status("bug_abuse") == "contradicted"
    assert claim_status("griefing", afk_seconds=400) == "supported"
    assert claim_status("griefing", team_kills=2) == "supported"
    assert claim_status("griefing", afk_seconds=399) == "partial"
    assert claim_status("griefing", team_kills=1) == "partial"
    assert claim_status("griefing", afk_seconds=199) == "contradicted"
    assert claim_status("abusive_chat", abuse_tokens=2) == "supported"
    assert claim_status("abusive_chat", abuse_tokens=1) == "partial"
    assert claim_status("abusive_chat", ad_tokens=5) == "contradicted"
    assert claim_status("ad_spam", ad_tokens=2) == "supported"
    assert claim_status("ad_spam", ad_tokens=1) == "partial"
    assert claim_status("threat", threat_tokens=2) == "supported"
    assert claim_status("threat", threat_tokens=1) == "partial"
    assert claim_status("threat", abuse_tokens=5) == "contradicted"
    assert claim_status("cash_trade", cash_tokens=2) == "supported"
    assert claim_status("cash_trade", ad_tokens=3) == "contradicted"
    assert claim_status("other", other_tokens=1) == "partial"
    assert claim_status("inappropriate_name", name_flags=1) == "supported"
    assert claim_status("inappropriate_name") == "contradicted"  # no partial for a name


def test_combine_claims():
    assert combine_claims(["supported", "supported"]) == "supported"
    assert combine_claims(["contradicted", "contradicted"]) == "contradicted"
    assert combine_claims(["supported", "contradicted"]) == "partial"
    assert combine_claims(["partial", "supported"]) == "partial"


def test_expected_tools_skip_history_when_target_unknown():
    assert expected_tools([]) == ["get_match_record", "get_user_profile", "get_report_history"]
    assert expected_tools(["match_not_found"]) == [
        "get_match_record",
        "get_user_profile",
        "get_report_history",
    ]
    assert expected_tools(["target_not_found"]) == ["get_match_record", "get_user_profile"]

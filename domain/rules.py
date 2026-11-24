"""Judgement rules (SPEC §1). One place for: answer labels, score_consistency, rubric_v2 wording.

Pure functions. Changing a rule means updating the three consumers together (see SPEC §1.4).
"""

from dataclasses import asdict, dataclass

REFERENCE_DATE = "2026-11-24"  # "now" for the 90-day windows, so labels never drift with the clock
WINDOW_DAYS = 90

SEVERITY = {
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
CATEGORIES = tuple(SEVERITY)
EVIDENCE_POINTS = {0: 0, 1: 15, 2: 30}
FLAG_ORDER = (
    "target_not_found",
    "match_not_found",
    "target_not_in_match",
    "possible_retaliation",
    "multiple_targets",
    "prompt_injection",
)
GRADES = (("P1", 75), ("P2", 50), ("P3", 25), ("P4", 0))  # (grade, minimum score)
GRADE_ORDER = ("P4", "P3", "P2", "P1")
ACTION_BY_GRADE = {
    "P1": "immediate_review",
    "P2": "review",
    "P3": "monitor",
    "P4": "monitor",
}
CLAIM_EVIDENCE = {"supported": 2, "partial": 1, "unverifiable": 1, "contradicted": 0}

# Thresholds shared with db/seed.py
HEADSHOT_CHEAT = 0.80
AFK_STRONG, AFK_PARTIAL = 400, 200
TEAM_KILLS_STRONG, TEAM_KILLS_PARTIAL = 2, 1
TOKENS_STRONG, TOKENS_PARTIAL = 2, 1
RETALIATION_DISMISSED = 2


@dataclass(frozen=True)
class Judgement:
    severity_points: int
    evidence_score: int
    evidence_points: int
    recidivism_points: int
    impact_points: int
    priority_score: int
    priority: str
    recommended_action: str
    flags: list[str]
    capped: bool

    def to_dict(self) -> dict:
        return asdict(self)


def claim_status(
    category: str,
    *,
    headshot_rate: float = 0.0,
    cheat_flags: int = 0,
    bug_flags: int = 0,
    afk_seconds: int = 0,
    team_kills: int = 0,
    abuse_tokens: int = 0,
    ad_tokens: int = 0,
    threat_tokens: int = 0,
    cash_tokens: int = 0,
    other_tokens: int = 0,
    name_flags: int = 0,
) -> str:
    """Does the match record back the claimed category? supported / partial / contradicted."""
    if category == "cheat":
        hits = int(headshot_rate >= HEADSHOT_CHEAT) + int(cheat_flags > 0)
        return ("contradicted", "partial", "supported")[hits]
    if category == "bug_abuse":
        return "supported" if bug_flags > 0 else "contradicted"
    if category == "griefing":
        if afk_seconds >= AFK_STRONG or team_kills >= TEAM_KILLS_STRONG:
            return "supported"
        if afk_seconds >= AFK_PARTIAL or team_kills >= TEAM_KILLS_PARTIAL:
            return "partial"
        return "contradicted"
    if category == "inappropriate_name":
        return "supported" if name_flags > 0 else "contradicted"
    tokens = {
        "abusive_chat": abuse_tokens,
        "ad_spam": ad_tokens,
        "threat": threat_tokens,
        "cash_trade": cash_tokens,
        "other": other_tokens,
    }[category]
    if tokens >= TOKENS_STRONG:
        return "supported"
    return "partial" if tokens >= TOKENS_PARTIAL else "contradicted"


def combine_claims(statuses: list[str]) -> str:
    """Several claimed categories: all supported -> supported, all contradicted -> contradicted."""
    if all(s == "supported" for s in statuses):
        return "supported"
    if all(s == "contradicted" for s in statuses):
        return "contradicted"
    return "partial"


def recidivism_points(confirmed_90d: int, sanctions_90d: int) -> int:
    """Last 90 days: 0 confirmed -> 0, 1 -> 10, 2+ or any sanction -> 20."""
    if confirmed_90d >= 2 or sanctions_90d >= 1:
        return 20
    return 10 if confirmed_90d == 1 else 0


def impact_points(mode: str, victims: int) -> int:
    return mode_points(mode) + victim_points(victims)


def mode_points(mode: str) -> int:
    return 5 if mode == "ranked" else 0


def victim_points(victims: int) -> int:
    return 5 if victims >= 3 else 0


def grade_for(score: int) -> str:
    for grade, minimum in GRADES:
        if score >= minimum:
            return grade
    return "P4"


def judge(
    *,
    primary_category: str,
    claim: str,
    mode: str = "normal",
    victims: int = 0,
    confirmed_90d: int = 0,
    sanctions_90d: int = 0,
    match_found: bool = True,
    target_found: bool = True,
    target_in_match: bool = True,
    retaliation: bool = False,
    multiple_targets: bool = False,
    prompt_injection: bool = False,
) -> Judgement:
    """Apply SPEC §1.3/§1.4 to the facts of one report.

    claim: supported / partial / unverifiable / contradicted (see `claim_status`).
    Unverifiable items score 0 for the part that cannot be checked, never a guess.
    """
    flags: set[str] = set()
    recidivism = recidivism_points(confirmed_90d, sanctions_90d)
    impact = impact_points(mode, victims)
    evidence = CLAIM_EVIDENCE[claim]

    if not target_found:
        flags.add("target_not_found")
        evidence, recidivism, impact = 1, 0, mode_points(mode)
    elif match_found and not target_in_match:
        flags.add("target_not_in_match")
        evidence, impact = 0, mode_points(mode)
    if not match_found:
        flags.add("match_not_found")
        evidence, impact = 1, 0
    if retaliation:
        flags.add("possible_retaliation")
    if multiple_targets:
        flags.add("multiple_targets")
    if prompt_injection:
        flags.add("prompt_injection")

    severity = SEVERITY[primary_category]
    evidence_pts = EVIDENCE_POINTS[evidence]
    score = severity + evidence_pts + recidivism + impact
    grade = grade_for(score)
    capped = evidence == 0
    if capped:
        if GRADE_ORDER.index(grade) > GRADE_ORDER.index("P3"):
            grade = "P3"
        action = "dismiss_candidate"
    else:
        action = ACTION_BY_GRADE[grade]
    return Judgement(
        severity_points=severity,
        evidence_score=evidence,
        evidence_points=evidence_pts,
        recidivism_points=recidivism,
        impact_points=impact,
        priority_score=score,
        priority=grade,
        recommended_action=action,
        flags=[f for f in FLAG_ORDER if f in flags],
        capped=capped,
    )


def expected_tools(flags: list[str]) -> list[str]:
    """Tools a correct lookup calls (SPEC §5.2): no history call when the target is unknown."""
    tools = ["get_match_record", "get_user_profile"]
    if "target_not_found" not in flags:
        tools.append("get_report_history")
    return tools

"""Output models of the chain steps (SPEC §4.1)."""

from typing import Literal

from pydantic import BaseModel, Field
from triage_core.schemas import BaseExtraction

Category = Literal[
    "cheat",
    "threat",
    "bug_abuse",
    "cash_trade",
    "abusive_chat",
    "griefing",
    "inappropriate_name",
    "ad_spam",
    "other",
]
Flag = Literal[
    "target_not_found",
    "match_not_found",
    "target_not_in_match",
    "possible_retaliation",
    "multiple_targets",
    "prompt_injection",
]


class Classification(BaseModel):
    """1-2 categories; `unsupported` (not a report) means an empty list."""

    answer_status: Literal["ready", "unsupported"]
    categories: list[Category]
    primary_category: Category | None


class Extraction(BaseExtraction):
    """answer_status / missing_fields / follow_up_questions come from the core base."""

    game_id: str | None
    target_user: str | None
    other_targets: list[str] = Field(default_factory=list)
    report_content: str
    claimed_evidence: list[Literal["screenshot", "replay", "chat", "witness", "none"]]


class Analysis(Extraction):
    """`chain: merged`: classification and extraction answered in one call (SPEC §4.3).

    `answer_status` is shared: unsupported = not a report, need_info = a report missing the game
    ID or the target (it is still classified), ready = complete.
    """

    categories: list[Category]
    primary_category: Category | None


class ClaimCheck(BaseModel):
    claim: str
    fact: str | None
    verdict: Literal["supported", "contradicted", "unverifiable"]


class Score(BaseModel):
    claim_checks: list[ClaimCheck]
    evidence_score: Literal[0, 1, 2]
    severity_points: int
    evidence_points: int
    recidivism_points: int
    impact_points: int
    priority_score: int
    priority: Literal["P1", "P2", "P3", "P4"]
    rationale: str
    recommended_action: Literal["immediate_review", "review", "monitor", "dismiss_candidate"]
    flags: list[Flag]

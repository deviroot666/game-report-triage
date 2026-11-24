"""Function-calling tools over the dummy DB (SPEC §3).

A lookup that finds nothing returns {"found": false}; it never raises and never guesses a
similar nickname or game ID.
"""

import os
from contextlib import closing
from pathlib import Path

from triage_core.tools import ToolRegistry

from domain import queries

registry = ToolRegistry()


def _connect():
    """Open the game DB. GAME_DB_PATH overrides the default path (used by tests)."""
    path = Path(os.environ.get("GAME_DB_PATH") or queries.DB_PATH)
    if not path.is_file():
        raise FileNotFoundError(f"game DB not found: {path} (run `python db/seed.py`)")
    return closing(queries.connect(path))


@registry.tool(description="Look up one match by game ID: players, anomaly flags and chat log.")
def get_match_record(game_id: str):
    """Fetch the full record of a match.

    Args:
        game_id: Match ID in the form M-YYMMDD-NNNN.
    """
    with _connect() as conn:
        match = queries.get_match(conn, game_id)
    return {"found": False} if match is None else {"found": True, **match}


@registry.tool(description="Look up a user by exact nickname: account age and sanctions.")
def get_user_profile(nickname: str):
    """Fetch a user profile. The nickname must match exactly; similar names are not searched.

    Args:
        nickname: Exact nickname as written in the report.
    """
    with _connect() as conn:
        user = queries.get_user(conn, nickname)
    if user is None:
        return {"found": False}
    keys = ("user_id", "nickname", "account_age_days", "sanctions")
    return {"found": True, **{k: user[k] for k in keys}}


@registry.tool(description="Reports a user RECEIVED recently, with counts by status.")
def get_report_history(user_id: str, days: int = 90):
    """Fetch the reports received by a user (their reporters, categories, statuses).

    Args:
        user_id: User ID such as U012 (from get_user_profile).
        days: Look-back window in days.
    """
    with _connect() as conn:
        if not queries.user_exists(conn, user_id):
            return {"found": False}
        return {"found": True, **queries.report_history(conn, user_id, days)}

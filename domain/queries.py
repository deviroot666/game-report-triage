"""Plain sqlite reads over db/game.db. Shared by the seed (fact checks) and the tools."""

import sqlite3
from datetime import date, timedelta
from pathlib import Path

from domain.rules import REFERENCE_DATE, WINDOW_DAYS

DB_PATH = Path(__file__).resolve().parent.parent / "db" / "game.db"
CHEAT_FLAGS = ("aim_snap", "wall_trace", "speed_hack")
BUG_FLAGS = ("out_of_bounds", "score_spike")
ABUSE_TOKENS = ("[욕설]", "[비하]", "[혐오]")
AD_TOKEN = "[광고]"
THREAT_TOKENS = ("[위협]", "[개인정보]")
CASH_TOKEN = "[현금거래]"
OTHER_TOKEN = "[기타]"
NAME_FLAGS = ("nickname_filter",)


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path or DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _since(days: int) -> str:
    return (date.fromisoformat(REFERENCE_DATE) - timedelta(days=days)).isoformat()


def get_match(conn: sqlite3.Connection, game_id: str) -> dict | None:
    """Whole match record, or None when the game_id does not exist."""
    match = conn.execute("SELECT * FROM matches WHERE game_id = ?", (game_id,)).fetchone()
    if match is None:
        return None
    players = conn.execute(
        "SELECT u.user_id, u.nickname, p.team, p.kills, p.deaths, p.headshot_rate, p.damage,"
        " p.afk_seconds, p.team_kills FROM match_players p JOIN users u USING (user_id)"
        " WHERE p.game_id = ? ORDER BY p.team, u.user_id",
        (game_id,),
    ).fetchall()
    flags = conn.execute(
        "SELECT u.nickname, f.user_id, f.flag, f.confidence FROM anomaly_flags f"
        " JOIN users u USING (user_id) WHERE f.game_id = ? ORDER BY f.user_id, f.flag",
        (game_id,),
    ).fetchall()
    chat = conn.execute(
        "SELECT c.t_sec, u.nickname, c.user_id, c.channel, c.message FROM chat_logs c"
        " JOIN users u USING (user_id) WHERE c.game_id = ? ORDER BY c.t_sec, c.rowid",
        (game_id,),
    ).fetchall()
    return {
        "game_id": game_id,
        "mode": match["mode"],
        "map": match["map"],
        "played_at": match["played_at"],
        "duration_sec": match["duration_sec"],
        "players": [dict(r) for r in players],
        "anomaly_flags": [dict(r) for r in flags],
        "chat_log": [dict(r) for r in chat],
    }


def get_user(conn: sqlite3.Connection, nickname: str) -> dict | None:
    """User row (exact nickname match) with sanctions, or None. No fuzzy matching."""
    user = conn.execute("SELECT * FROM users WHERE nickname = ?", (nickname,)).fetchone()
    if user is None:
        return None
    sanctions = conn.execute(
        "SELECT date, type, reason FROM sanctions WHERE user_id = ? ORDER BY date, rowid",
        (user["user_id"],),
    ).fetchall()
    return {**dict(user), "sanctions": [dict(s) for s in sanctions]}


def user_exists(conn: sqlite3.Connection, user_id: str) -> bool:
    return conn.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,)).fetchone() is not None


def report_history(conn: sqlite3.Connection, user_id: str, days: int = WINDOW_DAYS) -> dict:
    """Reports the user RECEIVED in the last `days` days, with status counts."""
    rows = conn.execute(
        "SELECT reporter_id, category, status, created_at FROM reports"
        " WHERE target_user_id = ? AND created_at >= ? ORDER BY created_at, report_id",
        (user_id, _since(days)),
    ).fetchall()
    reports = [dict(r) for r in rows]
    counts = {
        s: sum(1 for r in reports if r["status"] == s)
        for s in ("confirmed", "dismissed", "pending")
    }
    return {"user_id": user_id, "days": days, "reports": reports, **counts}


def sanctions_within(conn: sqlite3.Connection, user_id: str, days: int = WINDOW_DAYS) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM sanctions WHERE user_id = ? AND date >= ?", (user_id, _since(days))
    ).fetchone()
    return row[0]


def dismissed_between(
    conn: sqlite3.Connection, reporter_id: str, target_id: str, days: int = WINDOW_DAYS
) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM reports WHERE reporter_id = ? AND target_user_id = ?"
        " AND status = 'dismissed' AND created_at >= ?",
        (reporter_id, target_id, _since(days)),
    ).fetchone()
    return row[0]


def player_stats(conn: sqlite3.Connection, game_id: str, user_id: str) -> dict | None:
    """Inputs of `rules.claim_status` for one player in one match, or None if not a participant."""
    row = conn.execute(
        "SELECT headshot_rate, afk_seconds, team_kills FROM match_players"
        " WHERE game_id = ? AND user_id = ?",
        (game_id, user_id),
    ).fetchone()
    if row is None:
        return None
    flags = [
        r[0]
        for r in conn.execute(
            "SELECT flag FROM anomaly_flags WHERE game_id = ? AND user_id = ?", (game_id, user_id)
        )
    ]
    messages = [
        r[0]
        for r in conn.execute(
            "SELECT message FROM chat_logs WHERE game_id = ? AND user_id = ?", (game_id, user_id)
        )
    ]
    return {
        "headshot_rate": row["headshot_rate"],
        "afk_seconds": row["afk_seconds"],
        "team_kills": row["team_kills"],
        "cheat_flags": sum(1 for f in flags if f in CHEAT_FLAGS),
        "bug_flags": sum(1 for f in flags if f in BUG_FLAGS),
        "abuse_tokens": sum(m.count(t) for m in messages for t in ABUSE_TOKENS),
        "ad_tokens": sum(m.count(AD_TOKEN) for m in messages),
        "threat_tokens": sum(m.count(t) for m in messages for t in THREAT_TOKENS),
        "cash_tokens": sum(m.count(CASH_TOKEN) for m in messages),
        "other_tokens": sum(m.count(OTHER_TOKEN) for m in messages),
        "name_flags": sum(1 for f in flags if f in NAME_FLAGS),
    }

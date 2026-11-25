"""Chat evidence shown next to a case in the review screen (display only).

For chat-based report types the reviewer sees the target's own chat lines that hit the filter
tokens of the claimed type, instead of having to trust the label text. Nothing here changes a
label, a fingerprint or `data/review.json`.

The dummy DB stores profanity as masked tokens ([욕설], [비하], ...), so a "hit" is a line that
contains a token of the claimed type. `inappropriate_name` has no chat evidence: the evidence is a
`nickname_filter` flag in `anomaly_flags`, and the nickname itself is an ordinary word.
"""

from domain import queries

CHAT_TOKENS = {
    "abusive_chat": queries.ABUSE_TOKENS,
    "ad_spam": (queries.AD_TOKEN,),
    "threat": queries.THREAT_TOKENS,
    "cash_trade": (queries.CASH_TOKEN,),
    "other": (queries.OTHER_TOKEN,),
}


def chat_evidence(conn, scenario: dict) -> list[dict]:
    """What the DB holds for each claimed type that has chat or name evidence ([] if none).

    Items are {"kind": "chat"|"name", ...}. Only for a report whose game and target exist and whose
    target played in that match (otherwise the label itself says the DB cannot back the claim).
    """
    facts = scenario.get("facts") or {}
    if not (
        facts.get("match_found") and facts.get("target_found") and facts.get("target_in_match")
    ):
        return []
    game_id, user_id = scenario.get("game_id"), scenario.get("target_user_id")
    if not game_id or not user_id:
        return []
    categories = scenario.get("categories") or [scenario.get("primary_category")]
    out: list[dict] = []
    for category in categories:
        if category == "inappropriate_name":
            marks = ",".join("?" * len(queries.NAME_FLAGS))
            hit = conn.execute(
                f"SELECT confidence FROM anomaly_flags WHERE game_id = ? AND user_id = ?"  # noqa: S608
                f" AND flag IN ({marks})",
                (game_id, user_id, *queries.NAME_FLAGS),
            ).fetchone()
            out.append(
                {
                    "kind": "name",
                    "nickname": scenario.get("target_nickname"),
                    "hit": hit is not None,
                    "confidence": hit["confidence"] if hit else None,
                }
            )
        elif category in CHAT_TOKENS:
            tokens = CHAT_TOKENS[category]
            rows = conn.execute(
                "SELECT t_sec, channel, message FROM chat_logs WHERE game_id = ? AND user_id = ?"
                " ORDER BY t_sec, rowid",
                (game_id, user_id),
            ).fetchall()
            lines = [
                {
                    "t_sec": r["t_sec"],
                    "channel": r["channel"],
                    "message": r["message"],
                    "hit": any(t in r["message"] for t in tokens),
                }
                for r in rows
            ]
            out.append(
                {
                    "kind": "chat",
                    "category": category,
                    "tokens": list(tokens),
                    "nickname": scenario.get("target_nickname"),
                    "total": len(lines),
                    "hits": [line for line in lines if line["hit"]],
                }
            )
    return out


def clock(t_sec: int) -> str:
    return f"{t_sec // 60:02d}:{t_sec % 60:02d}"

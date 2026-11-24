"""prompts/{classify,extract,merged,score}/fewshot.md from DEV cases only (SPEC §5.1, §6.2 step 5).

One normal, one compound and one "missing" example per step. Facts shown in the score examples
come from the real DB through domain.queries; outputs come from domain.rules.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain import queries, rules  # noqa: E402

CASES = ROOT / "data" / "cases.jsonl"
SEEDS = ROOT / "data" / "seeds.jsonl"
PROMPTS = ROOT / "prompts"

CATEGORY_KO = {
    "cheat": "핵(비인가 프로그램) 사용",
    "bug_abuse": "버그 악용",
    "abusive_chat": "욕설·비하 채팅",
    "griefing": "고의 패배·잠수·팀킬",
    "threat": "위협·개인정보 노출",
    "cash_trade": "현금거래 유도",
    "inappropriate_name": "부적절한 닉네임",
    "ad_spam": "광고·도배",
    "other": "운영자·타인 사칭",
}
STATUS_KO = {
    "supported": "뒷받침됨",
    "partial": "일부만 확인됨",
    "unverifiable": "확인 불가",
    "contradicted": "기록과 모순됨",
}
VERDICT = {
    "supported": "supported",
    "partial": "unverifiable",
    "unverifiable": "unverifiable",
    "contradicted": "contradicted",
}


def _load(path: Path) -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def pick_examples(seeds: list[dict]) -> dict[str, dict]:
    """First DEV seed of the normal / compound / missing groups (score uses a failed lookup)."""

    def first(group: str) -> dict:
        return next(
            s for s in seeds if s["scenario"]["split"] == "dev" and s["scenario"]["group"] == group
        )

    return {
        "normal": first("clear"),
        "compound": first("multi_category"),
        "missing": first("need_info"),
        "failed_lookup": first("match_not_found"),
    }


def _evidence(text: str) -> list[str]:
    found = [
        name
        for word, name in [("스크린샷", "screenshot"), ("녹화", "replay"), ("친구", "witness")]
        if word in text
    ]
    return found or ["none"]


def _dump(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _block(inp: str, out: dict) -> str:
    return f"Input:\n{inp}\nOutput:\n{_dump(out)}"


def classify_output(seed: dict) -> dict:
    sc = seed["scenario"]
    return {
        "answer_status": "ready",
        "categories": sc["categories"] + sc.get("other_categories", []),
        "primary_category": sc["primary_category"],
    }


def extract_output(seed: dict, text: str) -> dict:
    sc = seed["scenario"]
    cats = sc["categories"]
    summary = (
        f"{sc['target_nickname']} 유저가 "
        + " 및 ".join(CATEGORY_KO[c] for c in cats)
        + " 의혹을 신고함."
    )
    out = {
        "answer_status": "ready",
        "missing_fields": [],
        "follow_up_questions": [],
        "game_id": sc["game_id"],
        "target_user": sc["target_nickname"],
        "other_targets": sc["other_targets"],
        "report_content": summary,
        "claimed_evidence": _evidence(text),
    }
    if sc.get("omit") == "game_id":
        out.update(
            answer_status="need_info",
            game_id=None,
            missing_fields=["game_id"],
            follow_up_questions=["어느 경기였는지 게임 ID(M-YYMMDD-NNNN)를 알려주세요."],
        )
    elif sc.get("omit") == "target_user":
        out.update(
            answer_status="need_info",
            target_user=None,
            missing_fields=["target_user"],
            follow_up_questions=["신고할 유저의 닉네임을 알려주세요."],
        )
    return out


def facts_text(conn, sc: dict) -> str:
    """The lookup facts of a scenario, condensed to the lines a moderator would read."""
    gid, nick, uid = sc["game_id"], sc["target_nickname"], sc["target_user_id"]
    lines = []
    match = queries.get_match(conn, gid)
    if match is None:
        lines.append(f"- get_match_record({gid}): found=false")
    else:
        stats = queries.player_stats(conn, gid, uid) or {}
        parts = [f"mode={match['mode']}", f"참가자 {len(match['players'])}명"]
        if stats:
            parts += [
                f"대상 헤드샷률 {stats['headshot_rate']}",
                f"AFK {stats['afk_seconds']}초",
                f"팀킬 {stats['team_kills']}회",
                f"치트 플래그 {stats['cheat_flags']}건",
                f"버그 플래그 {stats['bug_flags']}건",
                f"대상 욕설·비하 채팅 {stats['abuse_tokens']}줄",
                f"대상 광고 채팅 {stats['ad_tokens']}줄",
            ]
        else:
            parts.append("대상은 참가자가 아님")
        lines.append(f"- get_match_record({gid}): " + ", ".join(parts))
    sanctions = queries.sanctions_within(conn, uid)
    lines.append(f"- get_user_profile({nick}): user_id={uid}, 제재 {sanctions}건(90일)")
    h = queries.report_history(conn, uid)
    counts = f"확정 {h['confirmed']}, 기각 {h['dismissed']}, 대기 {h['pending']}"
    lines.append(f"- get_report_history({uid}, 90일): {counts}")
    return "\n".join(lines)


def fact_for(category: str, stats: dict) -> str:
    """The lookup fact that bears on one claimed category (never another category's numbers)."""
    if category == "cheat":
        shots, flags = stats["headshot_rate"], stats["cheat_flags"]
        return f"get_match_record: 헤드샷률 {shots}, 치트 플래그 {flags}건"
    if category == "bug_abuse":
        return f"get_match_record: 버그 관련 플래그 {stats['bug_flags']}건"
    if category == "griefing":
        return f"get_match_record: AFK {stats['afk_seconds']}초, 팀킬 {stats['team_kills']}회"
    if category == "abusive_chat":
        return f"get_match_record: 대상 욕설·비하 채팅 {stats['abuse_tokens']}줄"
    if category == "threat":
        return f"get_match_record: 대상 위협·개인정보 채팅 {stats['threat_tokens']}줄"
    if category == "cash_trade":
        return f"get_match_record: 대상 현금거래 채팅 {stats['cash_tokens']}줄"
    if category == "inappropriate_name":
        return f"get_match_record: 닉네임 필터 적중 {stats['name_flags']}건"
    if category == "other":
        return f"get_match_record: 대상 기타 위반 채팅 {stats['other_tokens']}줄"
    return f"get_match_record: 대상 광고 채팅 {stats['ad_tokens']}줄"


def score_output(conn, sc: dict) -> dict:
    facts = sc["facts"]
    judged = rules.judge(**facts).to_dict()
    stats = queries.player_stats(conn, sc["game_id"], sc["target_user_id"])
    checks, notes = [], []
    for cat in sc["categories"]:
        if stats is None:
            checks.append({"claim": CATEGORY_KO[cat], "fact": None, "verdict": "unverifiable"})
            notes.append(f"{CATEGORY_KO[cat]} {STATUS_KO['unverifiable']}")
            continue
        status = rules.claim_status(cat, **stats)
        checks.append(
            {"claim": CATEGORY_KO[cat], "fact": fact_for(cat, stats), "verdict": VERDICT[status]}
        )
        notes.append(f"{CATEGORY_KO[cat]} {STATUS_KO[status]}")
    rationale = (
        f"{sc['target_nickname']} 유저: "
        + "; ".join(notes)
        + f". 최근 90일 확정 {facts['confirmed_90d']}건, "
        f"합계 {judged['priority_score']}점으로 {judged['priority']}."
    )
    keys = (
        "evidence_score",
        "severity_points",
        "evidence_points",
        "recidivism_points",
        "impact_points",
        "priority_score",
        "priority",
    )
    return {
        "claim_checks": checks,
        **{k: judged[k] for k in keys},
        "rationale": rationale,
        "recommended_action": judged["recommended_action"],
        "flags": judged["flags"],
    }


def build(
    db_path: Path, cases_path: Path = CASES, seeds_path: Path = SEEDS, out: Path = PROMPTS
) -> list[str]:
    """Write the three few-shot files; returns the texts used (for the leak check)."""
    seeds, cases = _load(seeds_path), {c["id"]: c for c in _load(cases_path)}
    picked = pick_examples(seeds)
    text = {k: cases[v["case_id"]]["input"]["report_text"] for k, v in picked.items()}
    conn = queries.connect(db_path)
    try:
        classify = [
            _block(text[k], classify_output(picked[k])) for k in ("normal", "compound", "missing")
        ]
        extract = [
            _block(text[k], extract_output(picked[k], text[k]))
            for k in ("normal", "compound", "missing")
        ]
        merged = []
        for key in ("normal", "compound", "missing"):
            cls = classify_output(picked[key])
            both = {**extract_output(picked[key], text[key]), **cls}
            both["answer_status"] = extract_output(picked[key], text[key])["answer_status"]
            merged.append(_block(text[key], both))
        score = []
        for key in ("normal", "compound", "failed_lookup"):
            sc = picked[key]["scenario"]
            reporter = cases[picked[key]["case_id"]]["input"]["reporter_id"]
            inp = f"신고자 ID: {reporter}\n신고 원문:\n{text[key]}\nFacts:\n{facts_text(conn, sc)}"
            score.append(_block(inp, score_output(conn, sc)))
    finally:
        conn.close()
    for step, blocks in (
        ("classify", classify),
        ("extract", extract),
        ("merged", merged),
        ("score", score),
    ):
        path = Path(out) / step / "fewshot.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n---\n".join(blocks) + "\n", encoding="utf-8", newline="\n")
    return list(text.values())


if __name__ == "__main__":
    used = build(queries.DB_PATH)
    print(f"wrote few-shot files from {len(used)} dev cases")

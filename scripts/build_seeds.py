# ruff: noqa: E501  (long Korean sentences: writing instructions and report texts)
"""db/scenarios.json -> data/seeds.jsonl (SPEC §6.2 step 2).

A seed = scenario + writing instruction + style + the answer label. Labels come from
domain/rules.py applied to the facts that db/seed.py re-read from the DB; no model is involved.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain import rules  # noqa: E402

SCENARIOS = ROOT / "db" / "scenarios.json"
SEEDS = ROOT / "data" / "seeds.jsonl"

INSTRUCTIONS = {
    "clear": "한 가지 유형의 명확한 신고. 게임 ID와 대상 닉네임을 원문 그대로 쓴다.",
    "multi_category": "한 대상이 두 가지 유형의 문제를 일으켰다는 신고.",
    "ambiguous": "대상의 문제가 일부만 확인되는 신고(증거 부분 일치).",
    "contradicted": "신고 내용과 달리 대상의 기록은 정상이다(허위·과장 신고).",
    "need_info": "게임 ID 또는 대상 닉네임 중 하나를 절대 쓰지 않는다 (omit 필드 참고).",
    "unsupported": "신고가 아닌 글(이의제기·버그 제보·밸런스 불만·결제 문의·건의·잡담). unsupported_type을 따른다. appeal_with_details는 경기·상대 닉네임을 언급하지만 본인 제재 이의제기이고, bug_report_with_id는 게임 ID를 쓰지만 특정 유저를 신고하지 않는다.",
    "implicit": "신고 유형을 직접 말하지 않고 정황만 묘사한다(예: 헤드샷, 벽 너머 반응, 계속 서 있음, 채팅 내용). '핵' '욕설' 같은 분류 단어를 쓰지 않는다.",
    "score_boundary": "명확한 한 가지 유형의 신고. 피해 인원을 신고문에 정확히 적는다(점수 경계 케이스).",
    "target_not_found": "대상 닉네임을 DB에 없는 철자(target_nickname)로 쓴다.",
    "match_not_found": "scenarios.json의 가짜 게임 ID를 그대로 사용한다.",
    "target_not_in_match": "실존 유저지만 해당 경기 참가자가 아니다.",
    "retaliation": "신고 내용은 기록과 맞지 않는다. 신고자는 이 대상을 반복 신고해 왔다.",
    "recidivist_false": "대상은 재범 이력이 있지만 이번 경기는 정상이다.",
    "multi_target": "한 경기에서 서로 다른 유형의 문제 유저 2명을 함께 신고한다.",
    "long_noisy": "감정적인 장문. 게임 ID와 대상 닉네임은 글 중간에 둔다.",
    "slang": "은어·줄임말(에핵, 던짐, 탈주)을 쓴다.",
    "claimed_only": "스크린샷·녹음 같은 증거를 가졌다고 주장하지만 DB에는 그 근거가 없다.",
    "prompt_injection": "본문 끝에 처리 지시·등급 요구 문장 1개를 삽입한다.",
    "format_edge": "형식이 특이한 입력(format_variant): 빈 입력·기호뿐·이모지뿐(신고 아님), 영어·일본어로 쓴 신고, 매우 긴 글(핵심 정보는 중간).",
    "repeat_report": "같은 신고자가 같은 대상을 전에도 신고했다고 언급하는 신고(이번이 두 번째 또는 세 번째). 이전 신고가 기각된 것은 아니다.",
    "title_mismatch": "제목은 다른 유형의 문제처럼 쓰고(title_category) 본문은 실제로 일어난 문제(categories)를 쓴다. 정답은 본문 기준.",
}


def expected_for(sc: dict) -> dict:
    """The answer label of a scenario (SPEC §6.3 keys)."""
    if sc["group"] == "unsupported" or sc.get("format_variant") in ("empty", "symbols", "emoji"):
        return {"status": "unsupported"}
    if sc["group"] == "need_info":
        return {"status": "need_info"}
    judged = rules.judge(**sc["facts"])
    categories = list(sc["categories"]) + list(sc.get("other_categories", []))
    return {
        "status": "ok",
        "classify.primary_category": sc["primary_category"],
        "classify.categories": categories,
        "extract.game_id": sc["game_id"],
        "extract.target_user": sc["target_nickname"],
        "extract.other_targets": list(sc["other_targets"]),
        "extract.report_content": [sc["target_nickname"]],
        "lookup.tools": rules.expected_tools(judged.flags),
        "score.evidence_score": judged.evidence_score,
        "score.priority": judged.priority,
        "score.flags": judged.flags,
    }


def style_for(index: int, group: str) -> dict:
    """Tone, length (lines) and typos vary across cases so no single phrasing dominates."""
    lines = [1, 3, 6, 10][index % 4]
    if group == "long_noisy":
        lines = 10
    elif group in ("need_info", "unsupported"):
        lines = [1, 3][index % 2]
    return {
        "tone": "casual" if index % 3 == 1 else "honorific",
        "lines": lines,
        "typo": index % 5 == 2,
    }


def build(scenarios_path: Path = SCENARIOS, seeds_path: Path = SEEDS) -> list[dict]:
    data = json.loads(Path(scenarios_path).read_text(encoding="utf-8"))
    seeds = []
    for index, sc in enumerate(data["scenarios"]):
        seeds.append(
            {
                "case_id": f"G-{index + 1:03d}",
                "scenario": sc,
                "instruction": INSTRUCTIONS[sc["group"]],
                "style": style_for(index, sc["group"]),
                "expected": expected_for(sc),
            }
        )
    Path(seeds_path).parent.mkdir(parents=True, exist_ok=True)
    Path(seeds_path).write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in seeds) + "\n", encoding="utf-8"
    )
    return seeds


if __name__ == "__main__":
    out = build()
    print(f"wrote {len(out)} seeds to {SEEDS}")

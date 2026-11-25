# ruff: noqa: E501  (Korean sentences for the reviewer screen)
"""Reader-friendly 'why is this the answer' text for the review screen (Markdown).

`build_review_sheet.explain` stays as the plain text used by the Excel sheet; this one is for people.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain import rules  # noqa: E402
from domain.labels_ko import FLAG_KO, LABEL_KO  # noqa: E402
from scripts.build_review_sheet import UNSUPPORTED_KO  # noqa: E402

CLAIM_SENTENCE = {
    "supported": "DB 기록이 신고 내용을 **뒷받침**한다",
    "partial": "DB 기록이 신고 내용을 **일부만** 뒷받침한다",
    "unverifiable": "신고자가 말한 증거(스크린샷 등)는 DB에서 **확인할 수 없다**",
    "contradicted": "DB 기록이 신고 내용과 **모순**된다(허위 신고 의심)",
}
EVIDENCE_WHY = {
    2: "기록이 신고를 뒷받침 → 만점",
    1: "일부만 확인되거나 확인 불가 → 절반",
    0: "기록과 모순되거나 대상이 경기에 없음 → 0점",
}
ACTION_KO = {
    "immediate_review": "즉시 검토",
    "review": "검토",
    "monitor": "지켜보기",
    "dismiss_candidate": "기각 후보",
}


# P1~P4는 화면에서 숨기고, 색 배지 + 말로 보여준다
URGENCY = {
    "P1": ("red", "매우 높음"),
    "P2": ("orange", "높음"),
    "P3": ("blue", "보통"),
    "P4": ("gray", "낮음"),
}


def _status_answer(title: str, why: str) -> tuple[str, str]:
    return f"#### {title}\n\n{why}", ""


def explain_md(seed: dict) -> str:
    summary, detail = explain_parts(seed)
    return summary + (chr(10) * 2 + detail if detail else "")


def explain_parts(seed: dict) -> tuple[str, str]:
    """(결론 문단, 점수 표·특이사항). 화면에서 서로 다른 자리에 놓는다."""
    sc = seed["scenario"]
    if sc.get("format_variant") in ("empty", "symbols", "emoji"):
        return _status_answer(
            "신고가 아닌 입력 → 처리하지 않음",
            "내용이 비어 있거나 기호·이모지뿐이라 신고로 볼 수 없다.",
        )
    if sc["group"] == "unsupported":
        return _status_answer(
            "신고가 아님 → 처리하지 않음",
            f"성격: **{UNSUPPORTED_KO[sc['unsupported_type']]}**\n\n신고처럼 보여도 운영자가 검토할 대상이 없다.",
        )
    if sc["group"] == "need_info":
        missing = "게임 ID" if sc["omit"] == "game_id" else "신고 대상 닉네임"
        return _status_answer(
            "정보가 부족 → 되묻기",
            f"신고문에 **{missing}**가 없다. 이 상태로는 DB 조회와 점수 매기기를 하지 않고 신고자에게 다시 묻는다.",
        )

    f = sc["facts"]
    j = rules.judge(**f)
    category = LABEL_KO.get(f["primary_category"], f["primary_category"])
    mode = "랭크전" if f["mode"] == "ranked" else "일반전"

    if not f["target_found"]:
        fact = "신고문의 닉네임이 DB에 **없다**(오타·유사 닉네임일 수 있어도 추측해서 고치지 않는다). 신고 내용 자체는 확인하지 못했다."
    elif not f["match_found"]:
        fact = "신고문의 게임 ID에 해당하는 경기가 DB에 **없다**. 경기 기록을 확인하지 못했다."
    elif not f["target_in_match"]:
        fact = "대상 유저는 있지만 **그 경기 참가자가 아니다**. 신고와 맞지 않는다."
    else:
        fact = CLAIM_SENTENCE[f["claim"]] + "."
        if f["primary_category"] == "inappropriate_name":
            fact += (
                " 근거는 닉네임의 뜻이 아니라 DB의 **닉네임 자동 필터(nickname_filter) 적중 기록**이다: "
                + (
                    "이 경기에 적중 기록이 **있다**"
                    if f["claim"] == "supported"
                    else "적중 기록이 **없다**"
                )
                + "(더미 닉네임은 모두 평범한 단어라 눈으로는 구분되지 않는다)"
            )

    out = [
        f"##### :{URGENCY[j.priority][0]}-badge[긴급도 {URGENCY[j.priority][1]}] "
        f"{j.priority_score}/100점 → {ACTION_KO[j.recommended_action]}",
        f"**{category}** 신고. {fact}",
    ]
    if j.capped:
        out += ["", "> ⚠️ 증거가 0이라 점수와 상관없이 **최대 P3**, 기각 후보로 낮춘다."]

    if f["confirmed_90d"] or f["sanctions_90d"]:
        recid = f"최근 90일 확정 신고 {f['confirmed_90d']}건 · 제재 {f['sanctions_90d']}건"
    else:
        recid = "최근 90일 확정 신고·제재 없음"
    if not f["target_found"]:
        recid = "대상 이력을 확인할 수 없음"
    if not f["match_found"]:
        impact = "경기를 확인할 수 없어 0점"
    else:
        impact = f"{mode}" + (" +5" if f["mode"] == "ranked" else " +0")
        impact += f" · 피해 {f['victims']}명(신고문 기준)" + (" +5" if f["victims"] >= 3 else " +0")
    summary = chr(10).join(out)
    out = [
        "| 항목 | 점수 | 이유 |",
        "|---|:---:|---|",
        f"| 심각도 | {j.severity_points} / 40 | {category} 유형의 기본 점수 |",
        f"| 증거 | {j.evidence_points} / 30 | {EVIDENCE_WHY[j.evidence_score]} |",
        f"| 재범 | {j.recidivism_points} / 20 | {recid} |",
        f"| 영향 | {j.impact_points} / 10 | {impact} |",
        f"| **합계** | **{j.priority_score}** | 75↑ 매우 높음 · 50↑ 높음 · 25↑ 보통 · 그 아래 낮음 |",
    ]
    if j.flags:
        out += ["", "**특이사항**"] + [f"- {FLAG_KO[x]}" for x in j.flags]
    return summary, chr(10).join(out)

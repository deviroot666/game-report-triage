"""모델 점수의 코드 검산 (SPEC §9 항목 10, 서비스 계층만).

모델이 낸 4개 부분 점수와 등급을 `rules.py`로 다시 계산해 어긋나는 곳을 알려 준다.
점수·정답·평가는 바꾸지 않는다(표시만). 사실 조회가 필요한 재범·영향 점수는 검산하지 않는다.
"""

from __future__ import annotations

from domain import rules

PARTS = ("severity_points", "evidence_points", "recidivism_points", "impact_points")


def recheck(score: dict, primary_category: str | None) -> dict:
    """Returns {"ok": bool, "problems": [str], "code_score", "code_priority", "code_action"}.

    problems는 사람이 읽는 한국어 문장이다. 비어 있으면 코드 계산과 모두 일치한다.
    """
    problems: list[str] = []
    total = sum(score[key] for key in PARTS)
    if total != score["priority_score"]:
        problems.append(
            f"부분 점수 합계는 {total}인데 모델은 {score['priority_score']}점이라고 했다"
        )

    evidence = score["evidence_score"]
    expected_evidence_pts = rules.EVIDENCE_POINTS[evidence]
    if score["evidence_points"] != expected_evidence_pts:
        problems.append(
            f"증거 완성도 {evidence}이면 증거 점수는 {expected_evidence_pts}점인데 "
            f"{score['evidence_points']}점이다"
        )

    if primary_category in rules.SEVERITY:
        expected_severity = rules.SEVERITY[primary_category]
        if score["severity_points"] != expected_severity:
            problems.append(
                f"주 유형 {primary_category}의 심각도는 {expected_severity}점인데 "
                f"{score['severity_points']}점이다"
            )

    grade = rules.grade_for(total)
    capped = evidence == 0
    if capped and rules.GRADE_ORDER.index(grade) > rules.GRADE_ORDER.index(rules.GRADE_CAP):
        grade = rules.GRADE_CAP
    action = "dismiss_candidate" if capped else rules.ACTION_BY_GRADE[grade]
    if score["priority"] != grade:
        problems.append(
            f"합계 {total}점(증거 {evidence})이면 등급은 {grade}인데 모델은 {score['priority']}이다"
        )
    if score["recommended_action"] != action:
        problems.append(
            f"등급 {grade}에서 권장 조치는 {action}인데 모델은 {score['recommended_action']}이다"
        )
    return {
        "ok": not problems,
        "problems": problems,
        "code_score": total,
        "code_priority": grade,
        "code_action": action,
    }

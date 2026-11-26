"""정책 파일(`policy.yaml`) 로더. 점수 기준표의 값은 코드가 아니라 이 파일에 있다.

`rules.py`가 여기서 값을 읽어 판정 함수에 쓴다. 정책 값을 바꾸면 정답 라벨·rubric 프롬프트·
평가 결과를 다시 만들어야 한다(policy.yaml 머리말 참고).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

POLICY_PATH = Path(__file__).resolve().parent.parent / "policy.yaml"


class PolicyError(ValueError):
    pass


def _validate(p: dict) -> dict:
    for key in (
        "version",
        "status",
        "severity",
        "evidence_points",
        "recidivism",
        "impact",
        "retaliation_dismissed_min",
        "grades",
        "action_by_grade",
        "grade_cap_when_no_evidence",
    ):
        if key not in p:
            raise PolicyError(f"policy.yaml에 '{key}'가 없습니다")
    if p["status"] not in ("draft", "approved"):
        raise PolicyError("status는 draft 또는 approved여야 합니다")
    if p["status"] == "approved" and not p.get("approved_by"):
        raise PolicyError("approved 정책에는 approved_by(승인자·날짜)가 필요합니다")
    if sorted(p["evidence_points"]) != [0, 1, 2]:
        raise PolicyError("evidence_points는 0, 1, 2 세 키가 필요합니다")
    grades = [(g, int(m)) for g, m in p["grades"]]
    mins = [m for _, m in grades]
    if mins != sorted(mins, reverse=True) or mins[-1] != 0:
        raise PolicyError("grades는 최소 점수가 내림차순이고 마지막이 0이어야 합니다")
    if set(p["action_by_grade"]) != {g for g, _ in grades}:
        raise PolicyError("action_by_grade의 등급이 grades와 다릅니다")
    if p["grade_cap_when_no_evidence"] not in {g for g, _ in grades}:
        raise PolicyError("grade_cap_when_no_evidence가 grades에 없는 등급입니다")
    return p


@lru_cache(maxsize=1)
def load(path: str | None = None) -> dict:
    with open(path or POLICY_PATH, encoding="utf-8") as f:
        return _validate(yaml.safe_load(f))


def summary() -> str:
    """화면에 보여 줄 한 줄: 어떤 기준표로 채점했는가."""
    p = load()
    state = "고객 승인" if p["status"] == "approved" else "설계 초안(고객 미승인)"
    return f"채점 기준표 v{p['version']} · {state}"

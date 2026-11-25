"""Operator decisions on analysed reports (append-only) and how well the model agrees.

Service-layer only: nothing here feeds the score, the labels or the evaluation. The ground truth
of the eval stays the seed rules; operator decisions are a separate, weaker signal.

Each decision stores a snapshot of the model's verdict at that time, so later prompt changes
cannot rewrite history. The latest decision per request wins; older ones stay as history.
"""

import json
import os
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

ACTIONS = ("confirmed", "dismissed", "escalated", "on_hold")
ACTION_KO = {
    "confirmed": "제재 진행",
    "dismissed": "기각",
    "escalated": "상위 보고",
    "on_hold": "보류",
}
GRADES = ("P1", "P2", "P3", "P4")
MIN_SAMPLE = 30  # below this the agreement numbers are hidden (too few to mean anything)
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "db" / "decisions.db"


class DecisionError(ValueError):
    """The decision cannot be saved (missing reason, unknown action, ...)."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class DecisionStore:
    def __init__(self, path: str | Path | None = None):
        path = path or os.environ.get("DECISIONS_DB") or DEFAULT_PATH
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS decisions ("
            "decision_id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL,"
            " operator_id TEXT NOT NULL, action TEXT NOT NULL, final_priority TEXT,"
            " reason TEXT NOT NULL, decided_at TEXT NOT NULL, model_priority TEXT,"
            " model_evidence INTEGER, model_action TEXT, model_flags TEXT NOT NULL)"
        )
        self._db.commit()

    def add(
        self,
        request_id: str,
        operator_id: str,
        action: str,
        score: dict | None,
        *,
        final_priority: str | None = None,
        reason: str = "",
    ) -> int:
        """Append a decision. `score` is the model's score dict at this moment (or None)."""
        operator_id, reason = operator_id.strip(), reason.strip()
        if action not in ACTIONS:
            raise DecisionError(f"알 수 없는 결정입니다: {action}")
        if not operator_id:
            raise DecisionError("운영자 ID를 입력하세요.")
        if final_priority is not None and final_priority not in GRADES:
            raise DecisionError(f"알 수 없는 등급입니다: {final_priority}")
        score = score or {}
        model_priority = score.get("priority")
        if final_priority == model_priority:
            final_priority = None  # same as the model: store "no change"
        if (action == "dismissed" or final_priority is not None) and not reason:
            raise DecisionError("기각이나 등급 변경은 사유를 적어야 합니다.")
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO decisions (request_id, operator_id, action, final_priority, reason,"
                " decided_at, model_priority, model_evidence, model_action, model_flags)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    request_id,
                    operator_id,
                    action,
                    final_priority,
                    reason,
                    _now(),
                    model_priority,
                    score.get("evidence_score"),
                    score.get("recommended_action"),
                    json.dumps(score.get("flags", []), ensure_ascii=False),
                ),
            )
            self._db.commit()
            return cur.lastrowid

    def history(self, request_id: str) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM decisions WHERE request_id = ? ORDER BY decision_id", (request_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def latest(self) -> dict[str, dict]:
        """request_id -> the latest decision of that request."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM decisions ORDER BY decision_id").fetchall()
        return {r["request_id"]: dict(r) for r in rows}


def agreement(latest: dict[str, dict]) -> dict:
    """Model vs operator over the latest decision per request.

    grade_exact / grade_within_1: operator kept the model's grade (final_priority empty) or moved
    it by at most one step. dismiss_hit: of the model's dismiss_candidate, the share the operator
    dismissed. false_alarm: of the model's immediate_review, the share the operator dismissed.
    Numbers are None below MIN_SAMPLE (or when their denominator is 0).
    """
    rows = [d for d in latest.values() if d["model_priority"] in GRADES]
    n = len(rows)
    out = {
        "n": n,
        "enough": n >= MIN_SAMPLE,
        "grade_exact": None,
        "grade_within_1": None,
        "dismiss_hit": None,
        "false_alarm": None,
    }
    if n < MIN_SAMPLE:
        return out

    def step(d: dict) -> int:
        final = d["final_priority"] or d["model_priority"]
        return abs(GRADES.index(final) - GRADES.index(d["model_priority"]))

    out["grade_exact"] = sum(1 for d in rows if step(d) == 0) / n
    out["grade_within_1"] = sum(1 for d in rows if step(d) <= 1) / n

    def share(model_action: str) -> float | None:
        group = [d for d in rows if d["model_action"] == model_action]
        if not group:
            return None
        return sum(1 for d in group if d["action"] == "dismissed") / len(group)

    out["dismiss_hit"] = share("dismiss_candidate")
    out["false_alarm"] = share("immediate_review")
    return out

"""Backend calls and display shaping for app.py (no Streamlit import: unit-testable).

The UI only talks to the FastAPI backend over HTTP (SPEC §6); keys, models and tools stay there.
"""

import json
import os
from pathlib import Path

import httpx

from domain.decisions import ACTION_KO as DECISION_KO
from domain.labels_ko import FLAG_KO, GROUP_KO, LABEL_KO, STATUS_KO, pretty_game_id
from domain.surge import surge_signal

BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")
STEPS = ("classify", "extract", "lookup", "score")
MODELS = ("haiku", "sonnet")
DEFAULT_MODEL = "haiku"

STATUS = {
    "ok": ("분석 완료", "green"),
    "need_info": ("정보 부족", "orange"),
    "unsupported": ("접수 대상 아님", "gray"),
    "error": ("오류", "red"),
}
VERDICT = {"supported": "🟢 일치", "contradicted": "🔴 모순", "unverifiable": "⚪ 확인 불가"}
ACTION = {
    "immediate_review": "즉시 검토",
    "review": "검토",
    "monitor": "모니터링",
    "dismiss_candidate": "기각 후보",
}
FLAG_TEXT = {
    "target_not_found": "대상 닉네임을 DB에서 찾지 못했습니다. 철자를 확인하세요.",
    "match_not_found": "게임 ID에 해당하는 경기가 없습니다.",
    "target_not_in_match": "대상이 해당 경기 참가자가 아닙니다.",
    "possible_retaliation": "같은 신고자의 반복 신고 이력이 있습니다(보복 신고 가능성).",
    "multiple_targets": "신고 대상이 2명 이상입니다. 가장 심각한 유형의 대상만 채점했습니다.",
    "prompt_injection": "신고문에 처리 지시 문장이 있어 무시하고 판정했습니다.",
}
SCORE_PARTS = (
    ("severity_points", "심각도", 40),
    ("evidence_points", "증거 일치", 30),
    ("recidivism_points", "재범", 20),
    ("impact_points", "영향 범위", 10),
)


class BackendError(RuntimeError):
    """The backend is unreachable or answered with an error status."""


def client_factory() -> httpx.Client:
    """Tests replace this to talk to an in-process app."""
    return httpx.Client(base_url=BACKEND_URL, timeout=180)


def _call(method: str, path: str, **kwargs) -> dict:
    client = client_factory()
    try:
        response = getattr(client, method)(path, **kwargs)
    except httpx.HTTPError as exc:
        raise BackendError(f"백엔드에 연결할 수 없습니다 ({BACKEND_URL}): {exc}") from exc
    finally:
        client.close()
    if response.status_code != 200:
        raise BackendError(f"백엔드 오류 {response.status_code}: {response.text}")
    return response.json()


def analyze(
    report_text: str, reporter_id: str, game_id: str | None = None, models: dict | None = None
) -> dict:
    payload = {"report_text": report_text, "reporter_id": reporter_id}
    if game_id:
        payload["game_id"] = game_id
    return _call("post", "/analyze", json={"input": payload, "models": models or None})


def supplement(request_id: str, fields: dict, models: dict | None = None) -> dict:
    body = {"fields": fields, "models": models or None}
    return _call("post", f"/requests/{request_id}/supplement", json=body)


def fetch(request_id: str) -> dict:
    return _call("get", f"/requests/{request_id}")


def model_choices(selected: dict[str, str]) -> dict[str, str] | None:
    """The `models` payload: only the steps moved away from the default model."""
    changed = {s: m for s, m in selected.items() if m != DEFAULT_MODEL}
    return changed or None


def status_label(status: str) -> tuple[str, str]:
    return STATUS.get(status, (status, "gray"))


def ctx_of(response: dict) -> dict:
    return response["result"]["ctx"]


def extracted_view(ctx: dict) -> dict:
    """What the report says (the reporter's side), as read by classify and extract."""
    classify, extract = ctx.get("classify") or {}, ctx.get("extract") or {}
    primary = classify.get("primary_category")
    return {
        "신고 유형": ", ".join(LABEL_KO.get(c, c) for c in classify.get("categories") or []) or "-",
        "주 유형": LABEL_KO.get(primary, primary) or "-",
        "게임 ID": pretty_game_id(extract.get("game_id")),
        "신고 대상": extract.get("target_user") or "-",
        "다른 대상": ", ".join(extract.get("other_targets") or []) or "-",
        "신고 내용": extract.get("report_content") or "-",
        "주장한 증거": ", ".join(extract.get("claimed_evidence") or []) or "-",
    }


def facts_rows(ctx: dict) -> list[dict]:
    """What the database says (tool results), one row per lookup."""
    rows = []
    for fact in (ctx.get("lookup") or {}).get("facts", []):
        result = fact["result"]
        found = result.get("found")
        rows.append(
            {
                "도구": fact["tool"],
                "인자": ", ".join(f"{k}={v}" for k, v in fact["args"].items()),
                "조회 결과": "있음" if found else "없음 (found=false)",
            }
        )
    return rows


def claims_rows(ctx: dict) -> list[dict]:
    """Reporter's claim next to the fact that answers it, with the verdict."""
    rows = []
    for check in (ctx.get("score") or {}).get("claim_checks", []):
        rows.append(
            {
                "신고자 주장": check["claim"],
                "조회 사실": check["fact"] or "(조회 사실 없음)",
                "판정": VERDICT.get(check["verdict"], check["verdict"]),
            }
        )
    return rows


def score_breakdown(score: dict) -> list[dict]:
    return [
        {"항목": label, "점수": score[key], "만점": maximum} for key, label, maximum in SCORE_PARTS
    ]


def flag_messages(score: dict) -> list[str]:
    return [FLAG_TEXT.get(f, f) for f in score.get("flags", [])]


def trace_rows(response: dict) -> list[dict]:
    rows = []
    for t in response["traces_summary"]:
        usage = t["usage"]
        rows.append(
            {
                "step": t["step"],
                "model": t["model"],
                "latency(s)": round(t["latency_ms"] / 1000, 2),
                "cost($)": t["cost_usd"],
                "input": usage["input_tokens"],
                "output": usage["output_tokens"],
                "cache write": usage["cache_creation_input_tokens"],
                "cache read": usage["cache_read_input_tokens"],
                "tool calls": t["tool_calls"],
                "schema ok": t["schema_valid"],
                "error": t["error"] or "",
            }
        )
    return rows


CASES_PATH = Path(__file__).resolve().parent / "data" / "cases.jsonl"


def load_examples(path: Path = CASES_PATH) -> list[dict]:
    """Demo cases for the intake form: dev split only (test cases stay out of tuning), non-blank.

    Sorted by group (GROUP_KO order) then id, so the picker lists them top-down by group.
    """
    if not path.exists():
        return []
    order = list(GROUP_KO)
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        case = json.loads(line) if line.strip() else None
        if not case or case["split"] != "dev" or not case["input"]["report_text"].strip():
            continue
        cases.append(case)
    cases.sort(key=lambda c: (order.index(c["tags"][0]) if c["tags"][0] in order else 99, c["id"]))
    return cases


def example_label(case: dict) -> str:
    """'[허위·모순] G-082 · 채팅창 광고 및 도배 신고합니다'"""
    text = case["input"]["report_text"]
    first = text.splitlines()[0].strip()
    title = first.removeprefix("제목:").strip() if first.startswith("제목:") else first
    group = GROUP_KO.get(case["tags"][0], case["tags"][0])
    return f"[{group}] {case['id']} · {title[:30] or '(제목 없음)'}"


def compare_expected(response: dict, expected: dict) -> list[dict]:
    """Model answer next to the answer label of the loaded example case (✅ / ❌ per field)."""
    ctx = ctx_of(response)
    classify, extract = ctx.get("classify") or {}, ctx.get("extract") or {}
    score = ctx.get("score") or {}
    pairs = [("처리 상태", expected.get("status"), response["status"], STATUS_KO)]
    if expected.get("status") == "ok":
        pairs += [
            (
                "주 유형",
                expected.get("classify.primary_category"),
                classify.get("primary_category"),
            ),
            ("게임 ID", expected.get("extract.game_id"), extract.get("game_id")),
            ("신고 대상", expected.get("extract.target_user"), extract.get("target_user")),
            ("증거 완성도", expected.get("score.evidence_score"), score.get("evidence_score")),
            ("우선순위", expected.get("score.priority"), score.get("priority")),
            (
                "위험 플래그",
                sorted(expected.get("score.flags") or []),
                sorted(score.get("flags") or []),
            ),
        ]

    def shown(value, names=None):
        if isinstance(value, list):
            return ", ".join((names or FLAG_KO).get(v, v) for v in value) or "없음"
        if names:
            return names.get(value, value)
        if value in LABEL_KO:
            return LABEL_KO[value]
        return "-" if value is None else str(value)

    rows = []
    for name, want, got, *names in pairs:
        rows.append(
            {
                "항목": name,
                "정답": shown(want, *names),
                "모델": shown(got, *names),
                "결과": "✅" if want == got else "❌",
            }
        )
    return rows


def surge_text(signal: dict | None) -> str:
    """One line for the result screen / queue; '' when there is nothing to say."""
    if signal is None:
        return ""
    if not signal["known"]:
        return f"최근 {signal['days']}일 신고자 수를 확인할 수 없음(조회 기간이 짧음)"
    return f"최근 {signal['days']}일 서로 다른 신고자 {signal['reporters']}명(이번 신고 포함)"


def queue_entry(response: dict) -> dict:
    ctx = ctx_of(response)
    score, extract = ctx.get("score") or {}, ctx.get("extract") or {}
    return {
        "request_id": response["request_id"],
        "status": response["status"],
        "priority": score.get("priority"),
        "priority_score": score.get("priority_score"),
        "action": ACTION.get(score.get("recommended_action"), ""),
        "target": extract.get("target_user"),
        "game_id": extract.get("game_id"),
        "surge": surge_signal(ctx, response.get("reporter_id")),
    }


def queue_rows(entries: list[dict]) -> list[dict]:
    """Review queue: highest priority_score first; reports without a score go last."""
    ordered = sorted(
        entries, key=lambda e: (e["priority_score"] is None, -(e["priority_score"] or 0))
    )
    return [
        {
            "우선순위": e["priority"] or "-",
            "점수": e["priority_score"],
            "상태": status_label(e["status"])[0],
            "신고 대상": e["target"] or "-",
            "게임 ID": pretty_game_id(e["game_id"]),
            "권장 조치": e["action"] or "-",
            "다수 신고": ("🔴 " if (e.get("surge") or {}).get("surge") else "")
            + (surge_text(e.get("surge")) or "-"),
            "처리 상태": DECISION_KO.get((e.get("decision") or {}).get("action"), "미처리"),
            "요청 ID": e["request_id"][:8],
        }
        for e in ordered
    ]

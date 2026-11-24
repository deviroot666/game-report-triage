import httpx
import pytest

import webui


def response(status="ok", ctx=None, traces=None, questions=None):
    return {
        "request_id": "abcdef1234567890",
        "status": status,
        "result": {"stop_reason": None, "ctx": ctx or {}, "follow_up_questions": questions or []},
        "traces_summary": traces or [],
    }


SCORE = {
    "claim_checks": [
        {"claim": "핵 사용", "fact": "get_match_record: 헤드샷률 0.9", "verdict": "supported"},
        {"claim": "욕설", "fact": None, "verdict": "unverifiable"},
        {"claim": "잠수", "fact": "AFK 3초", "verdict": "contradicted"},
    ],
    "evidence_score": 2,
    "severity_points": 40,
    "evidence_points": 30,
    "recidivism_points": 10,
    "impact_points": 5,
    "priority_score": 85,
    "priority": "P1",
    "rationale": "근거",
    "recommended_action": "immediate_review",
    "flags": ["target_not_found", "prompt_injection"],
}
CTX = {
    "classify": {"categories": ["cheat", "abusive_chat"], "primary_category": "cheat"},
    "extract": {
        "game_id": "M-261101-0001",
        "target_user": "Zed",
        "other_targets": ["Kim"],
        "report_content": "핵 의심",
        "claimed_evidence": ["replay"],
    },
    "lookup": {
        "calls": [],
        "facts": [
            {
                "tool": "get_match_record",
                "args": {"game_id": "M-261101-0001"},
                "result": {"found": True},
            },
            {"tool": "get_user_profile", "args": {"nickname": "Zed"}, "result": {"found": False}},
        ],
    },
    "score": SCORE,
}


def test_status_labels_cover_every_chain_status():
    assert webui.status_label("ok") == ("분석 완료", "green")
    assert webui.status_label("need_info")[0] == "정보 부족"
    assert webui.status_label("unsupported")[0] == "접수 대상 아님"
    assert webui.status_label("error") == ("오류", "red")
    assert webui.status_label("weird") == ("weird", "gray")


def test_the_reporters_side_and_the_database_side_are_kept_apart():
    view = webui.extracted_view(CTX)
    assert view["신고 대상"] == "Zed" and view["다른 대상"] == "Kim" and view["주 유형"] == "cheat"
    assert view["신고 유형"] == "cheat, abusive_chat"
    rows = webui.facts_rows(CTX)
    assert [r["도구"] for r in rows] == ["get_match_record", "get_user_profile"]
    assert rows[0]["조회 결과"] == "있음" and "없음" in rows[1]["조회 결과"]
    assert rows[1]["인자"] == "nickname=Zed"
    assert "조회 결과" not in view and "신고 내용" not in rows[0]


def test_missing_values_render_as_dashes():
    view = webui.extracted_view({})
    assert set(view.values()) == {"-"}
    assert webui.facts_rows({}) == [] and webui.claims_rows({}) == []


def test_claims_rows_show_verdicts_and_missing_facts():
    rows = webui.claims_rows(CTX)
    assert [r["판정"] for r in rows] == ["🟢 일치", "⚪ 확인 불가", "🔴 모순"]
    assert rows[1]["조회 사실"] == "(조회 사실 없음)"


def test_score_breakdown_and_flags():
    parts = webui.score_breakdown(SCORE)
    assert [(p["항목"], p["점수"], p["만점"]) for p in parts] == [
        ("심각도", 40, 40),
        ("증거 일치", 30, 30),
        ("재범", 10, 20),
        ("영향 범위", 5, 10),
    ]
    assert sum(p["만점"] for p in parts) == 100
    messages = webui.flag_messages(SCORE)
    assert len(messages) == 2 and "철자" in messages[0] and "지시" in messages[1]
    assert webui.flag_messages({"flags": ["new_flag"]}) == ["new_flag"]


def test_trace_rows_convert_units():
    trace = {
        "step": "score",
        "model": "sonnet",
        "latency_ms": 2345.0,
        "cost_usd": None,
        "usage": {
            "input_tokens": 10,
            "output_tokens": 5,
            "cache_creation_input_tokens": 100,
            "cache_read_input_tokens": 0,
        },
        "tool_calls": 2,
        "schema_valid": True,
        "error": None,
    }
    row = webui.trace_rows(response(traces=[trace]))[0]
    assert row["latency(s)"] == 2.35 and row["cost($)"] is None and row["cache write"] == 100
    assert row["error"] == "" and row["tool calls"] == 2


def test_queue_is_sorted_by_priority_score_and_unscored_go_last():
    def entry(rid, status, score, priority=None):
        ctx = {"extract": {"target_user": rid, "game_id": "M-1"}}
        if score is not None:
            ctx["score"] = {
                "priority_score": score,
                "priority": priority,
                "recommended_action": "review",
            }
        return webui.queue_entry({**response(status, ctx), "request_id": rid * 9})

    entries = [
        entry("low", "ok", 30, "P3"),
        entry("none", "need_info", None),
        entry("high", "ok", 90, "P1"),
        entry("mid", "ok", 55, "P2"),
    ]
    rows = webui.queue_rows(entries)
    assert [r["신고 대상"] for r in rows] == ["high", "mid", "low", "none"]
    assert rows[0]["우선순위"] == "P1" and rows[0]["권장 조치"] == "검토"
    assert rows[-1]["우선순위"] == "-" and rows[-1]["상태"] == "정보 부족"
    assert rows[0]["요청 ID"] == "highhighh"[:8]


def test_model_choices_send_only_non_default_steps():
    assert webui.model_choices({s: "haiku" for s in webui.STEPS}) is None
    chosen = {"classify": "haiku", "extract": "haiku", "lookup": "haiku", "score": "sonnet"}
    assert webui.model_choices(chosen) == {"score": "sonnet"}


class _Client:
    def __init__(self, handler):
        self.handler, self.closed = handler, False
        self.requests = []

    def post(self, path, json=None):
        self.requests.append(("post", path, json))
        return self.handler()

    def get(self, path):
        self.requests.append(("get", path, None))
        return self.handler()

    def close(self):
        self.closed = True


def _resp(status, body):
    return httpx.Response(status, json=body)


def test_analyze_sends_input_and_optional_fields(monkeypatch):
    client = _Client(lambda: _resp(200, {"ok": True}))
    monkeypatch.setattr(webui, "client_factory", lambda: client)
    webui.analyze("본문", "U7", game_id="M-1", models={"score": "sonnet"})
    _, path, body = client.requests[0]
    assert path == "/analyze" and client.closed
    assert body == {
        "input": {"report_text": "본문", "reporter_id": "U7", "game_id": "M-1"},
        "models": {"score": "sonnet"},
    }
    webui.analyze("본문", "U7")
    assert client.requests[1][2] == {
        "input": {"report_text": "본문", "reporter_id": "U7"},
        "models": None,
    }
    webui.supplement("rid", {"game_id": "M-2"})
    assert client.requests[2][1] == "/requests/rid/supplement"
    webui.fetch("rid")
    assert client.requests[3][:2] == ("get", "/requests/rid")


def test_backend_errors_become_backend_error(monkeypatch):
    bad = _Client(lambda: _resp(422, {"detail": "unknown model alias"}))
    monkeypatch.setattr(webui, "client_factory", lambda: bad)
    with pytest.raises(webui.BackendError, match="422"):
        webui.analyze("본문", "U1")
    assert bad.closed

    class Down:
        def post(self, *a, **k):
            raise httpx.ConnectError("refused")

        def close(self):
            pass

    monkeypatch.setattr(webui, "client_factory", lambda: Down())
    with pytest.raises(webui.BackendError, match="연결할 수 없습니다"):
        webui.analyze("본문", "U1")

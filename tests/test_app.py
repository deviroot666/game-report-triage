"""Drive app.py headless (Streamlit AppTest) against the real chain, tools and DB (fake LLM)."""

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from test_chain import classify_ok, extract_ok, happy_script
from triage_core.api import create_project_app
from triage_core.llm.client import FakeLLMClient
from triage_core.project import load_project

import webui
from db import seed
from domain import rules

ROOT = Path(__file__).resolve().parent.parent
LABELS = {"status": "분석", "again": "추가 정보로 다시 분석"}


@pytest.fixture(scope="module")
def scenarios(tmp_path_factory):
    base = tmp_path_factory.mktemp("appdb")
    seed.build(base / "game.db", base / "scenarios.json")
    data = json.loads((base / "scenarios.json").read_text(encoding="utf-8"))
    return base / "game.db", data["scenarios"]


@pytest.fixture
def case(scenarios):
    return next(
        s
        for s in scenarios[1]
        if s["group"] == "clear"
        and s["categories"] == ["cheat"]
        and s["facts"]["confirmed_90d"] == 0
    )


class _Shared:
    """webui closes its client after every call; the in-process app must outlive that."""

    def __init__(self, client):
        self._client = client

    def post(self, *args, **kwargs):
        return self._client.post(*args, **kwargs)

    def get(self, *args, **kwargs):
        return self._client.get(*args, **kwargs)

    def close(self):
        pass


@pytest.fixture
def backend(project_dir, scenarios, monkeypatch):
    """Serve the project app in-process; the UI's HTTP client is pointed at it."""
    monkeypatch.setenv("GAME_DB_PATH", str(scenarios[0]))

    def start(script):
        fake = FakeLLMClient(script)
        client = TestClient(create_project_app(load_project(), client=fake))
        monkeypatch.setattr(webui, "client_factory", lambda: _Shared(client))
        return fake

    return start


def open_app() -> AppTest:
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()


def click(at: AppTest, label: str) -> AppTest:
    next(b for b in at.button if b.label == label).click()
    return at.run()


def submit(at: AppTest, text: str) -> AppTest:
    at.text_area[0].input(text)
    return click(at, LABELS["status"])


def markdown(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def with_claim(script):
    claim = {"claim": "핵 사용", "fact": "get_match_record: 헤드샷률 0.9", "verdict": "supported"}
    return [*script[:-1], {**script[-1], "claim_checks": [claim]}]


def test_ok_flow_shows_result_claims_facts_and_traces(backend, case):
    fake = backend(with_claim(happy_script(case)))
    at = submit(open_app(), "신고합니다. 핵 의심")
    assert not at.exception and not at.error
    assert ":green-badge[분석 완료]" in markdown(at)
    expected = rules.judge(**case["facts"])
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["검토 우선순위"] == expected.priority
    assert metrics["점수"] == str(expected.priority_score)
    text = markdown(at)
    assert "신고 내용 (신고자 주장)" in text and "조회 사실 (DB 도구 결과)" in text
    assert "주장 vs 사실" in text
    tables = [list(df.value.columns) for df in at.dataframe]
    assert ["도구", "인자", "조회 결과"] in tables
    assert ["신고자 주장", "조회 사실", "판정"] in tables
    assert any("latency(s)" in cols for cols in tables)  # the trace table
    claims = next(df.value for df in at.dataframe if "신고자 주장" in df.value.columns)
    assert list(claims["판정"]) == ["🟢 일치"]
    assert [c["model"] for c in fake.calls] == ["haiku"] * 6


def test_empty_report_is_refused_without_calling_the_backend(backend, case):
    fake = backend(happy_script(case))
    at = click(open_app(), LABELS["status"])
    assert [w.value for w in at.warning] == ["신고 내용을 입력하세요."]
    assert fake.calls == []


def test_need_info_then_supplement_reaches_the_result(backend, case):
    no_id = {
        **extract_ok(case),
        "answer_status": "need_info",
        "game_id": None,
        "missing_fields": ["game_id"],
        "follow_up_questions": ["게임 ID를 알려주세요."],
    }
    fake = backend([classify_ok(case), no_id, *happy_script(case)])
    at = submit(open_app(), "핵 쓰는 유저가 있었어요")
    assert ":orange-badge[정보 부족]" in markdown(at)
    assert "게임 ID를 알려주세요." in markdown(at)
    labels = [t.label for t in at.text_input]
    assert "게임 ID (M-YYMMDD-NNNN)" in labels and "신고 대상 닉네임" not in labels
    next(t for t in at.text_input if t.label.startswith("게임 ID (M-")).input(case["game_id"])
    at = click(at, LABELS["again"])
    assert not at.exception and ":green-badge[분석 완료]" in markdown(at)
    rerun_extract = fake.calls[3]["messages"][0]["content"]
    assert case["game_id"] in rerun_extract and "supplement" in rerun_extract


def test_supplement_without_a_value_warns(backend, case):
    no_id = {
        **extract_ok(case),
        "answer_status": "need_info",
        "game_id": None,
        "missing_fields": ["game_id"],
        "follow_up_questions": ["게임 ID를 알려주세요."],
    }
    fake = backend([classify_ok(case), no_id])
    at = click(submit(open_app(), "핵 신고"), LABELS["again"])
    assert [w.value for w in at.warning] == ["입력한 값이 없습니다."]
    assert len(fake.calls) == 2


def test_unsupported_report_is_explained(backend):
    backend([{"answer_status": "unsupported", "categories": [], "primary_category": None}])
    at = submit(open_app(), "결제가 안 됐어요")
    assert ":gray-badge[접수 대상 아님]" in markdown(at)
    assert any("신고로 보기 어려운 글" in i.value for i in at.info)


def test_backend_down_shows_an_error_not_a_traceback(monkeypatch, project_dir):
    class Down:
        def post(self, *a, **k):
            raise httpx.ConnectError("refused")

        def close(self):
            pass

    monkeypatch.setattr(webui, "client_factory", lambda: Down())
    at = submit(open_app(), "핵 신고")
    assert not at.exception
    assert any("백엔드에 연결할 수 없습니다" in e.value for e in at.error)


def test_a_failed_submission_does_not_leave_the_previous_result_on_screen(
    backend, case, monkeypatch
):
    backend(happy_script(case))
    at = submit(open_app(), "첫 번째 신고")
    assert ":green-badge[분석 완료]" in markdown(at)

    class Down:
        def post(self, *a, **k):
            raise httpx.ConnectError("refused")

        def close(self):
            pass

    monkeypatch.setattr(webui, "client_factory", lambda: Down())
    at = submit(at, "두 번째 신고")
    assert any("백엔드에 연결할 수 없습니다" in e.value for e in at.error)
    assert ":green-badge[분석 완료]" not in markdown(at)  # the first report's result is gone
    assert not at.metric
    assert at.tabs[1].dataframe  # but it is still in the review queue


def test_an_empty_rationale_does_not_render_a_blank_box(backend, case):
    script = happy_script(case)
    backend([*script[:-1], {**script[-1], "rationale": ""}])
    at = submit(open_app(), "핵 신고")
    assert ":green-badge[분석 완료]" in markdown(at)
    assert len(at.info) == 0


def test_model_toggle_changes_only_the_selected_step(backend, case):
    fake = backend(happy_script(case))
    at = open_app()
    assert [s.label for s in at.sidebar.selectbox] == list(webui.STEPS)
    next(s for s in at.sidebar.selectbox if s.label == "score").select("sonnet")
    submit(at, "핵 신고")
    assert [c["model"] for c in fake.calls] == ["haiku"] * 5 + ["sonnet"]


def test_intake_game_id_reaches_the_extract_step(backend, case):
    fake = backend(happy_script(case))
    at = open_app()
    next(t for t in at.text_input if t.label.startswith("게임 ID")).input("M-261101-0001")
    submit(at, "핵 신고")
    extract_user = fake.calls[1]["messages"][0]["content"]
    assert "M-261101-0001" in extract_user


def test_review_queue_lists_analyzed_reports_by_priority_score(backend, scenarios, case):
    pool = [s for s in scenarios[1] if s["group"] == "clear" and s["facts"]["confirmed_90d"] == 0]
    other = next(
        s
        for s in pool
        if rules.judge(**s["facts"]).priority_score != rules.judge(**case["facts"]).priority_score
    )
    first_score = rules.judge(**case["facts"]).priority_score
    second_score = rules.judge(**other["facts"]).priority_score
    backend([*happy_script(case), *happy_script(other)])
    at = submit(open_app(), "첫 번째 신고")
    at = submit(at, "두 번째 신고")
    frames = at.tabs[1].dataframe
    assert len(frames) == 1
    rows = frames[0].value
    assert len(rows) == 2
    assert list(rows["점수"]) == sorted([first_score, second_score], reverse=True)
    assert list(rows["상태"]) == ["분석 완료", "분석 완료"]


def test_operator_decision_is_saved_and_shown_in_the_queue(backend, case):
    backend(with_claim(happy_script(case)))
    at = submit(open_app(), "신고합니다. 핵 의심")
    assert "운영자 결정" in markdown(at)
    at = click(
        at, "결정 저장"
    )  # default action (제재 진행), same grade as the model: no reason needed
    assert not at.exception and not at.error
    from domain.decisions import DecisionStore

    saved = list(DecisionStore().latest().values())
    assert len(saved) == 1 and saved[0]["action"] == "confirmed"
    assert saved[0]["model_priority"] == rules.judge(**case["facts"]).priority


def test_load_examples_dev_only_and_sorted():
    cases = webui.load_examples()
    assert cases
    assert {c["split"] for c in cases} == {"dev"}
    assert all(c["input"]["report_text"].strip() for c in cases)
    assert webui.example_label(cases[0]).startswith("[명확] ")


def test_compare_expected_marks_each_field():
    response = {
        "status": "ok",
        "result": {
            "ctx": {
                "classify": {"primary_category": "cheat"},
                "extract": {"game_id": "M-261006-0191", "target_user": "IronRaven"},
                "score": {"evidence_score": 2, "priority": "P2", "flags": []},
            }
        },
    }
    expected = {
        "status": "ok",
        "classify.primary_category": "cheat",
        "extract.game_id": "M-261006-0191",
        "extract.target_user": "IronRaven",
        "score.evidence_score": 2,
        "score.priority": "P1",
        "score.flags": [],
    }
    rows = {r["항목"]: r["결과"] for r in webui.compare_expected(response, expected)}
    assert rows["우선순위"] == "❌"
    assert rows["주 유형"] == rows["증거 완성도"] == rows["위험 플래그"] == "✅"
    short = webui.compare_expected(
        {"status": "need_info", "result": {"ctx": {}}}, {"status": "need_info"}
    )
    assert [r["결과"] for r in short] == ["✅"]

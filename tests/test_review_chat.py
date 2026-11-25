import json

import pytest

from db import seed
from domain import queries
from scripts.review_chat import chat_evidence, clock


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base = tmp_path_factory.mktemp("rc")
    seed.build(base / "game.db", base / "scenarios.json")
    data = json.loads((base / "scenarios.json").read_text(encoding="utf-8"))
    return queries.connect(base / "game.db"), data["scenarios"]


def pick(world, category, **facts):
    for s in world[1]:
        f = s.get("facts") or {}
        if (
            s.get("primary_category") == category
            and f.get("match_found")
            and f.get("target_found")
            and f.get("target_in_match")
            and all(f.get(k) == v for k, v in facts.items())
        ):
            return s
    pytest.skip(f"no scenario for {category}")


def test_abusive_chat_lists_only_the_targets_lines_that_hit_a_token(world):
    conn, _ = world
    s = pick(world, "abusive_chat", claim="supported")
    (ev,) = chat_evidence(conn, s)
    assert ev["kind"] == "chat" and ev["tokens"] == list(queries.ABUSE_TOKENS)
    assert ev["hits"] and all(any(t in h["message"] for t in ev["tokens"]) for h in ev["hits"])
    assert ev["total"] >= len(ev["hits"])


def test_contradicted_chat_report_shows_no_hits(world):
    conn, _ = world
    s = pick(world, "abusive_chat", claim="contradicted")
    (ev,) = chat_evidence(conn, s)
    assert ev["hits"] == []


def test_name_report_shows_the_filter_flag_not_the_nickname_meaning(world):
    conn, _ = world
    yes = pick(world, "inappropriate_name", claim="supported")
    no = pick(world, "inappropriate_name", claim="contradicted")
    (a,), (b,) = chat_evidence(conn, yes), chat_evidence(conn, no)
    assert a["kind"] == "name" and a["hit"] is True and a["confidence"] is not None
    assert b["hit"] is False


def test_types_without_chat_evidence_and_unreachable_targets_show_nothing(world):
    conn, scenarios = world
    assert chat_evidence(conn, pick(world, "cheat")) == []
    missing = next(s for s in scenarios if not (s.get("facts") or {}).get("target_found", True))
    assert chat_evidence(conn, missing) == []


def test_clock_format():
    assert clock(0) == "00:00" and clock(125) == "02:05" and clock(3601) == "60:01"

import json

import pytest
from triage_core.schemas import to_api_schema, with_reasoning

from db import seed
from domain import queries, rules
from domain.schemas import Classification, Extraction, Score
from domain.tools import registry


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base = tmp_path_factory.mktemp("tools")
    seed.build(base / "game.db", base / "scenarios.json")
    data = json.loads((base / "scenarios.json").read_text(encoding="utf-8"))
    return base / "game.db", data["scenarios"]


@pytest.fixture(autouse=True)
def use_test_db(world, monkeypatch):
    monkeypatch.setenv("GAME_DB_PATH", str(world[0]))


def call(name, **args):
    outcome = registry.execute(name, args)
    return outcome.result, outcome.is_error


def scenario(world, group):
    return next(s for s in world[1] if s["group"] == group)


def test_registration_order_and_definitions_are_fixed():
    names = [d["name"] for d in registry.definitions()]
    assert names == ["get_match_record", "get_user_profile", "get_report_history"]
    history = registry.definitions()[2]["input_schema"]
    assert history["required"] == ["user_id"]  # days has a default
    assert history["properties"]["days"]["type"] == "integer"
    assert registry.definitions() == registry.definitions()


def test_match_record_found_has_players_flags_and_chat(world):
    s = scenario(world, "clear")
    result, error = call("get_match_record", game_id=s["game_id"])
    assert not error and result["found"] is True
    assert result["game_id"] == s["game_id"] and len(result["players"]) == 10
    assert {"players", "anomaly_flags", "chat_log", "mode", "map", "played_at"} <= set(result)
    assert {
        "nickname",
        "team",
        "kills",
        "deaths",
        "headshot_rate",
        "afk_seconds",
        "team_kills",
    } <= set(result["players"][0])


def test_match_record_missing_is_found_false_not_an_error(world):
    fake = json.loads(json.dumps(world[1]))  # any fake id from the scenarios
    fake_id = next(s["game_id"] for s in fake if s["group"] == "match_not_found")
    assert call("get_match_record", game_id=fake_id) == ({"found": False}, False)
    assert call("get_match_record", game_id="nonsense") == ({"found": False}, False)


def test_user_profile_found_and_sanctions(world):
    conn = queries.connect(world[0])
    sanctioned = conn.execute("SELECT user_id FROM sanctions LIMIT 1").fetchone()[0]
    nickname = conn.execute(
        "SELECT nickname FROM users WHERE user_id = ?", (sanctioned,)
    ).fetchone()[0]
    conn.close()
    result, error = call("get_user_profile", nickname=nickname)
    assert not error and result["found"] is True and result["user_id"] == sanctioned
    assert set(result) == {"found", "user_id", "nickname", "account_age_days", "sanctions"}
    assert len(result["sanctions"]) >= 1


def test_user_profile_never_guesses_a_similar_nickname(world):
    for typo in ("ProGammer", "progamer", "Pr0Gamer "):
        assert call("get_user_profile", nickname=typo) == ({"found": False}, False)
    assert call("get_user_profile", nickname="Pr0Gamer")[0]["found"] is True
    assert call("get_user_profile", nickname="ProGamer")[0]["found"] is True


def test_report_history_counts_and_window(world):
    target = next(s for s in world[1] if s["facts"] and s["facts"]["confirmed_90d"] >= 2)[
        "target_user_id"
    ]
    full, error = call("get_report_history", user_id=target)
    assert not error and full["found"] is True and full["days"] == 90
    assert full["confirmed"] >= 2
    assert full["confirmed"] + full["dismissed"] + full["pending"] == len(full["reports"])
    assert {"reporter_id", "category", "status", "created_at"} == set(full["reports"][0])
    short, _ = call("get_report_history", user_id=target, days=1)
    assert len(short["reports"]) <= len(full["reports"]) and short["days"] == 1
    wide, _ = call("get_report_history", user_id=target, days=400)
    assert len(wide["reports"]) >= len(full["reports"])


def test_report_history_unknown_user_is_found_false():
    assert call("get_report_history", user_id="U999") == ({"found": False}, False)


def test_history_matches_what_the_rules_were_computed_from(world):
    for s in world[1]:
        if not s["facts"]:
            continue
        result, _ = call("get_report_history", user_id=s["target_user_id"])
        assert result["confirmed"] == s["facts"]["confirmed_90d"], s["scenario_id"]


def test_missing_db_and_bad_arguments_are_tool_errors(monkeypatch, tmp_path):
    monkeypatch.setenv("GAME_DB_PATH", str(tmp_path / "absent.db"))
    result, error = call("get_match_record", game_id="M-1")
    assert error and "FileNotFoundError" in result["error"]
    assert not (tmp_path / "absent.db").exists()  # no stray empty DB gets created
    _, bad_args = call("get_user_profile")  # missing required argument
    assert bad_args


def test_schemas_convert_to_api_schemas_with_reasoning_first():
    for model in (Classification, Extraction, Score):
        schema = to_api_schema(model)
        assert "$ref" not in json.dumps(schema) and schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])
        cot = to_api_schema(with_reasoning(model))
        assert next(iter(cot["properties"])) == "reasoning"
    assert to_api_schema(Score)["properties"]["evidence_score"]["enum"] == [0, 1, 2]
    assert "answer_status" in to_api_schema(Extraction)["properties"]


def test_score_fields_cover_what_the_rules_produce(world):
    s = next(x for x in world[1] if x["facts"])
    judged = rules.judge(**s["facts"]).to_dict()
    assert {
        "evidence_score",
        "severity_points",
        "evidence_points",
        "recidivism_points",
        "impact_points",
        "priority_score",
        "priority",
        "recommended_action",
        "flags",
    } <= set(Score.model_fields)
    Score(
        claim_checks=[],
        rationale="x",
        **{k: v for k, v in judged.items() if k in Score.model_fields},
    )

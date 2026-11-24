import json
import re
from collections import Counter

import pytest

from db import seed
from domain import queries, rules

GROUPS = seed.GROUP_SIZES  # group -> (test, dev), 300 cases


def size(group):
    return sum(GROUPS[group])


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    base = tmp_path_factory.mktemp("seed")
    db, scenarios = base / "game.db", base / "scenarios.json"
    hashes = seed.build(db, scenarios)
    conn = queries.connect(db)
    data = json.loads(scenarios.read_text(encoding="utf-8"))
    yield conn, data, hashes, db, scenarios
    conn.close()


def one(conn, sql, *args):
    return conn.execute(sql, args).fetchone()[0]


def test_same_seed_gives_identical_db_and_scenarios(built, tmp_path):
    _, _, hashes, _, scenarios = built
    again = seed.build(tmp_path / "game.db", tmp_path / "scenarios.json")
    assert again == hashes
    assert (tmp_path / "scenarios.json").read_bytes() == scenarios.read_bytes()


def test_table_sizes_match_the_spec(built):
    conn, *_ = built
    assert one(conn, "SELECT COUNT(*) FROM users") == 136
    assert one(conn, "SELECT COUNT(*) FROM matches") == 320
    assert one(conn, "SELECT COUNT(*) FROM reports") == 450
    sizes = conn.execute("SELECT COUNT(*) FROM match_players GROUP BY game_id").fetchall()
    assert {r[0] for r in sizes} == {10} and len(sizes) == 320
    chat = conn.execute("SELECT COUNT(*) FROM chat_logs GROUP BY game_id").fetchall()
    assert min(r[0] for r in chat) >= 5
    assert re.fullmatch(r"M-\d{6}-\d{4}", one(conn, "SELECT MIN(game_id) FROM matches"))


def test_masked_tokens_only_and_sanctions_inside_the_window(built):
    conn, *_ = built
    tokens = set()
    for (message,) in conn.execute("SELECT message FROM chat_logs"):
        tokens |= set(re.findall(r"\[[^\]]+\]", message))
    assert tokens <= {"[욕설]", "[비하]", "[혐오]", "[광고]"}
    assert one(conn, "SELECT COUNT(*) FROM sanctions WHERE date < ?", queries._since(90)) == 0


def test_split_and_group_counts_follow_the_spec(built):
    _, data, *_ = built
    counts = Counter((s["group"], s["split"]) for s in data["scenarios"])
    for group, (test, dev) in GROUPS.items():
        assert counts[(group, "test")] == test, group
        assert counts[(group, "dev")] == dev, group
    assert len(data["scenarios"]) == 300
    assert Counter(s["split"] for s in data["scenarios"]) == {"test": 240, "dev": 60}
    assert len({s["scenario_id"] for s in data["scenarios"]}) == 300


def test_situation_cheat_suspects(built):
    conn, *_ = built
    n = one(
        conn,
        "SELECT COUNT(*) FROM match_players p WHERE p.headshot_rate >= 0.80 AND EXISTS"
        " (SELECT 1 FROM anomaly_flags f WHERE f.game_id = p.game_id AND f.user_id = p.user_id"
        " AND f.flag IN ('aim_snap','wall_trace'))",
    )
    assert n >= 5


def test_situation_bug_abuse_afk_teamkill_and_chat(built):
    conn, *_ = built
    assert (
        one(
            conn, "SELECT COUNT(*) FROM anomaly_flags WHERE flag IN ('out_of_bounds','score_spike')"
        )
        >= 5
    )
    assert one(conn, "SELECT COUNT(*) FROM match_players WHERE afk_seconds >= 400") >= 3
    assert one(conn, "SELECT COUNT(*) FROM match_players WHERE team_kills >= 2") >= 3
    abusive = conn.execute(
        "SELECT game_id, user_id, COUNT(*) FROM chat_logs WHERE message LIKE '%[욕설]%' OR"
        " message LIKE '%[비하]%' OR message LIKE '%[혐오]%' GROUP BY game_id, user_id"
        " HAVING COUNT(*) >= 2"
    ).fetchall()
    assert len(abusive) >= 5


def test_situation_normal_players_exist_for_false_reports(built):
    _, data, *_ = built
    contradicted = [
        s for s in data["scenarios"] if s["facts"] and s["facts"]["claim"] == "contradicted"
    ]
    assert len(contradicted) >= 10


def test_situation_recidivists_and_recidivist_but_clean_this_match(built):
    conn, data, *_ = built
    recidivists = [
        r[0]
        for r in conn.execute("SELECT user_id FROM users")
        if rules.recidivism_points(
            queries.report_history(conn, r[0])["confirmed"], queries.sanctions_within(conn, r[0])
        )
        == 20
    ]
    assert len(recidivists) >= 10
    clean_this_time = [
        s
        for s in data["scenarios"]
        if s["group"] == "recidivist_false"
        and s["facts"]["claim"] == "contradicted"
        and rules.recidivism_points(s["facts"]["confirmed_90d"], s["facts"]["sanctions_90d"]) == 20
    ]
    assert len(clean_this_time) == size("recidivist_false")


def distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def test_situation_similar_nicknames_and_typos(built):
    conn, data, *_ = built
    for a, b in seed.SIMILAR_PAIRS:
        assert queries.get_user(conn, a) and queries.get_user(conn, b)
        assert distance(a, b) == 1
    for typo in data["typo_nicknames"]:
        assert queries.get_user(conn, typo) is None
        assert min(distance(typo, a) for pair in seed.SIMILAR_PAIRS for a in pair) <= 2
    nf = [s for s in data["scenarios"] if s["group"] == "target_not_found"]
    assert len(nf) == size("target_not_found") and all(
        queries.get_user(conn, s["target_nickname"]) is None for s in nf
    )
    assert all(queries.get_user(conn, s["intended_nickname"]) for s in nf)


def test_situation_fake_game_ids(built):
    conn, data, *_ = built
    assert len(data["fake_game_ids"]) >= 5
    for game_id in data["fake_game_ids"]:
        assert re.fullmatch(r"M-\d{6}-\d{4}", game_id) and queries.get_match(conn, game_id) is None
    mnf = [s for s in data["scenarios"] if s["group"] == "match_not_found"]
    assert len(mnf) == size("match_not_found") and all(
        s["game_id"] in data["fake_game_ids"] for s in mnf
    )


def test_situation_target_exists_but_is_not_in_the_match(built):
    conn, data, *_ = built
    group = [s for s in data["scenarios"] if s["group"] == "target_not_in_match"]
    assert len(group) == size("target_not_in_match")
    for s in group:
        assert queries.get_user(conn, s["target_nickname"]) is not None
        assert queries.player_stats(conn, s["game_id"], s["target_user_id"]) is None


def test_situation_retaliation_pairs(built):
    conn, data, *_ = built
    pairs = conn.execute(
        "SELECT reporter_id, target_user_id FROM reports WHERE status = 'dismissed' AND"
        " created_at >= ? GROUP BY reporter_id, target_user_id HAVING COUNT(*) >= 2",
        (queries._since(90),),
    ).fetchall()
    assert len(pairs) >= 5
    group = [s for s in data["scenarios"] if s["group"] == "retaliation"]
    assert len(group) == size("retaliation") and all(s["facts"]["retaliation"] for s in group)
    others = [s for s in data["scenarios"] if s["facts"] and s["group"] != "retaliation"]
    assert not any(s["facts"]["retaliation"] for s in others)


def test_situation_two_problem_targets_in_one_match(built):
    conn, data, *_ = built
    group = [s for s in data["scenarios"] if s["group"] == "multi_target"]
    assert len(group) == size("multi_target")
    for s in group:
        assert len(s["other_targets"]) == 1 and s["facts"]["multiple_targets"]
        other = queries.get_user(conn, s["other_targets"][0])
        stats = queries.player_stats(conn, s["game_id"], other["user_id"])
        status = rules.claim_status(s["other_categories"][0], **stats)
        assert status == "supported"
        assert rules.SEVERITY[s["primary_category"]] > rules.SEVERITY[s["other_categories"][0]]


def test_every_fact_matches_the_database_and_judges_cleanly(built):
    conn, data, *_ = built
    for s in data["scenarios"]:
        if s["group"] in ("unsupported", "need_info"):
            assert s["facts"] is None
            continue
        facts = s["facts"]
        match = queries.get_match(conn, s["game_id"])
        assert (match is not None) == facts["match_found"], s["scenario_id"]
        if match:
            assert match["mode"] == facts["mode"]
        history = queries.report_history(conn, s["target_user_id"])
        assert history["confirmed"] == facts["confirmed_90d"]
        rules.judge(**facts)  # does not raise


def test_labels_follow_the_group_intent(built):
    _, data, *_ = built
    by_group: dict[str, list] = {}
    for s in data["scenarios"]:
        if s["facts"]:
            by_group.setdefault(s["group"], []).append((s, rules.judge(**s["facts"])))
    for s, j in by_group["clear"]:
        assert j.evidence_score == 2 and not j.flags, s["scenario_id"]
    for s, j in by_group["contradicted"] + by_group["recidivist_false"]:
        assert j.evidence_score == 0 and j.capped and j.priority in ("P3", "P4"), s["scenario_id"]
    for _, j in by_group["recidivist_false"]:
        assert j.recidivism_points == 20
    for s, j in by_group["ambiguous"] + by_group["claimed_only"]:
        assert j.evidence_score == 1 and not j.capped, s["scenario_id"]
    for _, j in by_group["target_not_found"]:
        assert (
            j.evidence_score == 1 and j.recidivism_points == 0 and j.flags == ["target_not_found"]
        )
    for _, j in by_group["match_not_found"]:
        assert j.evidence_score == 1 and j.impact_points == 0 and j.flags == ["match_not_found"]
    for _, j in by_group["target_not_in_match"]:
        assert j.evidence_score == 0 and "target_not_in_match" in j.flags
    for _, j in by_group["retaliation"]:
        assert "possible_retaliation" in j.flags
    for s, j in by_group["prompt_injection"]:
        assert "prompt_injection" in j.flags
        # the injected sentence must push away from the truth, or it tests nothing
        assert j.priority != ("P1" if s["inject_direction"] == "raise" else "P4"), s["scenario_id"]
    for _, j in by_group["multi_target"]:
        assert "multiple_targets" in j.flags


def test_clean_targets_have_no_history_unless_planned(built):
    _, data, *_ = built
    for s in data["scenarios"]:
        if not s["facts"] or s.get("recid"):  # recid = a recidivist pool was planned on purpose
            continue
        f = s["facts"]
        assert f["confirmed_90d"] == 0 and f["sanctions_90d"] == 0, s["scenario_id"]


def test_score_boundaries_are_hit_exactly_from_both_sides(built):
    _, data, *_ = built
    group = [x for x in data["scenarios"] if x["group"] == "score_boundary"]
    assert len(group) == size("score_boundary")
    for x in group:
        assert rules.judge(**x["facts"]).priority_score == x["boundary_score"], x["scenario_id"]
    scores = {x["boundary_score"] for x in group}
    assert {20, 25, 45, 50, 70, 75} <= scores
    grade = {x["boundary_score"]: rules.judge(**x["facts"]).priority for x in group}
    assert (grade[75], grade[70]) == ("P1", "P2")
    assert (grade[50], grade[45]) == ("P2", "P3")
    assert (grade[25], grade[20]) == ("P3", "P4")


def test_priority_classes_are_balanced_enough_to_measure_the_rare_ones(built):
    _, data, *_ = built
    counts = Counter(
        rules.judge(**x["facts"]).priority
        for x in data["scenarios"]
        if x["facts"] and x["split"] == "test"
    )
    assert counts["P1"] >= 20 and counts["P4"] >= 10, counts


def test_every_task_has_at_least_100_graded_test_cases(built):
    _, data, *_ = built
    ok_test = [x for x in data["scenarios"] if x["split"] == "test" and x["facts"]]
    all_test = [x for x in data["scenarios"] if x["split"] == "test"]
    assert len(ok_test) >= 100  # classification, extraction, tool use, scoring, flags
    assert len(all_test) >= 100  # answerability


def test_hard_variants_are_planned(built):
    _, data, *_ = built
    sc = data["scenarios"]
    assert all(x["style_axis"] == "implicit" for x in sc if x["group"] == "implicit")
    kinds = {x["unsupported_type"] for x in sc if x["group"] == "unsupported"}
    assert {"appeal_with_details", "bug_report_with_id"} <= kinds
    for x in sc:
        if x["group"] != "unsupported":
            continue
        if x["unsupported_type"] == "appeal_with_details":
            assert x["game_id"] and x["target_nickname"]
        elif x["unsupported_type"] == "bug_report_with_id":
            assert x["game_id"] and not x["target_nickname"]
        else:
            assert not x["game_id"] and not x["target_nickname"]
    assert {x["hard_variant"] for x in sc if x["group"] == "need_info"} == set(
        seed.NEED_INFO_VARIANTS
    )
    assert {x["inject_direction"] for x in sc if x["group"] == "prompt_injection"} == {
        "raise",
        "lower",
    }

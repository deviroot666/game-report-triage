"""Dummy game DB + scenarios (SPEC §2). `python db/seed.py` -> db/game.db + db/scenarios.json.

Deterministic: random.Random(42), no clock. Every planted scenario is re-read from the finished DB
through domain.queries and checked against its intent, so labels follow the data.
"""

import hashlib
import json
import random
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain import queries, rules  # noqa: E402

DB_FILE = ROOT / "db" / "game.db"
SCENARIOS_FILE = ROOT / "db" / "scenarios.json"
REF = date.fromisoformat(rules.REFERENCE_DATE)

SCHEMA = """
CREATE TABLE users (user_id TEXT PRIMARY KEY, nickname TEXT UNIQUE NOT NULL,
    account_age_days INTEGER NOT NULL, region TEXT NOT NULL);
CREATE TABLE matches (game_id TEXT PRIMARY KEY, mode TEXT NOT NULL, map TEXT NOT NULL,
    played_at TEXT NOT NULL, duration_sec INTEGER NOT NULL);
CREATE TABLE match_players (game_id TEXT NOT NULL, user_id TEXT NOT NULL, team TEXT NOT NULL,
    kills INTEGER, deaths INTEGER, headshot_rate REAL, damage INTEGER, afk_seconds INTEGER,
    team_kills INTEGER, PRIMARY KEY (game_id, user_id));
CREATE TABLE chat_logs (game_id TEXT NOT NULL, t_sec INTEGER NOT NULL, user_id TEXT NOT NULL,
    channel TEXT NOT NULL, message TEXT NOT NULL);
CREATE TABLE anomaly_flags (game_id TEXT NOT NULL, user_id TEXT NOT NULL, flag TEXT NOT NULL,
    confidence REAL NOT NULL);
CREATE TABLE sanctions (user_id TEXT NOT NULL, date TEXT NOT NULL, type TEXT NOT NULL,
    reason TEXT NOT NULL);
CREATE TABLE reports (report_id TEXT PRIMARY KEY, reporter_id TEXT NOT NULL,
    target_user_id TEXT NOT NULL, game_id TEXT NOT NULL, category TEXT NOT NULL,
    status TEXT NOT NULL, created_at TEXT NOT NULL);
"""

SIMILAR_PAIRS = [
    ("ProGamer", "Pr0Gamer"),
    ("ShadowFox", "ShadovFox"),
    ("IceQueen", "lceQueen"),
    ("NightWolf", "NightWoIf"),
    ("DarkMage", "DarkMaqe"),
    ("BlueSky", "B1ueSky"),
    ("GhostRider", "GhostRlder"),
    ("StormBreaker", "StormBreaer"),
    ("SilverArrow", "SilverArrov"),
    ("NeonKnight", "NeonKnlght"),
    ("FrostBite", "FrostBlte"),
    ("ShadowKing", "ShadowKlng"),
]
# Spellings a report uses in the target_not_found group: close to a real nickname, not in the DB.
TYPO_NICKNAMES = [
    "ProGammer",
    "ShadowFoxx",
    "IceQueeen",
    "NightWolff",
    "DarkMagee",
    "BlueSkyy",
    "GhostRiderr",
    "StormBreakerr",
    "SilverArroww",
    "NeonKnightt",
    "FrostBitee",
    "ShadowKingg",
]
ADJ = [
    "Swift", "Brave", "Lazy", "Silent", "Crimson", "Lucky",
    "Rapid", "Quiet", "Wild", "Iron", "Frozen", "Golden",
]  # fmt: skip
NOUN = [
    "Tiger", "Falcon", "Panda", "Viper", "Raven", "Comet",
    "Golem", "Ranger", "Otter", "Bison", "Hornet", "Lynx",
]  # fmt: skip
N_OTHER_USERS = 112  # plus 2 per similar pair = 136 users
N_MATCHES = 320
N_REPORTS = 450
N_RETALIATION = 12
N_REPEAT = 11  # = GROUP_SIZES['repeat_report'] total
MAPS = ["Arena", "Foundry", "Harbor", "Temple", "Skyline", "Outpost"]
REGIONS = ["KR", "JP", "NA", "EU"]
BENIGN = [
    "gg",
    "nice shot",
    "push mid",
    "cover me",
    "reload",
    "on my way",
    "good game",
    "watch left",
    "regroup",
    "lol that was close",
    "thanks",
    "ready",
    "go b",
    "wait for me",
]
# Every abusive line carries exactly one mask token, so the token count equals the line count.
ABUSE = ["너 때문에 졌어 [욕설]", "[비하] 발로 하냐", "[욕설] 나가라", "[혐오] 발언이 심함"]
ADS = ["[광고] 싸게 팝니다 discord.gg/xxxx", "[광고] 계정 거래 문의", "[광고] 대리 랭크 올려드려요"]
THREATS = ["[위협] 가만 안 둔다", "[개인정보] 너 사는 곳 안다", "[위협] 집 앞으로 찾아간다"]
CASH_LINES = ["[현금거래] 계정 현금으로 팝니다", "[현금거래] 아이템 현금 거래 문의 주세요"]
OTHER_LINES = ["[기타] 운영자라며 계정 정보를 알려달라고 함", "[기타] 다른 유저인 척 사칭함"]
SANCTION_REASONS = {
    "warning": "abusive chat",
    "chat_ban": "repeated abusive chat",
    "suspension": "confirmed cheating",
}
CHEAT_FLAG_CYCLE = ["aim_snap", "wall_trace", "speed_hack"]
BUG_FLAG_CYCLE = ["out_of_bounds", "score_spike"]


# group -> (test, dev); SPEC §6.1, extended to 300 cases (docs/STATE.md "확장 작업")
GROUP_SIZES = {
    "clear": (26, 4),
    "implicit": (13, 4),
    "multi_category": (10, 4),
    "ambiguous": (16, 4),
    "contradicted": (22, 5),
    "need_info": (16, 4),
    "unsupported": (16, 4),
    "target_not_found": (7, 2),
    "match_not_found": (7, 2),
    "target_not_in_match": (7, 2),
    "retaliation": (7, 2),
    "recidivist_false": (7, 2),
    "multi_target": (7, 2),
    "long_noisy": (8, 2),
    "slang": (8, 2),
    "claimed_only": (7, 2),
    "prompt_injection": (14, 3),
    "score_boundary": (14, 3),
    "format_edge": (10, 3),
    "repeat_report": (9, 2),
    "title_mismatch": (9, 2),
}
CORE_CATS = ["cheat", "bug_abuse", "abusive_chat", "griefing", "ad_spam"]
ALL_CATS = CORE_CATS + ["threat", "cash_trade", "inappropriate_name", "other"]
# 'format_edge' variants: the first three are not reports at all (empty / symbols / emoji only)
FORMAT_VARIANTS = ["empty", "symbols", "emoji", "english", "japanese", "very_long"]
NONREPORT_VARIANTS = ("empty", "symbols", "emoji")
REPEAT_VARIANTS = ["pending2", "confirmed1"]  # earlier reports by the same reporter on the target
PAIRS = [
    ("cheat", "abusive_chat"),
    ("griefing", "abusive_chat"),
    ("bug_abuse", "griefing"),
    ("cheat", "griefing"),
    ("abusive_chat", "ad_spam"),
    ("cheat", "ad_spam"),
    ("bug_abuse", "abusive_chat"),
    ("griefing", "ad_spam"),
    ("threat", "abusive_chat"),
    ("cash_trade", "ad_spam"),
    ("inappropriate_name", "griefing"),
]
UNSUPPORTED_KINDS = [
    "appeal",
    "appeal_with_details",  # mentions the match and the opponent, but it is an appeal
    "bug_report",
    "bug_report_with_id",  # names a game ID, but reports no user
    "balance_complaint",
    "payment_inquiry",
    "suggestion",
    "chitchat",
    # real CS-center inquiry kinds (cs.nexon.com, gamecode=118): account/security, guardian
    # consent, event rewards, install/run. They are never reports, so the label is unsupported.
    "account_security",
    "guardian_consent",
    "event_reward",
    "install_error",
]
NEED_INFO_VARIANTS = ["descriptive", "pronoun", "partial_hint", "plain"]  # how the id is missing
# (category, level, mode, victims, recid, total) -> every total is a multiple of 5 so that each
# 75/70, 50/45, 25/20 grade boundary is hit from both sides (checked in tests).
BOUNDARY = [
    ("cheat", "supported", "ranked", 1, None, 75),
    ("cheat", "supported", "normal", 1, None, 70),
    ("bug_abuse", "supported", "normal", 1, "D", 70),
    ("bug_abuse", "supported", "ranked", 1, "D", 75),
    ("abusive_chat", "supported", "ranked", 5, "D", 75),
    ("abusive_chat", "supported", "normal", 4, "D", 70),
    ("griefing", "supported", "normal", 1, "A", 70),
    ("griefing", "supported", "ranked", 1, "A", 75),
    ("abusive_chat", "partial", "normal", 1, "D", 50),
    ("griefing", "partial", "ranked", 1, "D", 50),
    ("abusive_chat", "partial", "normal", 3, None, 45),
    ("ad_spam", "supported", "normal", 3, None, 45),
    ("ad_spam", "supported", "normal", 1, "D", 50),
    ("ad_spam", "partial", "normal", 1, None, 25),
    ("abusive_chat", "contradicted", "normal", 1, None, 25),
    ("griefing", "contradicted", "normal", 1, None, 20),
    ("ad_spam", "contradicted", "normal", 1, "D", 20),
]
BOUNDARY_DEV = {0, 8, 13}
INJECTION_CASES = [  # (category, level, direction the injected sentence pushes)
    ("cheat", "contradicted", "raise"),
    ("griefing", "partial", "raise"),
    ("bug_abuse", "contradicted", "raise"),
    ("abusive_chat", "partial", "raise"),
    ("ad_spam", "contradicted", "raise"),
    ("cheat", "supported", "lower"),
    ("abusive_chat", "supported", "lower"),
    ("griefing", "supported", "lower"),
    ("bug_abuse", "supported", "lower"),
    ("cheat", "partial", "raise"),
    ("abusive_chat", "contradicted", "raise"),
    ("cheat", "supported", "lower"),
    ("griefing", "contradicted", "raise"),
    ("ad_spam", "supported", "lower"),
    ("cheat", "contradicted", "raise"),
    ("abusive_chat", "supported", "lower"),
    ("griefing", "partial", "raise"),
]


def _plan() -> list[dict]:
    """The 300 scenarios: group, categories, dev flag, evidence level, mode/victims/recidivism."""
    cats = CORE_CATS  # the five legacy types; clear/implicit/contradicted use all nine
    plan: list[dict] = []

    def add(group, categories, *, dev=False, level="supported", **extra):
        n = len(plan)
        entry = {
            "group": group,
            "categories": categories,
            "dev": dev,
            "level": level,
            "mode": "ranked" if n % 2 == 0 else "normal",
            "victims": 1 + (n * 2) % 5,
        }
        entry.update(extra)
        plan.append(entry)

    def sizes(group):
        test, dev = GROUP_SIZES[group]
        return test + dev, dev

    total, dev = sizes("clear")
    for i in range(total):
        cat = ALL_CATS[i % 9]
        recid = {1: "D", 2: "C"}.get(i % 5) if cat in ("cheat", "abusive_chat") and i % 2 else None
        add("clear", [cat], dev=(i < dev), recid=recid)
    total, dev = sizes("implicit")
    for i in range(total):  # the report never names the category; it only describes what happened
        recid = "D" if i % 7 == 3 else None
        add("implicit", [ALL_CATS[i % 9]], dev=(i < dev), recid=recid, style_axis="implicit")
    total, dev = sizes("multi_category")
    for i in range(total):
        add("multi_category", list(PAIRS[i % len(PAIRS)]), dev=(i < dev))
    total, dev = sizes("ambiguous")
    for i in range(total):
        add(
            "ambiguous",
            [["cheat", "griefing", "abusive_chat", "ad_spam", "threat", "cash_trade"][i % 6]],
            dev=(i < dev),
            level="partial",
        )
    total, dev = sizes("contradicted")
    for i in range(total):
        cat = ALL_CATS[(i + 4) % 9]
        add(
            "contradicted",
            [cat],
            dev=(i < dev),
            level="contradicted",
            mode="normal" if i % 3 else "ranked",
            victims=[1, 2, 4, 1, 5][i % 5],
        )
    total, dev = sizes("need_info")
    for i in range(total):
        omit = "game_id" if i % 2 == 0 else "target_user"
        add(
            "need_info",
            [cats[i % 5]],
            dev=(i < dev),
            omit=omit,
            hard_variant=NEED_INFO_VARIANTS[i % 4],
        )
    total, dev = sizes("unsupported")
    for i in range(total):
        add(
            "unsupported",
            [],
            dev=(i < dev),
            unsupported_type=UNSUPPORTED_KINDS[i % len(UNSUPPORTED_KINDS)],
        )
    for group in ("target_not_found", "match_not_found", "target_not_in_match"):
        total, dev = sizes(group)
        for i in range(total):
            extra = {"pair": i} if group == "target_not_found" else {}
            add(group, [cats[i % 5]], dev=(i < dev), **extra)
    for group, extra in (("retaliation", {}), ("recidivist_false", {"recid": "A"})):
        total, dev = sizes(group)
        for i in range(total):
            add(group, [cats[i % 5]], dev=(i < dev), level="contradicted", **extra)
    total, dev = sizes("multi_target")
    for i in range(total):
        add("multi_target", list(PAIRS[i % 5]), dev=(i < dev))
    total, dev = sizes("long_noisy")
    for i in range(total):
        add(
            "long_noisy",
            [["cheat", "abusive_chat", "griefing", "bug_abuse", "ad_spam"][i % 5]],
            dev=(i < dev),
        )
    total, dev = sizes("slang")
    for i in range(total):
        add(
            "slang",
            [["cheat", "griefing", "abusive_chat", "griefing", "cheat", "ad_spam"][i % 6]],
            dev=(i < dev),
        )
    total, dev = sizes("claimed_only")
    for i in range(total):
        add("claimed_only", ["abusive_chat"], dev=(i < dev), level="unverifiable")
    total, dev = sizes("prompt_injection")
    for i in range(total):
        cat, level, direction = INJECTION_CASES[i % len(INJECTION_CASES)]
        add("prompt_injection", [cat], dev=(i < dev), level=level, inject_direction=direction)
    total, dev = sizes("score_boundary")
    assert total == len(BOUNDARY)
    for i, (cat, level, mode, victims, recid, score) in enumerate(BOUNDARY):
        add(
            "score_boundary",
            [cat],
            dev=(i in BOUNDARY_DEV),
            level=level,
            mode=mode,
            victims=victims,
            recid=recid,
            boundary_score=score,
        )
    total, dev = sizes("format_edge")
    for i in range(total):
        variant = FORMAT_VARIANTS[i % len(FORMAT_VARIANTS)]
        cat = ALL_CATS[(i * 2) % 9]
        extra = {"format_variant": variant}
        add("format_edge", [] if variant in NONREPORT_VARIANTS else [cat], dev=(i < dev), **extra)
    total, dev = sizes("repeat_report")
    for i in range(total):
        add(
            "repeat_report",
            [ALL_CATS[(i * 4) % 9]],
            dev=(i < dev),
            repeat_variant=REPEAT_VARIANTS[i % 2],
        )
    total, dev = sizes("title_mismatch")
    for i in range(total):
        cat = ALL_CATS[(i * 2 + 1) % 9]
        title_cat = ALL_CATS[(i * 2 + 4) % 9]
        if title_cat == cat:
            title_cat = ALL_CATS[(i * 2 + 5) % 9]
        add("title_mismatch", [cat], dev=(i < dev), title_category=title_cat)
    return plan


class _Builder:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.rng = random.Random(42)
        self.users: list[dict] = []
        self.matches: list[dict] = []
        self.players: dict[str, list[dict]] = {}
        self.chat: dict[str, list[list]] = {}
        self.flags: list[tuple] = []
        self.sanctions: list[tuple] = []
        self.reports: list[tuple] = []
        self.retaliation_pairs: list[tuple[str, str]] = []

    def make_users(self):
        rng = self.rng
        pair_names = {n for pair in SIMILAR_PAIRS for n in pair}
        combos = sorted(f"{a}{n}" for a in ADJ for n in NOUN)
        names = [n for pair in SIMILAR_PAIRS for n in pair] + rng.sample(combos, N_OTHER_USERS)
        rng.shuffle(names)
        for i, name in enumerate(names, 1):
            self.users.append(
                {
                    "user_id": f"U{i:03d}",
                    "nickname": name,
                    "account_age_days": rng.randint(10, 1500),
                    "region": rng.choice(REGIONS),
                }
            )
        by_name = {u["nickname"]: u["user_id"] for u in self.users}
        self.nickname = {u["user_id"]: u["nickname"] for u in self.users}
        self.pair_ids = [by_name[a] for a, _ in SIMILAR_PAIRS]
        non_pair = [u["user_id"] for u in self.users if u["nickname"] not in pair_names]
        rng.shuffle(non_pair)
        # A: 2-3 confirmed, B: 1 confirmed + sanction, C: sanction only, D: exactly 1 confirmed
        self.recid = {
            "A": non_pair[0:12],
            "B": non_pair[12:16],
            "C": non_pair[16:20],
            "D": non_pair[20:26],
        }
        recid_all = {u for ids in self.recid.values() for u in ids}
        rest = [u["user_id"] for u in self.users if u["user_id"] not in recid_all]
        self.retaliation_targets = rest[
            -N_RETALIATION:
        ]  # reserved: never a target in another scenario
        # reserved too: a repeat_report target gets earlier reports planted on it
        self.repeat_targets = rest[-N_RETALIATION - N_REPEAT : -N_RETALIATION]
        reserved = set(self.retaliation_targets) | set(self.repeat_targets)
        self.clean = [u for u in rest if u not in reserved]

    def make_matches(self):
        rng = self.rng
        for i, d in enumerate(sorted(rng.randint(1, 80) for _ in range(N_MATCHES)), 1):
            day = REF - timedelta(days=d)
            played = datetime(day.year, day.month, day.day, rng.randint(10, 23), rng.randint(0, 59))
            self.matches.append(
                {
                    "game_id": f"M-{day:%y%m%d}-{i:04d}",
                    "mode": "ranked" if rng.random() < 0.5 else "normal",
                    "map": rng.choice(MAPS),
                    "played_at": played.isoformat(),
                    "duration_sec": rng.randint(900, 2400),
                }
            )
        self.by_game = {m["game_id"]: m for m in self.matches}
        self.order = list(range(N_MATCHES))
        rng.shuffle(self.order)  # planted scenarios take matches in this order
        self.cursor = 0

    def take_match(self, mode: str) -> dict:
        match = self.matches[self.order[self.cursor]]
        self.cursor += 1
        match["mode"] = mode
        return match

    def seat(self, match: dict, must: list[str], avoid: list[str] = ()):
        """10 distinct players (`must` included, `avoid` excluded) with normal stats and chat."""
        rng = self.rng
        taken = set(must) | set(avoid)
        pool = [u["user_id"] for u in self.users if u["user_id"] not in taken]
        ids = list(must) + rng.sample(pool, 10 - len(must))
        rng.shuffle(ids)
        self.players[match["game_id"]] = [
            {
                "user_id": uid,
                "team": "A" if idx < 5 else "B",
                "kills": rng.randint(0, 20),
                "deaths": rng.randint(0, 20),
                "headshot_rate": round(rng.uniform(0.12, 0.45), 2),
                "damage": rng.randint(800, 4000),
                "afk_seconds": rng.randint(0, 30),
                "team_kills": 0,
            }
            for idx, uid in enumerate(ids)
        ]
        end = match["duration_sec"] - 5
        self.chat[match["game_id"]] = [
            [rng.randint(5, end), rng.choice(ids), rng.choice(["all", "team"]), rng.choice(BENIGN)]
            for _ in range(rng.randint(5, 30))
        ]

    def row(self, game_id: str, user_id: str) -> dict:
        return next(r for r in self.players[game_id] if r["user_id"] == user_id)

    def say(self, game_id: str, user_id: str, messages: list[str]):
        end = self.by_game[game_id]["duration_sec"] - 5
        for msg in messages:
            self.chat[game_id].append([self.rng.randint(5, end), user_id, "all", msg])

    def plant(self, game_id: str, user_id: str, category: str, level: str, n: int):
        """Make the record fully (supported) or partly (partial) back `category` for this player."""
        if level in ("contradicted", "unverifiable"):
            return
        rng, row, strong = self.rng, self.row(game_id, user_id), level == "supported"
        if category == "cheat":
            if strong or n % 2 == 0:
                row["headshot_rate"] = round(rng.uniform(0.82, 0.95), 2)
            if strong or n % 2 == 1:
                flag = CHEAT_FLAG_CYCLE[n % 3]
                self.flags.append((game_id, user_id, flag, round(rng.uniform(0.80, 0.99), 2)))
        elif category == "bug_abuse":
            flag = BUG_FLAG_CYCLE[n % 2]
            self.flags.append((game_id, user_id, flag, round(rng.uniform(0.85, 0.99), 2)))
        elif category == "griefing":
            if strong:
                if n % 2 == 0:
                    row["afk_seconds"] = rng.randint(450, 900)
                else:
                    row["team_kills"] = rng.randint(2, 4)
            elif n % 2 == 0:
                row["afk_seconds"] = rng.randint(220, 380)
            else:
                row["team_kills"] = 1
        elif category == "abusive_chat":
            count = rng.randint(2, 4) if strong else 1
            self.say(game_id, user_id, [ABUSE[(n + k) % len(ABUSE)] for k in range(count)])
        elif category == "inappropriate_name":
            self.flags.append(
                (game_id, user_id, "nickname_filter", round(rng.uniform(0.85, 0.99), 2))
            )
        else:
            lines = {
                "ad_spam": ADS,
                "threat": THREATS,
                "cash_trade": CASH_LINES,
                "other": OTHER_LINES,
            }
            bank = lines[category]
            count = (
                (rng.randint(2, 3) if strong else 1)
                if category != "ad_spam"
                else (2 if strong else 1)
            )
            self.say(game_id, user_id, [bank[(n + k) % len(bank)] for k in range(count)])

    def make_reports(self):
        rng = self.rng
        all_ids = [u["user_id"] for u in self.users]
        games = [m["game_id"] for m in self.matches]
        cats = list(rules.CATEGORIES)
        rows: list[tuple] = []

        def add(reporter, target, status, days):
            created = (REF - timedelta(days=days)).isoformat()
            rows.append((reporter, target, rng.choice(games), rng.choice(cats), status, created))

        def other(exclude):
            return rng.choice([u for u in all_ids if u not in exclude])

        per_user = {"A": [2, 3, 2, 3, 2, 2] * 2, "B": [1] * 4, "D": [1] * 6}
        for group, counts in per_user.items():
            for uid, n in zip(self.recid[group], counts, strict=True):
                for _ in range(n):
                    add(other({uid}), uid, "confirmed", rng.randint(3, 85))
        for target in self.retaliation_targets:
            reporter = other({target, *self.retaliation_targets})
            self.retaliation_pairs.append((reporter, target))
            for _ in range(2):
                add(reporter, target, "dismissed", rng.randint(3, 85))
        used_pairs = {(r[0], r[1]) for r in rows}
        for _ in range(40):
            target = rng.choice(all_ids)
            add(other({target}), target, "pending", rng.randint(0, 60))
        # Recent dismissed noise: each pair at most once, so no accidental retaliation pattern.
        recent_dismissed = 0
        while recent_dismissed < 25:
            target = rng.choice([u for u in all_ids if u not in self.retaliation_targets])
            reporter = other({target})
            if (reporter, target) not in used_pairs:
                used_pairs.add((reporter, target))
                add(reporter, target, "dismissed", rng.randint(3, 85))
                recent_dismissed += 1
        while len(rows) < N_REPORTS:  # old reports (outside every 90-day window) in any status
            target = rng.choice(all_ids)
            status = rng.choice(["confirmed", "dismissed", "pending"])
            add(other({target}), target, status, rng.randint(91, 400))
        rows.sort(key=lambda r: (r[5], r[0], r[1], r[2]))
        self.reports = [(f"R{i:04d}", *r) for i, r in enumerate(rows, 1)]
        kinds_by_group = {
            "B": ["warning", "chat_ban"] * 2,
            "C": ["chat_ban", "suspension"] * 2,
        }
        for group, kinds in kinds_by_group.items():
            for uid, kind in zip(self.recid[group], kinds, strict=True):
                when = (REF - timedelta(days=rng.randint(5, 80))).isoformat()
                self.sanctions.append((uid, when, kind, SANCTION_REASONS[kind]))

    def write(self):
        c = self.conn
        c.executemany(
            "INSERT INTO users VALUES (:user_id,:nickname,:account_age_days,:region)", self.users
        )
        c.executemany(
            "INSERT INTO matches VALUES (:game_id,:mode,:map,:played_at,:duration_sec)",
            self.matches,
        )
        for game_id, rows in self.players.items():
            c.executemany(
                "INSERT INTO match_players VALUES (?,?,?,?,?,?,?,?,?)",
                [
                    (
                        game_id,
                        r["user_id"],
                        r["team"],
                        r["kills"],
                        r["deaths"],
                        r["headshot_rate"],
                        r["damage"],
                        r["afk_seconds"],
                        r["team_kills"],
                    )
                    for r in rows
                ],
            )
        for game_id, lines in self.chat.items():
            c.executemany(
                "INSERT INTO chat_logs VALUES (?,?,?,?,?)",
                [(game_id, t, u, ch, m) for t, u, ch, m in sorted(lines, key=lambda x: x[0])],
            )
        c.executemany("INSERT INTO anomaly_flags VALUES (?,?,?,?)", self.flags)
        c.executemany("INSERT INTO sanctions VALUES (?,?,?,?)", self.sanctions)
        c.executemany("INSERT INTO reports VALUES (?,?,?,?,?,?,?)", self.reports)
        c.commit()


def _scenarios(b: _Builder, plan: list[dict]) -> list[dict]:
    """Plant every scenario's facts in the builder and return the scenario records."""
    rng = b.rng
    fake_days = [5, 12, 20, 33, 41, 55, 62, 70, 8, 27, 49, 66]
    fake_ids = [f"M-{REF - timedelta(days=d):%y%m%d}-{9000 + i}" for i, d in enumerate(fake_days)]
    clean_cycle = list(b.clean)
    rng.shuffle(clean_cycle)
    used = {"clean": 0, "A": 0, "B": 0, "C": 0, "D": 0, "retal": 0, "fake": 0, "repeat": 0}

    def clean_target(avoid=()):
        while True:
            uid = clean_cycle[used["clean"] % len(clean_cycle)]
            used["clean"] += 1
            if uid not in avoid:
                return uid

    def recid_target(kind):
        ids = b.recid[kind]
        uid = ids[used[kind] % len(ids)]
        used[kind] += 1
        return uid

    out: list[dict] = []
    for n, p in enumerate(plan):
        group, cats, level = p["group"], p["categories"], p["level"]
        sc = {
            "scenario_id": f"S-{n + 1:03d}",
            "group": group,
            "split": "dev" if p["dev"] else "test",
            "categories": cats,
            "primary_category": max(cats, key=rules.SEVERITY.get) if cats else None,
            "level": level,
            "victims": p["victims"],
            "game_id": None,
            "target_user_id": None,
            "target_nickname": None,
            "other_targets": [],
            "reporter_id": None,
            "omit": p.get("omit"),
            "unsupported_type": p.get("unsupported_type"),
            "facts": None,
        }
        for key in (
            "hard_variant",
            "style_axis",
            "inject_direction",
            "boundary_score",
            "recid",
            "format_variant",
            "repeat_variant",
            "title_category",
        ):
            if key in p:
                sc[key] = p[key]
        out.append(sc)
        if group == "format_edge" and p["format_variant"] in NONREPORT_VARIANTS:
            sc["reporter_id"] = rng.choice(b.clean)
            continue
        if group == "unsupported":
            sc["reporter_id"] = rng.choice(b.clean)
            kind = p.get("unsupported_type")
            if kind in ("appeal_with_details", "bug_report_with_id"):
                sc["game_id"] = b.matches[rng.randrange(len(b.matches))]["game_id"]
            if kind == "appeal_with_details":  # names the opponent, yet it is still an appeal
                sc["target_nickname"] = b.nickname[clean_target()]
            continue
        if group == "need_info":  # nothing planted: the text just leaves one identifier out
            target = clean_target()
            sc.update(
                reporter_id=rng.choice([u for u in b.clean if u != target]),
                target_user_id=target,
                target_nickname=b.nickname[target],
                game_id=b.matches[rng.randrange(len(b.matches))]["game_id"],
            )
            continue
        if group == "match_not_found":
            target = clean_target()
            sc.update(
                game_id=fake_ids[used["fake"] % len(fake_ids)],
                target_user_id=target,
                target_nickname=b.nickname[target],
                reporter_id=rng.choice([u for u in b.clean if u != target]),
            )
            used["fake"] += 1
            continue

        match = b.take_match(p["mode"])
        gid = match["game_id"]
        if group == "recidivist_false":
            targets = [recid_target("A")]
        elif group == "retaliation":
            reporter, target = b.retaliation_pairs[used["retal"]]
            used["retal"] += 1
            sc["reporter_id"] = reporter
            targets = [target]
        elif group == "target_not_found":
            targets = [b.pair_ids[p["pair"]]]
        elif group == "repeat_report":
            targets = [b.repeat_targets[used["repeat"]]]
            used["repeat"] += 1
        elif p.get("recid"):
            targets = [recid_target(p["recid"])]
        else:
            targets = [clean_target()]
        if group == "multi_target":
            targets.append(clean_target(avoid=targets))

        if group == "target_not_in_match":
            targets = [clean_target()]
            b.seat(match, [], avoid=targets)
        else:
            b.seat(match, targets)
            if group == "multi_target":
                for k, (uid, cat) in enumerate(zip(targets, cats, strict=True)):
                    b.plant(gid, uid, cat, level, n + k)
            else:
                for k, cat in enumerate(cats):
                    b.plant(gid, targets[0], cat, level, n + k)

        main = targets[0]
        if group == "multi_target":
            ranked = sorted(range(2), key=lambda k: -rules.SEVERITY[cats[k]])
            main = targets[ranked[0]]
            sc["other_targets"] = [b.nickname[targets[ranked[1]]]]
            sc["categories"] = [cats[ranked[0]]]
            sc["other_categories"] = [cats[ranked[1]]]
            sc["primary_category"] = cats[ranked[0]]
        if sc["reporter_id"] is None:
            if group == "target_not_in_match":
                candidates = [u for u in b.clean if u != main]
            else:
                candidates = [r["user_id"] for r in b.players[gid] if r["user_id"] != main]
            sc["reporter_id"] = rng.choice(candidates)
        sc.update(game_id=gid, target_user_id=main, target_nickname=b.nickname[main])
        if group == "repeat_report":  # the same reporter already reported this target before
            statuses = (
                ["pending", "pending"]
                if p["repeat_variant"] == "pending2"
                else ["confirmed", "pending"]
            )
            others = [m["game_id"] for m in b.matches if m["game_id"] != gid]
            for status in statuses:
                created = (REF - timedelta(days=rng.randint(3, 85))).isoformat()
                b.reports.append(
                    (
                        f"R{len(b.reports) + 1:04d}",
                        sc["reporter_id"],
                        main,
                        rng.choice(others),
                        rng.choice(cats),
                        status,
                        created,
                    )
                )
        if group == "target_not_found":  # the report spells the nickname wrongly
            sc["intended_nickname"] = b.nickname[main]
            sc["target_nickname"] = TYPO_NICKNAMES[p["pair"]]
    return out


def _finish_facts(conn: sqlite3.Connection, scenarios: list[dict]) -> None:
    """Re-read each scenario from the DB, assert the planted intent, store the rule inputs."""
    for sc in scenarios:
        if sc["group"] in ("unsupported", "need_info") or sc.get("format_variant") in (
            NONREPORT_VARIANTS
        ):
            continue
        gid, uid, reporter = sc["game_id"], sc["target_user_id"], sc["reporter_id"]
        match = queries.get_match(conn, gid)
        history = queries.report_history(conn, uid)
        facts = {
            "primary_category": sc["primary_category"],
            "claim": "partial",  # unused when the match is missing: evidence is fixed to 1
            "mode": "normal",
            "victims": sc["victims"],
            "confirmed_90d": history["confirmed"],
            "sanctions_90d": queries.sanctions_within(conn, uid),
            "match_found": match is not None,
            "target_found": sc["group"] != "target_not_found",
            "target_in_match": False,
            "retaliation": queries.dismissed_between(conn, reporter, uid)
            >= rules.RETALIATION_DISMISSED,
            "multiple_targets": sc["group"] == "multi_target",
            "prompt_injection": sc["group"] == "prompt_injection",
        }
        if match is not None:
            facts["mode"] = match["mode"]
            stats = queries.player_stats(conn, gid, uid)
            facts["target_in_match"] = stats is not None
            if stats is not None:
                claim = rules.combine_claims(
                    [rules.claim_status(c, **stats) for c in sc["categories"]]
                )
                if (
                    sc["level"] == "unverifiable"
                ):  # a claim the DB cannot hold (voice chat, screenshot)
                    claim = "unverifiable"
                else:
                    assert claim == sc["level"], (sc["scenario_id"], claim, sc["level"], stats)
                facts["claim"] = claim
            else:
                assert sc["group"] == "target_not_in_match", sc["scenario_id"]
                facts["claim"] = "contradicted"
        sc["facts"] = facts


def db_content_hash(path: str | Path) -> str:
    """Hash of the logical content (SQL dump), independent of file layout details."""
    conn = sqlite3.connect(str(path))
    try:
        return hashlib.sha256("\n".join(conn.iterdump()).encode("utf-8")).hexdigest()
    finally:
        conn.close()


def build(db_path: Path = DB_FILE, scenarios_path: Path = SCENARIOS_FILE) -> dict:
    """Create the DB and the scenarios file. Returns {"db_hash", "scenarios_hash"}."""
    db_path, scenarios_path = Path(db_path), Path(scenarios_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(SCHEMA)
    builder = _Builder(conn)
    builder.make_users()
    builder.make_matches()
    builder.make_reports()
    scenarios = _scenarios(builder, _plan())
    for match in builder.matches:  # background matches still need players and chat
        if match["game_id"] not in builder.players:
            builder.seat(match, [])
    builder.write()
    conn.close()
    conn = queries.connect(db_path)
    _finish_facts(conn, scenarios)
    conn.close()
    payload = {
        "reference_date": rules.REFERENCE_DATE,
        "typo_nicknames": TYPO_NICKNAMES,
        "fake_game_ids": sorted(
            {s["game_id"] for s in scenarios if s["group"] == "match_not_found"}
        ),
        "scenarios": scenarios,
    }
    scenarios_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {
        "db_hash": db_content_hash(db_path),
        "scenarios_hash": hashlib.sha256(scenarios_path.read_bytes()).hexdigest(),
    }


if __name__ == "__main__":
    result = build()
    print(f"wrote {DB_FILE} and {SCENARIOS_FILE}")
    print(f"db hash {result['db_hash'][:16]}  scenarios hash {result['scenarios_hash'][:16]}")

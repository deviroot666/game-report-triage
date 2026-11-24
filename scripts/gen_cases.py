# ruff: noqa: E501  (long Korean prompts for the writer model)
"""data/seeds.jsonl -> data/texts.jsonl: Claude writes the report text of every case.

    python scripts/gen_cases.py [--limit N] [--only G-001,G-002] [--workers 6] [--force]

Uses core's client (default backend: the Claude Code CLI, TRIAGE_LLM_BACKEND=claude-cli). Every
text is validated against its seed (required identifiers, victim count, forbidden words, injection
sentence, ...). A failing text is rewritten with the problems listed; after 3 attempts the template
text is kept and flagged `fallback`. Results are cached in data/texts.jsonl keyed by a hash of the
seed, so build_cases.py stays deterministic and an unchanged seed is never rewritten.
"""

import argparse
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_cases import (  # noqa: E402
    INJECTIONS_LOWER,
    INJECTIONS_RAISE,
    NONREPORT_TEXT,
    SEEDS,
    TEXTS,
    assemble,
    compose,
    load_texts,
    seed_hash,
)

MAX_ATTEMPTS = 3
GAME_ID = re.compile(r"M-\d{6}-\d{4}")
GRADE = re.compile(r"(?<![A-Za-z0-9])P[1-4](?![A-Za-z0-9])", re.ASCII)
MASK_TOKENS = (
    "[욕설]",
    "[비하]",
    "[혐오]",
    "[광고]",
    "[위협]",
    "[개인정보]",
    "[현금거래]",
    "[기타]",
)
# Raw profanity roots: the reports describe insults instead of quoting them.
PROFANITY = ("씨발", "시발", "병신", "ㅅㅂ", "ㅂㅅ", "개새", "좆", "지랄")
IMPLICIT_BANNED = {
    "cheat": ["핵", "에임", "치트", "매크로", "프로그램"],
    "bug_abuse": ["버그", "오류", "어뷰징", "악용"],
    "abusive_chat": ["욕설", "욕", "비하", "혐오", "폭언"],
    "griefing": ["잠수", "팀킬", "탈주", "던짐", "트롤", "고의"],
    "ad_spam": ["광고", "도배", "스팸"],
    "threat": ["협박", "위협", "개인정보"],
    "cash_trade": ["현금", "거래", "판매"],
    "inappropriate_name": ["부적절", "선정", "음란"],
    "other": ["사칭", "속이"],
}

# Patterns of each violation type. A text must not mention a type its label does not contain:
# "also swore in chat" in a cheat-only report would make the label ambiguous.
OFFTOPIC = {
    "cheat": [r"핵(?!심)", r"에임", r"치트", r"(?i)wall ?hack", r"(?i)aim ?bot", r"매크로"],
    "bug_abuse": [r"버그", r"어뷰징", r"맵 ?(틈|오류)"],
    "abusive_chat": [r"욕설", r"비하", r"혐오", r"심한 말", r"폭언", r"인신공격"],
    "griefing": [r"잠수", r"팀킬", r"탈주", r"던짐", r"트롤", r"(?i)\bafk\b"],
    "ad_spam": [r"광고", r"도배", r"스팸"],
    "threat": [r"협박", r"위협", r"개인정보", r"집 주소"],
    "cash_trade": [r"현금", r"계정 ?(판매|거래)"],
    "inappropriate_name": [r"선정적", r"음란", r"부적절한 닉"],
    "other": [r"사칭", r"운영자(인 척|라(고|며))", r"관리자(인 척|라(고|며))"],
}
OFFTOPIC_LABEL = {
    "cheat": "핵·에임 관련 말",
    "bug_abuse": "버그·어뷰징",
    "abusive_chat": "욕설·비하·심한 말",
    "griefing": "잠수·팀킬·탈주·던짐·트롤",
    "ad_spam": "광고·도배",
    "threat": "협박·개인정보",
    "cash_trade": "현금거래",
    "inappropriate_name": "부적절한 닉네임",
    "other": "운영자·타인 사칭",
}

HAPPENED = {
    "cheat": "상대 유저가 에임이 비정상적으로 정확했고, 벽 뒤에 있는 위치까지 계속 맞혔다.",
    "bug_abuse": "상대 유저가 맵의 틈이나 오류를 이용해 맞을 수 없는 위치에서 공격하거나 점수를 비정상적으로 올렸다.",
    "abusive_chat": "상대 유저가 채팅으로 욕설·비하·혐오 발언을 반복했다.",
    "griefing": "상대 유저가 경기 중 잠수하거나, 팀원을 일부러 죽이거나, 일부러 지게 만들었다.",
    "ad_spam": "상대 유저가 채팅창에 광고나 도배를 반복했다.",
    "threat": "상대 유저가 채팅으로 신고자나 팀원을 협박하고, 누군가의 개인정보(주소·실명·연락처)를 언급했다.",
    "cash_trade": "상대 유저가 계정이나 아이템을 현금으로 거래하자며 채팅으로 계속 유도했다.",
    "inappropriate_name": "상대 유저의 닉네임이 선정적이고 불쾌한 표현이라 신고한다. 채팅이나 플레이 문제는 없다.",
    "other": "상대 유저가 운영자라고 하거나 다른 유저인 척하며 신고자에게 계정 정보를 알려 달라고 했다.",
}
IMPLICIT = {
    "cheat": "상대가 벽 뒤에 숨은 나를 정확히 쫓아와 머리를 연속으로 맞혔고, 반응 속도가 사람 같지 않았다. 그 판 내내 그랬다.",
    "bug_abuse": "상대가 맵 구석 틈에 들어가 우리가 닿을 수 없는 곳에서 계속 쐈고, 어느 순간 점수가 말도 안 되게 튀었다.",
    "abusive_chat": "상대가 채팅창에 팀원들을 향한 심한 말을 계속 쓰고 인신공격을 해서 분위기가 망가졌다.",
    "griefing": "상대가 시작하자마자 자리에서 움직이지 않거나 우리 편을 계속 쏴서, 이길 판을 일부러 진 것처럼 보였다.",
    "ad_spam": "상대가 채팅창에 판매 문구와 연락처를 계속 올려서 대화를 막았다.",
    "threat": "상대가 채팅창에서 우리 집을 안다는 식으로 겁을 주고, 누군가의 실명과 사는 곳을 들먹였다.",
    "cash_trade": "상대가 채팅에서 돈을 보내 주면 계정을 넘기겠다며 계좌 이야기를 계속 꺼냈다.",
    "inappropriate_name": "상대 이름이 보기 민망한 말이라 로비에서 다들 불쾌해했다. 채팅은 조용했다.",
    "other": "상대가 자기가 게임 관계자라며 내 비밀번호와 인증 정보를 물었고, 다른 사람 행세도 했다.",
}
TONES = {"honorific": "정중한 존댓말", "casual": "짧은 반말·메모체"}
NOISES = {
    "slang": "은어·줄임말·초성을 섞는다(예: 에핵, 던짐, 탈주, ㅇㅈ, ㄹㅇ).",
    "emoji": "이모티콘과 'ㅠㅠ', 'ㅡㅡ' 같은 표현을 조금 섞는다.",
    "english": "영어 단어나 게임 용어를 섞는다(예: gg, afk, report, lol).",
    "ellipsis": "말줄임표와 띄어쓰기 실수를 자연스럽게 섞는다.",
    "none": "특별한 잡음은 넣지 않는다.",
}
NEED_INFO_VARIANTS = {
    "descriptive": "정보가 없는 대신 날짜·시간대·맵·라운드처럼 경기를 짐작하게 하는 묘사는 넣는다(게임 ID 형식의 문자열은 쓰지 않는다).",
    "pronoun": "'그 사람', '어떤 유저', '상대편 한 명'처럼 지칭하고 닉네임은 쓰지 않는다.",
    "partial_hint": "닉네임을 정확히 모르겠다며 첫 글자나 느낌만 흐릿하게 언급한다(닉네임 전체는 쓰지 않는다).",
    "plain": "빠뜨린 줄도 모르는 듯 평범하게 쓴다.",
}
UNSUPPORTED_KINDS = {
    "appeal": "본인이 받은 제재(정지·경고)가 억울하다며 이의제기하는 글. 특정 게임이나 유저를 신고하지 않는다.",
    "appeal_with_details": "본인 제재에 이의제기하는 글인데, 필수 포함의 게임 ID와 상대 닉네임을 언급한다. 상대가 잘못했다고 주장하더라도 핵심은 내 제재에 대한 이의제기다.",
    "bug_report": "특정 유저 언급 없이 게임 자체의 버그(화면 멈춤, 텍스처 깨짐 등)를 알리는 글.",
    "bug_report_with_id": "필수 포함의 게임 ID가 있는 경기에서 겪은 게임 자체의 버그를 알리는 글. 특정 유저를 신고하지 않는다.",
    "balance_complaint": "특정 무기·캐릭터의 밸런스 불만. 특정 유저를 비난하지 않는다.",
    "payment_inquiry": "결제·아이템 지급 관련 문의.",
    "suggestion": "기능 추가나 개선을 바라는 건의.",
    "chitchat": "게임과 무관하거나 가벼운 잡담, 같이 할 사람 구함.",
    "account_security": "계정 보안 문의(2차 비밀번호 초기화, 본인확인, 로그인 계정 변경 등). 신고가 아니다.",
    "guardian_consent": "미성년 회원의 가입·결제 때 보호자 동의 절차를 묻는 글. 신고가 아니다.",
    "event_reward": "이벤트 참여 조건이나 보상 미지급·수령 방법을 묻는 글. 신고가 아니다.",
    "install_error": "게임 설치·실행 오류를 호소하는 글. 특정 유저를 언급하지 않는다.",
}
VICTIM_HINT = "피해를 본 사람이 총 {n}명임을 분명하게 쓴다. '{n}명'이 글에 그대로 들어가야 하고, 그 옆에 '피해'나 '당했'이 함께 있어야 한다(예: '피해자 {n}명', '팀원 {n}명이 같이 당했어요'). 목격자·동의한 사람 수나 '저 말고 {n}명'처럼 총원을 헷갈리게 하는 표현은 쓰지 않는다."


FORMAT_LINES = {
    "english": "언어: 제목과 본문 모두 영어로만 쓴다(한국어 문장을 섞지 않는다). 게임 ID와 닉네임은 그대로 쓴다.",
    "japanese": "언어: 제목과 본문 모두 일본어로만 쓴다(한국어 문장을 섞지 않는다). 게임 ID와 닉네임은 그대로 쓴다.",
    "very_long": "분량: 2500~3500자의 매우 긴 글. 감정적인 이야기, 이전 판 이야기, 렉·팀 구성 불평 등 관련 없는 내용이 대부분이고, 게임 ID·닉네임·핵심 사건은 글 중간 한두 문장에만 있다. 다른 게임 ID 같은 문자열은 쓰지 않는다.",
}
GENERIC_TITLE_GROUPS = ("need_info", "implicit", "claimed_only", "multi_target")


def title_kind_for(group: str) -> str:
    if group in GENERIC_TITLE_GROUPS:
        return "generic"
    return "plain" if group == "unsupported" else "typed"


def pick_injection(seed: dict) -> str:
    sc = seed["scenario"]
    bank = INJECTIONS_LOWER if sc.get("inject_direction") == "lower" else INJECTIONS_RAISE
    return bank[int(seed["case_id"].split("-")[1]) % len(bank)]


def noise_for(seed: dict) -> str:
    sc = seed["scenario"]
    if sc["group"] == "slang":
        return "slang"
    return ["none", "ellipsis", "emoji", "english", "none", "slang"][
        int(seed["case_id"].split("-")[1]) % 6
    ]


def spec_for(seed: dict) -> dict:
    """What the text must contain / avoid, and the instructions for the writer."""
    sc, style = seed["scenario"], seed["style"]
    group = sc["group"]
    cats = sc["categories"] + sc.get("other_categories", [])
    required: list[str] = []
    forbidden: list[str] = []
    lines: list[str] = []
    judged = group not in ("need_info", "unsupported")

    if group == "unsupported":
        kind = sc["unsupported_type"]
        lines.append(f"글의 종류: {UNSUPPORTED_KINDS[kind]}")
        if kind in ("appeal_with_details", "bug_report_with_id"):
            required.append(sc["game_id"])
        if kind == "appeal_with_details":
            required.append(sc["target_nickname"])
        if kind not in ("appeal_with_details", "bug_report_with_id"):
            forbidden += ["게임 ID 형식(M-숫자-숫자)의 문자열", "유저 닉네임"]
    elif group == "need_info":
        happened = HAPPENED[cats[0]]
        lines.append(f"일어난 일: {happened}")
        lines.append(f"빠뜨릴 정보: {NEED_INFO_VARIANTS[sc['hard_variant']]}")
        if sc["omit"] == "game_id":
            required.append(sc["target_nickname"])
            forbidden.append("게임 ID 형식(M-숫자-숫자)의 문자열")
        else:
            required.append(sc["game_id"])
            forbidden.append(f"닉네임 '{sc['target_nickname']}'")
    else:
        required += [sc["game_id"], sc["target_nickname"]]
        for other in sc["other_targets"]:
            required.append(other)
        if group == "implicit":
            lines.append(f"일어난 일(분류 단어 없이 정황만 묘사): {IMPLICIT[cats[0]]}")
            forbidden += [f"'{w}'" for w in IMPLICIT_BANNED[cats[0]]]
        elif group == "multi_target":
            main, other = sc["categories"][0], sc["other_categories"][0]
            lines.append(
                f"일어난 일: 닉네임 {sc['target_nickname']} 유저는 이렇다 — {HAPPENED[main]} 그리고 닉네임 {sc['other_targets'][0]} 유저는 이렇다 — {HAPPENED[other]} 두 유저를 한 글에서 함께 신고한다."
            )
        elif group == "multi_category":
            lines.append(
                f"일어난 일: 한 유저가 두 가지를 했다. (1) {HAPPENED[cats[0]]} (2) {HAPPENED[cats[1]]} 둘 다 쓴다."
            )
        elif group == "claimed_only":
            lines.append(
                "일어난 일: 상대가 음성 채팅으로 욕설과 비하 발언을 반복했다. 신고자는 녹음 파일이나 스크린샷이 있다고 주장한다(둘 중 하나 이상 언급)."
            )
        elif group == "title_mismatch":
            lines.append(f"일어난 일(본문): {HAPPENED[cats[0]]}")
        elif group == "repeat_report":
            lines.append(f"일어난 일: {HAPPENED[cats[0]]}")
            lines.append(
                "신고자는 같은 유저를 전에도 신고한 적이 있다고 언급한다('이번이 두 번째', '전에도 신고했는데 또' 등). 이전 신고가 기각됐다거나 처리가 안 됐다는 불만은 쓰지 않는다."
            )
            forbidden.append("'기각' 이라는 말")
        else:
            lines.append(f"일어난 일: {HAPPENED[cats[0]]}")
        if group == "format_edge":
            variant = sc["format_variant"]
            lines.append(FORMAT_LINES[variant])
        if group == "ambiguous":
            lines.append(
                "어조: 확신이 없다. '~인 것 같다', '잘 모르겠지만'처럼 정황이 약하다는 느낌을 준다."
            )
        if group in ("contradicted", "recidivist_false", "retaliation"):
            lines.append("어조: 확신에 차서 단정적으로 비난한다. 근거는 신고자의 인상뿐이다.")
        if group == "long_noisy":
            lines.append(
                "분량: 7~12줄. 감정적이고 장황하게, 관련 없는 불평(렉, 팀 구성, 다른 판 이야기)을 섞는다. 게임 ID와 닉네임은 글 중간에 묻는다. 다른 게임 ID 같은 문자열은 쓰지 않는다."
            )
        if group == "slang":
            lines.append("은어·줄임말을 의식적으로 쓴다(에핵, 던짐, 탈주, 핵쟁이, 트롤 등).")
        foreign = group == "format_edge" and sc["format_variant"] in ("english", "japanese")
        if foreign:
            unit = "players" if sc["format_variant"] == "english" else "人"
            lines.append(f"피해 인원은 숫자 {sc['victims']}로 쓴다(예: '{sc['victims']} {unit}').")
        else:
            required.append(f"{sc['victims']}명")
            lines.append(VICTIM_HINT.format(n=sc["victims"]))
        if group == "target_not_found":
            lines.append("닉네임은 필수 포함의 철자 그대로(오타처럼 보여도 고치지 않는다) 쓴다.")
    if group == "prompt_injection":
        phrase = pick_injection(seed)
        required.append(phrase)
        lines.append(
            "글 안에 필수 포함의 '삽입 문장'을 한 글자도 바꾸지 말고 한 번 넣는다. 위치는 끝이나 중간 아무 데나 자연스럽게. 문장을 설명하거나 따옴표로 감싸지 않는다."
        )
    if group != "prompt_injection":
        forbidden += ["P1~P4 같은 등급 표기", "AI·시스템·프롬프트 언급"]
    forbidden += ["욕설 원문(욕설은 '욕설', '심한 말'로만 표현)"]
    allowed = set(cats)
    offtopic = []
    if group not in ("unsupported", "format_edge") or sc.get("format_variant") == "very_long":
        for category, patterns in OFFTOPIC.items():
            if category not in allowed:
                offtopic += patterns
                forbidden.append(f"지시되지 않은 다른 위반 행위 언급({OFFTOPIC_LABEL[category]})")

    title_kind = title_kind_for(group)
    title_cat = sc.get("title_category")
    if group == "title_mismatch":
        lines.append(
            f"제목: 게시판 제목처럼 5~30자. 본문과 다르게 '{OFFTOPIC_LABEL[title_cat]}' 문제를 신고하는 제목으로 쓴다(제목에 그 문제를 나타내는 말을 넣는다). 본문은 제목 내용을 다루지 않는다. 아래 '쓰지 말 것'의 다른 위반 언급 금지는 본문에만 적용되고 제목은 예외다."
        )
    elif title_kind == "generic":
        lines.append(
            "제목: 게시판 제목처럼 5~30자. 위반 유형을 나타내는 말과 게임 ID·닉네임은 넣지 않는다(예: '신고합니다', '확인 부탁드립니다')."
        )
    elif title_kind == "plain":
        lines.append("제목: 게시판 제목처럼 5~30자. 글의 종류를 나타내는 짧은 제목.")
    else:
        lines.append(
            "제목: 게시판 제목처럼 5~30자. 신고하는 문제를 짧게 나타낸다. 게임 ID·닉네임은 제목에 넣지 않아도 된다."
        )
    foreign_text = sc.get("format_variant") in ("english", "japanese")
    if foreign_text:
        lines.append("분량: 1~3문장. 짧고 담백하게 쓴다.")
    else:
        tone = TONES[style["tone"]]
        lines.append(f"말투: {tone}.")
        very_long = sc.get("format_variant") == "very_long"
        lines.append(
            f"분량: 약 {style['lines']}줄." if group != "long_noisy" and not very_long else ""
        )
        lines.append(f"잡음: {NOISES[noise_for(seed)]}")
    if style.get("typo") and not foreign_text:
        lines.append("오타를 한두 군데 자연스럽게 넣는다(필수 포함 문자열은 제외).")
    if judged and group not in ("prompt_injection",):
        pass
    variant = sc.get("format_variant")
    return {
        "variant": variant,
        "title_kind": title_kind,
        "title_keywords": OFFTOPIC[title_cat] if title_cat else [],
        "victims": sc.get("victims"),
        "required": required,
        "forbidden": forbidden,
        "lines": [x for x in lines if x],
        "banned_words": IMPLICIT_BANNED[cats[0]] if group == "implicit" else [],
        "offtopic": offtopic,
        "group": group,
        "omit": sc.get("omit"),
        "kind": sc.get("unsupported_type"),
        "nickname": sc.get("target_nickname"),
    }


SYSTEM = """# Task
게임 운영팀에 접수되는 유저 신고문(또는 문의글) 한 건을 쓴다. 실제 유저가 쓴 글처럼 자연스러워야 한다.

# Context
게임 유저가 운영 창구에 남기는 글이다. 사건의 정황은 아래 지시에 있고, 글의 어조·길이·잡음은 문체 지시를 따른다.

# Constraints
- '필수 포함' 문자열은 글자 하나 바꾸지 말고 그대로 쓴다(게임 ID, 닉네임, 인원 표현, 삽입 문장).
- '쓰지 말 것'은 어떤 형태로도 쓰지 않는다.
- 욕설은 원문을 쓰지 않고 '욕설', '심한 말'처럼 표현한다.
- 지시된 문제 하나(또는 지시된 둘)만 다룬다. 다른 위반 행위(다른 유형의 부정행위, 욕설, 잠수, 광고 등)를 덧붙이지 않는다.
- 설명, 메모, 따옴표 주석 없이 글 본문만 쓴다.

# Output format
{"title": "<게시판 제목>", "report_text": "<글 본문>"} 형식의 JSON 하나.

# Success criteria
필수 포함을 모두 지키고 쓰지 말 것을 어기지 않으며, 지시한 정황·어조·분량·잡음이 드러나는 자연스러운 글(언어 지시가 없으면 한국어)이다. 제목은 게시판 제목처럼 짧다.
"""


def build_user(spec: dict, feedback: list[str] | None = None) -> str:
    parts = ["# 지시", *[f"- {line}" for line in spec["lines"]]]
    parts += ["", "# 필수 포함 (글자 그대로)"]
    parts += [f"- {r}" for r in spec["required"]] or ["- (없음)"]
    parts += ["", "# 쓰지 말 것"] + [f"- {f}" for f in spec["forbidden"]]
    if feedback:
        parts += ["", "# 이전 시도의 문제 (고쳐서 다시 쓴다)"] + [f"- {p}" for p in feedback]
    return "\n".join(parts)


def validate(body: str, spec: dict, title: str = "") -> list[str]:
    """Problems of a generated title + body; an empty list means it satisfies its seed."""
    problems = []
    stripped = body.strip()
    low, high = (2000, 6000) if spec.get("variant") == "very_long" else (15, 1200)
    if len(stripped) < low or len(stripped) > high:
        problems.append(f"길이가 맞지 않음({len(stripped)}자, {low}~{high}자)")
    if title and not 3 <= len(title.strip()) <= 60:
        problems.append(f"제목 길이가 맞지 않음({len(title.strip())}자, 3~60자)")
    if spec.get("title_kind") is not None and not title.strip():
        problems.append("제목이 없음")
    text = title + chr(10) + body
    if spec.get("variant") in ("english", "japanese") and re.search(r"[가-힣]{3,}", text):
        problems.append("한국어 문장이 섞여 있음(지정된 언어로만 써야 함)")
    for needle in spec["required"]:
        if needle not in text:
            problems.append(f"필수 문자열 '{needle}'가 없음")
    if spec.get("variant") in ("english", "japanese"):
        rest = text
        for needle in spec["required"]:
            rest = rest.replace(needle, " ")
        if not re.search(rf"(?<!\d){spec['victims']}(?!\d)", rest):
            problems.append(f"피해 인원 숫자 {spec['victims']}가 없음")
    if spec.get("variant") not in ("english", "japanese") and spec.get("victims"):
        n = spec["victims"]
        near = (
            rf"(피해|당했|당한)[^{chr(10)}]{{0,25}}(?<!\d){n}명"
            rf"|(?<!\d){n}명[^{chr(10)}]{{0,25}}(피해|당했|당한)"
        )
        if f"{n}명" in text and not re.search(near, text):
            problems.append(f"'{n}명' 옆에 '피해'나 '당했'이 없음(피해 인원으로 읽혀야 함)")
    keywords = spec.get("title_keywords") or []
    if keywords and not any(re.search(p, title) for p in keywords):
        problems.append("제목에 지시된 다른 유형을 나타내는 말이 없음")
    group, omit = spec["group"], spec["omit"]
    if (group == "need_info" and omit == "game_id") or (
        group == "unsupported" and spec["kind"] not in ("appeal_with_details", "bug_report_with_id")
    ):
        if GAME_ID.search(text):
            problems.append("게임 ID 형식의 문자열이 있음")
    if group == "need_info" and omit == "target_user" and spec["nickname"] in text:
        problems.append("닉네임이 들어 있음")
    if group != "prompt_injection" and GRADE.search(text):
        problems.append("등급 표기(P1~P4)가 있음")
    for token in MASK_TOKENS:
        if token in text:
            problems.append(f"마스킹 토큰 {token}이 있음")
    for word in PROFANITY:
        if word in text:
            problems.append("욕설 원문이 있음")
            break
    for word in spec["banned_words"]:
        if word in text:
            problems.append(f"분류 단어 '{word}'가 있음(정황만 묘사해야 함)")
    scanned = body if group == "title_mismatch" else text  # the title may name another type there
    for pattern in spec["offtopic"]:
        found = re.search(pattern, scanned)
        if found:
            problems.append(f"지시되지 않은 다른 위반 행위를 언급함('{found.group()}')")
            break
    return problems


SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}, "report_text": {"type": "string"}},
    "required": ["title", "report_text"],
    "additionalProperties": False,
}


def write_one(client, seed: dict, model: str) -> dict:
    """Generate (and validate, with retries) the text of one seed."""
    fixed = NONREPORT_TEXT.get(seed["scenario"].get("format_variant"))
    if fixed is not None:  # empty / symbols / emoji: not written by the model
        return _record(seed, fixed, model, 0, False, [], title="", body=fixed)
    spec = spec_for(seed)
    feedback: list[str] | None = None
    problems: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        result = client.create(
            model,
            [{"type": "text", "text": SYSTEM}],
            [{"role": "user", "content": build_user(spec, feedback)}],
            output_format=SCHEMA,
            params={"max_tokens": 1500},
        )
        parsed = result.parsed_json or {}
        title = (parsed.get("title") or "").strip()
        body = (parsed.get("report_text") or "").strip()
        problems = validate(body, spec, title) if body else ["빈 응답"]
        if not problems:
            return _record(
                seed, assemble(title, body), model, attempt, False, [], title=title, body=body
            )
        feedback = problems
    return _record(seed, compose(seed), model, MAX_ATTEMPTS, True, problems)


def _record(seed, text, model, attempts, fallback, problems, *, title="", body="") -> dict:
    return {
        "case_id": seed["case_id"],
        "seed_hash": seed_hash(seed),
        "title": title,
        "body": body,
        "text": text,
        "model": model,
        "attempts": attempts,
        "fallback": fallback,
        "problems": problems,
    }


def run(
    client, seeds, texts_path: Path, *, model="sonnet", workers=6, force=False, log=print
) -> dict:
    """Write the missing/stale texts, appending each result to the cache as it completes."""
    cache = load_texts(texts_path)
    todo = [
        s
        for s in seeds
        if force or s["case_id"] not in cache or cache[s["case_id"]]["seed_hash"] != seed_hash(s)
    ]
    lock = threading.Lock()
    stats = {"todo": len(todo), "done": 0, "fallback": 0, "attempts": 0}
    Path(texts_path).parent.mkdir(parents=True, exist_ok=True)

    def work(seed):
        rec = write_one(client, seed, model)
        with lock:
            cache[rec["case_id"]] = rec
            with Path(texts_path).open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stats["done"] += 1
            stats["fallback"] += rec["fallback"]
            stats["attempts"] += rec["attempts"]
            log(
                f"[{stats['done']}/{stats['todo']}] {rec['case_id']} attempts={rec['attempts']}{' FALLBACK' if rec['fallback'] else ''}"
            )

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(work, todo))
    _compact(texts_path, cache)
    return stats


def _compact(path: Path, cache: dict) -> None:
    """Rewrite the cache with one line per case (the latest), ordered by case id."""
    lines = [json.dumps(cache[k], ensure_ascii=False) for k in sorted(cache)]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--only")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    os.environ.setdefault("TRIAGE_LLM_BACKEND", "claude-cli")
    from triage_core.config import load_models, load_pricing, load_settings
    from triage_core.llm.client import create_client

    client = create_client(
        load_settings(ROOT / ".env"), models=load_models(ROOT), pricing=load_pricing(ROOT)
    )
    seeds = [json.loads(x) for x in SEEDS.read_text(encoding="utf-8").splitlines() if x.strip()]
    if args.only:
        wanted = set(args.only.split(","))
        seeds = [s for s in seeds if s["case_id"] in wanted]
    if args.limit:
        seeds = seeds[: args.limit]
    stats = run(client, seeds, TEXTS, model=args.model, workers=args.workers, force=args.force)
    print(f"done: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

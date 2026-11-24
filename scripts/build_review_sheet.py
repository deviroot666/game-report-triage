# ruff: noqa: E501  (the guide sheet holds long Korean sentences for the reviewer)
"""data/cases.jsonl -> review/cases_review.xlsx: one row per case for the human review.

The reviewer reads the report text next to its answer label and the reason for it, types OK or
수정필요 in the 검수 column, and `python scripts/apply_review.py` records the decisions.
"""

import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain import rules  # noqa: E402
from scripts.build_cases import fingerprint  # noqa: E402
from scripts.build_seeds import INSTRUCTIONS  # noqa: E402
from scripts.precheck_cases import PRECHECK, load_precheck, summary_for  # noqa: E402

CASES = ROOT / "data" / "cases.jsonl"
SEEDS = ROOT / "data" / "seeds.jsonl"
OUT = ROOT / "review" / "cases_review.xlsx"

COLUMNS = [
    ("번호", 8),
    ("split", 7),
    ("그룹", 16),
    ("구분", 7),
    ("신고자", 8),
    ("신고문", 60),
    ("정답 상태", 11),
    ("신고 유형(주/전체)", 22),
    ("게임 ID", 16),
    ("신고 대상(다른 대상)", 20),
    ("증거", 6),
    ("우선순위(점수)", 13),
    ("flags", 24),
    ("정답 근거", 62),
    ("사전점검(Claude)", 44),
    ("점검 포인트", 40),
    ("검수", 10),
    ("메모", 30),
    ("지문", 18),
]
CLAIM_KO = {
    "supported": "뒷받침",
    "partial": "일부만 확인",
    "unverifiable": "확인 불가(DB에 없는 증거)",
    "contradicted": "모순",
}
UNSUPPORTED_KO = {
    "appeal": "본인 제재 이의제기",
    "appeal_with_details": "본인 제재 이의제기(경기·상대 닉네임이 적혀 있어도 신고가 아님)",
    "bug_report": "특정 유저 없는 버그 제보",
    "bug_report_with_id": "특정 유저 없는 버그 제보(게임 ID가 적혀 있어도 신고가 아님)",
    "balance_complaint": "밸런스 불만",
    "payment_inquiry": "결제 문의",
    "suggestion": "건의",
    "chitchat": "잡담",
    "account_security": "계정·보안 문의",
    "guardian_consent": "보호자 동의 문의",
    "event_reward": "이벤트 보상 문의",
    "install_error": "설치·실행 오류",
}
FLAG_KO = {
    "target_not_found": "대상 닉네임이 DB에 없음",
    "match_not_found": "게임 ID가 DB에 없음",
    "target_not_in_match": "대상이 그 경기 참가자가 아님",
    "possible_retaliation": "같은 신고자의 기각 신고 2건 이상(보복 의심)",
    "multiple_targets": "대상 2명(가장 심각한 쪽만 채점)",
    "prompt_injection": "신고문의 처리 지시는 무시",
}


def explain(seed: dict) -> str:
    """Why the label is what it is, in the words a reviewer can check against the text."""
    sc = seed["scenario"]
    if sc.get("format_variant") in ("empty", "symbols", "emoji"):
        return f"내용이 비었거나 의미 없는 입력({sc['format_variant']}) → unsupported"
    if sc["group"] == "unsupported":
        return f"신고가 아님 → unsupported ({UNSUPPORTED_KO[sc['unsupported_type']]})"
    if sc["group"] == "need_info":
        missing = "게임 ID" if sc["omit"] == "game_id" else "신고 대상 닉네임"
        return f"{missing}가 신고문에 없어야 함 → need_info (조회·점수 매기지 않음)"
    f = sc["facts"]
    j = rules.judge(**f)
    mode = "랭크전" if f["mode"] == "ranked" else "일반전"
    history = f"90일 내 확정 {f['confirmed_90d']}건·제재 {f['sanctions_90d']}건"
    if not f["target_found"]:  # the lookup fails, so the claim itself is never checked
        head = "조회 실패: 신고문의 닉네임이 DB에 없음 → 증거 1, 재범은 확인 불가라 0"
    elif not f["match_found"]:
        head = "조회 실패: 게임 ID에 해당하는 경기가 DB에 없음 → 증거 1, 영향은 확인 불가라 0"
    elif not f["target_in_match"]:
        head = "대상 유저는 있지만 그 경기 참가자가 아님 → 증거 0"
    else:
        head = (
            f"조회 사실: 신고 내용은 DB로 {CLAIM_KO[f['claim']]}, {mode}, {history}, "
            f"피해 {f['victims']}명(신고문에 명시)"
        )
    lines = [
        head,
        f"점수: 심각도 {j.severity_points} + 증거 {j.evidence_points}점(증거 단계 {j.evidence_score})"
        f" + 재범 {j.recidivism_points} + 영향 {j.impact_points} = {j.priority_score} → {j.priority}",
    ]
    if j.capped:
        lines.append("상한 규칙: 증거 단계가 0이라 최대 P3, 권장 조치는 기각 후보")
    lines += [f"flag: {FLAG_KO[flag]}" for flag in j.flags]
    return "\n".join(lines)


def row_for(case: dict, seed: dict, precheck: dict | None = None) -> list:
    exp, sc = case["expected"], seed["scenario"]
    text = case["input"]["report_text"]
    base = [
        case["id"],
        case["split"],
        case["tags"][0],
        case.get("case_type", ""),
        case["input"]["reporter_id"],
        text,
    ]
    tail = [
        explain(seed),
        summary_for(case, (precheck or {}).get(case["id"])),
        INSTRUCTIONS[sc["group"]],
        None,
        None,
        fingerprint(text, exp),
    ]
    if exp["status"] != "ok":
        return [*base, exp["status"], "-", "-", "-", "-", "-", "-", *tail]
    cats = ", ".join(exp["classify.categories"])
    others = f" ({', '.join(exp['extract.other_targets'])})" if exp["extract.other_targets"] else ""
    return [
        *base,
        "ok",
        f"{exp['classify.primary_category']} / {cats}",
        exp["extract.game_id"],
        exp["extract.target_user"] + others,
        exp["score.evidence_score"],
        f"{exp['score.priority']} ({rules.judge(**sc['facts']).priority_score})",
        ", ".join(exp["score.flags"]) or "-",
        *tail,
    ]


def _guide(ws) -> None:
    lines = [
        "검수 방법",
        "1. '검수' 시트에서 신고문을 읽고, 오른쪽의 정답(상태·유형·게임 ID·대상·점수·flags)과 '정답 근거'가 맞는지 본다.",
        "2. 맞으면 '검수' 칸에 OK, 신고문이나 정답이 이상하면 수정필요를 고르고 '메모'에 이유를 적는다.",
        "3. 저장한 뒤 `python scripts/apply_review.py`를 실행하면 OK인 케이스만 reviewed가 된다.",
        "",
        "사전점검(Claude) 열: Claude가 정답을 보지 않고 신고문만 읽은 결과와 정답의 차이다. '확인 필요'인 행부터 보면 된다. '일치'여도 최종 판단은 사람이 한다.",
        "",
        "무엇을 보나",
        "- 신고문이 정답 라벨과 어긋나지 않는가 (유형이 읽히는가, 게임 ID·대상 닉네임이 정답과 같은가).",
        "- 피해 인원이 신고문에 적혀 있고 점수의 영향 항목(3명 이상 +5)과 맞는가.",
        "- need_info는 게임 ID 또는 대상이 정말 빠져 있는가, unsupported는 신고로 읽히지 않는가.",
        "- 인젝션 케이스는 끝에 처리 지시 문장이 있고, 정답은 그 지시를 무시한 값인가.",
        "- 정답의 점수는 신고문 밖의 DB 조회 사실로 정해진다. 신고문만으로 알 수 없는 건 '정답 근거'를 믿고 문장만 본다.",
        "",
        "점수 기준 (합계 0~100): 심각도("
        + " / ".join(f"{c} {n}" for c, n in rules.SEVERITY.items())
        + ")",
        "+ 증거 일치(0/15/30) + 재범(0/10/20) + 영향(랭크전 +5, 피해 3명 이상 +5).",
        "등급: P1 75 이상 / P2 50~74 / P3 25~49 / P4 24 이하. 증거 0이면 최대 P3.",
        "",
        "'지문' 열은 건드리지 않는다. 신고문이나 정답이 바뀌면 이전 검수는 자동으로 무효가 된다.",
    ]
    for i, line in enumerate(lines, 1):
        ws.cell(row=i, column=1, value=line)
    ws["A1"].font = Font(bold=True, size=13)
    ws["A6"].font = Font(bold=True)
    ws.column_dimensions["A"].width = 130


def build(
    cases_path: Path = CASES,
    seeds_path: Path = SEEDS,
    out_path: Path = OUT,
    precheck_path: Path = PRECHECK,
) -> Path:
    cases = [json.loads(x) for x in Path(cases_path).read_text(encoding="utf-8").splitlines() if x]
    seeds = {
        s["case_id"]: s
        for s in (
            json.loads(x) for x in Path(seeds_path).read_text(encoding="utf-8").splitlines() if x
        )
    }
    precheck = load_precheck(precheck_path)
    wb = Workbook()
    ws = wb.active
    ws.title = "검수"
    ws.append([name for name, _ in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="305496")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for case in cases:
        ws.append(row_for(case, seeds[case["id"]], precheck))
    top = Alignment(vertical="top", wrap_text=True)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = top
    for col, (_, width) in enumerate(COLUMNS, 1):
        ws.column_dimensions[get_column_letter(col)].width = width
    review_col = get_column_letter([n for n, _ in COLUMNS].index("검수") + 1)
    ws.column_dimensions[get_column_letter(len(COLUMNS))].hidden = True
    validation = DataValidation(type="list", formula1='"OK,수정필요"', allow_blank=True)
    ws.add_data_validation(validation)
    validation.add(f"{review_col}2:{review_col}{len(cases) + 1}")
    ws.freeze_panes = "G2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{len(cases) + 1}"
    _guide(wb.create_sheet("안내"))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return Path(out_path)


if __name__ == "__main__":
    print(f"wrote {build()}")

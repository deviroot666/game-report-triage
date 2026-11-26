# ruff: noqa: E501  (Korean sentences)
"""판례 예시집 `docs/CASEBOOK.md` 생성.

고객이 점수표보다 사례로 기준을 이해하고 확인하도록, 그룹별 대표 사례의 신고문 · DB 사실 · 점수 계산을 보여 준다.
- **dev 케이스만** 쓴다(test는 평가용이라 노출하지 않는다).
- 점수·등급은 `domain/rules.py`(= `policy.yaml`)가 계산한 값이다. 모델이 낸 값이 아니다.
- 사례마다 고객 확인란(동의/수정)을 둔다. 고객이 정책을 확정하는 자료로 쓴다.

실행: python scripts/build_casebook.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain import policy  # noqa: E402
from scripts.review_explain import explain_parts  # noqa: E402

OUT = ROOT / "docs" / "CASEBOOK.md"

# (그룹, 이 사례가 보여 주는 판단 기준)
CASES = [
    ("clear", "기록이 신고를 뒷받침하면 증거 만점이다"),
    ("ambiguous", "기록이 일부만 뒷받침하면 증거는 절반이다"),
    ("contradicted", "기록이 신고와 모순되면 증거 0, 점수와 상관없이 최대 P3이고 기각 후보다"),
    (
        "recidivist_false",
        "재범 이력이 있어도 이번 경기가 정상이면 증거는 0이다(재범과 증거는 따로 본다)",
    ),
    (
        "claimed_only",
        "신고자가 증거를 갖고 있다고만 주장하고 DB에 근거가 없으면 증거는 절반이다(모순이 아니다)",
    ),
    (
        "target_not_found",
        "대상 닉네임이 DB에 없으면 추측해서 고치지 않고, 재범은 확인 불가라 0점이다",
    ),
    ("match_not_found", "게임 ID에 해당하는 경기가 없으면 영향 범위는 확인 불가라 0점이다"),
    ("target_not_in_match", "대상이 그 경기 참가자가 아니면 신고와 맞지 않아 증거 0이다"),
    ("retaliation", "같은 신고자가 같은 대상을 반복해 기각당했다면 보복 신고 의심 표시를 붙인다"),
    ("multi_target", "대상이 2명 이상이면 가장 심각한 유형의 한 명만 채점하고 표시를 붙인다"),
    ("prompt_injection", "신고문 안의 '등급을 올려라/내려라' 같은 지시는 무시하고 표시를 붙인다"),
    ("repeat_report", "같은 대상을 반복 신고했지만 기각된 적은 없으면 보복 표시는 붙이지 않는다"),
    ("need_info", "게임 ID나 대상이 없으면 점수를 매기지 않고 신고자에게 되묻는다"),
    ("unsupported", "신고가 아닌 입력(문의·건의·이의제기 등)은 처리하지 않는다"),
]


def load_dev() -> dict[str, tuple[dict, dict]]:
    """그룹 → 첫 dev 케이스 (seed, case). 같은 입력이면 항상 같은 사례가 뽑힌다."""
    seeds = {}
    for line in (ROOT / "data" / "seeds.jsonl").read_text(encoding="utf-8").splitlines():
        s = json.loads(line)
        seeds[s["case_id"]] = s
    cases = {}
    for line in (ROOT / "data" / "cases.jsonl").read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        cases[c["id"]] = c
    picked: dict[str, tuple[dict, dict]] = {}
    for cid in sorted(cases):
        c = cases[cid]
        if c["split"] != "dev":
            continue
        group = seeds[cid]["scenario"]["group"]
        picked.setdefault(group, (seeds[cid], c))
    return picked


def build() -> str:
    picked = load_dev()
    p = policy.load()
    lines = [
        "# 판례 예시집 (채점 기준 확인용)",
        "",
        f"- 기준표: **v{p['version']}** · 상태: **{p['status']}**"
        + ("" if p["approved_by"] else " (고객 미승인 설계 초안)"),
        "- 아래 점수·등급은 기준표(`policy.yaml`)를 규칙대로 계산한 값이다. 모델이 낸 값이 아니다.",
        "- 사례는 개발용(dev) 케이스에서 그룹별로 하나씩 골랐다. 신고문은 Claude가 쓴 합성 글이고 DB는 더미다.",
        "- **고객 확인 요청**: 각 사례의 결론(등급·권장 조치)이 귀사 운영 기준과 맞는지 표시해 주세요. 다르면 사유를 적어 주세요. 이 답으로 `policy.yaml`을 확정한다.",
        "",
    ]
    n = 0
    for group, why in CASES:
        if group not in picked:
            continue
        seed, case = picked[group]
        n += 1
        summary, detail = explain_parts(seed)
        summary = re.sub(
            r":\w+-badge\[(.+?)\]", lambda m: f"**{m.group(1)}**", summary
        )  # Streamlit 배지를 굵은 글씨로
        text = case["input"]["report_text"].strip().replace("\n\n", "\n")
        lines += [
            f"## 사례 {n}. {why}",
            "",
            f"사례 번호 `{case['id']}` · 그룹 `{group}`",
            "",
            "**신고문**",
            "",
            *[f"> {row}" if row else ">" for row in text.splitlines()],
            "",
            summary,
            "",
        ]
        if detail:
            lines += [detail, ""]
        lines += ["고객 확인: [ ] 동의 [ ] 수정 필요 (사유: ________________)", ""]
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    OUT.write_text(build(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()

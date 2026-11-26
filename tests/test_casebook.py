import json
import re
from pathlib import Path

from scripts import build_casebook

ROOT = Path(__file__).resolve().parent.parent


def test_casebook_uses_dev_cases_only():
    text = build_casebook.build()
    ids = set(re.findall(r"사례 번호 `(G-\d+)`", text))
    split = {}
    for line in (ROOT / "data" / "cases.jsonl").read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        split[c["id"]] = c["split"]
    assert ids and all(split[i] == "dev" for i in ids)


def test_casebook_is_readable_outside_streamlit_and_deterministic():
    first = build_casebook.build()
    assert "badge" not in first and "고객 확인:" in first
    assert first == build_casebook.build()


def test_casebook_header_states_the_policy_status():
    text = build_casebook.build()
    assert "고객 미승인 설계 초안" in text and "policy.yaml" in text


def test_committed_casebook_matches_the_generator():
    committed = (ROOT / "docs" / "CASEBOOK.md").read_text(encoding="utf-8")
    assert committed == build_casebook.build(), "python scripts/build_casebook.py 를 다시 실행"

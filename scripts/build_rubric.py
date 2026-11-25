"""Write prompts/score/rubric_v2.md, rubric_v3.md and rubric_v4.md from domain/rules.py."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain.rubric import render_rubric_v2, render_rubric_v3, render_rubric_v4  # noqa: E402

SCORE = ROOT / "prompts" / "score"

if __name__ == "__main__":
    for name, text in (
        ("rubric_v2.md", render_rubric_v2()),
        ("rubric_v3.md", render_rubric_v3()),
        ("rubric_v4.md", render_rubric_v4()),
    ):
        (SCORE / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {SCORE / name}")

"""Write prompts/score/rubric_v2.md from domain/rules.py."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain.rubric import render_rubric_v2  # noqa: E402

TARGET = ROOT / "prompts" / "score" / "rubric_v2.md"

if __name__ == "__main__":
    TARGET.write_text(render_rubric_v2(), encoding="utf-8", newline="\n")
    print(f"wrote {TARGET}")

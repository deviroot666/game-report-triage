"""reports/eval_results.xlsx 에서 test 최종 Run(Run-01~09)을 강조한다.

`triage-eval report`로 엑셀을 다시 만들면 서식이 사라지므로, 그 뒤에 이 스크립트를 다시 실행한다.
- History 시트: Run-로 시작하는 행에 노란 배경 + 굵게 (Dev-/Stk-는 그대로)
- Run-* 시트 탭 색: 주황, Dev-/Stk-* 시트 탭 색: 회색
- 시트 순서: History, ModelCompare, Run-* 시트, Dev-/Stk-* 시트
"""

from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill

PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("reports/eval_results.xlsx")
FILL = PatternFill("solid", fgColor="FFF2CC")


def main() -> None:
    wb = load_workbook(PATH)
    ws = wb["History"]
    marked = 0
    for row in ws.iter_rows(min_row=2):
        if str(row[0].value or "").startswith("Run-"):
            marked += 1
            for cell in row:
                cell.fill = FILL
                cell.font = Font(bold=True)
    for sheet in wb.worksheets:
        name = sheet.title.split("_", 1)[-1]
        if sheet.title.startswith(("PerCase_", "Failures_")):
            sheet.sheet_properties.tabColor = "F4B183" if name.startswith("Run-") else "BFBFBF"

    # 시트 순서: History, ModelCompare, test(Run-*) 시트, 나머지(Dev-/Stk-)
    def rank(sheet) -> int:
        if sheet.title in ("History", "ModelCompare"):
            return 0 if sheet.title == "History" else 1
        return 2 if sheet.title.split("_", 1)[-1].startswith("Run-") else 3

    wb._sheets.sort(key=rank)  # openpyxl은 안정 정렬(Run-01~09 순서 유지)
    wb.active = 0
    wb.save(PATH)
    print(f"{PATH}: History {marked}행 강조")


if __name__ == "__main__":
    main()

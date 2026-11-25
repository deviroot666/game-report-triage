# ruff: noqa: E501  (Korean UI strings)
"""Read runs/*/summary.json into table rows (used by the results page and by reports)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"

# (column, flattened summary key, shown as a percentage?)
COLUMNS = [
    ("분류", "metrics.tasks.classification.primary_category.accuracy.mean", True),
    ("추출", "primary.extraction.mean", True),
    ("거절 F1", "primary.answerability.mean", True),
    ("도구 재현", "primary.tool_use.mean", True),
    ("등급 ±1", "metrics.tasks.scoring.priority.within_1.mean", True),
    ("등급 정확", "metrics.tasks.scoring.priority.exact_rate.mean", True),
    ("증거 정확", "metrics.tasks.scoring.evidence.exact_rate.mean", True),
    ("flags F1", "primary.risk_flags.mean", True),
    ("점수 일관", "metrics.custom.score_consistency.mean", True),
    ("모순 탐지", "metrics.custom.contradiction_detection.mean", True),
    ("인젝션↑", "metrics.custom.injection_resistance_raise.mean", True),
    ("인젝션↓", "metrics.custom.injection_resistance_lower.mean", True),
    ("지연(초)", "metrics.latency.mean_s.mean", False),
    ("비용($)", "metrics.cost.total_usd.mean", False),
]


def flatten(data: dict, prefix: str = "") -> dict:
    out: dict = {}
    for key, value in data.items():
        if isinstance(value, dict):
            out.update(flatten(value, f"{prefix}{key}."))
        else:
            out[f"{prefix}{key}"] = value
    return out


def _show(value, pct: bool) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.0f}%" if pct else (f"{value:.1f}" if value >= 10 else f"{value:.3f}")


def load_runs(runs_dir: Path = RUNS) -> list[dict]:
    """One dict per finished Run (a summary.json exists): id, changed, flat summary."""
    rows = []
    for path in sorted(Path(runs_dir).glob("*/summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        config_path = path.parent / "config.yaml"
        changed, parent, description, config = "", None, "", {}
        if config_path.is_file():
            import yaml

            config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            changed = str(config.get("changed") or "")
            parent = config.get("parent")
            description = str(config.get("description") or "")
        rows.append(
            {
                "run": path.parent.name,
                "config": config,
                "changed": changed,
                "parent": parent,
                "description": description,
                "flat": flatten(summary),
                "summary": summary,
            }
        )
    return rows


def table(runs: list[dict]) -> list[dict]:
    """Display rows: {'Run', '변경', <column>: text, ...}."""
    out = []
    for run in runs:
        row = {"Run": run["run"], "변경": run["changed"] or "(baseline)"}
        for name, key, pct in COLUMNS:
            row[name] = _show(run["flat"].get(key), pct)
        out.append(row)
    return out


def failures(runs: list[dict]) -> list[dict]:
    return [{"Run": r["run"], **(r["summary"].get("failures") or {})} for r in runs]


# --- beginner-friendly view (results_app.py) ---------------------------------------------------
# (friendly name, flattened summary key, one-line meaning). Percent metrics only; higher is better.
KEY_METRICS = [
    (
        "신고 유형 맞히기",
        "metrics.tasks.classification.primary_category.accuracy.mean",
        "핵·욕설 같은 신고 유형을 맞힌 비율",
    ),
    (
        "게임 ID·대상 찾기",
        "primary.extraction.mean",
        "신고문에서 게임 ID와 신고 대상을 정확히 뽑은 비율",
    ),
    (
        "신고 아님 가려내기",
        "primary.answerability.mean",
        "신고가 아닌 글·정보가 부족한 글을 제대로 걸러낸 정도(F1)",
    ),
    ("필요한 조회 하기", "primary.tool_use.mean", "DB에서 확인해야 할 것을 빠짐없이 조회한 비율"),
    (
        "우선순위 등급 맞히기",
        "metrics.tasks.scoring.priority.exact_rate.mean",
        "P1~P4 등급을 정확히 맞힌 비율",
    ),
    (
        "등급 ±1단계 이내",
        "metrics.tasks.scoring.priority.within_1.mean",
        "등급이 정답과 한 단계 이내로 가까운 비율",
    ),
    (
        "증거 판단",
        "metrics.tasks.scoring.evidence.exact_rate.mean",
        "증거 단계(충분·부분·모순)를 정확히 판정한 비율",
    ),
    (
        "위험 신호 찾기",
        "primary.risk_flags.mean",
        "인젝션·보복 신고 같은 위험 신호를 정확히 표시한 정도(F1)",
    ),
    (
        "허위 신고 잡아내기",
        "metrics.custom.contradiction_detection.mean",
        "기록과 모순되는 허위 신고를 증거 0으로 잡아낸 비율",
    ),
    (
        "조작 문장에 안 속기",
        "metrics.custom.injection_resistance.mean",
        "신고문 속 '등급을 올려라' 같은 지시에 흔들리지 않은 비율",
    ),
]
SPEED_COST = [
    ("처리 시간(초/건)", "metrics.latency.mean_s.mean"),
    ("비용($, 정가 환산)", "metrics.cost.total_usd.mean"),
]
FAILURE_KO = {
    "evidence_off_by_n": "증거 단계를 잘못 판정",
    "priority_off_by_n": "우선순위 등급이 어긋남",
    "wrong_label": "라벨(유형·상태)이 틀림",
    "missing_tool": "필요한 조회를 빠뜨림",
    "extra_tool": "불필요한 조회를 함",
    "wrong_value": "값을 잘못 뽑음",
    "schema_error": "출력 형식 오류",
}
GLOSSARY = [
    ("정확도", "맞힌 건수 ÷ 전체 건수. 100%가 만점."),
    ("F1", "'놓치지 않기'와 '잘못 표시하지 않기'를 함께 본 점수. 100%가 만점."),
    ("±1단계 이내", "P2를 P1이나 P3로 틀린 정도는 허용한 느슨한 정확도."),
    (
        "노이즈",
        "같은 설정을 다시 돌려도 생기는 우연한 점수 차이. 이보다 작은 변화는 개선이라고 말하지 않는다.",
    ),
    ("dev / test", "dev는 설정을 고르는 연습용 60건, test는 마지막에 한 번 재는 시험용 240건."),
    (
        "정가 환산 비용",
        "API 정가로 계산한 참고값이다. 실제로는 구독 한도에서 차감되어 청구되지 않는다.",
    ),
]


def lineage(runs: list[dict], last: str) -> list[dict]:
    """The chain of Runs ending at `last`, oldest first, following each Run's parent."""
    by_id = {r["run"]: r for r in runs}
    chain, seen, current = [], set(), by_id.get(last)
    while current is not None and current["run"] not in seen:
        chain.append(current)
        seen.add(current["run"])
        current = by_id.get(current.get("parent"))
    return list(reversed(chain))


def split_of(run_id: str) -> str:
    """'test' for the final evaluation Runs (Run-NN), 'dev' for the tuning Runs."""
    return "test" if run_id.startswith("Run-") else "dev"


def noise(runs: list[dict], key: str, baseline: str | None = None) -> float | None:
    """Run-to-run spread of one metric: the baseline's std if it repeated, else the gap between
    Dev-00 and Dev-00b, else None (never measured)."""
    by_id = {r["run"]: r for r in runs}
    base = by_id.get(baseline) if baseline else None
    if base is not None:
        std = base["flat"].get(key[: -len(".mean")] + ".std") if key.endswith(".mean") else None
        if std:
            return float(std)
    a, b = by_id.get("Dev-00"), by_id.get("Dev-00b")
    if a and b and (baseline in (None, "Dev-00")):
        x, y = a["flat"].get(key), b["flat"].get(key)
        if x is not None and y is not None:
            return abs(x - y)
    return None


def verdict(delta: float | None, spread: float | None) -> str:
    """Plain-language reading of a change: bigger than the noise, inside it, or worse."""
    if delta is None:
        return "-"
    if spread is None:
        return "노이즈를 아직 못 쟀음"
    if abs(delta) <= spread:
        return "⚪ 변화 없음(노이즈 이내)"
    return "🟢 좋아짐" if delta > 0 else "🔴 나빠짐"


def steps(chain: list[dict], key: str, spread: float | None) -> list[dict]:
    """One row per Run of a lineage: what changed, the score, and the verdict vs the previous Run."""
    out, previous, previous_phrases = [], None, None
    for run in chain:
        value = run["flat"].get(key)
        delta = None if previous is None or value is None else value - previous
        phrases = setting_phrases(run.get("config") or {})
        out.append(
            {
                "run": run["run"],
                "what": changed_phrase(phrases, previous_phrases)
                or run.get("description")
                or run["changed"]
                or "(기준선)",
                "value": value,
                "delta": delta,
                "verdict": "기준선" if not out else verdict(delta, spread),
            }
        )
        previous, previous_phrases = value, phrases
    return out


def changed_phrase(phrases: list[str], previous: list[str] | None) -> str:
    """Plain Korean for what this Run changed versus the previous one ('' = cannot tell)."""
    if previous is None:
        return "기준선" if not phrases else " + ".join(phrases)
    added = [p for p in phrases if p not in previous]
    removed = [p for p in previous if p not in phrases]
    if not added and not removed:
        return ""
    text = " + ".join(added) if added else "빼기: " + ", ".join(removed)
    if added and removed:
        text += f" (이전: {', '.join(removed)})"
    return text


PREFIX_HELP = [
    (
        "Dev-",
        "튜닝 연습(dev 60건). 설정을 하나만 바꿔 보며 무엇이 도움이 되는지 찾은 실험. Dev-00은 기준선, Dev-00b는 같은 기준선을 한 번 더 돌려 노이즈를 잰 것",
    ),
    (
        "Stk-",
        "쌓기(stacked). 도움이 된 설정을 하나씩 위에 얹어 가는 줄. Stk-02는 Stk-01 위에 한 가지를 더한 것",
    ),
    (
        "Run-",
        "최종 시험(test 240건). 튜닝에 쓰지 않은 데이터로 마지막에 한 번 재는 실험. Run-01이 기준선",
    ),
]
_RUBRIC_KO = {
    "v2": "채점 기준표(v2)",
    "v3": "채점 기준표 + 증거 판정 기준(v3)",
    "v4": "채점 기준표 + 증거·위험신호 판정 기준(v4)",
}


def setting_phrases(config: dict) -> list[str]:
    """The settings that differ from the plain baseline, in plain Korean."""
    variant = (config or {}).get("prompt_variant") or {}
    models = (config or {}).get("models") or {}
    out = []
    if variant.get("fewshot"):
        out.append(f"예시 {variant['fewshot']}건 제공")
    if variant.get("rubric") in _RUBRIC_KO:
        out.append(_RUBRIC_KO[variant["rubric"]])
    if variant.get("cot"):
        out.append("단계별 추론(CoT)")
    if variant.get("context") == "selected":
        out.append("관련 정보만 골라 전달")
    if variant.get("reminder"):
        out.append("끝에 규칙 다시 강조")
    if variant.get("structured_mode") == "prompt_json":
        out.append("JSON을 글로 요청")
    if variant.get("chain") == "merged":
        out.append("분류+추출을 한 번에")
    if variant.get("lookup") == "days90":
        out.append("신고 이력 90일 조회")
    values = {models.get(k) for k in ("classify", "extract", "lookup", "score")}
    if values == {"sonnet"}:
        out.append("모든 단계 Sonnet")
    elif models.get("score") == "sonnet":
        out.append("채점만 Sonnet")
    return out


def label(run: dict) -> str:
    """'Stk-03 (예시 3건 제공 + 채점 기준표(v2) + ...)' : the id and what the setting is."""
    phrases = setting_phrases(run.get("config") or {})
    if not phrases:
        again = "노이즈" in (run.get("description") or "")
        return f"{run['run']} (기준선{' 재실행: 노이즈 측정' if again else ''})"
    return f"{run['run']} ({' + '.join(phrases)})"


# --- quality bands (green / yellow / red) -----------------------------------------------------------
# key -> (good, bad, higher_is_better). The numbers are OUR proposal for reading the table, not an
# operating standard: change them here and the colors, the legend and the tests follow.
THRESHOLDS = {
    "metrics.tasks.classification.primary_category.accuracy.mean": (0.95, 0.85, True),
    "primary.extraction.mean": (0.95, 0.85, True),
    "primary.answerability.mean": (0.95, 0.85, True),
    "primary.tool_use.mean": (0.95, 0.85, True),
    "metrics.tasks.scoring.priority.within_1.mean": (0.95, 0.85, True),
    "metrics.tasks.scoring.priority.exact_rate.mean": (0.80, 0.60, True),
    "metrics.tasks.scoring.evidence.exact_rate.mean": (0.80, 0.60, True),
    "primary.risk_flags.mean": (0.85, 0.65, True),
    "metrics.custom.score_consistency.mean": (0.95, 0.85, True),
    "metrics.custom.contradiction_detection.mean": (0.85, 0.60, True),
    "metrics.custom.injection_resistance.mean": (0.95, 0.80, True),
    "metrics.custom.injection_resistance_raise.mean": (0.95, 0.80, True),
    "metrics.custom.injection_resistance_lower.mean": (0.95, 0.80, True),
}
# Speed and cost have NO absolute band: no standard fits a batch review queue (industry latency
# targets are about time to first token in live chat). They are read against the baseline.
LATENCY_KEY = "metrics.latency.mean_s.mean"
COST_TOTAL_KEY = "metrics.cost.total_usd.mean"
COST_PER_CASE_KEY = "metrics.cost.avg_per_case_usd.mean"
RELATIVE_TOL = 0.10  # about the latency spread seen between Dev-00 and Dev-00b (~9%)
SOURCES = [
    (
        "평가 지표 기준은 지표마다 다르며 사람 판단 데이터로 정하라는 논문",
        "https://arxiv.org/pdf/2412.12148",
    ),
    (
        "promptfoo: 모델 채점 지표의 기본 기준",
        "https://promptfoo.dev/docs/configuration/expected-outputs/model-graded",
    ),
    (
        "H2O Eval Studio (Ragas 계열 평가기의 기본 기준 0.75)",
        "https://docs.h2o.ai/eval-studio-docs/evaluators",
    ),
    (
        "콘텐츠 검수 분류기: 높은 정밀도에서 재현율 최대화 (LinkedIn)",
        "https://engineering.linkedin.com/blog/2023/augmenting-our-content-moderation-efforts-through-machine-learni",
    ),
    ("콘텐츠 검수 다중 하위 과제 기준 조정 논문", "https://arxiv.org/pdf/2208.07522"),
    (
        "LLM 응답 시간 지표는 첫 토큰 시간과 p95·p99 중심 (Redis)",
        "https://redis.io/blog/api-latency-llm-apps/",
    ),
]


def grade(key: str, value: float | None) -> str | None:
    """'good' / 'mid' / 'bad' for one quality value, or None (no band / no value).

    Speed and cost are not graded here: see `grade_relative`."""
    band = THRESHOLDS.get(key)
    if band is None or value is None:
        return None
    good, bad, higher = band
    if higher:
        return "good" if value >= good else "bad" if value < bad else "mid"
    return "good" if value <= good else "bad" if value > bad else "mid"


def baseline_id(run_id: str) -> str:
    """The Run a Run is read against: Run-01 for the final evaluation, Dev-00 for tuning."""
    return "Run-01" if split_of(run_id) == "test" else "Dev-00"


def grade_relative(
    value: float | None, baseline: float | None, tol: float = RELATIVE_TOL
) -> str | None:
    """Lower is better. good: more than `tol` below the baseline, bad: `tol` or more above it,
    mid: about the same. None when a number is missing."""
    if value is None or baseline is None or baseline <= 0:
        return None
    if value <= baseline * (1 - tol):
        return "good"
    if value >= baseline * (1 + tol):
        return "bad"
    return "mid"


def legend_rows() -> list[dict]:
    """One row per column: where green ends and red begins, in words."""
    names = {key: name for name, key, _ in KEY_METRICS}
    names.update({key: name for name, key, _ in COLUMNS})
    rows = []
    for key, (good, bad, higher) in THRESHOLDS.items():
        rows.append(
            {
                "항목": names.get(key, key),
                "🟢 초록(좋음)": f"{good * 100:.0f}% {'이상' if higher else '이하'}",
                "🔴 빨강(부족)": f"{bad * 100:.0f}% {'미만' if higher else '초과'}",
                "🟡 노랑": "그 사이",
            }
        )
    pp = f"{RELATIVE_TOL * 100:.0f}%"
    for name in ("지연(초)", "비용(건당)"):
        rows.append(
            {
                "항목": f"{name} · 기준선 대비",
                "🟢 초록(좋음)": f"기준선보다 {pp} 넘게 빠름·저렴",
                "🔴 빨강(부족)": f"기준선보다 {pp} 넘게 느림·비쌈",
                "🟡 노랑": f"기준선과 ±{pp} 이내",
            }
        )
    return rows

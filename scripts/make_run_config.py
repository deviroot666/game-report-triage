"""Create configs/runs/<run>.yaml from a parent Run with exactly ONE variable group changed.

    python scripts/make_run_config.py Run-02 --parent Run-01 --set prompt_variant.fewshot=3
    python scripts/make_run_config.py Run-06 --parent Run-05 --set models.score=sonnet
    python scripts/make_run_config.py Run-0X --parent Run-0Y --set "models.*=sonnet"   # all steps

The one-variable rule (SPEC §8) is checked with core's own `change_groups`, so a config made here
passes `triage-eval run`. Paths must already exist in the parent (a typo like `fewshots` fails).
"""

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from triage_core.eval.runlog import RunConfigError, change_groups, check_one_variable  # noqa: E402

CONFIGS = ROOT / "configs" / "runs"


class MakeConfigError(ValueError):
    """The requested Run config cannot be made."""


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _apply(config: dict, path: str, raw_value: str) -> str:
    """Set one dotted path (existing keys only). Returns a short 'old -> new' note."""
    value = yaml.safe_load(raw_value)
    keys = path.split(".")
    node = config
    for key in keys[:-1]:
        if not isinstance(node, dict) or key not in node:
            raise MakeConfigError(f"unknown path {path!r}: no {key!r} in the parent config")
        node = node[key]
    last = keys[-1]
    if not isinstance(node, dict):
        raise MakeConfigError(f"unknown path {path!r}")
    if last == "*" and keys[0] == "models":
        old = dict(node)
        for step in node:
            node[step] = value
        return f"{old} -> all {value}"
    if last not in node:
        raise MakeConfigError(f"unknown path {path!r}: no {last!r} (known: {sorted(node)})")
    old, node[last] = node[last], value
    return f"{old} -> {value}"


def make(
    run_id: str,
    parent_id: str,
    sets: list[str],
    *,
    description: str | None = None,
    configs_dir: Path = CONFIGS,
    allow_multi: bool = False,
    force: bool = False,
) -> tuple[Path, dict]:
    """Write the new config and return (path, config)."""
    configs_dir = Path(configs_dir)
    target = configs_dir / f"{run_id}.yaml"
    if target.exists() and not force:
        raise MakeConfigError(f"{target.name} already exists (use --force to overwrite)")
    parent_path = configs_dir / f"{parent_id}.yaml"
    if not parent_path.is_file():
        raise MakeConfigError(f"parent config not found: {parent_path}")
    if not sets:
        raise MakeConfigError("nothing to change: give at least one --set path=value")

    parent = _load(parent_path)
    config = yaml.safe_load(yaml.safe_dump(parent))  # deep copy
    notes = []
    for item in sets:
        path, sep, raw = item.partition("=")
        if not sep:
            raise MakeConfigError(f"--set expects path=value, got {item!r}")
        notes.append(f"{path}: {_apply(config, path.strip(), raw.strip())}")

    config["run_id"] = run_id
    config["parent"] = parent_id
    try:
        groups = change_groups(parent, config)
        if not groups:
            raise MakeConfigError("the change leaves the config identical to the parent")
        check_one_variable(parent, {**config, "changed": None}, allow_multi=allow_multi)
    except RunConfigError as exc:
        raise MakeConfigError(str(exc)) from exc
    group = groups[0]
    config["changed"] = group.split(".", 1)[1] if group.startswith("prompt_variant.") else group
    config["description"] = description or "; ".join(notes)

    ordered = {
        k: config[k] for k in ("run_id", "parent", "changed", "description", *parent) if k in config
    }
    header = f"# {run_id}: parent {parent_id}, one variable group changed ({', '.join(groups)})\n"
    configs_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(
        header + yaml.safe_dump(ordered, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    return target, ordered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_id")
    parser.add_argument("--parent", required=True)
    parser.add_argument("--set", action="append", default=[], dest="sets", metavar="PATH=VALUE")
    parser.add_argument("--description")
    parser.add_argument("--allow-multi", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        path, config = make(
            args.run_id,
            args.parent,
            args.sets,
            description=args.description,
            allow_multi=args.allow_multi,
            force=args.force,
        )
    except MakeConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {path}")
    print(f"  parent: {config['parent']}   changed: {config['changed']}")
    print(f"  {config['description']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

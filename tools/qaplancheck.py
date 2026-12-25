#!/usr/bin/env python3
"""The browser checks run in four groups, side by side in CI; together they are the whole of ``npm run qa``.

Every ``qa:*`` script in package.json belongs to exactly one group, ``qa`` runs every group, and the
workflow's matrix lists the same groups.  REQUIRED names the checks the site relies on, so removing one
from package.json fails here.

Standard library only.
退出码(两字段约定):0 = 分组完整;1 = 意外错误;3 = 有检查缺失、重复或不在任何一组;4 = CI 没有照这几组跑。
失败时 stderr 打一行 qaplancheck: ok=0 code=<n> reason=<标识>。
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = """
poetry-library poetry-kunten-manuscript poetry-kunten-reader poetry-kunten-lines poetry-layout poetry-layers
poetry-kunten poetry-kunten-recovery poetry-kunten-multiline poetry-kunten-bands poetry-kunten-zoom
summer-translations html first-love voucher order-core shop pv-configurator pv-edition shop-locales
poetry-migration author-shop h10-print tuner browser a11y-functional editorial 404 about fonts wrap
published layout
""".split()
SCRIPTS = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["scripts"]
GROUP = re.compile(r"qa:group-(\d+)")


def checks(name: str) -> list[str]:
    """The checks a script runs, following ``npm run`` through groups."""
    called = re.findall(r"npm run (\S+)", SCRIPTS[name])
    return [check for step in called for check in checks(step)] if called else [name]


def plan_errors() -> list[str]:
    groups = {name: checks(name) for name in SCRIPTS if GROUP.fullmatch(name)}
    grouped = collections.Counter(check for group in groups.values() for check in group)
    errors = [f"{name} runs {count} times" for name, count in grouped.items() if count > 1]
    for name in ("qa", *groups):  # any other way of chaining could let a failure through
        if SCRIPTS[name] != " && ".join(f"npm run {step}" for step in re.findall(r"npm run (\S+)", SCRIPTS[name])):
            errors.append(f"{name} is not a plain chain of npm run steps")
    if collections.Counter(checks("qa")) != grouped:
        errors.append("npm run qa and the groups do not run the same checks")
    known = {name for name in SCRIPTS if name.startswith("qa:") and name not in groups}
    errors += [f"{name} is in no group" for name in sorted(known - set(grouped))]
    errors += [f"qa:{name} is gone" for name in REQUIRED if f"qa:{name}" not in grouped]
    return errors


def workflow_errors() -> list[str]:
    source = (ROOT / ".github/workflows/site-check.yml").read_text(encoding="utf-8")
    listed = re.search(r"^\s+group: \[([\d, ]+)\]$", source, re.M)
    wanted = sorted(GROUP.fullmatch(name)[1] for name in SCRIPTS if GROUP.fullmatch(name))
    if not listed or sorted(re.findall(r"\d+", listed[1])) != wanted:
        return [f"site-check.yml: the matrix does not list groups {', '.join(wanted)}"]
    if "run: npm run qa:group-${{ matrix.group }}" not in source:
        return ["site-check.yml: no step runs a group"]
    return []


def main() -> int:
    for code, reason, found in ((3, "plan", plan_errors()), (4, "workflow", workflow_errors())):
        if found:
            print("\n".join(found), file=sys.stderr)
            print(f"qaplancheck: ok=0 code={code} reason={reason}", file=sys.stderr)
            return code
    print(f"qaplancheck: {len(checks('qa'))} checks, each in one of the groups CI runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

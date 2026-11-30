"""Group gates: integrity and statistics of group (pair) runs. Spec: design/multi-symbol.md >
Gates/tools; research-runner.md > Group runs > Group gates.

    python -m backtester.tools.group_gates <group run folder | group research folder> [--sources default]

Writes `gates.json`. Integrity checks (each a list of failures, empty = pass) run on the group rows and
their legs; statistics use the group rows and the group daily MTM series only, never legs as
independent observations. The research gates as a whole are never labelled passed: the group-aware
diagnostics are unavailable (research.json).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from math import isclose
from pathlib import Path

import numpy as np

from backtester.analytics.bootstrap import block_bootstrap
from backtester.analytics.daily import daily_group_net_r_mtm
from backtester.analytics.records import read_trades
from backtester.data.sources import DEFAULT_SOURCES, SymbolSources
from backtester.tools.alternating_path_gates import BLOCK, RESAMPLES, SEED, STRESSES, net

TOL = 1e-9
PARTIAL = "partial (group diagnostics unavailable: see research.json)"
COSTS = ("spread_r", "commission_r", "swap_r", "funding_r")


def _csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _same(a, b) -> bool:
    return isclose(a, b, rel_tol=TOL, abs_tol=TOL)


def _end(run) -> datetime:
    text = str(run["end"])
    if len(text) == 10:
        return datetime.combine(date.fromisoformat(text) + timedelta(days=1), time(), UTC)
    return datetime.fromisoformat(text)


def _residual(folder: Path, end: datetime):
    """(report, failures); only a malformed unresolved.json fails."""
    try:
        items = json.loads((folder / "unresolved.json").read_text(encoding="utf-8"))
        legs = [
            {
                "group_id": g["group_id"], "symbol": leg["symbol"],
                "stale_hours": (end - datetime.fromisoformat(leg["mark_time"])).total_seconds() / 3600,
            }
            for g in items for leg in g["open_legs"]
        ]
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {"unresolved_groups": None, "open_legs": []}, [f"unresolved.json: {error!r}"]
    return {"unresolved_groups": len(items), "open_legs": legs}, []


def check_run(folder, sources: SymbolSources | None = None) -> dict:
    """Integrity checks + statistics of one group run folder (no file is written)."""
    folder = Path(folder)
    groups, legs = _csv(folder / "trades.csv"), _csv(folder / "group_legs.csv")
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    run, values = settings["run"], settings["values"]
    by_group = defaultdict(list)
    for r in legs:
        by_group[r["group_id"]].append(r)
    closed = {}
    for g in groups:
        closed[re.search(r"group_id=([^;]+)", g["reason"]).group(1)] = g
    checks = {name: [] for name in (
        "legs_match", "weights_risk", "reconciliation", "joint_fills", "unresolved", "missing_marks"
    )}  # fmt: skip

    for gid in by_group.keys() - closed.keys():
        checks["legs_match"].append(f"{gid}: legs without a closed group")
    bad = set()
    for gid, g in closed.items():
        want, got = sorted(g["symbol"].split("/")), sorted(r["symbol"] for r in by_group[gid])
        if want != got:
            bad.add(gid)
            checks["legs_match"].append(f"{gid}: legs {got}, expected {want}")
    good = [gid for gid in closed if gid not in bad]  # b, c, d need a complete leg set

    exposure = []
    for gid in good:
        rows, g = by_group[gid], closed[gid]
        weights, d_all = [float(r["weight"]) for r in rows], [float(r["D"]) for r in rows]
        if any(w <= 0 for w in weights) or not _same(sum(weights), 1) or any(d <= 0 for d in d_all):
            checks["weights_risk"].append(f"{gid}: weights {weights} (sum 1, all > 0) or D {d_all}")
        for r, w in zip(rows, weights, strict=True):
            risk = abs(float(r["quantity"])) * values[r["symbol"]] * float(r["stop_distance"])
            if float(r["D"]) > 0 and not _same(w, risk / float(r["D"])):
                checks["weights_risk"].append(f"{gid} {r['symbol']}: weight {w} != {risk / float(r['D'])}")
        for column in ("r_gross", "r_net", *COSTS):
            leg_column = {"r_gross": "gross_r", "r_net": "net_r"}.get(column, column)
            total = sum(float(r[leg_column]) for r in rows)
            if not _same(total, float(g[column])):
                checks["reconciliation"].append(f"{gid}: legs {column} {total} != group {g[column]}")
        entries = {r["entry_time"] for r in rows}
        if len(entries) != 1:
            checks["joint_fills"].append(f"{gid}: entry times {sorted(entries)}")
        entry = min(datetime.fromisoformat(t) for t in entries)
        exits = [(datetime.fromisoformat(r["exit_time"]), r["exit_reason"]) for r in rows]
        if any(t < entry for t, _ in exits):
            checks["joint_fills"].append(f"{gid}: exit before entry")
        stops = [t for t, why in exits if why != "signal"]
        if stops and any(t < min(stops) for t, why in exits if why == "signal"):
            checks["joint_fills"].append(f"{gid}: signal exit before the earliest stop")
        signed = [
            (1 if r["direction"] == "long" else -1) * abs(float(r["quantity"]))
            * values[r["symbol"]] * float(r["entry_fill"]) for r in rows
        ]  # fmt: skip
        exposure.append({
            "group_id": gid, "net_notional": sum(signed), "gross_notional": sum(map(abs, signed)),
        })  # fmt: skip

    end = _end(run)
    residual, checks["unresolved"] = _residual(folder, end)
    series = None
    if sources is None:
        sources = SymbolSources(
            {s: Path(d) for s, d in run["cache_dirs"].items()},
            {s: Path(d) for s, d in run.get("preferred_dirs", {}).items()},
            {s: Path(d) for s, d in run.get("fallback_dirs", {}).items()},
        )
    try:
        series = daily_group_net_r_mtm(
            folder, date.fromisoformat(str(run["start"])[:10]),
            date.fromisoformat(str(run["end"])[:10]), sources,
        )  # fmt: skip
    except ValueError as error:
        checks["missing_marks"].append(str(error))
    return {
        "integrity": "fail" if any(checks.values()) else "pass", "checks": checks,
        "residual": residual, "hedge_exposure": exposure,
        "statistics": statistics(read_trades(folder), series), "research_gates": PARTIAL,
    }  # fmt: skip


def statistics(trades, series) -> dict:
    """Net R under the cost stresses of the group rows; bootstrap of the daily MTM series."""
    out = {"groups": len(trades), "net_r": {s or "normal": net(trades, s) for s in STRESSES}}
    if series is not None and len(series):
        out["bootstrap"] = block_bootstrap(np.asarray(series), BLOCK, RESAMPLES, SEED) | {
            "days": len(series), "block_days": BLOCK, "resamples": RESAMPLES, "seed": SEED,
        }  # fmt: skip
    return out


def check_research(folder, sources: SymbolSources | None = None) -> dict:
    """One entry per variant of a group research folder; writes gates.json there."""
    folder = Path(folder)
    variants = {
        d.name: check_run(d, sources)
        for d in sorted((folder / "variants").iterdir()) if (d / "group_legs.csv").is_file()
    }  # fmt: skip
    report = {
        "integrity": "pass" if all(v["integrity"] == "pass" for v in variants.values()) else "fail",
        "research_gates": PARTIAL, "variants": variants,
    }  # fmt: skip
    (folder / "gates.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("folder", type=Path)
    p.add_argument("--sources", choices=["default"], help="read marks from the default sources")
    args = p.parse_args(argv)
    sources = DEFAULT_SOURCES if args.sources == "default" else None
    if (args.folder / "variants").is_dir():
        report = check_research(args.folder, sources)
        entries = report["variants"]
    else:
        report = check_run(args.folder, sources)
        (args.folder / "gates.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        entries = {args.folder.name: report}
    print(f"{'run':<12} {'integrity':<9} {'groups':>6} {'net R':>8} {'all x2':>8} {'boot 2.5%':>10}")
    for name, e in entries.items():
        s = e["statistics"]
        low = s.get("bootstrap", {}).get("lower_2_5")
        print(f"{name:<12} {e['integrity']:<9} {s['groups']:>6} {s['net_r']['normal']:>8.2f} "
              f"{s['net_r']['all']:>8.2f} {'n/a' if low is None else f'{low:>10.4f}'}")  # fmt: skip
        for check, failures in e["checks"].items():
            if failures:
                print(f"  FAIL {check}: {failures[0]}" + (f" (+{len(failures) - 1})" if len(failures) > 1 else ""))
    print(f"integrity: {report['integrity']}; research gates: {PARTIAL}")
    return 0 if report["integrity"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Run a group (pair) strategy and print its summary. Spec: design/multi-symbol.md > B.

    python -m backtester.run_group <strategy> --start 2026-09-01 --end 2026-09-30

The strategies are `GROUP_REGISTRY` (strategy/registry.py); settings are the spec defaults.
Results go to `results/<run-id>/` (see group_runner.py) and one line to the trial log.
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from backtester.analytics.records import read_trades
from backtester.analytics.trial_log import append, make_record, settings_dict
from backtester.data.sources import DEFAULT_SOURCES, SymbolSources
from backtester.group_runner import run_group, write_group_results
from backtester.runner import RESULTS_DIR, NoDataError
from backtester.strategy import registry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backtester.run_group", description=__doc__)
    parser.add_argument("strategy", help="a group strategy (GROUP_REGISTRY)")
    parser.add_argument("--start", type=date.fromisoformat, required=True, help="first UTC day")
    parser.add_argument("--end", type=date.fromisoformat, required=True, help="last UTC day")
    parser.add_argument("--out", type=Path, default=RESULTS_DIR, help="results folder")
    parser.add_argument("--cache-dir", type=Path, default=None, help="read every symbol here")
    parser.add_argument("--family", default=None, help="trial-log family (default: the strategy)")
    args = parser.parse_args(argv)

    if not registry.GROUP_REGISTRY:
        parser.error("no group strategy is registered")
    if args.strategy not in registry.GROUP_REGISTRY:
        parser.error(
            f"unknown group strategy {args.strategy!r} "
            f"(known: {', '.join(registry.GROUP_REGISTRY)})"
        )
    config = registry.group_default_config(args.strategy)
    strategy = registry.make_group_strategy(config)
    symbols = tuple(dict.fromkeys((*strategy.legs, *(r.symbol for r in strategy.references))))
    sources = SymbolSources.single(args.cache_dir, symbols) if args.cache_dir else DEFAULT_SOURCES
    try:
        result = run_group(strategy, args.start, args.end, sources)
    except NoDataError as e:
        parser.error(str(e))
    folder = write_group_results(
        result, args.out, None, settings={"strategy_config": settings_dict(config)}
    )
    closed = result.closed
    gross = sum(g.r_gross for g in closed)
    net = sum(g.r_net for g in closed)
    wins = sum(g.r_net > 0 for g in closed)
    win = f"{wins / len(closed):.1%}" if closed else "-"
    print(
        f"groups closed {len(closed)}, unresolved {len(result.unresolved)}, "
        f"rejected {len(result.rejected)}"
    )
    print(f"net R gross {gross:+.2f}, net R net {net:+.2f}, win rate {win}")
    print(f"\nresults: {folder}")
    source = "histdata" if args.cache_dir is None else str(args.cache_dir)
    append(make_record(
        args.family or args.strategy, args.strategy, config, strategy.legs, args.start,
        args.end, source, read_trades(folder),
    ))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

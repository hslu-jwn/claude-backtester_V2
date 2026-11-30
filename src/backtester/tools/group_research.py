"""Research runner for group (pair) strategies. Spec: research-runner.md > Group runs > Group grids.

`research.run_research` hands a grid whose strategy is in `GROUP_REGISTRY` to `run_group_research`
(same lock, same `results/research/<id>/` layout, `research.json` with "mode": "group"). Every
variant runs once over the development period only (`group_runner.run_group`), one trial-log line
per variant (one row per group, never per leg), ranked by group net R. The diagnostics that are not
group-aware are listed under "unavailable" in research.json and report.md, never computed on
flattened legs.
"""

from __future__ import annotations

import csv
import shutil
from datetime import timedelta

from backtester.analytics.daily import daily_net_r_mtm, read_group_legs
from backtester.analytics.deflated_sharpe import trade_stats
from backtester.analytics.records import read_trades
from backtester.analytics.scorecard import ScorecardConfig, scorecard
from backtester.analytics.trial_log import TRIALS_FILE, settings_dict, submission_identity
from backtester.analytics.trial_log import now_iso as _now
from backtester.group_runner import run_group, write_group_results
from backtester.strategy.registry import make_group_strategy
from backtester.tools import research, research_series
from backtester.tools.research import (
    SCORECARD_FILE,
    SOURCE_DEV,
    SOURCE_RETEST,
    SOURCE_TEST,
    TEST_COLUMNS,
    VARIANT_COLUMNS,
    ResearchError,
)
from backtester.tools.research_grid import swept_params, variant_settings

UNAVAILABLE = {
    "monkeys": "matched-null runs replay one symbol's price path; not group-aware",
    "entry_screen": "random-entry screening is per symbol; not group-aware",
    "significance": "uses single-symbol price paths and per-trade observations",
    "sensitivity": "re-runs the per-symbol runner",
    "walk_forward": "per-symbol runner; group folds not built",
    "news": "news calendars are per traded symbol",
    "profile": "strategy profile reads single-symbol price paths",
    "skill_bounds": "trend-explained check needs one symbol's price path",
    "drawdown_bounds": "needs per-symbol trades and prices",
    "bayes": "built on the per-symbol significance output",
}


def _group_series(spec, overrides, folder, start, end, sources, trials, source, trades=None, note=""):
    """daily.csv (booked + group MTM from the legs) and the trial line; resumable."""
    legs_mtm = lambda _t, s, e, src: daily_net_r_mtm(read_group_legs(folder), s, e, src)
    with submission_identity(research._trial_submission(spec, source)):
        research_series.ensure(
            folder, start, end, sources, trials,
            (spec.name, spec.strategy,
             {"strategy": spec.strategy, "base": spec.base, "set": overrides},
             spec.symbols, source),
            trades=trades, reader=read_trades, note=note, mtm=legs_mtm,
        )  # fmt: skip


def _score(spec, variant, vdir, start, end, sc_cfg, trials, sources, *, fresh) -> dict:
    trades = read_trades(vdir)
    _group_series(
        spec, variant.overrides, vdir, start, end, sources, trials, SOURCE_DEV,
        trades=trades if fresh else None,
    )
    with (vdir / "daily.csv").open(encoding="utf-8", newline="") as f:
        mtm = [float(r["net_r_mtm"]) for r in csv.DictReader(f)]
    data = {
        "id": variant.id, "name": variant.name, "overrides": variant.overrides,
        "scorecard": scorecard(trades, sc_cfg, start, end),
        "day_sharpe": trade_stats(mtm).sharpe,
    }  # fmt: skip
    research._dump(vdir / SCORECARD_FILE, data)  # written last: it marks the variant finished
    return data


def run_group_research(
    spec, variants, size, sampled, rid, folder, cfg, results_dir, *, retest, dev_only, sources, log
) -> dict:
    configs = {v.id: variant_settings(spec, v) for v in variants}
    refs = [r.symbol for c in configs.values() for r in make_group_strategy(c).references]
    spans = [research.cached_span([s], sources) for s in dict.fromkeys((*spec.symbols, *refs))]
    first, last = max(a for a, _ in spans), min(b for _, b in spans)  # joint span
    dev_end = min(cfg.cutoff - timedelta(days=1), last)
    if first > dev_end:
        raise ResearchError(
            f"no joint development data before {cfg.cutoff} for {', '.join(spec.symbols)}"
        )
    sc_cfg = ScorecardConfig(min_trades=spec.min_trades)
    previous = research._read_json(folder / "research.json") or {}
    test_info = previous.get("test") or {"status": "not_run", "run": 0, "retests": 0}
    free = swept_params(spec)
    info = {
        "id": rid, "name": spec.name, "mode": "group", "grid_file": str(spec.path), "version": 1,
        "created": previous.get("created", _now()), "updated": _now(), "status": "running",
        "strategy": spec.strategy, "idea": spec.idea, "symbols": list(spec.symbols),
        "references": list(dict.fromkeys(refs)), "base": spec.base, "grid": spec.grid,
        "grid_size": size, "variants": len(variants), "sampled": sampled, "seed": spec.seed,
        "min_trades": spec.min_trades, "max_variants": spec.max_variants,
        "periods": {
            "cutoff": cfg.cutoff.isoformat(),
            "development": {"start": first.isoformat(), "end": dev_end.isoformat()},
            "test": {"start": cfg.cutoff.isoformat(), "end": last.isoformat()},
        },
        "ranked": 0, "chosen": previous.get("chosen"), "test": test_info,
        "swept_params": free, "free_params": len(free), "max_free_params": cfg.max_free_params,
        "live_expectation_range": cfg.live_expectation_range, "unavailable": UNAVAILABLE,
        "flags": ["group_diagnostics_unavailable"]
        + (["too_many_parameters"] if len(free) > cfg.max_free_params else []),
    }  # fmt: skip
    info.update(research._code_version())
    if spec.submission is not None:
        info["submission"] = spec.submission
        info["dataset"] = research.dataset_version(
            (*spec.symbols, *info["references"]), first, last, sources
        )
    research._dump(folder / "research.json", info)
    log(
        f"research {rid}: group {spec.strategy} {','.join(spec.symbols)}, {len(variants)} "
        f"variants, development {first}..{dev_end}"
    )

    trials = results_dir / TRIALS_FILE
    done = {}
    for variant in variants:
        vdir = folder / "variants" / variant.id
        data = research._finished_variant(vdir)
        if data is not None and "day_sharpe" in data:
            _group_series(spec, variant.overrides, vdir, first, dev_end, sources, trials, SOURCE_DEV)
            card = data["scorecard"]
            log(f"{variant.id} {variant.name}: {card['trades']} groups, net {card['net_r']:+.1f} R "
                "(done before)")  # fmt: skip
        else:
            shutil.rmtree(vdir, ignore_errors=True)
            result = run_group(make_group_strategy(configs[variant.id]), first, dev_end, sources)
            write_group_results(
                result, folder / "variants", variant.id,
                {"strategy_config": settings_dict(configs[variant.id]), "set": variant.overrides},
            )
            data = _score(spec, variant, vdir, first, dev_end, sc_cfg, trials, sources, fresh=True)
            card = data["scorecard"]
            log(f"{variant.id} {variant.name}: {card['trades']} groups, net {card['net_r']:+.1f} R")
        done[variant.id] = data
    rows = [research._variant_row(spec, done[v.id], sc_cfg) for v in variants]
    if len(free) > cfg.max_free_params:
        for row in rows:
            row["flags"] = ";".join(filter(None, [row["flags"], "too_many_parameters"]))
    if spec.grids:
        for row, variant in zip(rows, variants, strict=True):
            row["family"] = variant.family
    rows = research._rank(rows, spec.min_trades)
    ranked = [r for r in rows if r["rank"] is not None]
    info["ranked"] = len(ranked)
    columns = [*VARIANT_COLUMNS, *research._set_columns(spec)]
    research._write_csv(folder / "variants.csv", columns, rows)

    def finish(status, message, chosen):
        info.update(status=status, chosen=chosen, test=test_info, updated=_now())
        research._dump(folder / "research.json", info)
        research._write_report(folder, info, rows, research._test_rows(folder))
        with (folder / "report.md").open("a", encoding="utf-8") as f:
            f.write("\n## Unavailable for group results\n\n")
            f.writelines(f"- {name}: {why}\n" for name, why in UNAVAILABLE.items())
        return {
            "status": status, "message": message, "id": rid, "folder": folder,
            "variants": len(variants), "ranked": len(ranked), "chosen": chosen, "test": test_info,
        }  # fmt: skip

    if not ranked:
        message = (
            f"no variant has at least {spec.min_trades} development groups; no test run. "
            "Lower min_trades in the grid file or widen the grid."
        )
        test_info.update(status="skipped", reason=message)
        return finish("no_test", message, None)

    best = ranked[0]
    skip = None
    if not dev_only and not research._test_authorized(spec.submission, results_dir):
        skip = f"test skipped: no user authorization for {research._submission_stem(spec.submission)}"
        log(skip)
        info["test_skip"] = skip
        dev_only = True
    if dev_only:
        test_info.setdefault("status", "not_run")
    elif test_info.get("status") == "done" and not retest:
        message = (
            f"the test of this grid was run on {test_info.get('ran_at')} (variant "
            f"{test_info.get('variant')}); a second test is only allowed with --retest"
        )
        return finish("refused", message, previous.get("chosen"))
    chosen = {
        "id": best["variant_id"], "name": best["variant"], "overrides": best["overrides"],
        "preset": "none (group run)", "dev_run": f"research/{rid}/variants/{best['variant_id']}",
        "dev_trades": best["trades"], "dev_net_r": best["net_r"],
    }  # fmt: skip
    if dev_only:
        return finish("dev_only", skip or "development done; the test run was not started", chosen)
    if cfg.cutoff > last:
        message = f"no cached data from {cfg.cutoff} on: no test run"
        test_info.update(status="skipped", reason=message)
        return finish("no_test", message, chosen)

    log(f"test: {best['variant_id']} {best['variant']} on {cfg.cutoff}..{last}")
    config = configs[best["variant_id"]]
    result = run_group(make_group_strategy(config), cfg.cutoff, last, sources)
    number = research._holdout_number(spec, test_info, trials)
    run_folder = f"research/{rid}/tests/t{number}"
    tdir = write_group_results(
        result, folder / "tests", f"t{number}",
        {"strategy_config": settings_dict(config), "set": best["overrides"]},
    )
    row = research._test_row(
        spec, chosen | {"variant_id": best["variant_id"], "variant": best["variant"]},
        read_trades(tdir), None, cfg.cutoff, last, number, run_folder, rows, sc_cfg,
    )  # fmt: skip
    if spec.grids:
        row["family"] = next(v.family for v in variants if v.id == best["variant_id"])
    research._write_csv(
        folder / "test.csv", [*TEST_COLUMNS, *research._set_columns(spec)],
        [*research._test_rows(folder), row],
    )  # fmt: skip
    test_info.clear()
    test_info.update(
        status="done", run=number, retests=number - 1, ran_at=_now(), variant=best["variant_id"],
        start=cfg.cutoff.isoformat(), end=last.isoformat(), run_folder=run_folder,
        trades=row["trades"], net_r=row["net_r"], t_stat=row["t_stat"],
        deflated_sharpe=row["deflated_sharpe"], verdict=row["verdict"],
        verdict_label=row["verdict_label"], verdict_reason=row["verdict_reason"],
        n_variants=row["n_variants"], flags=row["flags"].split(";") if row["flags"] else [],
    )  # fmt: skip
    research._dump(folder / "research.json", {**info, "chosen": chosen, "test": test_info})
    _group_series(
        spec, best["overrides"], tdir, cfg.cutoff, last, sources, trials,
        f"{SOURCE_RETEST}-{number - 1}" if number > 1 else SOURCE_TEST,
        trades=read_trades(tdir), note=f"test {number} of grid {rid}",
    )  # fmt: skip
    log(f"test result: {row['trades']} groups, net {row['net_r']:+.1f} R, verdict {row['verdict']}")
    return finish("done", "development and test done", chosen)


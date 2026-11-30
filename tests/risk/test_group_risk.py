"""2b-5: risk consumers see one row per closed group; prop limits use the combined floating P/L.

Spec: docs/design/multi-symbol.md > B; docs/risk-management.md > Group (pair) trades.
"""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

for sub in ("", "analytics"):  # reuse the group-run and group-daily fixtures
    sys.path.insert(0, str(Path(__file__).parents[1] / sub))
from test_group_daily import MON, TUE, folder_with, leg, srcs
from test_group_runner import DAY, Toy, costs, sources  # noqa: F401

from backtester import group_runner
from backtester.analytics.daily import daily_group_net_r_mtm
from backtester.analytics.records import read_trades
from backtester.risk import monte_carlo as mc
from backtester.risk.monte_carlo import MonteCarloConfig
from backtester.risk.prop_rules import GuardConfig, evaluate


@pytest.fixture
def folder(sources, tmp_path):  # noqa: F811
    result = group_runner.run_group(Toy(), DAY, DAY + timedelta(days=1), sources, costs(),
                                    values=(1, 1))
    assert len(result.closed) == 2
    return group_runner.write_group_results(result, tmp_path / "out", "r", {})


def test_trade_level_consumers_see_one_row_per_group_not_legs(folder):
    trades = read_trades(folder)
    assert len(trades) == 2  # group_legs.csv has 4 leg rows; they are never trades
    assert all(t.symbol == "A/B" and t.risk_weight == 1.0 for t in trades)  # no weight twice
    days = mc.build_days(trades, DAY, DAY + timedelta(days=1))
    assert [len(d.events) for d in days] == [2, 2]  # one entry + one exit per group
    assert [d.weights for d in days] == [(1.0, 1.0)] * 2
    assert [float(d.r[0]) for d in days] == pytest.approx([t.r_net for t in trades])


def test_reshuffle_moves_a_group_as_one_unit(folder):
    trades = read_trades(folder)
    days = mc.build_days(trades, DAY, DAY + timedelta(days=1))
    cfg = MonteCarloConfig(runs=20, seed=3)
    for order in mc.reshuffle_orders(len(days), cfg):
        seq = mc._run_sequence(days, order)
        # a day is a unit: its single group R appears once, 1 R-entry per day, nothing split
        assert list(seq.counts) == [1, 1]
        assert sorted(seq.r) == pytest.approx(sorted(t.r_net for t in trades))
    assert mc.run_monte_carlo(trades, DAY, DAY + timedelta(days=1), cfg)["days"] == 2


def test_group_floating_loss_triggers_daily_stop_when_neither_leg_alone_does():
    # risk 1 % of 100k = 1000, weights 1/2 each. Legs at -2.4R and -1.6R (group R of the
    # weighted legs): -1.2R and -0.8R -> -1200 and -800 alone (-1.2 %, -0.8 %), together -2000.
    balance, risk_money = 100_000.0, 1_000.0
    legs_r, weights = (-2.4, -1.6), (0.5, 0.5)
    group_r = sum(r * w for r, w in zip(legs_r, weights))
    assert group_r == pytest.approx(-2.0)
    cfg = GuardConfig()
    for r, w in zip(legs_r, weights):
        assert not evaluate(cfg, balance, balance + r * w * risk_money).stop_trading
    status = evaluate(cfg, balance, balance + group_r * risk_money)
    assert status.stop_trading and not status.breach
    assert status.day_pl_percent == pytest.approx(-2.0)
    assert "daily stop" in status.reason


def test_group_daily_mtm_feeds_prop_guard(tmp_path):
    t0, t1 = datetime(2026, 1, 5, 10, tzinfo=UTC), datetime(2026, 1, 6, 10, tzinfo=UTC)
    # A long 100 d=2 w=.5 -> (P-100)/4; B short 50 d=1 w=.5 -> (50-P)/2; Mon cut = 22:59 close.
    s = srcs(tmp_path, {"A": {MON: [("10:00", 100), ("22:59", 94)]},
                        "B": {MON: [("10:00", 50), ("22:59", 51.2)]}})
    rows = [leg("A", "long", 100, 100, 2, .5, t0, t1, 0),
            leg("B", "short", 50, 50, 1, .5, t0, t1, 0, leg_id=1)]
    series = daily_group_net_r_mtm(folder_with(tmp_path, rows), MON, TUE, s)
    assert isinstance(series, np.ndarray)
    # A: (94-100)/4 = -1.5; B: (50-51.2)/2 = -0.6 -> -2.1 R; alone -1.5 / -0.6 (both < 2 %).
    assert series[0] == pytest.approx(-2.1)
    status = evaluate(GuardConfig(), 100_000, 100_000 + series[0] * 1_000)
    assert status.stop_trading and status.day_pl_percent == pytest.approx(-2.1)

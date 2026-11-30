"""Gold/silver ratio engine check. Spec: strategy-gold_silver_ratio.md > Engine check (2026-11-30).

Hand-built candles: per weekday one M1 candle per leg closing at 21:00 UTC (the daily close)
and one opening at 21:00 (the fill candle); silver stays at 20, so the gold price is 20 x the
ratio. Flat candles never touch a stop.
"""

import math
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from m1_frames import m1

from backtester.core.models import Candle, Direction, Timeframe
from backtester.core.series import CandleSeries
from backtester.data.cache import cache_path
from backtester.data.sources import SymbolSources
from backtester.engine.costs import CostConfig
from backtester.engine.group_backtest import run_group_backtest
from backtester.group_runner import run_group
from backtester.strategy import registry
from backtester.strategy.gold_silver_ratio.config import GoldSilverRatioConfig
from backtester.strategy.gold_silver_ratio.strategy import GoldSilverRatio

FIRST = date(2026, 1, 5)  # a Monday
BASE = [50, 52] * 5  # ten closes, mean 51, inside +-2 sd
CFG = GoldSilverRatioConfig(lookback=10, atr_period=3, max_hold_days=20)


def weekdays(n, first=FIRST):
    out, d = [], first
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def utc(day, hh=0, mm=0):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=UTC)


class Rec(GoldSilverRatio):
    """Records every intent and every exit request."""

    def __init__(self, config):
        super().__init__(config)
        self.orders, self.exits = [], []

    def on_group_candle(self, now, market):
        orders = super().on_group_candle(now, market)
        self.orders += orders
        return orders

    def group_exits(self, now, market, open_groups):
        ids = super().group_exits(now, market, open_groups)
        self.exits += [(now, i) for i in ids]
        return ids


def inputs(ratios, missing=(), big_d1=(), xag=20.0, half=(500.0, 5.0), silver_at=None):  # wide stops by default
    days = weekdays(len(ratios))
    out = {}
    for sym in ("XAUUSD", "XAGUSD"):
        m, d1 = [], []
        base = 1000.0 if sym == "XAUUSD" else xag
        wide = half[0] if sym == "XAUUSD" else half[1]
        for k, day in enumerate([days[0] - timedelta(days=1), *days]):
            width = 1000.0 if (k - 1) in big_d1 else wide
            d1.append(Candle(utc(day), base, base + width, base - width, base))
        for k, day in enumerate(days):
            if sym == "XAGUSD" and k in missing:
                continue
            p = ratios[k] * xag if sym == "XAUUSD" else xag
            times = ((12, 0), (20, 59), (21, 0))
            if sym == "XAGUSD" and k in (silver_at or {}):  # this day: only these candles, at this price
                times, p = silver_at[k]
            for hh, mm in times:  # noon: a callback between two evaluations
                m.append(Candle(utc(day, hh, mm), p, p, p, p))
        out[sym] = (CandleSeries(sym, Timeframe.M1, m), CandleSeries(sym, Timeframe.D1, d1))
    return out


def run(ratios, config=CFG, **kw):
    strategy = Rec(config)
    result = run_group_backtest(strategy, inputs(ratios, **kw), CostConfig())
    return strategy, result


def test_no_signal_before_lookback_plus_one_closes():
    early, _ = run([*BASE[:9], 60])  # tenth aligned close: only 9 prior
    on_time, _ = run([*BASE, 60])  # eleventh close, ten prior
    assert early.orders == [] and len(on_time.orders) == 1


@pytest.mark.parametrize(("spike", "gold", "silver"), [
    (60, Direction.BEARISH, Direction.BULLISH),  # gold rich: short XAU / long XAG
    (42, Direction.BULLISH, Direction.BEARISH),
])
def test_direction_and_equal_notional(spike, gold, silver):
    s, _ = run([*BASE, spike])
    order, = s.orders
    xau, xag = order.legs
    assert (xau.symbol, xau.direction, xag.symbol, xag.direction) == (
        "XAUUSD", gold, "XAGUSD", silver)
    assert order.intent_time == utc(weekdays(11)[-1], 21)
    assert xau.quantity == pytest.approx(1 / (20 * spike))
    assert xag.quantity == pytest.approx(1 / 20)
    assert xau.quantity * 20 * spike == pytest.approx(xag.quantity * 20)  # equal gross USD


def test_stop_is_atr_multiple_of_closed_d1_bars_only():
    # Every closed D1 bar has true range 2 (gold) / 1 (silver); the signal day's own bar is
    # huge but not yet closed at 21:00, so it must not enter the ATR.
    s, _ = run([*BASE, 60], big_d1={10}, half=(1.0, 0.5))
    xau, xag = s.orders[0].legs
    assert xau.stop_distance == pytest.approx(1.5 * 2)
    assert xag.stop_distance == pytest.approx(1.5 * 1)


def test_cross_fires_once_and_one_pair_at_a_time():
    # idx 12 crosses +2 sd again (z 2.66, previous 0.03) while the first pair is still open
    s, r = run([*BASE, 60, 52, 60, 52])
    assert len(s.orders) == 1 and not r.rejected and not r.closed


def test_mean_cross_exit_at_the_right_close():
    days = weekdays(14)
    s, r = run([*BASE, 60, 55, 50, 50])  # entry day 10; 55 still above mean 51; 50 crosses
    assert [t for t, _ in s.exits] == [utc(days[12], 21)]
    fills = r.fills[s.orders[0].group_id]
    assert fills[0].entry_time == utc(days[10], 21) and fills[0].exit_time == utc(days[12], 21)


def test_stop_closes_the_group_without_an_exit_request_and_frees_the_slot():
    # Gold is short from 1200; 62 x 20 = 1240 breaks the 3-point stop. The engine closes both
    # legs; the strategy asks for no exit and may signal again from the next aligned close.
    s, r = run([*BASE, 60, 62, 52, 66], half=(1.0, 0.5))
    assert len(r.closed) >= 1 and r.closed[0].group_id == s.orders[0].group_id
    assert s.exits == [] and len(s.orders) == 2  # idx 13 crosses +2 sd again after the stop


def test_timeout_exit_after_max_hold_closes():
    days = weekdays(15)
    s, r = run([*BASE, 60, 60, 60, 60, 60], config=replace(CFG, max_hold_days=3))
    assert [t for t, _ in s.exits] == [utc(days[13], 21)]  # entry close 10 + 3 aligned closes
    assert len(r.closed) == 1


def test_missing_leg_date_is_not_aligned():
    short, _ = run([*BASE, 60], missing={3})  # 11 days, one unaligned: ten closes only
    longer, _ = run([*BASE, 52, 60], missing={3})
    assert short.orders == [] and len(longer.orders) == 1


def test_leg_without_a_candle_at_the_cutoff_uses_its_last_earlier_close():
    # Silver's last candle of the signal day closes 20:58 at 25 (no 20:59 / 21:00 candle): the
    # date is still aligned and silver's daily close is 25, so gold (1200) is cheap, not rich.
    s, _ = run([*BASE, 60], silver_at={10: (((20, 57),), 25.0)})
    order, = s.orders
    assert order.legs[0].direction is Direction.BULLISH
    assert order.legs[1].quantity == pytest.approx(1 / 25)
    assert order.intent_time == utc(weekdays(11)[-1], 21)  # first union close at or after 21:00


def test_leg_with_no_close_by_the_cutoff_skips_the_date():
    late = {3: (((21, 30),), 20.0)}  # silver's only candle that day closes 21:31
    short, _ = run([*BASE, 60], silver_at=late)
    longer, _ = run([*BASE, 52, 60], silver_at=late)
    assert short.orders == [] and len(longer.orders) == 1


def test_appending_future_candles_changes_nothing_earlier():
    rng = np.random.default_rng(7)
    ratios = list(50 * np.exp(0.03 * rng.standard_normal(90)))
    cut = 60
    short, _ = run(ratios[:cut])
    full, _ = run(ratios[:cut] + list(50 * np.exp(0.5 * rng.standard_normal(30))))
    n = len(short.orders)
    assert n and short.orders == full.orders[:n]
    last = utc(weekdays(cut)[-1], 22)  # after the last short-run event
    assert short.exits == [e for e in full.exits if e[0] <= last]


def screen_trades(s, cfg):
    """Port of research/screens/2026-11-12_pairs_screen.py: (entry i, exit j, side)."""
    out, i, n = [], cfg.lookback, len(s)
    while i < n:
        hist = s[i - cfg.lookback:i]
        m, sd = hist.mean(), hist.std(ddof=1)
        z, zp = (s[i] - m) / sd, (s[i - 1] - m) / sd
        side = -1 if (z > cfg.z_thresh and zp <= cfg.z_thresh) else (
            1 if (z < -cfg.z_thresh and zp >= -cfg.z_thresh) else 0)
        if not side:
            i += 1
            continue
        j = i + 1
        while j < n and j - i < cfg.max_hold_days and np.sign(s[j] - m) == np.sign(s[i] - m):
            j += 1
        out.append((i, j, side))
        i = j + 1
    return out


def test_reproduces_the_screen_entries_and_exits():
    cfg = replace(CFG, max_hold_days=6)
    s = 0.03 * np.random.default_rng(3).standard_normal(260)
    days = weekdays(len(s))
    strategy, result = run(list(50 * np.exp(s)), config=cfg)
    expected = [t for t in screen_trades(s, cfg) if t[1] < len(s) - 1]
    assert len(expected) >= 4
    got = [(f[0].entry_time, f[0].exit_time)
           for f in (result.fills[c.group_id] for c in result.closed)]
    assert got[:len(expected)] == [(utc(days[i], 21), utc(days[j], 21)) for i, j, _ in expected]
    for order, (_, _, side) in zip(strategy.orders, expected, strict=False):
        assert (order.legs[0].direction is Direction.BEARISH) == (side == -1)


def test_registry_entry_and_legacy_registry_unchanged():
    spec = registry.GROUP_REGISTRY["gold_silver_ratio"]
    assert spec.label.startswith("P02") and spec.config_cls is GoldSilverRatioConfig
    assert "gold_silver_ratio" not in registry.REGISTRY
    assert isinstance(registry.make_group_strategy(GoldSilverRatioConfig()), GoldSilverRatio)
    assert GoldSilverRatioConfig() == GoldSilverRatioConfig(
        z_thresh=2.0, lookback=120, stop_atr=1.5, atr_period=14, max_hold_days=20,
        expiry_minutes=5.0, signal_hour_utc=21)


def test_run_group_round_trip_on_a_synthetic_cache(tmp_path):
    ratios = [*BASE, 60, 55, 50]
    days = [FIRST - timedelta(days=1), *weekdays(len(ratios))]  # the Sunday feeds the first D1 bar
    dirs = {s: tmp_path / s for s in ("XAUUSD", "XAGUSD")}
    for sym, root in dirs.items():
        for k, day in enumerate(days):
            p = 20.0 if sym == "XAGUSD" else 20.0 * ratios[max(k - 1, 0)]
            path = cache_path(root, sym, day)
            path.parent.mkdir(parents=True, exist_ok=True)
            w = 500.0 if sym == "XAUUSD" else 5.0  # a daily range, so the ATR is not zero
            m1(("12:00", p, p + w, p - w, p, 1, 0), ("20:59", p, p, p, p, 1, 0),
               ("21:00", p, p, p, p, 1, 0), day=day.isoformat()).to_parquet(path, index=False)
    result = run_group(GoldSilverRatio(CFG), FIRST, days[-1], SymbolSources(dirs), CostConfig())
    group, = result.closed
    assert [leg.symbol for leg in group.legs] == ["XAUUSD", "XAGUSD"]
    assert [leg.direction for leg in group.legs] == [Direction.BEARISH, Direction.BULLISH]
    fills = result.fills[group.group_id]
    assert fills[0].entry_time == utc(days[11], 21) and fills[0].exit_time == utc(days[13], 21)
    assert math.isfinite(group.r_net) and not result.unresolved


def test_quantities_are_per_ounce_so_both_legs_are_valued_at_one():
    # Spec: equal gross USD notional, v_i(0) = 1.0; the cost table's per-lot values (100 / 5000 oz)
    # would give silver 50x gold's notional.
    assert GoldSilverRatio().values == {"XAUUSD": 1.0, "XAGUSD": 1.0}

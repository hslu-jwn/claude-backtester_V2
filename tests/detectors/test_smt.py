"""SMT divergence. Spec: confluences.md › SMT divergence (ICT rule 8).

Fixtures: `lows(spec)` builds M5 candles; each (low, extra) is a red candle with that low, a
green one (the swing low is confirmed by it) and `extra` more greens. So the swing lows of
spec [(100, 0), (102, 0)] are 100 confirmed at candle 1 and 102 confirmed at candle 3.
`mirror` negates prices: swing lows become swing highs. Symbols are "A" and "B", doji 0.
"""

from __future__ import annotations

import pytest
from conftest import DEFAULT_START, build_series

from backtester.core.models import Direction, Timeframe
from backtester.detectors.smt import SmtConfig, SmtDetector
from backtester.detectors.swings import SwingConfig, SwingKind

BULL, BEAR = Direction.BULLISH, Direction.BEARISH
CONFIG = SmtConfig(symbols=("A", "B"))
SWINGS = SwingConfig(doji_max_body={"A": 0.0, "B": 0.0})


def lows(spec):
    out = []
    for low, extra in spec:
        out.append((low + 10, low + 10, low, low + 5))  # red
        out += [(low + 5, low + 11, low + 5, low + 10)] * (1 + extra)  # greens
    return out


def mirror(ohlc):
    return [(-o, -lo, -h, -c) for o, h, lo, c in ohlc]


def run(a, b, bias=BULL, b_shift=0, timeframe=Timeframe.M5, stop=None):
    """Feed both series by candle time; a symbol without a candle at that time gets None."""
    sa = build_series(a, symbol="A")
    sb = build_series(b, symbol="B", start=DEFAULT_START + b_shift * Timeframe.M5.duration)
    detector = SmtDetector(timeframe, CONFIG, SWINGS)
    times = sorted({c.ts for s in (sa, sb) for c in s.view(len(s) - 1)})[:stop]
    events, cursors = [], {"A": 0, "B": 0}
    for t in times:
        views = []
        for s in (sa, sb):
            i = cursors[s.symbol]
            has = i < len(s) and s.view(i).current.ts == t
            views.append(s.view(i) if has else None)
            cursors[s.symbol] += has
        events += detector.update(*views, bias)
    return events


def test_bullish_divergence_stronger_a_weaker_b():
    # A lows 100 -> 102 (HL), B lows 50 -> 49 (LL), both confirmed at candles 1 and 3
    (e,) = run(lows([(100, 0), (102, 0)]), lows([(50, 0), (49, 0)]))
    assert (e.bias, e.stronger, e.weaker) == (BULL, "A", "B")
    assert (e.stronger_swing.kind, e.stronger_swing.price, e.weaker_swing.price) == (
        SwingKind.LOW, 102.0, 49.0)
    assert e.confirmed_index == 3
    assert e.confirmed_at == DEFAULT_START + 4 * Timeframe.M5.duration


def test_bullish_divergence_with_b_stronger():
    (e,) = run(lows([(100, 0), (99, 0)]), lows([(50, 0), (52, 0)]))
    assert (e.stronger, e.weaker) == ("B", "A")


def test_bearish_divergence_mirrors_on_swing_highs():
    # mirrored: A highs -100 -> -102 (LH, stronger), B highs -50 -> -49 (HH, weaker)
    (e,) = run(mirror(lows([(100, 0), (102, 0)])), mirror(lows([(50, 0), (49, 0)])), BEAR)
    assert (e.bias, e.stronger, e.weaker) == (BEAR, "A", "B")
    assert e.stronger_swing.kind is SwingKind.HIGH
    assert e.confirmed_index == 3


def test_bullish_bias_ignores_swing_highs_divergence():
    assert run(mirror(lows([(100, 0), (102, 0)])), mirror(lows([(50, 0), (49, 0)]))) == []


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ([(100, 0), (102, 0)], [(50, 0), (52, 0)]),  # both HL
        ([(100, 0), (98, 0)], [(50, 0), (49, 0)]),  # both LL
        ([(100, 0), (102, 0)], [(50, 0), (50, 0)]),  # equal low: neither HL nor LL
    ],
)
def test_no_divergence(a, b):
    assert run(lows(a), lows(b)) == []


def test_confirmation_gap_three_candles_is_valid_four_is_not():
    a = lows([(100, 0), (102, 0)])  # confirmed at 1 and 3
    # B's second low confirmed at 6 (gap 3) / 7 (gap 4)
    (e,) = run(a, lows([(50, 3), (49, 0)]))
    assert e.confirmed_index == 6
    assert run(a, lows([(50, 4), (49, 0)])) == []


def test_no_bias_no_event():
    assert run(lows([(100, 0), (102, 0)]), lows([(50, 0), (49, 0)]), bias=None) == []


def test_timeframe_below_m5_rejected():
    with pytest.raises(ValueError, match="M5"):
        SmtDetector(Timeframe.M1, CONFIG, SWINGS)


def test_gap_is_measured_by_time_not_candle_index():
    # B's candles start one candle later: its swings confirm one candle after A's
    (e,) = run(lows([(100, 0), (102, 0)]), lows([(50, 0), (49, 0)]), b_shift=1)
    assert e.confirmed_at == DEFAULT_START + 5 * Timeframe.M5.duration  # B's second low
    assert e.stronger == "A"


def test_each_swing_pair_emits_once():
    a = lows([(100, 0), (102, 0)]) + [(110, 111, 109, 110.5)] * 5
    b = lows([(50, 0), (49, 0)]) + [(60, 61, 59, 60.5)] * 5
    assert len(run(a, b)) == 1


def test_wrong_symbol_rejected():
    s = build_series(lows([(100, 0)]), symbol="X")
    with pytest.raises(ValueError, match="symbol"):
        SmtDetector(Timeframe.M5, CONFIG, SWINGS).update(s.view(0), None, BULL)


def test_no_lookahead_prefix_gives_same_events_and_none_early():
    a = lows([(100, 0), (102, 0), (104, 0)])
    b = lows([(50, 0), (49, 0), (47, 0)])
    full = run(a, b)
    assert [e.confirmed_index for e in full] == [3, 5]  # lows 2 and 3 are each HL vs LL
    for stop in range(len(run_times(a, b))):
        prefix = run(a, b, stop=stop)
        assert prefix == full[: len(prefix)]
        assert all(e.confirmed_index < stop for e in prefix)


def run_times(a, b):
    return list(range(max(len(a), len(b)) + 1))

"""Order block v2. Spec: confluences.md › Order block (sweep-based rules, 2026-10-06; ICT rule
decisions 4-6; red sweeping candle ruling 2026-11-30).

Candles are (open, high, low, close); M5 from Mon 2026-01-05 00:00 UTC, so candle i closes
at 00:05 + 5 min * i. Doji threshold 0.065 (absolute body).
"""

from __future__ import annotations

from conftest import build_series

from backtester.core.models import Direction
from backtester.detectors.order_block_v2 import OrderBlockV2, OrderBlockV2Detector
from backtester.detectors.sweep import SweepDetector
from backtester.detectors.zone import ZoneState, ZoneTransition

BULL, BEAR = Direction.BULLISH, Direction.BEARISH

# green, green, red, green, green(sweeping, 6): swing highs 11.0 and 11.5 get taken by 11.8.
UP = [
    (10.0, 11.0, 9.5, 10.8),  # 0 green
    (10.8, 10.9, 10.0, 10.2),  # 1 red: swing high 11.0
    (10.2, 10.6, 9.8, 10.5),  # 2 green: swing low 9.8
    (10.5, 11.5, 10.4, 11.3),  # 3 green: bullish BOS of 11.0
    (11.3, 11.4, 10.9, 11.0),  # 4 red: swing high 11.5
    (11.0, 11.3, 10.95, 11.2),  # 5 green: swing low 10.9 (the leg's bottom is its wick 10.95)
    (11.2, 11.8, 11.1, 11.7),  # 6 green: sweeping candle, wick 11.8
]
# 7 red (swing high 11.8 confirmed), 8 closes below the low 10.9: bearish BOS -> sweep, OB
DOWN = [
    (11.7, 11.75, 11.2, 11.3),
    (11.3, 11.35, 10.8, 10.85),
]


def run(ohlc):
    series = build_series(ohlc)
    detector = OrderBlockV2Detector(0.065)
    return [e for i in range(len(series)) for e in detector.update(series.view(i))]


def run_sweeps(ohlc):
    series = build_series(ohlc)
    detector = SweepDetector(0.065)
    return [e for i in range(len(series)) for e in detector.update(series.view(i))]


def obs(events):
    return [e for e in events if isinstance(e, OrderBlockV2)]


def boxes(events):
    return [(e.zone.start_index, e.zone.bottom, e.zone.top, e.confirmed_index) for e in obs(events)]


def test_leg_stops_at_the_first_red_candle():
    events = run([*UP, *DOWN])
    # green, green, red, green, green: only the last greens (5, 6) form the OB
    assert boxes(events) == [(5, 10.95, 11.8, 8)]
    ob = obs(events)[0]
    assert ob.direction is BEAR and ob.zone.created_index == 8
    assert ob.sweep.index == 6 and ob.sweep.bos.confirmed_index == 8


def test_exists_only_from_the_bos_candle():
    assert boxes(run([*UP, *DOWN][:8])) == []  # candles 0..7: no BOS yet


def test_red_sweeping_candle_is_skipped_and_the_greens_before_it_form_the_ob():
    ohlc = [
        *UP[:6],
        (11.2, 11.8, 11.1, 11.15),  # 6 red sweeping candle, wick 11.8
        (11.15, 11.4, 11.0, 11.1),  # 7 red: swing high 11.8
        (11.1, 11.15, 10.8, 10.85),  # 8 red: closes below 10.9, bearish BOS
    ]
    # candle 6 skipped, candle 5 green, candle 4 red ends the leg: only candle 5's wicks
    assert boxes(run(ohlc)) == [(5, 10.95, 11.3, 8)]


def test_red_sweeping_candle_right_after_a_red_has_no_ob():
    ohlc = [
        *UP[:6],
        (11.2, 11.35, 11.0, 11.05),  # 6 red
        (11.05, 11.8, 11.0, 11.02),  # 7 red sweeping candle, wick 11.8
        (11.02, 11.4, 10.8, 10.85),  # 8 red: swing high 11.8, closes below 10.9, bearish BOS
    ]
    (sweep,) = run_sweeps(ohlc)  # the sweep exists, but its leg is empty: skipped candle 7,
    assert (sweep.index, sweep.confirmed_index) == (7, 8)  # then red candle 6 ends the leg
    assert boxes(run(ohlc)) == []


def test_doji_is_skipped_and_its_wicks_do_not_count():
    ohlc = [
        *UP[:6],
        (11.2, 11.4, 10.5, 11.23),  # 6 doji with a low wick far below the leg
        (11.23, 11.8, 11.2, 11.75),  # 7 green sweeping candle
        (11.75, 11.78, 11.3, 11.4),  # 8 red: swing high 11.8
        (11.4, 11.45, 10.85, 10.88),  # 9 red: closes below 10.9, bearish BOS
    ]
    assert boxes(run(ohlc)) == [(5, 10.95, 11.8, 9)]


def test_invalidated_by_a_close_above_the_top_not_by_a_wick():
    ohlc = [
        *UP,
        *DOWN,
        (10.85, 11.9, 10.8, 11.0),  # 9 wick above 11.8, close inside: still valid
        (11.0, 11.9, 10.9, 11.85),  # 10 closes above 11.8: invalidated
    ]
    series = build_series(ohlc)
    detector = OrderBlockV2Detector(0.065)
    out = [(i, detector.update(series.view(i))) for i in range(len(series))]
    assert [i for i, ev in out if any(isinstance(e, ZoneTransition) for e in ev)] == [10]
    (transition,) = [e for e in out[10][1] if isinstance(e, ZoneTransition)]
    assert transition.state is ZoneState.INVALIDATED and transition.close == 11.85
    assert [z for z in detector.open_obs if z.direction is BEAR] == []
    # the candle that created the OB (8) and the one before (9) leave it open
    detector = OrderBlockV2Detector(0.065)
    for i in range(10):
        detector.update(series.view(i))
    assert len(detector.open_obs) == 1


def test_bullish_mirror():
    # prices mirrored around 20: highs become lows, green becomes red
    ohlc = [(20 - o, 20 - low, 20 - h, 20 - c) for o, h, low, c in [*UP, *DOWN]]
    events = run(ohlc)
    assert [(s, round(b, 2), round(t, 2), c) for s, b, t, c in boxes(events)] == [(5, 8.2, 9.05, 8)]
    assert obs(events)[0].direction is BULL


def test_no_lookahead():
    ohlc = [*UP, *DOWN, (10.85, 11.9, 10.8, 11.0), (11.0, 11.9, 10.9, 11.85)]
    series = build_series(ohlc)
    detector = OrderBlockV2Detector(0.065)
    emitted = []
    for i in range(len(series)):
        for e in detector.update(series.view(i)):
            assert e.confirmed_index == i  # nothing before its confirming candle
            emitted.append(e)
    # appending future candles never changes earlier events: a prefix run gives the same
    for n in range(1, len(ohlc) + 1):
        prefix = run(ohlc[:n])
        assert prefix == [e for e in emitted if e.confirmed_index < n]


def test_for_symbol_takes_the_timeframe_the_ict_doji_share_needs():
    # ICT swings: 10 % range share only from H4; below it the fixed XAUUSD amount (review 2026-11-30)
    from backtester.core.models import Timeframe
    from backtester.detectors.ict import ICT_DETECTORS, ICT_SWEEP
    from backtester.detectors.swings import SwingConfig

    swings = ICT_DETECTORS.swings
    m5 = OrderBlockV2Detector.for_symbol("XAUUSD", swings, ICT_SWEEP, Timeframe.M5)
    assert m5.doji_max_body == SwingConfig().doji_threshold("XAUUSD")
    h4 = OrderBlockV2Detector.for_symbol("XAUUSD", swings, ICT_SWEEP, Timeframe.H4)
    assert h4.doji_max_body == swings.doji_threshold("XAUUSD", Timeframe.H4)
    assert SweepDetector.for_symbol("XAUUSD", swings, ICT_SWEEP, Timeframe.H4).doji_max_body == (
        h4.doji_max_body
    )

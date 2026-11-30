"""ICT detector settings (spec: confluences.md › ICT rule decisions, 2026-11-30)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from backtester.core.models import Candle, Timeframe
from backtester.detectors.fvg import FvgConfig
from backtester.detectors.ict import ICT_DETECTORS, ICT_SWEEP
from backtester.detectors.order_block import OrderBlockConfig
from backtester.detectors.settings import DEFAULT_DETECTORS
from backtester.detectors.sweep import SweepConfig
from backtester.detectors.swings import SwingConfig, is_doji

TS = datetime(2026, 1, 5, tzinfo=UTC)


def candle(o: float, h: float, lo: float, c: float) -> Candle:
    return Candle(ts=TS, open=o, high=h, low=lo, close=c)


def test_old_defaults_unchanged():
    """The 'keep old' rule: the pre-ICT values, hard-coded."""
    s = SwingConfig()
    assert s.doji_range_share == 0.0
    assert s.doji_range_share_min_timeframe is None
    assert s.doji_relative_tolerance == 1e-9
    assert s.doji_max_body["XAUUSD"] == 0.065
    w = SweepConfig()
    assert (w.lookback_swings, w.bos_within, w.close_beyond_counts) == (3, 10, True)
    assert (w.equal_tolerance_atr, w.atr_period, w.two_closes_cancel) == (None, 14, False)
    assert (w.cancel_closes, w.cancel_wick_first, w.bos_before_top) == (2, False, False)
    ob = OrderBlockConfig()
    assert ob.strong_move_filter is True
    assert DEFAULT_DETECTORS.swings == s
    assert DEFAULT_DETECTORS.order_block == ob
    assert DEFAULT_DETECTORS.fvg == FvgConfig()
    assert FvgConfig().strong_move_filter is False


def test_ict_constants():
    assert ICT_SWEEP == SweepConfig(
        equal_tolerance_atr=0.05, two_closes_cancel=True, close_beyond_counts=True
    )
    assert ICT_DETECTORS.swings.doji_range_share == 0.10
    assert ICT_DETECTORS.swings.doji_range_share_min_timeframe is Timeframe.H4
    assert ICT_DETECTORS.order_block.strong_move_filter is False
    assert ICT_DETECTORS.fvg == DEFAULT_DETECTORS.fvg
    assert ICT_DETECTORS.equilibrium == DEFAULT_DETECTORS.equilibrium


# body 8 of range 100: a doji by the 10 % share, not by the fixed 0.065
WIDE = candle(1000.0, 1050.0, 950.0, 1008.0)
# body 0.04 of range 0.04: not a doji by the share, a doji by the fixed 0.065
TINY = candle(1000.0, 1000.04, 1000.0, 1000.04)


@pytest.mark.parametrize(
    ("tf", "wide_doji", "tiny_doji"),
    [(Timeframe.H4, True, False), (Timeframe.D1, True, False),
     (Timeframe.H1, False, True), (Timeframe.M30, False, True)],
)
def test_ict_doji_share_only_from_h4(tf, wide_doji, tiny_doji):
    thr = ICT_DETECTORS.swings.doji_threshold("XAUUSD", tf)
    assert is_doji(WIDE, thr) is wide_doji
    assert is_doji(TINY, thr) is tiny_doji


@pytest.mark.parametrize("tf", [Timeframe.M30, Timeframe.H4])
def test_default_doji_unchanged(tf):
    thr = SwingConfig().doji_threshold("XAUUSD", tf)
    assert thr == SwingConfig().doji_threshold("XAUUSD")
    assert is_doji(WIDE, thr) is False and is_doji(TINY, thr) is True


def test_share_on_every_timeframe_without_minimum():
    thr = SwingConfig(doji_range_share=0.10).doji_threshold("XAUUSD", Timeframe.M30)
    assert is_doji(WIDE, thr) is True


def test_minimum_needs_the_timeframe():
    with pytest.raises(ValueError):
        ICT_DETECTORS.swings.doji_threshold("XAUUSD")

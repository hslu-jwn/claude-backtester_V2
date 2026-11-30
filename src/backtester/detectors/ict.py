"""Detector settings for NEW ICT strategies (existing strategies keep their defaults).

Spec: confluences.md › ICT rule decisions (rule set by the user, 2026-11-30), points 1, 2,
3, 6, 7. Order block v2 is `order_block_v2.py` (pass `sweep_config=ICT_SWEEP`); SMT is a later step. Callers must pass the candle timeframe to
`SwingConfig.doji_threshold(symbol, timeframe)` (the 4h-and-above doji share needs it); the
OB v2 and sweep `for_symbol` factories take it as `timeframe=`.
"""

from __future__ import annotations

from backtester.core.models import Timeframe
from backtester.detectors.order_block import OrderBlockConfig
from backtester.detectors.settings import DetectorSettings
from backtester.detectors.sweep import SweepConfig
from backtester.detectors.swings import SwingConfig

ICT_SWEEP = SweepConfig(equal_tolerance_atr=0.05, two_closes_cancel=True, close_beyond_counts=True)

ICT_DETECTORS = DetectorSettings(
    swings=SwingConfig(doji_range_share=0.10, doji_range_share_min_timeframe=Timeframe.H4),
    order_block=OrderBlockConfig(strong_move_filter=False),
)

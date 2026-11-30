"""Order block v2: the sweep-based OB for new (ICT) strategies.

Spec: confluences.md › Order block (rules 2026-10-06; ICT rule decisions 4-6; red sweeping
candle ruling 2026-11-30). Described for a bearish OB, bullish mirrored:
- Every liquidity sweep (detectors/sweep.py) forms one OB of its direction. It exists from
  the close of the BOS candle (the candle the sweep event arrives on); no strong-move filter.
- Range = the green candles of the move up into the sweeping candle, lowest to highest wick.
  Walking back from the sweeping candle: dojis are skipped (their wicks don't count); the
  sweeping candle counts if green, a red one is skipped; after that the first red candle
  ends the leg and is excluded. No green candle before that: no OB.
- Valid until a candle closes beyond the far edge (bearish: a close above the top), checked
  from the candle after the one it exists from. That invalidates it for good. No tap or
  confirmation logic (the transition reuses `ZoneTransition`, ACTIVE -> INVALIDATED).
"""

from __future__ import annotations

from dataclasses import dataclass

from backtester.core.models import Direction, Timeframe
from backtester.core.series import SeriesView
from backtester.detectors.base import Detector, Event
from backtester.detectors.order_block import leg_color
from backtester.detectors.sweep import LiquiditySweep, SweepConfig, SweepDetector
from backtester.detectors.swings import SwingConfig, is_doji
from backtester.detectors.zone import (
    ZoneBox,
    ZoneKind,
    ZoneState,
    ZoneTransition,
    closes_beyond_far,
)


@dataclass(frozen=True, slots=True)
class OrderBlockV2(Event):
    """Exists from `confirmed_index`: the BOS candle of the sweep."""

    zone: ZoneBox  # start_index = the leg's first candle
    sweep: LiquiditySweep

    @property
    def direction(self) -> Direction:
        return self.zone.direction


def find_sweep_leg(
    view: SeriesView, direction: Direction, sweep_index: int, doji_max_body: float
) -> tuple[int, float, float] | None:
    """(first candle, bottom, top) of the leg into the sweeping candle, or None."""
    first, low, high = None, float("inf"), float("-inf")
    for i in range(sweep_index, -1, -1):
        candle = view[i]
        if is_doji(candle, doji_max_body):
            continue
        if not leg_color(direction, candle):
            if i == sweep_index:
                continue  # an opposite-colour sweeping candle is skipped, not a leg end
            break
        first, low, high = i, min(low, candle.low), max(high, candle.high)
    return None if first is None else (first, low, high)


class OrderBlockV2Detector(Detector[OrderBlockV2 | ZoneTransition]):
    """Incremental: `update(view)` once per closed candle, in order. Emits the
    invalidations of earlier OBs caused by this candle, then the OBs that exist from it."""

    def __init__(
        self,
        doji_max_body: float,
        sweep: SweepDetector | None = None,
        sweep_config: SweepConfig | None = None,
    ):
        self.doji_max_body = doji_max_body
        self._sweep = sweep if sweep is not None else SweepDetector(doji_max_body, sweep_config)
        self._open: list[ZoneBox] = []

    @classmethod
    def for_symbol(
        cls,
        symbol: str,
        swing_config: SwingConfig | None = None,
        sweep_config: SweepConfig | None = None,
        timeframe: Timeframe | None = None,  # needed with a doji-share minimum timeframe (ICT)
    ) -> OrderBlockV2Detector:
        doji = (swing_config or SwingConfig()).doji_threshold(symbol, timeframe)
        return cls(doji, sweep_config=sweep_config)

    @property
    def open_obs(self) -> list[ZoneBox]:
        """OBs not invalidated yet."""
        return list(self._open)

    def update(self, view: SeriesView) -> list[OrderBlockV2 | ZoneTransition]:
        sweeps = self._sweep.update(view)
        candle = view.current
        closed_at = candle.ts + view.timeframe.duration
        events: list[OrderBlockV2 | ZoneTransition] = []
        still = []
        for zone in self._open:
            if closes_beyond_far(zone, candle):
                events.append(
                    ZoneTransition(
                        view.cursor,
                        closed_at,
                        zone,
                        ZoneState.ACTIVE,
                        ZoneState.INVALIDATED,
                        candle.close,
                    )
                )
            else:
                still.append(zone)
        self._open = still
        for sweep in sweeps:
            leg = find_sweep_leg(view, sweep.direction, sweep.index, self.doji_max_body)
            if leg is None:
                continue
            first, bottom, top = leg
            zone = ZoneBox(
                ZoneKind.ORDER_BLOCK, sweep.direction, top, bottom, first, view.cursor, closed_at
            )
            self._open.append(zone)
            events.append(OrderBlockV2(view.cursor, closed_at, zone, sweep))
        return events

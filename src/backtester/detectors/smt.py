"""SMT divergence between two correlated symbols.

Spec: confluences.md › SMT divergence (ICT rule 8, user 2026-11-30).
With a bullish bias the latest confirmed swing LOWS of the two symbols are compared: one
makes a higher low (the stronger symbol), the other a lower low (the weaker one). Bearish
bias is mirrored on swing highs (lower high = stronger, higher high = weaker). Equal prices
are no divergence. The two latest swings must be confirmed within `max_confirm_gap`
candles of each other; the gap is measured by confirmation TIME in candles of the shared
timeframe, so a symbol with a missing candle is compared correctly. The event exists from
the later of the two confirmations. The caller owns the bias (the 4h trend).
"""

from __future__ import annotations

from dataclasses import dataclass

from backtester.core.models import Direction, Timeframe
from backtester.core.series import SeriesView
from backtester.detectors.base import Event
from backtester.detectors.swings import SwingConfig, SwingDetector, SwingKind, SwingPoint


@dataclass(frozen=True, slots=True)
class SmtConfig:
    symbols: tuple[str, str] = ("NAS100", "US500")
    max_confirm_gap: int = 3
    min_timeframe: Timeframe = Timeframe.M5


@dataclass(frozen=True, slots=True)
class SmtDivergence(Event):
    # confirmed_index / confirmed_at: the later of the two confirming candles (its own series)
    bias: Direction
    stronger: str
    weaker: str
    stronger_swing: SwingPoint
    weaker_swing: SwingPoint


class SmtDetector:
    """Incremental: `update(view_a, view_b, bias)` once per candle time; a symbol without a
    candle at that time passes None. Views are in `config.symbols` order, same timeframe."""

    def __init__(
        self,
        timeframe: Timeframe,
        config: SmtConfig | None = None,
        swing_config: SwingConfig | None = None,
    ):
        self.config = config or SmtConfig()
        if timeframe.value < self.config.min_timeframe.value:
            raise ValueError(f"SMT needs timeframe >= {self.config.min_timeframe.name}")
        self.timeframe = timeframe
        swing_config = swing_config or SwingConfig()
        self._swings = [
            SwingDetector(swing_config.doji_threshold(s, timeframe)) for s in self.config.symbols
        ]
        # per symbol and kind: [previous, latest] confirmed swing
        self._last = [{k: [None, None] for k in SwingKind} for _ in self._swings]

    def update(
        self, view_a: SeriesView | None, view_b: SeriesView | None, bias: Direction | None
    ) -> list[SmtDivergence]:
        kind = SwingKind.LOW if bias is Direction.BULLISH else SwingKind.HIGH
        new = False
        for i, view in enumerate((view_a, view_b)):
            if view is None:
                continue
            if view.symbol != self.config.symbols[i] or view.timeframe is not self.timeframe:
                raise ValueError(f"expected symbol {self.config.symbols[i]} {self.timeframe.name}")
            for swing in self._swings[i].update(view):
                pair = self._last[i][swing.kind]
                pair[:] = [pair[1], swing]
                new = new or swing.kind is kind
        if bias is None or not new:
            return []
        pairs = [self._last[i][kind] for i in (0, 1)]
        if any(p[0] is None for p in pairs):
            return []
        a, b = pairs[0][1], pairs[1][1]
        gap = abs(a.confirmed_at - b.confirmed_at) / self.timeframe.duration
        if gap > self.config.max_confirm_gap:
            return []
        # price change of each symbol's latest swing; stronger = the one moving with the bias
        sign = 1 if bias is Direction.BULLISH else -1
        moves = [sign * (p[1].price - p[0].price) for p in pairs]
        if not (moves[0] > 0 > moves[1] or moves[1] > 0 > moves[0]):
            return []
        s, w = (0, 1) if moves[0] > 0 else (1, 0)
        later = max((a, b), key=lambda x: x.confirmed_at)
        return [
            SmtDivergence(
                confirmed_index=later.confirmed_index,
                confirmed_at=later.confirmed_at,
                bias=bias,
                stronger=self.config.symbols[s],
                weaker=self.config.symbols[w],
                stronger_swing=pairs[s][1],
                weaker_swing=pairs[w][1],
            )
        ]

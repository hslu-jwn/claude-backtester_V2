"""Gold / silver ratio reversion, engine check only. Spec: strategy-gold_silver_ratio.md
> Rule and definitions, > Engine check (2026-11-30).

Evaluated once per weekday at the first union close at or after HH:00 UTC of that date.
Daily close of a leg = its last M1 close at or before HH:00 of that date, found by looking back in the closed M1 view (never forward).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from math import log
from statistics import fmean, stdev
from types import MappingProxyType

from backtester.core.market import MarketView, ReferenceInput
from backtester.core.models import Direction, Timeframe
from backtester.detectors.atr import Atr
from backtester.strategy.gold_silver_ratio.config import GoldSilverRatioConfig
from backtester.strategy.group import (
    EntryPolicy,
    ExitPolicy,
    GroupLeg,
    GroupOrder,
    GroupStrategy,
)

GOLD, SILVER = "XAUUSD", "XAGUSD"
_MINUTE = Timeframe.M1.duration
_LOOKBACK_CANDLES = 1500  # M1 candles scanned back for the daily close (25 h)


def _sign(x: float) -> int:
    return (x > 0) - (x < 0)


class GoldSilverRatio(GroupStrategy):
    legs = (GOLD, SILVER)
    values = MappingProxyType({GOLD: 1.0, SILVER: 1.0})  # spec: quantities per ounce, v_i(0) = 1

    def __init__(self, config: GoldSilverRatioConfig | None = None):
        self.config = config or GoldSilverRatioConfig()
        # M1 and D1 share one max_age in ReferenceInput: D1 needs days, so M1 freshness is
        # checked here (candle closing exactly now), not by the engine.
        self.references = tuple(
            ReferenceInput(s, "leg", (Timeframe.M1, Timeframe.D1), timedelta(days=5),
                           warmup_days=200, require_contiguous=False)
            for s in self.legs
        )
        self._s: list[float] = []
        self._done: date | None = None
        self._atr = {s: Atr(self.config.atr_period) for s in self.legs}
        self._pos: tuple[str, datetime, float, int, int] | None = None  # id, time, mean, sign, i
        self._open_ids: frozenset[str] = frozenset()
        self._exit: str | None = None

    def _daily_close(self, view, day: date) -> float | None:
        cutoff = datetime.combine(day, time(self.config.signal_hour_utc), tzinfo=UTC)
        for c in reversed(view.last(_LOOKBACK_CANDLES)):
            close = c.ts + _MINUTE
            if close <= cutoff:
                return c.close if close.date() == day and c.close > 0 else None
        return None

    def _live(self, now: datetime) -> bool:
        """Position open or still within its entry window (a never-filled order lapses)."""
        if self._pos is None:
            return False
        gid, intent, *_ = self._pos
        window = timedelta(minutes=self.config.expiry_minutes) + 2 * _MINUTE
        return gid in self._open_ids or now - intent <= window

    def on_group_candle(self, now: datetime, market: MarketView) -> list[GroupOrder]:
        cfg = self.config
        # The latest weekday whose cut-off (HH:00 UTC) has passed; it is evaluated at the first
        # union close after that, which may fall on a later calendar date (e.g. Friday, seen Sunday).
        day = now.date() if now.time() >= time(cfg.signal_hour_utc) else now.date() - timedelta(1)
        while day.weekday() > 4:
            day -= timedelta(1)
        if self._done is not None and day <= self._done:
            return []
        m1 = {s: market.views[s][Timeframe.M1] for s in self.legs}
        if any(v is None for v in m1.values()):
            return []
        self._done = day
        closes = {s: self._daily_close(m1[s], day) for s in self.legs}
        if None in closes.values():
            return []  # not an aligned date (the screen's intersection)
        self._s.append(log(closes[GOLD]) - log(closes[SILVER]))
        i, s = len(self._s) - 1, self._s
        if self._live(now):
            gid, _, mean, side, entry_i = self._pos
            if _sign(s[i] - mean) != side or i - entry_i >= cfg.max_hold_days:
                self._exit = gid
            return []  # the close after an exit is the first that may signal (screen: i = j + 1)
        self._pos = None
        if i < cfg.lookback:
            return []
        hist = s[i - cfg.lookback:i]
        mean, sd = fmean(hist), stdev(hist)
        if sd == 0:
            return []
        z, zp = (s[i] - mean) / sd, (s[i - 1] - mean) / sd
        rich = z > cfg.z_thresh and zp <= cfg.z_thresh  # gold rich: short XAU / long XAG
        cheap = z < -cfg.z_thresh and zp >= -cfg.z_thresh
        if not (rich or cheap):
            return []
        d1 = {s_: market.views[s_][Timeframe.D1] for s_ in self.legs}
        atr = {}
        for sym, view in d1.items():
            if view is None:
                return []
            for k in range(len(self._atr[sym]._values), view.cursor + 1):
                self._atr[sym].update(view.at(k))
            atr[sym] = self._atr[sym].current
        if None in atr.values():
            return []
        gold_dir = Direction.BEARISH if rich else Direction.BULLISH
        silver_dir = Direction.BULLISH if rich else Direction.BEARISH
        gid = f"gsr-{now:%Y%m%dT%H%M}"
        self._pos = (gid, now, mean, _sign(s[i] - mean), i)
        return [GroupOrder(
            gid,
            (GroupLeg(GOLD, gold_dir, 1 / closes[GOLD], cfg.stop_atr * atr[GOLD]),
             GroupLeg(SILVER, silver_dir, 1 / closes[SILVER], cfg.stop_atr * atr[SILVER])),
            now, EntryPolicy.NEXT_OPEN_ALL_OR_NONE, ExitPolicy.ALL_LEGS_NEXT_OPEN_AFTER_STOP,
            cfg.expiry_minutes, reason=f"z={z:+.2f}",
        )]

    def group_exits(self, now, market, open_groups):
        self._open_ids = frozenset(g.group_id for g in open_groups)
        exit_id, self._exit = self._exit, None
        return [exit_id] if exit_id in self._open_ids else []

    def on_group_closed(self, result) -> None:
        if self._pos and self._pos[0] == result.group_id:
            self._pos = None

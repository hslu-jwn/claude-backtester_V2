"""Position sizing: lots = risk % x balance / (SL distance x value of 1.0 price move per lot).

The value of a 1.0 price move per lot is `trade_tick_value / trade_tick_size` of the symbol (MT5
`symbol_info`, read at runtime; the tick value is already in the account currency). Lots are
rounded DOWN to the volume step, capped at the symbol's maximum; below the minimum there is no
trade and the reason says so. Spec: docs/live-trading.md › Risk, docs/risk-management.md.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

STEP_TOLERANCE = 1e-9  # float noise when dividing by the step (0.29 / 0.01 = 28.999999999999996)


@dataclass(frozen=True, slots=True)
class SymbolSpec:
    tick_size: float
    tick_value: float  # account currency per tick per 1 lot
    volume_min: float
    volume_step: float
    volume_max: float

    def __post_init__(self) -> None:
        for name in ("tick_size", "tick_value", "volume_min", "volume_step", "volume_max"):
            if not (math.isfinite(getattr(self, name)) and getattr(self, name) > 0):
                raise ValueError(f"{name} must be > 0")
        if self.volume_min > self.volume_max or self.volume_step > self.volume_max:
            raise ValueError("volume_min and volume_step must be <= volume_max")

    @property
    def value_per_unit(self) -> float:
        """Account currency per 1.0 price move per lot."""
        return self.tick_value / self.tick_size


@dataclass(frozen=True, slots=True)
class Sized:
    lots: float | None  # None: no trade
    risk_money: float = 0.0  # what the lots really risk at the SL distance
    reason: str = ""  # why there is no trade, or "capped at ..."


def spec_from_symbol_info(info) -> SymbolSpec:
    return SymbolSpec(
        info.trade_tick_size,
        info.trade_tick_value,
        info.volume_min,
        info.volume_step,
        info.volume_max,
    )


def lots_for_risk(
    balance: float, risk_percent: float, sl_distance: float, spec: SymbolSpec
) -> Sized:
    """Lots risking `risk_percent` % of `balance` over `sl_distance` (price units)."""
    if balance <= 0 or risk_percent <= 0 or sl_distance <= 0:
        raise ValueError("balance, risk_percent and sl_distance must be > 0")
    per_lot = sl_distance * spec.value_per_unit
    raw = balance * risk_percent / 100 / per_lot
    reason = f"capped at the maximum lot {spec.volume_max:g}" if raw > spec.volume_max else ""
    steps = math.floor(min(raw, spec.volume_max) / spec.volume_step + STEP_TOLERANCE)
    lots = round(steps * spec.volume_step, 8)
    if lots < spec.volume_min - STEP_TOLERANCE:
        return Sized(
            None,
            reason=f"{raw:.4f} lots is below the minimum lot {spec.volume_min:g}",
        )
    return Sized(lots, lots * per_lot, reason)


@dataclass(frozen=True, slots=True)
class GroupSized:
    lots: tuple[float, ...] | None  # one per leg, None: no trade (all-or-none)
    risk_money: float = 0.0  # total of what the leg lots really risk
    realized_weights: tuple[float, ...] = ()  # each leg's real risk / total (rounding drift)
    reason: str = ""


def lots_for_group(balance: float, risk_percent: float, legs) -> GroupSized:
    """Size a pair: leg i risks `balance * risk_percent / 100 * w_i` over its SL distance.

    `legs` is a sequence of (weight, sl_distance, SymbolSpec). All-or-none: one leg below its
    minimum lot means no trade. Spec: docs/risk-management.md > Group (pair) trades.
    """
    weights = [w for w, _, _ in legs]
    if len(weights) < 2 or not all(math.isfinite(w) and w > 0 for w in weights):
        raise ValueError("a group needs at least two legs with finite weights > 0")
    if abs(sum(weights) - 1) > 1e-9:
        raise ValueError("leg weights must sum to 1")
    sized = [lots_for_risk(balance, risk_percent * w, d, spec) for w, d, spec in legs]
    if any(s.lots is None for s in sized):
        return GroupSized(None, reason="; ".join(s.reason for s in sized if s.lots is None))
    total = sum(s.risk_money for s in sized)
    return GroupSized(
        tuple(s.lots for s in sized), total, tuple(s.risk_money / total for s in sized),
        "; ".join(s.reason for s in sized if s.reason),
    )

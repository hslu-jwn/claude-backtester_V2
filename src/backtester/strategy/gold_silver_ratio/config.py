"""Frozen defaults. Spec: strategy-gold_silver_ratio.md > Rule and definitions."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class GoldSilverRatioConfig:
    z_thresh: float = 2.0
    lookback: int = 120  # prior aligned daily closes for the mean and sample sd
    stop_atr: float = 1.5  # per-leg stop = stop_atr x Wilder ATR of the leg's completed D1 bars
    atr_period: int = 14
    max_hold_days: int = 20  # aligned closes after entry
    expiry_minutes: float = 5.0
    signal_hour_utc: int = 21  # daily close: the last M1 close at or before HH:00 UTC

    def __post_init__(self) -> None:
        for name in ("z_thresh", "stop_atr", "expiry_minutes"):
            if not isfinite(getattr(self, name)) or getattr(self, name) <= 0:
                raise ValueError(f"{name} must be finite and > 0")
        for name in ("lookback", "atr_period", "max_hold_days"):
            if type(getattr(self, name)) is not int or getattr(self, name) < (
                2 if name == "lookback" else 1
            ):
                raise ValueError(f"{name} must be an integer (lookback >= 2, others >= 1)")
        if not 0 <= self.signal_hour_utc <= 23:
            raise ValueError("signal_hour_utc must be 0..23")

"""The strategies the runner, the command line and the results know by name.

A new strategy is one folder under `strategy/` (start from `_template/`) plus one entry
in `_SPECS` below. Nothing else needs to change: the runner builds the strategy from its
config (`make_strategy`), `run.py --strategy` takes the names, the results file records
`strategy_name(config)`.

Spec: ROADMAP.md › C.3.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from backtester.detectors.settings import DetectorSettings
from backtester.strategy.alternating_path.config import AlternatingPathConfig
from backtester.strategy.alternating_path.strategy import AlternatingPath
from backtester.strategy.base import Strategy
from backtester.strategy.daily_reversal.config import DailyReversalConfig
from backtester.strategy.daily_reversal.strategy import DailyReversal
from backtester.strategy.energy_report.config import EnergyReportConfig
from backtester.strategy.energy_report.strategy import EnergyReport
from backtester.strategy.gap_fade.config import GapFadeConfig
from backtester.strategy.gap_fade.strategy import GapFade
from backtester.strategy.gap_momentum.config import GapMomentumConfig
from backtester.strategy.gap_momentum.strategy import GapMomentum
from backtester.strategy.gold_silver_ratio.config import GoldSilverRatioConfig
from backtester.strategy.gold_silver_ratio.strategy import GoldSilverRatio
from backtester.strategy.group import GroupStrategy
from backtester.strategy.h1_shock.config import H1ShockConfig
from backtester.strategy.h1_shock.strategy import H1Shock
from backtester.strategy.london_fix.config import LondonFixConfig
from backtester.strategy.london_fix.strategy import LondonFix
from backtester.strategy.no_wick.config import NoWickConfig
from backtester.strategy.no_wick.strategy import NoWick
from backtester.strategy.ny_index_sweep.config import NyIndexSweepConfig
from backtester.strategy.ny_index_sweep.strategy import NyIndexSweep
from backtester.strategy.opening_range.config import OpeningRangeConfig
from backtester.strategy.opening_range.strategy import OpeningRange
from backtester.strategy.session_zone_sweep.config import SessionZoneSweepConfig
from backtester.strategy.session_zone_sweep.strategy import SessionZoneSweep
from backtester.strategy.timed_hold.config import TimedHoldConfig
from backtester.strategy.timed_hold.strategy import TimedHold
from backtester.strategy.trend_following.config import TrendFollowingConfig
from backtester.strategy.trend_following.strategy import TrendFollowing
from backtester.strategy.us_close_de_open.config import UsCloseDeOpenConfig
from backtester.strategy.us_close_de_open.strategy import UsCloseDeOpen


@dataclass(frozen=True, slots=True)
class StrategySpec:
    name: str  # the folder name under strategy/, `--strategy`, results settings.json
    label: str  # for menus
    config_cls: type  # frozen dataclass with the spec defaults
    strategy_cls: type[Strategy]  # called as strategy_cls(symbol, config, detectors)


_SPECS = (
    StrategySpec(
        "session_zone_sweep", "Strategy 1 · Session zone sweep",
        SessionZoneSweepConfig, SessionZoneSweep,
    ),
    StrategySpec(
        "ny_index_sweep", "Strategy 2 · NY Open index sweep", NyIndexSweepConfig, NyIndexSweep
    ),
    StrategySpec("no_wick", "Strategy 3 · No-wick candle in the trend", NoWickConfig, NoWick),
    StrategySpec(
        "trend_following", "Strategy 4 · Trend following (Kaufman)",
        TrendFollowingConfig, TrendFollowing,
    ),
    StrategySpec("gap_fade", "Strategy 5 · Gap fade (index open)", GapFadeConfig, GapFade),
    StrategySpec(
        "opening_range", "Strategy 6 · Opening-range breakout", OpeningRangeConfig, OpeningRange
    ),
    StrategySpec(
        "gap_momentum", "Strategy 7 · Gap momentum (beyond the range)",
        GapMomentumConfig, GapMomentum,
    ),
    StrategySpec("london_fix", "Strategy 8 · London fix reversal", LondonFixConfig, LondonFix),
    StrategySpec("alternating_path", "Strategy 9 · Alternating M15 path", AlternatingPathConfig, AlternatingPath),
    StrategySpec(
        "timed_hold", "Strategy 10 · Timed hold (calendar / time of day)", TimedHoldConfig, TimedHold
    ),
    StrategySpec("h1_shock", "Strategy 11 · H1 shock response", H1ShockConfig, H1Shock),
    StrategySpec("energy_report", "Strategy 12 · Energy report", EnergyReportConfig, EnergyReport),
    StrategySpec("daily_reversal", "Strategy 13 · Daily reversal (Connors)", DailyReversalConfig, DailyReversal),
    StrategySpec("us_close_de_open", "Strategy 14 · US close -> German open", UsCloseDeOpenConfig, UsCloseDeOpen),
)  # fmt: skip

REGISTRY: Mapping[str, StrategySpec] = MappingProxyType({s.name: s for s in _SPECS})


@dataclass(frozen=True, slots=True)
class GroupStrategySpec:
    name: str  # `run_group.py <name>`, results settings.json
    label: str
    config_cls: type  # frozen dataclass with the spec defaults
    strategy_cls: type[GroupStrategy]  # called as strategy_cls(config)


# Pair / group strategies (design/multi-symbol.md > B).
_GROUP_SPECS: tuple[GroupStrategySpec, ...] = (
    GroupStrategySpec(
        "gold_silver_ratio", "P02 · Gold/silver ratio (killed 2026-11-12; engine check only)",
        GoldSilverRatioConfig, GoldSilverRatio,
    ),
)
GROUP_REGISTRY: Mapping[str, GroupStrategySpec] = MappingProxyType(
    {s.name: s for s in _GROUP_SPECS}
)


def _check_disjoint(group_registry: Mapping[str, GroupStrategySpec]) -> None:
    both = set(group_registry) & set(REGISTRY)
    if both:
        raise ValueError(f"names in both registries: {sorted(both)}")


_check_disjoint(GROUP_REGISTRY)


def group_default_config(name: str) -> object:
    """The config of a group strategy with the spec defaults."""
    try:
        return GROUP_REGISTRY[name].config_cls()
    except KeyError:
        known = ", ".join(GROUP_REGISTRY) or "none"
        raise ValueError(f"unknown group strategy {name!r} (known: {known})") from None


def make_group_strategy(config: object) -> GroupStrategy:
    for spec in GROUP_REGISTRY.values():
        if isinstance(config, spec.config_cls):
            return spec.strategy_cls(config)
    raise TypeError(f"no registered group strategy for a {type(config).__name__} config")


def spec_for_config(config: object) -> StrategySpec:
    for spec in REGISTRY.values():
        if isinstance(config, spec.config_cls):
            return spec
    raise TypeError(f"no registered strategy for a {type(config).__name__} config")


def make_strategy(
    symbol: str, config: object, detectors: DetectorSettings | None = None
) -> Strategy:
    """The strategy the config belongs to, with the shared detector settings."""
    return spec_for_config(config).strategy_cls(symbol, config, detectors)


def strategy_name(config: object) -> str:
    return spec_for_config(config).name


def default_config(name: str) -> object:
    """The config of a strategy with the spec defaults."""
    try:
        return REGISTRY[name].config_cls()
    except KeyError:
        raise ValueError(f"unknown strategy {name!r} (known: {', '.join(REGISTRY)})") from None

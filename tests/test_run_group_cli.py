"""`python -m backtester.run_group` and the group registry, on a synthetic cache."""

import json
from dataclasses import dataclass
from types import MappingProxyType

import pytest
from test_group_runner import DAY, Toy, cache, costs

from backtester import run_group
from backtester.strategy import registry
from backtester.strategy.registry import GroupStrategySpec


@dataclass(frozen=True)
class ToyConfig:
    size: int = 1


class ToyPair(Toy):
    def __init__(self, config):
        super().__init__()
        self.config = config


SPEC = GroupStrategySpec("toy_pair", "Toy pair", ToyConfig, ToyPair)


@pytest.fixture
def registered(monkeypatch):
    monkeypatch.setattr(registry, "GROUP_REGISTRY", MappingProxyType({"toy_pair": SPEC}))
    # the toy costs: the default cost table knows no symbol "A" or "B"
    monkeypatch.setattr(run_group, "run_group", _with_toy_costs(run_group.run_group))


def _with_toy_costs(real):
    def run(strategy, start, end, sources):
        return real(strategy, start, end, sources, costs())

    return run


@pytest.fixture
def root(tmp_path):
    base = tmp_path / "cache"
    for symbol in ("A", "B", "REF"):
        cache(base, symbol)
    return base


def run(root, tmp_path, *extra, strategy="toy_pair"):
    return run_group.main([
        strategy, "--start", str(DAY), "--end", str(DAY), "--out", str(tmp_path / "out"),
        "--cache-dir", str(root), *extra,
    ])


def trial_lines(tmp_path):
    path = tmp_path / "_results" / "trials.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_round_trip_writes_artifacts_summary_and_one_trial_line(registered, root, tmp_path, capsys):
    assert run(root, tmp_path) == 0
    folder, = (tmp_path / "out").iterdir()
    for name in ("trades.csv", "group_legs.csv", "rejected.csv", "settings.json", "unresolved.json"):
        assert (folder / name).exists()
    rows = (folder / "trades.csv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 2  # header + one closed group
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    assert settings["settings"]["strategy_config"] == {"size": 1}
    out = capsys.readouterr().out
    assert "groups closed 1, unresolved 0, rejected 0" in out
    assert "net R gross +0.67, net R net +0.33" in out  # 2/3 gross, 1/3 net (test_group_runner)
    assert "win rate 100.0%" in out
    assert f"results: {folder}" in out
    line, = trial_lines(tmp_path)
    assert line["symbols"] == ["A", "B"] and line["trades"] == 1
    assert line["family"] == line["strategy"] == "toy_pair"


def test_family_option_names_the_trial_family(registered, root, tmp_path):
    run(root, tmp_path, "--family", "pairs")
    assert trial_lines(tmp_path)[0]["family"] == "pairs"


def test_unknown_strategy_is_a_parser_error(registered, root, tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        run(root, tmp_path, strategy="nope")
    assert e.value.code == 2
    assert "unknown group strategy 'nope'" in capsys.readouterr().err
    assert not (tmp_path / "out").exists() and not trial_lines(tmp_path)


def test_empty_registry_says_so(root, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(registry, "GROUP_REGISTRY", MappingProxyType({}))
    with pytest.raises(SystemExit) as e:
        run(root, tmp_path, strategy="anything")
    assert e.value.code == 2
    assert "no group strategy is registered" in capsys.readouterr().err


def test_missing_leg_data_exits_2_and_leaves_nothing(registered, tmp_path, capsys):
    base = tmp_path / "cache"
    for symbol in ("A", "REF"):
        cache(base, symbol)
    with pytest.raises(SystemExit) as e:
        run(base, tmp_path)
    assert e.value.code == 2
    assert not (tmp_path / "out").exists() and not trial_lines(tmp_path)
    assert "B" in capsys.readouterr().err


def test_help_works(capsys):
    with pytest.raises(SystemExit) as e:
        run_group.main(["--help"])
    assert e.value.code == 0
    assert "--cache-dir" in capsys.readouterr().out


def test_registry_helpers(monkeypatch):
    monkeypatch.setattr(registry, "GROUP_REGISTRY", MappingProxyType({"toy_pair": SPEC}))
    assert registry.group_default_config("toy_pair") == ToyConfig()
    strategy = registry.make_group_strategy(ToyConfig(size=3))
    assert isinstance(strategy, ToyPair) and strategy.config.size == 3
    with pytest.raises(ValueError, match="unknown group strategy"):
        registry.group_default_config("nope")
    with pytest.raises(TypeError):
        registry.make_group_strategy(object())


def test_a_name_in_both_registries_is_rejected():
    clash = {"no_wick": SPEC}
    with pytest.raises(ValueError, match="no_wick"):
        registry._check_disjoint(clash)
    registry._check_disjoint(registry.GROUP_REGISTRY)


def test_legacy_registry_is_unchanged():
    assert tuple(registry.REGISTRY) == (
        "session_zone_sweep", "ny_index_sweep", "no_wick", "trend_following", "gap_fade",
        "opening_range", "gap_momentum", "london_fix", "alternating_path", "timed_hold",
        "h1_shock", "energy_report", "daily_reversal", "us_close_de_open",
    )

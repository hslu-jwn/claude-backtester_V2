"""Group (pair) research grids on a synthetic cache. Spec: research-runner.md > Group runs > Group grids."""

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from types import MappingProxyType

import pytest
from test_group_runner import Toy, cache, costs

from backtester.analytics.trial_log import TRIALS_FILE, read_all
from backtester.data.adapters.cache_adapter import CacheAdapter
from backtester.data.sources import SymbolSources
from backtester.strategy import registry
from backtester.strategy.registry import GroupStrategySpec
from backtester.tools import group_research, research
from backtester.tools.research_grid import (
    GridError,
    ResearchConfig,
    expand,
    grid_id,
    load_grid,
)

CUTOFF = date(2026, 1, 8)  # development Jan 5-7, holdout Jan 8-9
DAYS = [date(2026, 1, d) for d in range(5, 10)]
GRID = """
strategy = "toy_pair"
min_trades = 1
[grid]
size = [1, 2]
"""
IDENTITY = {
    "strategy_id": "TOY_PAIR",
    "specification_version": "0.1.0",
    "submission_sha256": "a" * 64,
    "experiment_id": "TOY_PAIR__v0.1.0__DEVELOPMENT__1",
}


@dataclass(frozen=True)
class ToyConfig:
    size: int = 1


class ToyPair(Toy):
    constructed = 0

    def __init__(self, config):
        super().__init__()
        self.config = config


SPEC = GroupStrategySpec("toy_pair", "Toy pair", ToyConfig, ToyPair)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "GROUP_REGISTRY", MappingProxyType({"toy_pair": SPEC}))
    base = tmp_path / "cache"
    for symbol in ("A", "B", "REF"):
        for day in DAYS:
            cache(base / symbol, symbol, day)
    calls = []
    real = group_research.run_group

    def toy_costs(strategy, start, end, sources):
        calls.append((start, end))
        return real(strategy, start, end, sources, costs())

    monkeypatch.setattr(group_research, "run_group", toy_costs)
    sources = SymbolSources({s: base / s for s in ("A", "B", "REF")})
    return tmp_path, sources, calls


def go(env, text=GRID, **kw):
    tmp_path, sources, _ = env
    path = tmp_path / "pairs.toml"
    path.write_text(text, encoding="utf-8")
    kw.setdefault("dev_only", True)
    return research.run_research(
        path, results_dir=tmp_path / "results", sources=sources,
        config=ResearchConfig(cutoff=CUTOFF), log=lambda *a, **k: None, **kw,
    )  # fmt: skip


def test_two_variants_run_rank_and_log(env):
    out = go(env)
    folder = out["folder"]
    info = json.loads((folder / "research.json").read_text(encoding="utf-8"))
    assert info["mode"] == "group" and info["symbols"] == ["A", "B"]
    assert info["periods"]["development"] == {"start": "2026-01-05", "end": "2026-01-07"}
    assert out["status"] == "dev_only" and out["ranked"] == 2 and out["chosen"]["id"] == "v0000"
    for vid in ("v0000", "v0001"):
        for name in ("trades.csv", "group_legs.csv", "settings.json", "scorecard.json", "daily.csv"):
            assert (folder / "variants" / vid / name).is_file()
    assert "rank" in (folder / "variants.csv").read_text(encoding="utf-8").splitlines()[0]
    lines = read_all(env[0] / "results" / TRIALS_FILE)
    assert len(lines) == 2 and all(r.symbols == ["A", "B"] and r.family == "pairs" for r in lines)
    assert all(r.trades == 3 for r in lines)  # one row per group, never per leg


def test_resume_skips_finished_variants(env):
    go(env)
    assert len(env[2]) == 2
    go(env)
    assert len(env[2]) == 2
    assert len(read_all(env[0] / "results" / TRIALS_FILE)) == 2


def test_dev_only_never_loads_holdout(env, monkeypatch):
    seen = []
    fetch = CacheAdapter.fetch_frame

    def spy(self, *args, **kwargs):
        frame = fetch(self, *args, **kwargs)
        seen.extend(frame["ts"])
        return frame

    monkeypatch.setattr(CacheAdapter, "fetch_frame", spy)
    go(env)
    assert seen and max(seen) < datetime.combine(CUTOFF, datetime.min.time(), UTC)


def test_test_needs_authorization_and_runs_once(env):
    grid = GRID + "[submission]\n" + "\n".join(f'{k} = "{v}"' for k, v in IDENTITY.items())
    out = go(env, grid, dev_only=False)
    assert out["status"] == "dev_only" and out["test"]["status"] == "not_run"
    assert "no user authorization" in (out["folder"] / "report.md").read_text(encoding="utf-8")
    out = go(env, dev_only=False)  # no submission: authorized
    assert out["status"] == "done" and out["test"]["run"] == 1
    assert (out["folder"] / "test.csv").is_file() and len(env[2]) == 5  # 2 + 2 variants (the submission is its own grid) + 1 test
    assert env[2][-1] == (CUTOFF, date(2026, 1, 9))
    assert go(env, dev_only=False)["status"] == "refused"
    assert len(env[2]) == 5
    assert go(env, dev_only=False, retest=True)["test"]["run"] == 2


def test_unavailable_diagnostics_are_listed_with_reasons(env):
    out = go(env)
    info = json.loads((out["folder"] / "research.json").read_text(encoding="utf-8"))
    assert {"monkeys", "entry_screen", "significance", "walk_forward", "news", "profile"} <= set(
        info["unavailable"]
    )
    assert all(info["unavailable"].values())
    assert "group_diagnostics_unavailable" in info["flags"]
    assert "Unavailable for group results" in (out["folder"] / "report.md").read_text("utf-8")
    assert not (out["folder"] / "monkeys.json").exists()


def test_grid_errors(env):
    tmp_path = env[0]
    for text in (GRID.replace("size", "bogus"), 'symbols = ["A", "C"]\n' + GRID):
        path = tmp_path / "bad.toml"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(GridError):
            expand(load_grid(path))
    path = tmp_path / "ok.toml"
    path.write_text('symbols = ["a", "b"]\n' + GRID, encoding="utf-8")
    assert load_grid(path).symbols == ("A", "B")


def test_grid_id_follows_the_group_config(env, monkeypatch):
    path = env[0] / "g.toml"
    path.write_text(GRID, encoding="utf-8")
    spec = load_grid(path)
    before = grid_id(spec, expand(spec)[0])

    @dataclass(frozen=True)
    class Changed(ToyConfig):
        size: int = 7

    monkeypatch.setattr(
        registry, "GROUP_REGISTRY",
        MappingProxyType({"toy_pair": GroupStrategySpec("toy_pair", "x", Changed, ToyPair)}),
    )  # fmt: skip
    assert grid_id(spec, expand(spec)[0]) != before


def test_single_symbol_grid_id_is_unchanged():
    path = Path(__file__).resolve().parents[2] / "research" / "grids" / "orb_example.toml"
    spec = load_grid(path)
    assert grid_id(spec, expand(spec)[0]) == "orb_example_ccd88137"

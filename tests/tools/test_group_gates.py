"""2b-4 group gates, test cases written before the code.

1. A real run folder passes every integrity check; hedge exposure and residual legs are reported.
2. Corrupt copies fail exactly the intended check: dropped leg (legs_match), weight (weights_risk),
   leg net_r (reconciliation), shifted leg entry (joint_fills), malformed unresolved.json
   (unresolved), no marks for an overnight hold (missing_marks).
3. Stress table of a hand-made one-group folder; bootstrap deterministic with its fixed seed.
4. A research folder gets one entry per variant, the folder summary and the "partial" label.
"""

import csv
import json
import shutil
from datetime import datetime, timedelta

import numpy as np
import pytest
from test_group_research import (
    env,  # noqa: F401
    go,
)
from test_group_runner import DAY, Toy, costs, sources  # noqa: F401

from backtester import group_runner
from backtester.analytics.records import read_trades
from backtester.data.sources import SymbolSources
from backtester.tools import group_gates

PARTIAL = "partial (group diagnostics unavailable: see research.json)"
CHECKS = ("legs_match", "weights_risk", "reconciliation", "joint_fills", "unresolved", "missing_marks")


@pytest.fixture
def run(sources, tmp_path):  # noqa: F811
    result = group_runner.run_group(Toy(), DAY, DAY + timedelta(days=1), sources, costs(),
                                    values=(1, 1))
    return group_runner.write_group_results(result, tmp_path / "out", "r", {}), sources


def failing(report):
    return {k for k, v in report["checks"].items() if v}


def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def rewrite(folder, name, edit):
    data = rows(folder / name)
    edit(data)
    group_runner._write_csv(folder / name, list(data[0]), data)


def corrupt(run, tmp_path, name, edit):
    folder = tmp_path / "bad"
    shutil.copytree(run[0], folder)
    if name:
        rewrite(folder, name, edit)
    return folder


def test_clean_run_passes_and_reports(run):
    folder, sources = run  # noqa: F811
    report = group_gates.check_run(folder, sources)
    assert set(report["checks"]) == set(CHECKS)
    assert failing(report) == set() and report["integrity"] == "pass"
    assert report["research_gates"] == PARTIAL
    assert report["residual"]["unresolved_groups"] == 0
    # Toy: A long 1 lot, B short 1 lot, values 1: signed fill sum is the entry price gap, gross the sum
    first = report["hedge_exposure"][0]
    assert first["gross_notional"] == pytest.approx(
        sum(float(r["entry_fill"]) for r in rows(folder / "group_legs.csv")[:2])
    )
    assert first["net_notional"] == pytest.approx(
        float(rows(folder / "group_legs.csv")[0]["entry_fill"])
        - float(rows(folder / "group_legs.csv")[1]["entry_fill"])
    )
    assert report["statistics"]["groups"] == 2


def test_dropped_leg(run, tmp_path):
    folder = corrupt(run, tmp_path, "group_legs.csv", lambda d: d.pop(1))
    assert failing(group_gates.check_run(folder, run[1])) == {"legs_match"}


def test_changed_weight(run, tmp_path):
    def edit(d):
        d[0]["weight"] = float(d[0]["weight"]) + 0.01

    folder = corrupt(run, tmp_path, "group_legs.csv", edit)
    assert failing(group_gates.check_run(folder, run[1])) == {"weights_risk"}


def test_changed_leg_net_r(run, tmp_path):
    def edit(d):
        d[0]["net_r"] = float(d[0]["net_r"]) + 0.01

    folder = corrupt(run, tmp_path, "group_legs.csv", edit)
    assert failing(group_gates.check_run(folder, run[1])) == {"reconciliation"}


def test_shifted_leg_entry(run, tmp_path):
    def edit(d):
        d[1]["entry_time"] = (
            datetime.fromisoformat(d[1]["entry_time"]) + timedelta(minutes=1)
        ).isoformat()

    folder = corrupt(run, tmp_path, "group_legs.csv", edit)
    assert failing(group_gates.check_run(folder, run[1])) == {"joint_fills"}


def test_malformed_unresolved(run, tmp_path):
    folder = corrupt(run, tmp_path, None, None)
    (folder / "unresolved.json").write_text("{not json", encoding="utf-8")
    assert failing(group_gates.check_run(folder, run[1])) == {"unresolved"}


def test_missing_marks_for_an_overnight_hold(run, tmp_path):
    def edit(d):
        for r in d:  # hold every leg over the next Prague midnight: marks are needed
            r["exit_time"] = (
                datetime.fromisoformat(r["exit_time"]) + timedelta(days=1)
            ).isoformat()

    folder = corrupt(run, tmp_path, "group_legs.csv", edit)
    empty = SymbolSources({s: tmp_path / "nothing" / s for s in ("A", "B")})
    report = group_gates.check_run(folder, empty)
    assert failing(report) == {"missing_marks"}
    assert "missing mark" in report["checks"]["missing_marks"][0]
    assert "bootstrap" not in report["statistics"]


def test_open_leg_stale_mark_age(run, tmp_path):
    folder = corrupt(run, tmp_path, None, None)
    (folder / "unresolved.json").write_text(json.dumps([{
        "group_id": "u", "residual": True,
        "open_legs": [{"symbol": "A", "mark_time": "2026-01-06T23:00:00+00:00"}],
    }]), encoding="utf-8")
    report = group_gates.check_run(folder, run[1])
    assert failing(report) == set()
    # run end = DAY + 1 day inclusive -> 2026-01-07 00:00 UTC; 1 hour stale
    assert report["residual"] == {
        "unresolved_groups": 1, "open_legs": [{"group_id": "u", "symbol": "A", "stale_hours": 1.0}]
    }


def test_stress_table_hand_values(run, tmp_path):
    folder = tmp_path / "hand"
    folder.mkdir()
    row = rows(run[0] / "trades.csv")[0] | {
        "r_gross": 1.0, "r_net": 0.6, "spread_r": 0.1, "commission_r": 0.2,
        "swap_r": 0.0, "funding_r": 0.0, "conversion_r": 0.0,
    }
    group_runner._write_csv(folder / "trades.csv", list(row), [row])
    stats = group_gates.statistics(read_trades(folder), np.full(10, 0.1))
    # slippage = 1 - (0.6 + 0.2) - 0.1 = 0.1
    assert stats["net_r"] == pytest.approx(
        {"normal": 0.6, "spread": 0.5, "commission": 0.4, "slippage": 0.5, "all": 0.2}
    )
    assert stats["bootstrap"]["mean"] == pytest.approx(0.1)
    assert stats["bootstrap"]["lower_2_5"] == pytest.approx(0.1)  # constant series: no spread
    series = np.array([1.0, -1, 2, 0, 0.5, -0.5, 1, 1, -2, 0.25])
    assert group_gates.statistics([], series) == group_gates.statistics([], series)
    assert group_gates.statistics([], series)["bootstrap"]["lower_2_5"] < series.mean()


def test_research_folder_entries_and_partial_label(env):  # noqa: F811
    out = go(env)
    report = group_gates.check_research(out["folder"])
    assert set(report["variants"]) == {"v0000", "v0001"}
    assert report["integrity"] == "pass" and report["research_gates"] == PARTIAL
    assert all(v["integrity"] == "pass" for v in report["variants"].values())
    saved = json.loads((out["folder"] / "gates.json").read_text(encoding="utf-8"))
    assert saved["research_gates"] == PARTIAL and set(saved["variants"]) == {"v0000", "v0001"}

"""Results page for group (pair) runs. Spec: design/multi-symbol.md > UI (two-leg 2b-6).
The synthetic "A/B" trades.csv row must never reach the chart, trade list or risk tools."""

from __future__ import annotations

import json

import pytest

from backtester import group_runner
from backtester.ui.pages import results
from backtester.ui.run_paths import group_folder, is_group_run
from tests.test_group_runner import DAY, Toy, costs, sources  # noqa: F401  (fixture)

REFUSAL = "Pair run: the chart and risk tools do not support group runs yet (two-leg 2b-6)"


@pytest.fixture
def group_dir(sources, tmp_path):  # noqa: F811
    result = group_runner.run_group(Toy(), DAY, DAY, sources, costs())
    out = tmp_path / "res"
    folder = group_runner.write_group_results(result, out, "20261008-120000_A-B", {})
    (folder / "unresolved.json").write_text(json.dumps([{"group_id": "x"}, {"group_id": "y"}]))
    (folder / "rejected.csv").write_text("group_id,reason\n2026-01-06,spread too wide\n")
    return out


def test_detection_helper(group_dir, tmp_path):
    assert is_group_run(group_dir / "20261008-120000_A-B")
    plain = tmp_path / "plain"
    plain.mkdir()
    assert not is_group_run(plain)  # no settings.json
    (plain / "settings.json").write_text(json.dumps({"run": {"mode": "single"}}))
    assert not is_group_run(plain)
    (plain / "settings.json").write_text("not json")
    assert not is_group_run(plain)
    assert group_folder("20261008-120000_A-B", group_dir) is not None
    for bad in ("..", "../res", "", "missing"):
        assert group_folder(bad, group_dir) is None


def test_group_run_is_listed_in_the_selector(group_dir):
    (option,) = results.list_runs(group_dir)
    assert option["value"] == "20261008-120000_A-B"
    assert "A, B" in option["label"]


def test_group_page_shows_summary_groups_legs_rejected_unresolved(group_dir):
    text = str(results.layout("20261008-120000_A-B", group_dir))
    assert "Run not found" not in text
    assert "+0.33 R" in text and "+0.67 R" in text  # net / gross R of the one group
    assert "A/B" in text
    assert "Groups closed" in text and "Groups unresolved" in text and "Groups rejected" in text
    assert "group_id=2026-01-05" not in text  # the group id is shown clean
    assert "2026-01-05" in text
    assert "spread too wide" in text
    assert "open exposure, not results" in text
    assert text.count("rs-leg-row") == 2  # two leg rows for the one group
    for column in ("entry_fill", "exit_reason", "net_r", "weight", "quantity"):
        assert column in text


def test_group_page_refuses_chart_and_risk_instead_of_single_symbol_views(group_dir):
    text = str(results.layout("20261008-120000_A-B", group_dir))
    assert REFUSAL in text
    for forbidden in ("rs-trades", "rs-equity", "mc-start", "pf-firm", "rs-symbol"):
        assert forbidden not in text


def test_single_symbol_page_is_unchanged(tmp_path):
    folder = tmp_path / "20261008-120000_XAUUSD"
    folder.mkdir()
    (folder / "summary.json").write_text(json.dumps({"symbols": ["XAUUSD"], "start": "a", "end": "b"}))
    (folder / "settings.json").write_text("{}")
    text = str(results.layout(folder.name, tmp_path))
    assert "rs-trades" in text or "No trades" in text
    assert REFUSAL not in text


def test_research_variant_id_resolves_a_group_variant(group_dir):
    import shutil

    variant = group_dir / "research" / "rid1" / "variants" / "v01"
    shutil.copytree(group_dir / "20261008-120000_A-B", variant)
    assert group_folder("research~rid1~v01", group_dir) == variant
    for bad in ("research~..~v01", "research~rid1~..", "research~rid1~missing"):
        assert group_folder(bad, group_dir) is None

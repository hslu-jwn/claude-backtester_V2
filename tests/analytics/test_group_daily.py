"""2b-2 test cases (written before implementation): group daily MTM from leg pseudo-trades.

1. Closed intraday groups from a real run: series sum == trades.csv r_net, no double counting.
2. Overnight hold over a Prague cut, asymmetric weights 2/3 and 1/3, opposite directions.
3. Stale mark for a market without a candle at the cut; candles after the cut are ignored.
4. DST change day 2026-10-25: cuts at 22:00 UTC (summer) then 23:00 UTC (winter).
5. No lookahead: appending later candles never changes the series.
6. Legacy group-2a-3 folder (no stop_distance) is read by deriving it from settings.json.
"""

import csv
import json
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from m1_frames import m1
from test_group_runner import DAY, START, Toy, at, costs, sources  # noqa: F401

from backtester import group_runner
from backtester.analytics.daily import daily_group_net_r_mtm, read_group_legs
from backtester.data.cache import cache_path
from backtester.data.sources import SymbolSources


def write_cache(root, symbol, day, rows):
    path = cache_path(root, symbol, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    m1(*((t, p, p, p, p, 1, 0) for t, p in rows), day=day.isoformat()).to_parquet(path, index=False)


def leg(symbol, direction, entry, fill_exit, d, w, t0, t1, net, **kw):
    return dict.fromkeys(group_runner.LEG_COLUMNS, 0.0) | {
        "group_id": "g", "leg_id": 0, "symbol": symbol, "direction": direction, "quantity": 1,
        "weight": w, "D": 1, "entry_time": t0.isoformat(), "exit_time": t1.isoformat(),
        "chart_entry": entry, "entry_fill": entry, "chart_exit": fill_exit,
        "exit_fill": fill_exit, "exit_reason": "signal", "gross_r": net, "net_r": net,
        "stop_distance": d} | kw


def folder_with(tmp_path, rows, columns=group_runner.LEG_COLUMNS, settings=None):
    folder = tmp_path / "run"
    folder.mkdir()
    group_runner._write_csv(folder / "group_legs.csv", columns, rows)
    if settings:
        (folder / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    return folder


def srcs(tmp_path, data):
    """data: {symbol: {day: [(HH:MM, close), ...]}}"""
    for s, days in data.items():
        for day, rows in days.items():
            write_cache(tmp_path / s, s, day, rows)
    return SymbolSources({s: tmp_path / s for s in data})


def test_column_appended_and_version():
    assert group_runner.LEG_COLUMNS[-1] == "stop_distance"


def test_intraday_runs_sum_equals_trades_and_counts_groups_once(sources, tmp_path):  # noqa: F811
    result = group_runner.run_group(Toy(), DAY, DAY + timedelta(days=1), sources, costs(),
                                    values=(1, 1))
    assert len(result.closed) == 2
    folder = group_runner.write_group_results(result, tmp_path / "out", "r", {})
    assert json.loads((folder / "settings.json").read_text())["artifact_version"] == "group-2b-2"
    with (folder / "trades.csv").open(newline="", encoding="utf-8") as f:
        total = sum(float(r["r_net"]) for r in csv.DictReader(f))
    legs = read_group_legs(folder)
    assert len(legs) == 4  # two groups x two legs
    series = daily_group_net_r_mtm(folder, DAY, DAY + timedelta(days=1), sources)
    assert series.sum() == pytest.approx(total, abs=1e-9)
    assert series == pytest.approx([result.closed[0].r_net, result.closed[1].r_net])
    # stop_distance is the frozen tick-rounded distance: A 2, B 1
    assert [x.initial_stop for x in legs[:2]] == [100 - 2, 100 + 1]


# Mon 2026-01-05 10:00Z -> Tue 01-06 10:00Z, cut at 01-05 23:00Z (Prague midnight, winter).
# A long entry 100, d=2, w=2/3 -> (P-100)/3; B short entry 50, d=1, w=1/3 -> (50-P)/3.
MON, TUE = date(2026, 1, 5), date(2026, 1, 6)
T0, T1 = datetime(2026, 1, 5, 10, tzinfo=UTC), datetime(2026, 1, 6, 10, tzinfo=UTC)


def overnight_rows():
    return [leg("A", "long", 100, 104, 2, 2 / 3, T0, T1, 4 / 3),
            leg("B", "short", 50, 51, 1, 1 / 3, T0, T1, -1 / 3, leg_id=1)]


def test_overnight_asymmetric_pair_hand_values(tmp_path):
    s = srcs(tmp_path, {
        "A": {MON: [("10:00", 100), ("22:58", 90), ("22:59", 103), ("23:00", 500)]},
        "B": {MON: [("10:00", 50), ("22:30", 40), ("22:59", 52), ("23:00", 500)]},
    })
    folder = folder_with(tmp_path, overnight_rows())
    series = daily_group_net_r_mtm(folder, MON, TUE, s)
    # Mon: A +3/3 = 1, B (50-52)/3 = -2/3 -> 1/3 (A alone 1, B alone -2/3). Tue: 1 - 1/3.
    assert series == pytest.approx([1 / 3, 2 / 3])
    assert series.sum() == pytest.approx(1.0, abs=1e-9)


def test_stale_mark_for_market_without_candle_at_cut(tmp_path):
    s = srcs(tmp_path, {
        "A": {MON: [("10:00", 100), ("22:59", 103)]},
        "B": {MON: [("10:00", 50), ("22:30", 52), ("23:30", 70)]},  # last close before cut: 52
    })
    series = daily_group_net_r_mtm(folder_with(tmp_path, overnight_rows()), MON, TUE, s)
    assert series == pytest.approx([1 / 3, 2 / 3])


def test_no_lookahead_later_candles_change_nothing(tmp_path):
    data = {"A": {MON: [("10:00", 100), ("22:59", 103)]}, "B": {MON: [("10:00", 50), ("22:59", 52)]}}
    s = srcs(tmp_path, data)
    folder = folder_with(tmp_path, overnight_rows())
    before = daily_group_net_r_mtm(folder, MON, TUE, s)
    write_cache(tmp_path / "A", "A", TUE, [("10:30", 999)])
    write_cache(tmp_path / "B", "B", TUE, [("10:30", 1)])
    assert np.array_equal(daily_group_net_r_mtm(folder, MON, TUE, s), before)


def test_dst_change_day_cuts(tmp_path):
    # Fri 10-23 10:00Z -> Tue 10-27 10:00Z. Cuts: 10-23 22:00Z, 10-24 22:00Z (CEST),
    # 10-25 23:00Z, 10-26 23:00Z (CET). A long entry 100, d=2, w=1/2 -> (P-100)/4; B flat at 50.
    fri, mon, tue = date(2026, 10, 23), date(2026, 10, 26), date(2026, 10, 27)
    t0, t1 = datetime(2026, 10, 23, 10, tzinfo=UTC), datetime(2026, 10, 27, 10, tzinfo=UTC)
    flat = [("10:00", 50), ("21:59", 50), ("22:59", 50)]
    s = srcs(tmp_path, {
        "A": {fri: [("21:59", 104), ("22:00", 999)],
              date(2026, 10, 24): [("21:59", 108), ("22:00", 999)],
              date(2026, 10, 25): [("21:59", 777), ("22:59", 112), ("23:00", 888)],
              mon: [("22:59", 116)], tue: [("10:00", 120)]},
        "B": {d: flat for d in (fri, date(2026, 10, 24), date(2026, 10, 25), mon, tue)},
    })
    rows = [leg("A", "long", 100, 120, 2, .5, t0, t1, 5),
            leg("B", "short", 50, 50, 1, .5, t0, t1, 0, leg_id=1)]
    # Fri cut value (104-100)/4=1; cuts 2,3,4 -> 2,3,4; exit 5. Weekend cuts roll to Monday.
    series = daily_group_net_r_mtm(folder_with(tmp_path, rows), fri, tue, s)
    assert series == pytest.approx([1, 3, 1])


def test_legacy_folder_derives_stop_distance(tmp_path):
    cols = group_runner.LEG_COLUMNS[:-1]
    rows = [{k: v for k, v in r.items() if k != "stop_distance"} for r in overnight_rows()]
    # d = w * D / (q * v) with q = D = 1, v = 1/3: A (2/3)/(1/3) = 2, B (1/3)/(1/3) = 1
    folder = folder_with(tmp_path, rows, cols, {"artifact_version": "group-2a-3",
                                                "values": {"A": 1 / 3, "B": 1 / 3}})
    a, b = read_group_legs(folder)
    assert abs(a.entry - a.initial_stop) == pytest.approx(2)
    assert abs(b.entry - b.initial_stop) == pytest.approx(1)

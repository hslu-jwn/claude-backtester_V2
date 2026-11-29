"""I-155 census (return-blind): perp-spot deviation entries on 5 Binance coins, development 2020-2023.

Card knowledge/ideas.md › I-155, registered 2026-11-29 (aa51880) before any hourly data. No trade return is computed:
entries and exits use only the premium d; the power line uses random-timed windows (signal-free).
  download : hourly spot + USD-M perp klines 2019-12 .. 2023-12 -> data/cache/binance_1h/{spot,perp}/klines_1h/
  census   : entries per coin and year, mean hold, signal-free sd of the hedged position, M4 pass chance
Run: .venv/Scripts/python.exe research/screens/2026-11-29_i155_perp_spot_census.py download | census | selftest
"""

import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

from backtester.data import binance_wide as bw

ROOT = Path("data/cache/binance_1h")
COINS = ("BTC", "ETH", "BNB", "DOGE", "ADA")
ENTRY_D, MAX_H, COST_BP = 1.795 / 1095, 30 * 24, 30.0
START, END = pd.Timestamp("2020-01-01", tz="UTC"), pd.Timestamp("2023-12-31 23:00", tz="UTC")
T_GATE, M4 = 3.0, 0.15


def download():
    for c in COINS:
        for kind, prefix in (("spot", f"data/spot/monthly/klines/{c}USDT/1h/"),
                             ("perp", f"data/futures/um/monthly/klines/{c}USDT/1h/")):
            path = ROOT / kind / "klines_1h" / f"{c}USDT.csv"
            bw._append_months(path, prefix, bw.KCOLS, "open_time", "2019-11", "2023-12", bw._fetch)
            print(c, kind, path.exists(), flush=True)


def download_test():
    """Months 2024-01 .. 2026-10 appended (for a return-blind entry count only; no test return is read)."""
    for c in COINS:
        for kind, prefix in (("spot", f"data/spot/monthly/klines/{c}USDT/1h/"),
                             ("perp", f"data/futures/um/monthly/klines/{c}USDT/1h/")):
            path = ROOT / kind / "klines_1h" / f"{c}USDT.csv"
            bw._append_months(path, prefix, bw.KCOLS, "open_time", "2023-12", "2026-10", bw._fetch)
            print(c, kind, flush=True)


def census_test():
    """Return-blind: entries and holds after the paper's sample (2024-04 .. 2026-10); d only, no price return."""
    a, b = pd.Timestamp("2024-04-01", tz="UTC"), pd.Timestamp("2026-10-31 23:00", tz="UTC")
    n = 0
    for c in COINS:
        s, p = closes("spot", c), closes("perp", c)
        j = pd.concat([s, p], axis=1, keys=["s", "p"], sort=True).dropna().loc[a:b]
        tr = trades(j.p / j.s - 1)
        n += len(tr)
        print(f"{c}: {len(tr)} entries, by year {pd.Series([x.year for x, _ in tr]).value_counts().sort_index().to_dict()}")
    print(f"test-period entries: {n}")


def closes(kind, c):
    d = pd.read_csv(ROOT / kind / "klines_1h" / f"{c}USDT.csv", usecols=["open_time", "close"])
    t = d.open_time.astype("int64")
    t = np.where(t > 1e14, t // 1000, t)  # spot archives switched to microseconds in 2025; guard anyway
    return pd.Series(d.close.to_numpy(float), index=pd.to_datetime(t, unit="ms", utc=True)).sort_index()


def trades(d):
    """(entry hour, exit hour) from the premium only: enter at the next open after d > ENTRY_D, exit at the first
    close with d <= 0 or after MAX_H hours."""
    out, i, v, idx = [], 0, d.to_numpy(), d.index
    while i < len(v) - 1:
        if v[i] > ENTRY_D:
            j = i + 1
            while j < len(v) - 1 and v[j] > 0 and j - (i + 1) < MAX_H:
                j += 1
            out.append((idx[i + 1], idx[j]))
            i = j + 1
        else:
            i += 1
    return out


def census():
    fund_all = {c: bw.read_funding(f"{c}USDT") for c in COINS}
    rng, rows, sds = np.random.default_rng(1), [], []
    for c in COINS:
        s, p = closes("spot", c), closes("perp", c)
        j = pd.concat([s, p], axis=1, keys=["s", "p"]).dropna().loc[START:END]
        d = j.p / j.s - 1
        tr = trades(d)
        holds = [(b - a) / pd.Timedelta(hours=1) for a, b in tr]
        for a, _ in tr:
            rows.append((c, a.year))
        # signal-free: the same hedged position over random start hours with the census hold lengths
        f = fund_all[c]
        r = []
        for h in holds or [24]:
            k = int(rng.integers(0, len(j) - int(h) - 2))
            a, b = j.index[k], j.index[k + int(h)]
            leg = (j.s.iloc[k + int(h)] / j.s.iloc[k] - 1) - (j.p.iloc[k + int(h)] / j.p.iloc[k] - 1)
            r.append((leg + f[(f.index > a) & (f.index < b)].sum()) * 1e4)
        sds.append(np.std(r, ddof=1) if len(r) > 1 else np.nan)
        print(f"{c}: {len(tr)} entries, mean hold {np.mean(holds) if holds else 0:.0f} h, "
              f"share of hours above the band {(d > ENTRY_D).mean():.3f}, random-window sd {sds[-1]:.0f} bp")
    e = pd.DataFrame(rows, columns=["coin", "year"])
    print("entries by year:", e.groupby("year").size().to_dict())
    n, sd = len(e), float(np.nanmean(sds))
    for edge in (30, 60, 100):  # assumed net bp per trade (halved paper, after our 30 bp)
        t = edge / (sd / np.sqrt(n)) if n else 0
        print(f"edge {edge} bp: t ~{t:.2f}, pass chance {1 - NormalDist().cdf(T_GATE - t):.2f}")
    print(f"n {n}, pooled sd ~{sd:.0f} bp; PARK if the pass chance at the expected edge < {M4:.0%}")


def bars(kind, c):
    d = pd.read_csv(ROOT / kind / "klines_1h" / f"{c}USDT.csv", usecols=["open_time", "open", "close"])
    t = d.open_time.astype("int64")
    t = np.where(t > 1e14, t // 1000, t)
    return d[["open", "close"]].set_axis(pd.to_datetime(t, unit="ms", utc=True)).sort_index()


def run():
    """The one development look (card I-155): long spot / short perp, entry at the next hourly open, exit at the close
    where d <= 0 (or 30 days), funding strictly inside, 30 bp. Reported only: exit at the next open, placebo +7 days."""
    rows = []
    for c in COINS:
        s, p = bars("spot", c), bars("perp", c)
        j = pd.concat([s, p], axis=1, keys=["s", "p"], sort=True).dropna().loc[START:END]
        d = j[("p", "close")] / j[("s", "close")] - 1
        f = bw.read_funding(f"{c}USDT")
        pos = {t: k for k, t in enumerate(j.index)}
        for a, b in trades(d):
            ka, kb = pos[a], pos[b]
            for label, ea, eb in (("rule", ka, kb), ("next_open", ka, min(kb + 1, len(j) - 1)),
                                  ("placebo", min(ka + 168, len(j) - 1), min(kb + 168, len(j) - 1))):
                s0 = j[("s", "open")].iloc[ea]
                p0 = j[("p", "open")].iloc[ea]
                exit_open = label == "next_open"
                s1 = j[("s", "open" if exit_open else "close")].iloc[eb]
                p1 = j[("p", "open" if exit_open else "close")].iloc[eb]
                t0, t1 = j.index[ea], j.index[eb] + (pd.Timedelta(0) if exit_open else pd.Timedelta(hours=1))
                fund = f[(f.index > t0) & (f.index < t1)].sum()
                gross = ((s1 / s0 - 1) - (p1 / p0 - 1) + fund) * 1e4
                rows.append((label, c, a, gross, fund * 1e4))
    r = pd.DataFrame(rows, columns=["label", "coin", "entry", "gross", "fund"])
    x = r[r.label == "rule"].copy()
    x["net"], x["net2"] = x.gross - COST_BP, x.gross - 2 * COST_BP
    wk = x.groupby(x.entry.dt.to_period("W")).net.mean()
    t = wk.mean() / (wk.std(ddof=1) / np.sqrt(len(wk)))
    h1, h2 = x[x.entry.dt.year <= 2021].net.mean(), x[x.entry.dt.year >= 2022].net.mean()
    no2 = wk.drop(wk.nlargest(2).index).mean()
    gates = {"net > 0": x.net.mean() > 0, "t >= 3.0": t >= T_GATE, "halves": h1 > 0 and h2 > 0,
             "doubled > 0": x.net2.mean() > 0, "without 2 best weeks > 0": no2 > 0}
    print(f"I-155: {len(x)} trades, {len(wk)} weeks; gross {x.gross.mean():+.1f} bp (funding {x.fund.mean():+.1f}), "
          f"net {x.net.mean():+.1f}, week-cluster t {t:.2f}; halves {h1:+.1f} (n {int((x.entry.dt.year <= 2021).sum())}) / "
          f"{h2:+.1f} (n {int((x.entry.dt.year >= 2022).sum())}); doubled {x.net2.mean():+.1f}; without 2 best weeks {no2:+.1f}")
    print("gates:", {k: bool(v) for k, v in gates.items()}, "->", "PASSED" if all(gates.values()) else "FAILED")
    print("by coin net:", x.groupby("coin").net.mean().round(1).to_dict())
    for lab in ("next_open", "placebo"):
        y = r[r.label == lab]
        print(f"report only, {lab}: net {(y.gross - COST_BP).mean():+.1f} bp")


def selftest():
    idx = pd.date_range("2020-01-01", periods=8, freq="h", tz="UTC")
    d = pd.Series([0, 0.002, 0.001, 0.0005, -0.0001, 0, 0.003, 0.0], index=idx)
    assert trades(d) == [(idx[2], idx[4]), (idx[7], idx[7])], trades(d)
    print("selftest ok")


if __name__ == "__main__":
    {"download": download, "census": census, "run": run, "selftest": selftest, "download_test": download_test, "census_test": census_test}[sys.argv[1]]()

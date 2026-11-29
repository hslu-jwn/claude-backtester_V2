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


def selftest():
    idx = pd.date_range("2020-01-01", periods=8, freq="h", tz="UTC")
    d = pd.Series([0, 0.002, 0.001, 0.0005, -0.0001, 0, 0.003, 0.0], index=idx)
    assert trades(d) == [(idx[2], idx[4]), (idx[7], idx[7])], trades(d)
    print("selftest ok")


if __name__ == "__main__":
    {"download": download, "census": census, "selftest": selftest}[sys.argv[1]]()

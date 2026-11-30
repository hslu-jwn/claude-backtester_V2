"""I-157 census, return-blind (rule frozen in knowledge/ideas.md I-157, 74e6dbd, before this ran).

Counts entries and holds of the frozen z-score rule per share-class pair on development data (2016-01 .. 2021-09-13)
WITHOUT reading any trade return; the signal-free sd of the equal-notional pair return over random windows of the
census hold lengths; the Abdi-Ranaldo cost; then M4 (c = cost / sd) and the pass chance at the halved guess.
"""

import math

import numpy as np
import pandas as pd

PAIRS = [("GOOG", "GOOGL"), ("BRK.A", "BRK.B"), ("FOX", "FOXA"), ("NWS", "NWSA"), ("LBRDA", "LBRDK"), ("UA", "UAA"),
         ("DISCA", "DISCK"), ("Z", "ZG"), ("BF.A", "BF.B"), ("HEI", "HEI.A"), ("LEN", "LEN.B"), ("LSXMA", "LSXMK"),
         ("FWONA", "FWONK"), ("BATRA", "BATRK"), ("QRTEA", "QRTEB")]
END = "2021-09-13"
LOOK, Z, MAX_HOLD = 60, 2.0, 10
GUESS_HALVED_BP = 20.0


def bars(sym):
    d = pd.read_csv(f"data/cache/alpaca_1d/{sym}.csv", usecols=["ts", "open", "high", "low", "close"])
    d.index = pd.to_datetime(d.ts, utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    return d[d.index <= END]


def ar_half_spread_bp(d):
    eta = (np.log(d.high) + np.log(d.low)) / 2
    c = np.log(d.close)
    s2 = 4 * (c - eta) * (c - eta.shift(-1))
    m = s2.groupby(d.index.str[:7]).mean().clip(lower=0) ** 0.5
    return float(np.nanmedian(m)) / 2 * 1e4


def census(a, b):
    da, db = bars(a), bars(b)
    days = da.index.intersection(db.index)
    ca, cb = da.close[days].to_numpy(), db.close[days].to_numpy()
    s = np.log(ca) - np.log(cb)
    entries, holds, i = [], [], LOOK
    while i < len(days) - 1:
        h = s[i - LOOK:i]
        m, sd = h.mean(), h.std(ddof=1)
        z, zp = (s[i] - m) / sd, (s[i - 1] - m) / sd
        if not ((z > Z and zp <= Z) or (z < -Z and zp >= -Z)):
            i += 1
            continue
        j = i + 1  # entry at day i+1 open; exit at the first close crossing m, or the 10th close
        while j < len(days) - 1 and j - i < MAX_HOLD and np.sign(s[j] - m) == np.sign(s[i] - m):
            j += 1
        entries.append(days[i])
        holds.append(j - i)
        i = j + 1
    cost = 0.5 * sum(2 * (ar_half_spread_bp(d) + 1.0) for d in (da, db)) + 0.5
    return days, ca, cb, entries, holds, cost


rng = np.random.default_rng(157)
rows, all_entries, all_holds, all_costs, samples = [], [], [], [], []
for a, b in PAIRS:
    days, ca, cb, entries, holds, cost = census(a, b)
    sd_pair = float("nan")
    if holds:
        sm = []
        for _ in range(4000):  # signal-free: random start days, the census hold lengths, direction-free sd
            k = int(rng.choice(holds))
            t0 = int(rng.integers(LOOK, len(days) - k))
            sm.append(1e4 * 0.5 * ((ca[t0 + k] / ca[t0] - 1) - (cb[t0 + k] / cb[t0] - 1)))
        sd_pair = float(np.std(sm, ddof=1))
        samples += sm[: 4000 * len(holds) // 50 or 1]
    rows.append((f"{a}/{b}", len(days), len(entries), np.mean(holds) if holds else 0, cost, sd_pair))
    all_entries += entries
    all_holds += holds
    all_costs += [cost] * len(entries)

print(f"{'pair':14s} {'days':>5s} {'entries':>7s} {'hold':>5s} {'cost bp':>7s} {'sd bp':>7s} {'c':>6s}")
for p, nd, ne, mh, cost, sd in rows:
    print(f"{p:14s} {nd:5d} {ne:7d} {mh:5.1f} {cost:7.1f} {sd:7.0f} {cost / sd if sd == sd else float('nan'):6.3f}")
n = len(all_entries)
weeks = len({pd.Timestamp(e).strftime("%G-%V") for e in all_entries})
cost = float(np.mean(all_costs))
w_sd = [r[5] for r in rows for _ in range(r[2])]
sd = float(np.sqrt(np.mean(np.square(w_sd))))  # entry-weighted pooled signal-free sd
c = cost / sd
se = sd / math.sqrt(n)
true_net = GUESS_HALVED_BP - cost
pass_chance = 0.5 * math.erfc((3.0 - true_net / se) / math.sqrt(2))
print(f"\nentries {n} on {weeks} distinct ISO weeks; mean hold {np.mean(all_holds):.1f} d; mean cost {cost:.1f} bp")
print(f"pooled signal-free sd {sd:.0f} bp; c = {c:.4f} (close if > 0.03); MDE at t 3 = {3 * se:.0f} bp net")
print(f"pass chance at halved guess {GUESS_HALVED_BP:.0f} bp gross (net {true_net:.1f}): {pass_chance:.3f} (PARK if < 0.15)")

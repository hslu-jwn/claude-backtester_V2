"""I-156 census, return-blind (rule frozen in knowledge/ideas.md I-156 before this ran).

Counts entries and holds of the frozen z-score rule on development data (2020-01-01 .. 2023-12-31) WITHOUT reading
any trade return or direction outcome; then the signal-free sd of the equal-notional pair return over random windows
of the census's hold lengths (direction-free: |pair return| distribution only enters through its sd), and M4.
"""
import math
from datetime import UTC, date, datetime, time

import numpy as np

from backtester.data.sources import DEFAULT_SOURCES
from backtester.tools.entry_screen import load_m1

START, END = date(2020, 1, 1), date(2023, 12, 31)
COST_BP = 12.0  # 10 bp taker + 2 bp slippage per unit gross notional (funding excluded here)
GUESS_HALVED_BP = 50.0


def closes(symbol):
    d = load_m1(symbol, DEFAULT_SOURCES, START, END)
    ts = np.array(d.open_s.tolist()) + 60
    c = np.array(d.close.tolist())
    days = np.arange(np.datetime64(START, "D"), np.datetime64(END, "D") + np.timedelta64(1, "D"))
    cut = days.astype("datetime64[s]").astype(np.int64)
    idx = np.searchsorted(ts, cut, side="right") - 1
    ok = idx >= 0
    return {str(days[i]): c[idx[i]] for i in range(len(days)) if ok[i] and cut[i] - ts[idx[i]] < 86400}


a, b = closes("BTCUSDT"), closes("ETHUSDT")
days = sorted(set(a) & set(b))
s = np.array([math.log(a[d]) - math.log(b[d]) for d in days])
entries, holds, i = [], [], 120
while i < len(days):
    h = s[i - 120:i]
    m, sd = h.mean(), h.std(ddof=1)
    z, zp = (s[i] - m) / sd, (s[i - 1] - m) / sd
    if not ((z > 2 and zp <= 2) or (z < -2 and zp >= -2)):
        i += 1
        continue
    j = i + 1
    while j < len(days) and j - i < 20 and np.sign(s[j] - m) == np.sign(s[i] - m):
        j += 1
    j = min(j, len(days) - 1)
    entries.append(days[i]); holds.append(j - i)
    i = j + 1
n = len(entries)
mean_hold = float(np.mean(holds))
print(f"aligned days {len(days)} ({days[0]} .. {days[-1]}); entries {n}; mean hold {mean_hold:.1f} d")
print("entries by year:", {y: sum(e.startswith(y) for e in entries) for y in ("2020", "2021", "2022", "2023")})
# signal-free sd: equal-notional pair return 0.5*(r_A - r_B) over random windows with the census hold lengths
rng = np.random.default_rng(156)
px_a = np.array([a[d] for d in days]); px_b = np.array([b[d] for d in days])
samples = []
for _ in range(20000):
    k = int(rng.choice(holds))
    t0 = int(rng.integers(120, len(days) - k))
    samples.append(1e4 * 0.5 * ((px_a[t0 + k] / px_a[t0] - 1) - (px_b[t0 + k] / px_b[t0] - 1)))
sd_bp = float(np.std(samples, ddof=1))
c = COST_BP / sd_bp
mde = 3.0 * sd_bp / math.sqrt(n) if n else float("inf")
# pass chance: P(t >= 3) when the true net mean = halved guess - cost
true_net = GUESS_HALVED_BP - COST_BP
se = sd_bp / math.sqrt(n) if n else float("inf")
pass_chance = 0.5 * math.erfc((3.0 - true_net / se) / math.sqrt(2)) if n else 0.0
print(f"signal-free sd {sd_bp:.0f} bp per pair; c = {c:.4f} (close if > 0.03); MDE at t 3 = {mde:.0f} bp net")
print(f"pass chance at halved guess {GUESS_HALVED_BP:.0f} bp gross (net {true_net:.0f}): {pass_chance:.3f} (PARK if < 0.15)")

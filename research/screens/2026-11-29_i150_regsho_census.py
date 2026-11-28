"""I-150 census (return-blind): Reg SHO threshold-list exits / entries of Nasdaq names in the US top-1,000.

Card knowledge/ideas.md › I-150, registered 2026-11-29 (6b101e2) before any download. No price is read here.
  download : Nasdaq daily threshold files 2016-03-01 .. 2021-09-13 -> data/cache/regsho_nasdaq/ (1 request / s)
  census   : exit / entry events in the top-1,000 (event month), independent event dates; PARK under 800 exits (M4)
Run: .venv/Scripts/python.exe research/screens/2026-11-29_i150_regsho_census.py download | census
"""

import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

OUT = Path("data/cache/regsho_nasdaq")
UNI = Path("data/cache/alpaca_meta/universe.csv")
URL = "https://www.nasdaqtrader.com/dynamic/symdir/regsho/nasdaqth{:%Y%m%d}.txt"
FIRST, LAST = pd.Timestamp("2016-03-01"), pd.Timestamp("2021-09-13")
DEV_FIRST = pd.Timestamp("2016-04-01")
M4_EXITS, EXIT_AFTER, ENTRY_AFTER = 800, 5, 20


def download():
    OUT.mkdir(parents=True, exist_ok=True)
    for d in pd.bdate_range(FIRST, LAST):
        p = OUT / f"{d:%Y%m%d}.txt"
        if p.exists():
            continue
        r = subprocess.run(["curl", "-s", "-f", "-L", "-A", "Mozilla/5.0", "--max-time", "30", URL.format(d)],
                           check=False, capture_output=True)  # holidays answer 404: skipped
        if r.returncode == 0 and r.stdout.startswith(b"Symbol|"):
            p.write_bytes(r.stdout)
        time.sleep(1.0)
    print(f"{len(list(OUT.glob('*.txt')))} files")


def listed():
    """day -> set of symbols on the list (the file of that date)."""
    out = {}
    for p in sorted(OUT.glob("*.txt")):
        d = pd.read_csv(p, sep="|", dtype=str).dropna(subset=["Symbol"])
        d = d[d["Reg SHO Threshold Flag"].str.strip() == "Y"]
        out[pd.Timestamp(p.stem)] = set(d.Symbol.str.strip())
    return out


def events(days):
    """(kind, day, symbol): exit = first day absent after >= 5 listed days; entry = first listed day after >= 20 absent."""
    order = sorted(days)
    run, gap, ev = {}, {}, []
    for day in order:
        now = days[day]
        for s in set(run) | now:
            if s in now:
                if gap.get(s, ENTRY_AFTER) >= ENTRY_AFTER and run.get(s, 0) == 0:
                    ev.append(("entry", day, s))
                run[s], gap[s] = run.get(s, 0) + 1, 0
            else:
                if run.get(s, 0) >= EXIT_AFTER:
                    ev.append(("exit", day, s))
                run[s], gap[s] = 0, gap.get(s, 0) + 1
    return pd.DataFrame(ev, columns=["kind", "day", "symbol"])


def census():
    e = events(listed())
    u = pd.read_csv(UNI)
    members = set(zip(u.month, u.symbol))
    e = e[(e.day >= DEV_FIRST) & (e.day <= LAST)]
    e = e[[(f"{d:%Y-%m}", s) in members for d, s in zip(e.day, e.symbol)]]
    for kind in ("exit", "entry"):
        x = e[e.kind == kind]
        print(f"{kind}: {len(x)} top-1,000 events on {x.day.nunique()} dates, {x.symbol.nunique()} names; "
              f"by year {x.day.dt.year.value_counts().sort_index().to_dict()}")
    n = (e.kind == "exit").sum()
    print("PARK on M4: under 800 exits" if n < M4_EXITS else "enough exits for the one look")


def selftest():
    days = {pd.Timestamp(f"2020-01-{i:02d}"): ({"A"} if 2 <= i <= 7 else set()) | ({"B"} if i == 9 else set())
            for i in range(1, 11)}
    e = events(days)
    assert list(map(tuple, e[e.kind == "exit"][["day", "symbol"]].values)) == [(pd.Timestamp("2020-01-08"), "A")]
    assert set(e[e.kind == "entry"].symbol) == {"A", "B"}
    print("selftest ok")


if __name__ == "__main__":
    {"download": download, "census": census, "selftest": selftest}[sys.argv[1]]()

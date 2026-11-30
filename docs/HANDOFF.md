# Handoff

Read first in every session; rewritten at every `End.` (about 60 lines, current state only; history in git, results in
`research/ledger.csv`, plan in `docs/ROADMAP.md`).

## Where things are (2026-11-30, `End.` of the Continue.Research Mode=auto run 2026-11-27 .. 30)

- **Repo:** branch `v2-6-research` (pushed); `main` is behind, merge only on the user's word. Full suite and ruff at
  End.: see the End. commit message (6,114 passed, 14 skipped, 4 xfailed on 2026-11-29). `tools/notify.py` hook trace
  committed (the user's yes, 2026-11-27).
- **Strategies alive (goal 2):** Strategy 20 crypto taker-flow sort (test passed +147 bp a week, t 3.76; plan on ~+60 to
  +90, M10); Strategy 19 carry forward only; I-109 Treasury month-end (dev +18.4 bp t 4.42; the live future earns the
  raw window move, plan ~+10 bp per micro and month-end, Open 2).
- **Forward logs:** none written yet; first rows on 2026-12-03 (task `monthly-forward-logs`). Shelf (M3): I-100, I-84,
  I-98, H11, I-71, I-143, I-109 (DGS10 and IEF). Forward-only: I-134, I-135, I-147 (frozen flow + carry composite,
  first complete week 2026-12-07). Forward book `research/screens/2026-11-27_forward_book.py report` (reporting only).
- **12-03 task rehearsed (2026-11-29):** steps 3-5 run in a mirror folder with an empty `research/forward/`: all 19
  commands exit 0, I-147 canary reproduces I-78 (186 weeks, +145.0, t 3.24). Step 2 (MT5) not rehearsed.
- **This run (all in `docs/research-log.md`):** audit of the forward chain, fixes A1 late Binance archive guard, A3
  Strategy 19 missing-price guard, A5 I-143 raw pre-market, A6 complete-month share universe (A2 withdrawn, A4 = the
  I-109 raw-window note). Ten harvest batches T0172-T0225 (60 tasks, canaries all pass): cards I-149 .. I-155, six
  parked on M4 before any data, I-155 perp-spot convergence killed (net +26 bp, t 4.65, doubled cost -3.7, placebo
  -8.8; 12 entries since 2024-04, dead at any fee). Auto decision 10: harvesting stopped, the free-data idea space on
  our venues is exhausted; dead ends in `knowledge/topics/cost-wall.md` stop list.
- **Process slip (recorded):** a share dress rehearsal printed the I-105 / I-143 values of 2026-11-18 / 19; no decision,
  size or rule uses them.
- **Reading:** the binding constraints are sample length (shares from 2016, crypto from 2020) and verdict power, not
  idea supply. New edges need a new lever from the user (Open 3).

## Accepted / decided by the user (do not ask again; older ones in git history)

- 2026-11-30: blanket ok ("I allow ok for everything you dont need my explicit help yet"): steps that waited only
  for an ok are accepted (two-leg 2b, V2.4b, V2.6d, V2.8, V2.4e built parts); 2c has its go. Still the user's:
  defaults (costs, spread table, risk), live orders and money, merges to `main`, sign-ups and purchases, trading rules.
- 2026-11-28 (auto run): Opus may (1) edit the scheduled task `monthly-forward-logs`, (2) change shared code
  (analytics/, tools/, data/ readers, gates) without asking, never defaults or live/, each change tested, committed
  and sent on Telegram, (3) run a one-time test itself for a candidate that passes every pre-registered development
  gate. Opus takes its own pick otherwise. Audit fixes A1, A3, A5, A6 approved ("Yes, fix both" and the run go).
- 2026-11-28: I-149 parked on power, no return read.
- 2026-11-27: M13 rule P, I-147 forward composite, forward book, goal-1 freeze; empirical priors not yet.
- 2026-11-26: Codex out; route its work to Claude sonnet / haiku subagents.
- 2026-11-18: I-109 on CME Micro 10-Year Yield futures via IBKR (1 contract, first 6 month-ends, orders by hand);
  Strategy 20 at a prop firm not pursued; no paid futures data; rules M2, M4-M12, T-21, T-24, T-25.
- 2026-11-17 and earlier: M1, M3; shelf loggers and the monthly task; crypto split; Mode=manual|auto.

## Open (needs the user)

1. **Next lever (asked at End. 2026-11-30, no answer yet):** settle the ICT rules (report
   `knowledge/research/reports/2026-11-19_idea-sources-and-ict.md` B, Opus's pick), or paid data (pre-2016 US share
   prices reopen I-148 / I-154-type share cards; futures data reopens I-142), or the IBKR account for I-109.
2. **I-109 live plan:** test net on the raw window +14.4 bp (t 1.49), not the registered +24.9; plan ~+10 bp (~$10) per
   micro and month-end after shrink. Verdict unchanged.
3. **Codex:** tell Opus when it is back.
4. **R12 (the user only):** Swiss tax check of goal-2 derivative streams (ESTV KS 36); SSRN 7601879 PDF by hand;
   reopen Databento / HyroTrader only if wanted.
5. **Books:** Tier 1 missing: Burghardt, Bouchaud, Madhavan / Abner; broken files: Williams *Long-Term Secrets*, Vince
   *Leverage Space*, Johnson *DMA* (scans).
6. Older: strike the two spent MT5 tests; B4 dividends question to FTMO; GBPUSD 2020-21 placeholder spreads; stressed
   p90 refresh; USDCHF 2015.

## Next step

1. **2026-12-03 (task `monthly-forward-logs`, Claude app and MT5 terminal open):** first forward rows for Strategies
   19 / 20 and the shelf incl. I-109; I-134 / I-135 checks; I-147 from the week of 2026-12-07 once the December Binance
   archive is loaded (the late-archive guard may skip crypto logs for a few days: rerun then); first forward book report.
2. Then the lever the user picks (Open 1).

## First prompt for the next chat

> Read `docs/HANDOFF.md`. Check that the 2026-12-03 forward run went through, then propose in max 10 lines the next
> step (forward book, my lever from Open 1) with your pick, and start it after my ok.

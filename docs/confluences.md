# Structure & Confluence Detection Rules

**Global invariant:** no lookahead. Every detector only sees candles up to and including the current closed candle, and a pattern exists only from the candle that confirms it. All tools are timeframe-agnostic; the strategy decides which timeframe uses which tool. Bullish described, bearish mirrored.

## ICT rule decisions (rule set by the user, 2026-11-30: "Use your defaults" on Opus's proposals)

Settle the open points of `knowledge/research/reports/2026-11-19_idea-sources-and-ict.md` › B (decided without chart
examples; the user may refine them on the chart later). Code follows in its own steps; until a point is built, its
section below says so.
**Scope (rule set by the user, 2026-11-30: "Yes, keep old"):** these rulings apply to new strategies through a
separate ICT settings set; existing strategies keep their current detector settings, so their results and the golden
lists stay identical. The shared defaults (`DEFAULT_DETECTORS`, `SweepConfig()`) do not change.

1. **Sweep tolerance:** `equal_tolerance_atr` = **0.05** (a high within 0.05 x ATR(14) of the sweep's timeframe of the
   most extreme of the last N counts as the level). › Liquidity sweep.
2. **Two closes beyond the level = no sweep:** `two_closes_cancel` **on**. › Liquidity sweep.
3. **A close beyond the level still counts as taking it:** **yes** (unchanged default). › Liquidity sweep.
4. **Canonical order block for new strategies:** the **sweep-based rules of 2026-10-06** (› Order block, v2), no longer
   on hold. The first version (ROADMAP 2.6) stays only where an existing strategy already uses it.
5. **Order-block range:** **wicks** (unchanged).
6. **Strong-move filter for order blocks:** **off** (the sweep and the BOS are enough). › Strong-move filter.
7. **Doji share:** `doji_range_share` = **0.10 on 4h and above**; below 4h the fixed amounts stay. › Swing high / low.
8. **SMT:** bias = the **4h trend** (› Trend); pair **NAS100 / US500**; compare each symbol's **latest confirmed swing
   of the same kind, confirmed within 3 candles of each other** on the same timeframe (5m+). › SMT divergence.
9. **Killzones** (New York time, each with its own DST): Asia **20:00-00:00**, London **02:00-05:00**, NY AM
   **07:00-10:00**, NY PM **13:30-16:00**. A killzone limits **entries** to inside the window; the sweep (or other
   setup) may happen earlier. › Killzones.

Built (all points): `detectors/ict.py` (`ICT_DETECTORS`, `ICT_SWEEP`) for new strategies; order block v2 (4) in
`detectors/order_block_v2.py` (pass `sweep_config=ICT_SWEEP`); SMT (8) in `detectors/smt.py`; killzones (9) in `sessions.py`. Callers pass the candle timeframe to `SwingConfig.doji_threshold(symbol, timeframe)`.

## Swing high / low
- High: green candle followed by red. High = highest wick of the two.
- Low: red candle followed by green. Low = lowest wick of the two.
- **Only the two candles at the turn count** (the last green and the first red for a high; dojis between them skipped). Example: green high 4410, green high 4408, red high 4405 → swing high = 4408, not 4410. Lows mirrored.
- The swing is confirmed at the close of the turning candle (the red one for a high).
- Doji/thin candles are skipped and don't break the pattern, so a swing can span more than 2 candles.
- **Doji/thin candle:** body |close − open| ≤ a per-symbol maximum (setting). XAUUSD: 0.065 (user-defined, same on every timeframe). Bid prices, as on the chart.
- **Inclusive threshold tolerance** (rule set by the user, 2026-10-22; B9): both fixed-body and range-share thresholds use `body ≤ threshold + SwingConfig.doji_relative_tolerance × max(|open|, |close|)`. Default **1e-9 of price**, finite and nonnegative; **0** restores a strict comparison. This slack prevents floating-point rounding from turning an exact-threshold doji into a directional candle. The same configured tolerance applies everywhere dojis are used, through the shared threshold; direct float thresholds use the same default.
- **Doji as a share of the candle's own range** (rule set by the user 2026-10-12, because the fixed amounts are tuned to 5m: on 4h NAS100 candles that look like dojis have bodies of 5–13 points against a threshold of 0.18): ⚙️ `SwingConfig.doji_range_share` (default **0 = off**; **0.10 on 4h and above** for new strategies, rule set by the user 2026-11-30, › ICT rule decisions 7; below 4h the fixed amounts above stay): a doji is a body ≤ that share of the candle's own range (high − low), on every timeframe and symbol; a flat candle is a doji. Applies everywhere a doji is used (swings, BOS, sweeps, FVG, OB, zones, strategies). ⚙️ `SwingConfig.doji_range_share_min_timeframe` (default **None** = the share applies on every timeframe; `H4` = only candles of 4h and above, shorter ones use the fixed amounts; `doji_threshold` then needs the timeframe; ICT settings set, no panel widget). In the settings menu under Detectors.
- **Other pairs: gold is the reference** (rule confirmed by the user). Their threshold covers the same share of a typical candle as gold's: 0.065 is 1.53% of gold's median 5m candle range (4.255, XAUUSD 2026-09-01..07), so a pair's default is 1.53% × its own median 5m range. Every pair's value can be changed in the settings. GBPUSD: median 0.00028 → 0.0000043 (below one point: only zero-body candles are dojis). GBPJPY: median 0.066 → 0.00101 (bodies of 0–1 point). Both measured on histdata.com 2026-09-02..30 (`tools.check` prints the values). NAS100: median 11.57 → 0.1767; US500: median 2.51 → 0.0384, both over the full history 2020-01..2026-09 (user's choice, 2026-10-10). Pairs without a value get no swings.

  **Every other symbol** (rule set by the user 2026-10-20, "yes"): the median 5m range over the symbol's **full cached history**, read through `DEFAULT_SOURCES` (MT5 preferred day by day, histdata.com / Binance for older days; bid, flat zero-volume minutes dropped), threshold = 1.53% of it (`MEDIAN_M5_RANGE` in `detectors/swings.py`, `tools.check.history_median_m5_range`). The values above stay unchanged. (measured 2026-10-20, full history, user's choice)

  | Symbol | Median 5m range | Doji threshold | Period (cached days) |
  |---|---|---|---|
  | EURUSD | 0.00034 | 0.0000052 | 2010-02-01..2026-10-18 (6104) |
  | USDJPY | 0.035 | 0.00053 | 2010-02-01..2026-10-18 (6104) |
  | AUDUSD | 0.00032 | 0.0000049 | 2010-02-01..2026-10-18 (6104) |
  | USDCAD | 0.00034 | 0.0000052 | 2010-02-01..2026-10-18 (6104) |
  | USDCHF | 0.00029 | 0.0000044 | 2010-02-01..2026-10-18 (6104) |
  | NZDUSD | 0.00031 | 0.0000047 | 2010-02-01..2026-10-18 (6104) |
  | EURJPY | 0.050 | 0.00076 | 2010-03-04..2026-10-18 (6073) |
  | EURGBP | 0.00024 | 0.0000037 | 2010-02-01..2026-10-18 (6104) |
  | XAGUSD | 0.024 | 0.00037 | 2010-02-02..2026-10-18 (6103) |
  | GER40 | 9.0 | 0.137 | 2015-01-02..2026-10-18 (4307) |
  | UK100 | 4.29 | 0.0655 | 2015-01-02..2026-10-18 (4307) |
  | JP225 | 20.0 | 0.305 | 2015-01-02..2026-10-18 (4307) |
  | EU50 | 3.0 | 0.0458 | 2015-01-02..2026-10-18 (3686) |
  | USOIL | 0.079 | 0.00121 | 2015-01-02..2026-10-18 (4308) |
  | UKOIL | 0.081 | 0.00124 | 2015-01-02..2026-10-18 (4307) |
  | DXY | 0.060 | 0.00092 | 2015-01-02..2026-10-18 (3246) |
  | US30 | 17.0 | 0.260 | 2019-02-09..2026-10-18 (2809) |
  | US2000 | 1.40 | 0.0214 | 2018-01-24..2026-10-18 (3190) |
  | NATGAS | 0.0060 | 0.000092 | 2024-10-24..2026-10-18 (725) |
  | BTCUSD | 52.5 | 0.802 | 2017-04-06..2026-10-18 (3483) |
  | ETHUSD | 3.5 | 0.0535 | 2018-01-10..2026-10-18 (3204) |
  | BTCUSDT | 74.8 | 1.14 | 2020-01-01..2026-10-18 (2483) |
  | ETHUSDT | 4.48 | 0.0685 | 2020-01-01..2026-10-18 (2483) |
- A turning candle also starts the next swing: green, red, green gives a high (confirmed by the red) and a low (confirmed by the second green).
- If both turn candles have the same extreme wick, the swing belongs to the earlier candle.

## Break of structure (BOS)
- **Bullish BOS:** a candle **closes above** the most recent confirmed swing high (its wick price). **Bearish BOS:** a candle closes below the most recent confirmed swing low. A wick alone never counts.
- **Only a move in the BOS direction counts** (rule set by the user): a bullish BOS needs a green breaking candle (close > open), a bearish BOS a red one. A red candle closing above the high (e.g. after a gap up) is no bullish BOS. A doji (body ≤ the symbol's doji threshold, see Swing high / low) is neither green nor red, so it never causes a BOS.
- The swing must already be confirmed when the breaking candle closes (no lookahead). Each swing level can be broken only once (the first close beyond it).
- **Only the most recent swing counts** (rule set by the user): once it is broken, there is no further BOS in that direction until a new swing high (low) is confirmed, even if price later closes above an older, higher high that was never broken. A close through several highs at once is one BOS, against the most recent one.
- **A BOS only happens against the current trend** (rule set by the user): in a downtrend a close below the latest swing low (a lower low) is **no BOS**; in an uptrend a close above the latest swing high (a higher high) is no BOS. Such a close changes nothing, but the swing level counts as broken (each level only once). So BOS directions alternate; before the first BOS on a chart either direction counts.
- Works the same on every timeframe.

## Trend
- **Defined only by BOS** (rule set by the user; replaces the earlier higher-high/higher-low rule):
  - after a bullish BOS the market is in an **uptrend**, after a bearish BOS in a **downtrend**;
  - it stays in that trend until a BOS in the other direction occurs (that BOS flips it immediately);
  - a break in the trend's own direction is no BOS (see above) and changes nothing, so every BOS after the first one flips the trend.
- Before the first BOS on a chart there is no trend yet.
- **Overall trend = the 4H trend** (rule set by the user): the trend above, on the 4H chart. The timeframe is a setting (`TrendConfig.overall_timeframe`, default 4H), so it can be changed and compared in backtests. On a lower timeframe it is read without lookahead: only 4H candles closed at the current candle's close count. Each timeframe also has its own trend from its own BOS (e.g. the 5m trend); "the trend" without a timeframe means the overall trend.

## Strong-move filter
- A candle is a strong move if its range (high − low) ≥ k × ATR(n). Default k = 2, n = 14 (n still to be swept); k and n are settings.
- **ATR as on TradingView:** true range (max of high − low, |high − previous close|, |low − previous close|; the first candle uses high − low) smoothed with Wilder's RMA, seeded with the simple average of the first n true ranges. Gaps (daily break, weekend) therefore count.
- The candle is compared with the ATR of the n candles **before** it (the ATR known at the previous candle's close), so a big candle doesn't raise its own threshold. While fewer than n earlier candles exist, no candle is a strong move.
- The ATR is on the **same timeframe** as the candle being checked (a 5m FVG uses the 5m ATR, a 30m FVG the 30m ATR).
- The filter can be **switched on/off** for FVGs, so backtests can compare with and without it. Default **off** (rule set by the user: at k = 2 it removed far too many FVGs). Order blocks no longer use it under the new OB rules (2026-10-06: the sweep and the BOS are enough); those rules are on hold, so the code still has the OB switch (default on), see › Order block. **Off for order blocks** (rule set by the user 2026-11-30, › ICT rule decisions 6).
- **FVG** (when switched on): the middle candle (candle 2, the push that creates the gap) must be a strong move.
- BPRs inherit it: a BPR comes from filtered FVGs.

## Validation (FVG, breaker, BPR; OBs only use the invalidation, see › Order block)
Described for a bullish zone (price comes from above), bearish mirrored. Checking starts with the candle after the one that confirms the zone.
- **Tap:** a wick into the zone is enough; no close inside needed. The wick must go **into** the zone (low < top): touching the edge is no tap (rule set by the user).
- **Confirmed (usable for entry):** a candle closes beyond the zone boundary in the zone's bias direction (bullish: green close above the top). **Only after a tap** (rule set by the user); the tap may be on the same candle (wick into the zone, green close above it). A close above the top without a tap does nothing. A doji (body ≤ the symbol's doji threshold) never confirms.
- **Invalidated:** a candle closes beyond the opposite boundary (bullish: below the bottom). Any candle counts, also a doji or a green one, tapped before or not (rule set by the user).
- Confirmed and invalidated are **final**: the zone is no longer checked. What a strategy does with an invalidated zone (e.g. an inverse FVG) is up to the strategy.
- How long a zone is **drawn** on the chart is display only and never limits its use (FVG drawing: ROADMAP 2.5).

## Fair value gap (FVG)
- 3-candle pattern; the gap lies between the wicks of candle 1 and candle 3. Candle 2's wick is ignored. Bullish: candle 3's low > candle 1's high; the zone runs from candle 1's high to candle 3's low. Equal wicks are no gap. Candle 2's color doesn't matter (rule set by the user).
- Confirmed at the close of candle 3.
- **Every gap is an FVG**, in both directions, whatever the trend (rule set by the user). Which direction a strategy **uses** is the strategy's rule (strategy 1: the trend of the FVG's own timeframe, see `strategy-session-zones.md` › Entry sequence).
- Gaps across the daily break or a weekend count like any other.
- An FVG is used when price **retraces back into it**: a bullish FVG forms in a move up, and a later bearish move into it uses it (taps it). Bearish mirrored.
- **On the chart** every FVG is **green**, whatever its direction (rule set by the user). Overlapping FVGs (imbalances) are not drawn separately: their fills stack, so the overlap shows darker.

## Liquidity sweep
> **Settled 2026-11-30** (rule set by the user, › ICT rule decisions 1-3): `equal_tolerance_atr` = 0.05, `two_closes_cancel` on, a close beyond still counts.
> 🔧 **Being reworked iteratively** (user, 2026-10-12). Rules added so far, code not updated yet: (1) a swing at about the same height as the highest of the last N counts as swept even if an earlier swing lay beyond its level, differences that are not significant are ignored (⚙️ setting; threshold unit and value to be agreed before implementing); (2) if **two consecutive candles close beyond** the level (dojis excluded) it was no sweep, just a new high forming. More changes expected: discuss with the user before and during implementation.
> **Code state (2026-10-12):** both new rules are built in `detectors/sweep.py` behind settings, **off by default** until the user has settled them on the chart: `equal_tolerance_atr` (None = one of the last N, today's code; 0 = the most extreme of the last N must be taken, as set 2026-10-11; > 0 = a high within that many ATR of the most extreme counts as the level, ATR of the sweep's timeframe known before the sweeping candle, 0 while unknown; measured against the most extreme, not neighbour to neighbour) and `two_closes_cancel` (rule set by the user: two consecutive closes beyond the swept level, the sweeping candle's own close counts as the first, dojis neither count nor break the streak; the candidate is dropped and the levels both closes are beyond stop counting). The tolerance setting is shared (one `SweepConfig`, strategies may override). A temporary **Sweep** menu in the chart toolbar switches both for the Liquidity sweep and Equilibrium overlays; the user picks the values by eye, then the defaults are set here. Strategy 2's own sweep code (`strategy/ny_index_sweep/setup.py`) is not changed yet.
> **More options (2026-10-13, off by default):** `cancel_closes` (2 or 3 consecutive closes beyond make it a breakout), `cancel_wick_first` (the older candles of that streak need only their wick beyond: "one wick, one close"), `bos_before_top` (the BOS must break a swing made before the top candle, not the top candle's own low or a later one), plus `lookback_swings` N (1..5). All are in the chart's Sweep menu. **Study (2026-10-13, `tools/sweep_study.py`, removed 2026-10-22, in git history; 5 symbols, 5m / 30m / 1h / 4h, ~35,000 sweeps, entry at the BOS close, stop at the sweeping wick, 20 candles after):** no variant (N, tolerance, 2 / 3 closes, wick+close, BOS before top, BOS window 5 / 10 / 20, doji share) and no sweep property (risk, size of the wick beyond the level, levels taken, age of the level, BOS delay) separates good from bad sweeps: the move after a sweep is symmetric (average favorable 2.6 ATR, adverse 2.6 ATR, drift 0.0 ± 0.02 ATR, 1R result −0.004 R); the same at 5 and 60 candles. The rules change how many sweeps there are (35,100 base, 21,000 with wick+close, 15,400 with BOS before top), not how good they are. So these rules are definitions of what a sweep is, to be chosen by the user's eye, not by a measured edge. **With the trend (2026-10-13):** sweeps whose BOS goes with the 4h trend (4h = TradingView alignment, trend before the BOS candle) are no better than against it (all symbols, 5m–1h: 1R result −0.003 vs −0.011, drift +0.01 vs −0.05 ATR, both within noise). Indices inside the NY Open windows (AM with the 4h trend, PM with the 15m trend, 5m sweeps) looked good over the last 6 months (+0.10 R, drift +0.5 ATR) but over 2020–2026 (n = 7,289) they are −0.025 ± 0.011 R: negative in 2020–2021, positive in 2024–2026, so no stable edge on this measure. Entering at the BOS close with the stop at the sweeping wick is only a proxy; strategy 2 enters on a confluence retest with its own SL/TP, so the sweep rules need to be tested inside strategy 2 itself.
- **Idea** (user): liquidity causes reversals, a BOS shifts the market's structure, and FVGs and equilibrium are retracement patterns (e.g. once an OB has formed and price revisits it with pressure out of it, an FVG can be used to enter). The sweep is the liquidity part.
- Described for a sweep of highs (it leads to a bearish BOS and a bearish OB), lows mirrored.
- **Candidate:** a candle whose wick goes **above the highest of the last ⚙️ N confirmed swing highs** (default N = 3, counted on the sweep's timeframe). Rule set by the user 2026-10-11 ("the max swing of the N previous highs needs to be swept"); it replaces "above **one of** the last N" (2026-10-10), under which a candle far above an old, lower high already counted (example: NAS100 2026-09-24 AM, price ~30,200 "swept" a 4h high at 29,669). **Code not updated yet** (ROADMAP 8.2.1 / 8.4). One tick above is enough, touching is no sweep. ⚙️ Whether a **close** above the level still counts (default: yes). Off: a candle that closes above a high does not sweep that high (rule set by the user 2026-10-10); if such a candle goes above the candidate's high, the candidate is gone (price went above it before the BOS). The swing must be confirmed by an earlier candle than the sweeping one. The high need not be untouched, and the same high can be taken more than once.
- **Several highs taken:** the swept level is the highest of the last N (the one that had to be taken). Taking out more than N highs is still a sweep (rule set by the user).
- **No pools:** equal highs / liquidity pools are not used (rule set by the user).
- **The candidate is the top of the move:** a later candle that goes above the candidate's high replaces it (it takes the same highs and more). A higher high is always "a kind of sweep" (user).
- **Only a BOS makes it a liquidity sweep** (rule set by the user): the candidate becomes a liquidity sweep when the next move down makes a **bearish BOS** (› Break of structure, so only against the trend) before price goes above the candidate's high, **within ⚙️ 10 candles of the sweep's timeframe**, counted from the candle that made the sweep extreme (the top). A new, higher extreme restarts the count (rule set by the user 2026-10-10; the limit is a separate setting per strategy session where a strategy needs it). The sweep therefore **exists from the close of that BOS candle**, not from the sweeping candle (no lookahead: before the BOS nobody knows it was one). A lower high between the sweep and the BOS doesn't matter (rule set by the user).
- Which timeframe the BOS is on is the strategy's choice (strategy 2: the same timeframe as the sweep in the PM, the setup timeframe in the AM).
- If the new high is followed by no BOS, the market is just in an uptrend: no sweep, no OB.
- **Consequences and edge cases** (confirmed by the user, 2026-10-07):
  - A bullish BOS candle always closes above the high it breaks, so it takes that high (with the close setting on). A bearish BOS after a bullish one comes with a sweep only if it follows the top within the ⚙️ X candles (rule set by the user 2026-10-10; before, every one did).
  - A doji's wick can sweep (no doji exception here).
  - Before the first BOS on a chart, the same rule applies: the last ⚙️ N confirmed highs count (2026-10-10).
  - One candle can be both: if it wicks above the top and then closes below the low (bearish BOS), it is the sweeping candle and the BOS candle.
- Timeframe-agnostic, like every detector. Strategy 1's session-zone sweep (a wick into a session zone) is the strategy's own rule and stays in `strategy/session_zone_sweep/`.
- Example for the broken high: a bullish BOS closes above a swing high, price runs a bit higher and then reverses with a bearish BOS. The top took the broken high, so this is a liquidity sweep and forms an OB.
- **On the chart:** a thin magenta line at the swept high's price, from that swing's extreme-wick candle to the sweeping candle, with a small marker on the sweeping wick, drawn from the BOS candle on. If several highs were taken, the line goes to the highest of them and the hover lists all (display choice).

## Order block (OB)
> **Canonical for new strategies since 2026-11-30** (rule set by the user, › ICT rule decisions 4-5; range = wicks); rebuilt 2026-11-30 as `detectors/order_block_v2.py` (`OrderBlockV2Detector`; existing strategies keep the first version). Earlier note:
> ⏸ **Not in use** (user, 2026-10-07): these rules were built (ROADMAP 2.12, branch `ob-rework-2.12`) and reverted; the code still uses the first version (ROADMAP 2.6: the leg into the most recent swing at each BOS, strong-move filter on by default, tap / confirm / invalidate). The user may come back to this.

Rules set by the user on 2026-10-06; they replace the earlier OB rules (leg into the most recent swing at any BOS, strong-move filter).
Described for a bearish OB (the user's example), bullish mirrored. Example: XAUUSD, a previous high at 3947.89 is swept by the move up, a big red candle then makes the bearish BOS, and the green candles of the move up into the sweep are the OB; price later came back up into it.
- **Every liquidity sweep forms an OB** (› Liquidity sweep: sweep of a high, then a bearish BOS in the next move down; so only against the trend). In a downtrend a wick above a high followed by a close below the low is no BOS, so no OB (confirmed by the user).
- **Range** = the green candles of the move up into the sweeping candle, from the lowest wick to the highest wick (rule set by the user: wicks for now; sometimes only the bodies matter, possibly a setting later). Walking back from the sweeping candle (included if green, not if red), the first red candle ends the leg and is excluded: with green, green, red, green, green before the top, only the last two greens form the OB (rule set by the user). Dojis are skipped and their wicks don't count. If the sweeping candle is red, it is skipped and the walk continues to the green candles before it; it does not end the leg (rule set by the user, 2026-11-30: "Yes, continue"). With no green candle before the next red one, there is no OB.
- Even if the move down makes a lower high before the BOS, the OB is the leg into the sweep (rule set by the user).
- **Exists from** the close of the BOS candle. **No strong-move filter** for OBs (rule set by the user: the sweep and the BOS are enough).
- **Valid until broken to the other side** (rule set by the user): a candle closes beyond the far edge (bearish OB: a close above its top). That close invalidates it for good. Tap and confirmation (› Validation) only matter for strategies and are left out of the OB detector until a strategy needs them.
- Use (strategy matter, not the detector's): higher-timeframe OBs can serve as TP targets / obstacles; a revisit of the OB with pressure out of it, plus an FVG, can be an entry.
- **On the chart:** from the leg's first candle until the candle that closes beyond its far edge, up to the cursor while still valid. Every OB is **yellow**, whatever its direction (rule set by the user). Sub-entry ✕ for the invalidation only.

## Breaker block
Rules set by the user on 2026-10-10 (replace "an invalidated OB becomes a breaker"). Described bullish, bearish mirrored.
- **Created by every bullish BOS:** the BOS candle closes above the most recent swing high H (› Break of structure). The breaker is the **move up that formed H**.
- **Range** = the **last unbroken run of green candles** into H, from the lowest wick to the highest wick of those green candles. Walking back from H, the first red candle ends the run and is excluded (a red candle inside the move would form a new swing low, so the move starts after it; rule set by the user). Dojis are skipped and their wicks don't count.
- **Green candles only:** if the swing high's higher wick is on the red turn candle, that wick is not part of the zone; the zone ends at the green candle's high (rule set by the user).
- **Bias:** bullish (price is expected to hold when it comes back down into it).
- **Exists from** the close of the BOS candle; validation (› Validation) starts with the next candle.
- Every breaker is **orange** on the chart, whatever its direction, drawn from the breaking candle onward.
- An OB (first version) and a breaker can form at the same BOS and overlap (› Overlapping confluences).

## Balanced price range (BPR)
- Overlap of a bullish and a bearish FVG: an older FVG invalidated by the move that creates a newer FVG in the opposite direction. The older one's stored range is used.
- **Range** = the overlap of the two FVG ranges (no overlap, no BPR).
- **Direction** = the direction of the **newer** FVG (rule set by the user). Example: a bearish FVG, then price reverses up and leaves an overlapping bullish FVG → bullish BPR.
- **Timing** (rule set by the user): the older FVG must be **invalidated by the same move that creates the newer one**, i.e. by a candle from the newer FVG's candle 1 to its candle 3. An older FVG that is still open when the newer one forms, or was confirmed or invalidated before the newer one's candle 1, forms no BPR. (Invalidation by candle 1 can't give an overlap: candle 1's wick is then beyond the older FVG and is the newer gap's edge.)
- **Pairs** (rule set by the user): if the move invalidates several older opposite FVGs that overlap the newer one, each of them forms its own BPR with it. An older FVG forms **at most one BPR**: if the move creates two newer FVGs that both qualify, only the first one (the earlier candle 3) pairs with it.
- Exists from the close of the newer FVG's candle 3. Validation as in › Validation, starting with the next candle.
- Further staleness rules, if any, are the strategy's.
- **On the chart:** like the FVG: from the older FVG's candle 1 until the candle that confirms or invalidates it, up to the cursor while still open. Every BPR is **purple**, whatever its direction (rule set by the user).

## Equilibrium (EQ)
Reworked with the user on 2026-10-10 (used by strategy 1 and strategy 2). Described bullish, bearish mirrored.
- **Leg:** from the swing low (after a liquidity sweep: the sweep extreme, wick) to the **high wick of the BOS candle**. The leg is **fixed** at the BOS candle; it does not grow if price runs further after it (rule set by the user).
  - Without a sweep (e.g. an entry timeframe, strategy 1's 5m): from the lowest point the BOS move started at to the BOS candle's wick.
- **EQ = the 50% level** of the leg. It works like the near edge of a zone (like an FVG's edge); the zone for stop-loss purposes is the **whole leg**.
- **Tap:** a wick below the 50% line. **Confirmed:** a green candle closes back above the 50% (only needed where a strategy needs a confirmed confluence; a tap is enough where a strategy only waits for a tap). **Invalidated:** a **close** below the leg's swing low; a wick doesn't count.
- Every sweep + BOS has an EQ, so it is the weakest confluence (ranking OB > BB > BPR > FVG > EQ) and ⚙️ can be switched off.
- **Stop loss with EQ** (rule set by the user, used by both strategies): beyond the leg's swing low, buffer = ⚙️ 10% of the distance from the swing low to the **deepest wick into the EQ** before the entry. ⚙️ EQ-only toggle (default off): SL beyond that deepest wick instead, buffer = 10% of the same distance. Example: swing low 100, BOS high 200, EQ 150, deepest wick 140 → distance 40 → default SL 96, toggle SL 136. **Wick beyond the swing low** (no close, so the EQ is still valid): the SL goes beyond that wick, buffer = 10% of the same distance (rule set by the user 2026-10-10). Example: wick 95 → distance 5 → SL 94.5.

## Overlapping confluences
Rule set by the user on 2026-10-10, for every strategy that ranks confluences.
- Overlap alone decides nothing: **only confluences that were actually hit (tapped) count**. If zones overlap but price taps only one of them, that one is used, **even if it ranks lower**.
- Only when **several are hit by the same candle** does the strategy's ranking pick one (strategy 2: OB > BB > BPR > FVG > EQ).

## Confluence toggles
- ⚙️ Each confluence type (OB, breaker, BPR, FVG, EQ) can be switched on/off per backtest (rule set by the user), so results with and without a type can be compared.

## SMT divergence (future, needs multiple symbols)
- Compare the latest swings of two correlated symbols at the same time. If one makes a stronger swing (HL) while the other makes a weaker one (LL), expect the weaker one to reverse and follow the stronger one.
- Only valid on 5m+ timeframes, and requires an overall market bias.
- Settled 2026-11-30 (rule set by the user, › ICT rule decisions 8): bias = 4h trend; NAS100 / US500; the latest confirmed swing of the same kind on each, confirmed within 3 candles of each other. Built in `src/backtester/detectors/smt.py`: with a bullish bias the swing lows are compared (one higher low = stronger, the other a lower low = weaker; equal is none), bearish mirrored on swing highs; the gap is measured by confirmation time in candles of the shared timeframe.

## Killzones
- Rule set by the user 2026-11-30 (› ICT rule decisions 9): New York time, each window following New York DST: Asia 20:00-00:00, London 02:00-05:00, NY AM 07:00-10:00, NY PM 13:30-16:00. Entries only inside a window; the setup may form earlier. Built in `src/backtester/sessions.py` (`KILLZONES`, `killzone_at`, `in_killzone`); existing strategies are unchanged.

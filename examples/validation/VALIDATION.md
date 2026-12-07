# US validation: QuantConnect data against eodhd-lean-lake data

The same algorithm (`UsValidation.py`) runs on QuantConnect's cloud with QuantConnect's US data,
and in local LEAN on data built by `eodhd-lean-lake` from EODHD. Same code, same fees (5 bps),
same cash; only the data differs. Run December 2026.

| Test | Period | QuantConnect | eodhd-lean-lake | Gap |
|---|---|---|---|---|
| 1. 50 large companies, equal weight, monthly | 2016-01-04 to 2025-12-31 | 15.64% a year, 1,075 orders, drawdown 29.9% | 15.67% a year, 1,074 orders, drawdown 29.9% | +0.03 points a year; final wealth +0.25% |
| 2. Point-in-time top 1000, 12-1 momentum top 50 | 2016-01-04 to 2025-12-31 | 21.06% a year, 5,717 orders, drawdown 51.0% | 20.44% a year, 5,716 orders, drawdown 48.5% | -0.62 points a year |
| 3. Failed and acquired companies, 2021 to 2024, without SBNY and BBBY | 2021-01-04 to 2024-12-31 | 7.48% a year, 259 orders, net +33.4% | 8.06% a year, 260 orders, net +36.3% | +0.58 points a year, explained below |

## Reproduce it

You need an EODHD key with US data (delisted tickers included), Docker for local LEAN, a QuantConnect account and the LEAN CLI logged in (`pip install lean`, `lean login`, `lean init` in an empty folder).

**EODHD side, local LEAN.**

1. Build the US market: `python -m eodhd_lean_lake build --market us --start 2005-01-01 --out data-us` (about 60,000 API units the first time, for about 19,000 tickers; the raw cache makes reruns free).
2. Build the universe: `python -m eodhd_lean_lake universe --market us --data data-us --top 1000 --start 2006-01-01`.
3. Run the three tests:

   ```bash
   examples/run_lean.sh data-us examples/validation/UsValidation.py test=large
   examples/run_lean.sh data-us examples/validation/UsValidation.py test=universe
   examples/run_lean.sh data-us examples/validation/UsValidation.py test=delist skip=SBNY,BBBY
   ```

   Results go to `examples/results/UsValidation-<parameters>/`.

**QuantConnect side, cloud.**

1. Upload the universe file, which only lists companies and dates: from your LEAN folder, `lean cloud object-store set usa-top1000-all.json <path to data-us>/universes/usa-top1000-all.json`. Wait a minute before the backtest of test 2.
2. Create a Python project, put `UsValidation.py` in `main.py`, and add `examples/universe_file.py` as a second file named `universe_file.py`.
3. Backtest three times with these parameters: `test=large`; `test=universe`; `test=delist` and `skip=SBNY,BBBY`.

Compare compounding annual return, order count and drawdown with the table above. Your EODHD side can differ slightly from it if EODHD revised its history since December 2026, and the cloud side if QuantConnect changed its data or engine.

**The figure.** Download each cloud backtest's results as JSON (they hold its "Strategy Equity" chart), then `python examples/validation/plot_validation.py out.png "Title=cloud.json:examples/results/<run>/UsValidation.json"`, one argument per panel.

## Test 1 in detail

* 293 of 297 sampled orders fall on the same day for the same company, in the same direction.
* Monthly returns: correlation 0.988, mean absolute gap 0.46 points. The largest gaps come in
  pairs of opposite sign in consecutive months: QuantConnect resamples its equity chart (2,600
  points over ten years), so month ends fall on different days. The data is not the cause.
* Fill prices: within a company, the ratio between the two adjusted prices varies by a median of
  0.22% over ten years (dividend adjustment rounding). A constant ratio is expected: the two
  sources adjust to different end dates.
* **Spin-offs are missing at EODHD.** AT&T's ratio moves 12.6% between 2016 and 2025: the
  WarnerMedia spin-off (April 2022) appears in neither EODHD's splits nor its dividends, so the
  adjusted history and a LEAN holder's return miss its value. QuantConnect folds spin-offs into its
  price factor. Smaller moves of the same kind: Honeywell 1.8%, Pfizer 1.3%.

## Test 2 in detail

The membership file (`usa-top1000-all.json`, built by `eodhd-lean-lake universe --market us` from
EODHD data) is read by both runs: QuantConnect resolves each company on its own data, so the
picks and prices are QuantConnect's own. A 50-name momentum book picked from 1,000 names is
sensitive: a small price difference changes a pick, and the whole month after it.

* Same membership, same rules: 5,717 orders in the cloud, 5,716 locally.
* On EODHD data, 198 of 5,900 monthly picks (3.4%) had no price on the order day.
* Universe built 2006 to 2026: 3,952 companies were ever members, 1,648 have since delisted.
  Equal weight, monthly, no costs: 8.58% a year with every company listed at the time, 10.94% with
  today's survivors only. Survivorship adds **2.36 points a year** on the US top 1000.
* This file was built before the universe's plausibility checks (see the main README). The current
  build passes over months of foreign lines and of the Nasdaq Composite filed as a stock: it differs
  by about 27 of 1,000 members a month and gives 8.53% and 10.98% (2.45 points). Both runs of
  test 2 read the same file, so the comparison of the two data sources is unchanged.

## Test 3 in detail

EODHD has neither Signature Bank nor Bed Bath & Beyond (below), so both sides ran without them
(`skip=SBNY,BBBY`): eight companies, equal weight, monthly. Each failed or acquired company was
sold by LEAN's delisting liquidation on both sides:

| Company | Last session | QuantConnect exit | eodhd-lean-lake exit |
|---|---|---|---|
| SVB Financial (SIVB) | 2023-03-09 | 2023-03-28 at 106.04 | 2023-03-10 at 106.04 |
| First Republic (FRC) | 2023-04-28 | 2023-05-03 at 1.82 | 2023-05-03 at 3.51 |
| Twitter (TWTR) | 2022-10-27 | 2022-10-29 at 53.78 | 2022-10-28 at 53.70 |
| Activision Blizzard (ATVI) | 2023-10-12 | 2023-10-14 at 94.42 | 2023-10-14 at 94.42 |

Where the 0.58 points come from: final equity is $290,993 higher on EODHD data, and almost all of
it traces to one price.

* **First Republic, +$195,718 for EODHD.** EODHD's last two bars (1 and 2 May 2023) repeat the
  28 April close of 3.51 with no range, the second with no volume; QuantConnect has a trade at 1.82
  after the seizure. EODHD's exit is the more generous one.
* **The four survivors, +$48,064, and dividends, about +$39k.** The extra First Republic cash was
  reinvested: the local run ends with about 2% more shares of Apple, JPMorgan, Microsoft and
  Exxon, and collects their extra dividends.
* **Twitter, SVB and Activision together, +$8,450.** One Twitter order differs: in the August 2022
  rebalance local LEAN sold 599 shares and the cloud placed no order.

Measured from both runs' fills, each company's trades valued at the 31 December 2024 close. A first
version of this report counted 257 cloud orders and attributed $658k to Twitter: two orders had been
lost while downloading the cloud's order list page by page, one of them a Twitter sale of 12,187
shares in April 2022. The cloud run has 259 orders, one of them canceled, and the Twitter trades agree.

With Signature Bank and Bed Bath included, the cloud run lost 4.13% a year (307 orders): Bed
Bath was sold at 0.08.

## What EODHD lacks (US)

* **Signature Bank** is in none of EODHD's lists, active or delisted; only its preferred shares
  and warrants are.
* **Bed Bath & Beyond's history is missing.** BBBY.US holds Overstock (now Beyond) from its 2002
  listing, and BBBY_old, labelled "Bed Bath & Beyond Inc", holds the same Overstock bars.
* **Spin-offs** (AT&T and WarnerMedia, above).

## Findings fixed in the tool

* EODHD files about 1,000 US warrants, rights and units as Common Stock (SBNYW is "Signature Bank
  WT"). The build now drops them.
* EODHD keeps about 1,500 earlier holders of reused US tickers under `<code>_old`, `<code>_old1`,
  ... The build now writes them as LEAN's earlier holders of the ticker (`bbby.1`), starts the
  current holder after the earlier one's last bar, and skips an `_old` code that repeats the current
  code's bars (BBBY_old).

# Examples

| File | What it shows | Where it runs |
|---|---|---|
| `ParisBuyAndHold.py` | five Paris stocks, one delisted, in LEAN (below) | local LEAN (`run_lean.sh`) |
| `ParisUniverse.py` | the Paris top 250 each month, every company listed at the time or survivors only | local LEAN |
| `qc/ParisCloud.py` | the same universe from your own Object Store | QuantConnect's cloud |
| `validation/UsValidation.py` | three US tests run on QuantConnect's data and on EODHD data | both; results in [validation/VALIDATION.md](validation/VALIDATION.md) |

# Paris stocks in LEAN

An equal-weight buy and hold of five Paris stocks from 2015 to 2024, one of them (Albioma) delisted in September 2022. It shows LEAN running on Euronext data and handling a delisting: LEAN closes the position on the last trading day.

## Run it

You need Docker, Python 3.10 or newer, and an EODHD key ([plans](https://eodhd.com/pricing?via=slmar), affiliate link).

```bash
export EODHD_API_TOKEN=your_key
python -m eodhd_lean_lake build --market fr --symbols MC TTE AIR BNP ABIO --start 2014-01-01 --out data
examples/run_lean.sh
```

The build uses about 15 API units. The first run downloads the official `quantconnect/lean` image, which is large (about 28 GB). The backtest itself runs offline (`--network none`) and as your own user.

## What the script does

1. Copies LEAN's market-hours and symbol-properties databases out of the image.
2. Adds the Euronext Paris market to them (`lean-config --market fr`): Europe/Paris time zone, continuous trading 09:00 to 17:30, Euronext holidays, euros.
3. Runs the strategy with your data and prints LEAN's statistics.

## Three things the strategy sets that a US strategy does not

- **Registers the market.** LEAN does not know `euronext`, and it reads its databases before your strategy starts, so `register_euronext()` registers the name and copies the Paris entries in.
- **Fees.** LEAN's default fee model has no Euronext rate, so the example uses an assumption: 0.05% of trade value, minimum 3 EUR (Interactive Brokers fixed pricing). Replace it with your broker's.
- **Benchmark and risk-free rate.** The defaults are US ones (SPY, US rates), so the example uses a flat benchmark and a zero risk-free rate. The Sharpe ratio is therefore measured against zero, not against euro cash.

## Checking the result

On our build, LEAN ended at 349,102 EUR from 100,000. Recomputing the same portfolio directly from EODHD's adjusted closes gives 349,765 EUR: the 0.19% difference is the 48 EUR of fees and LEAN buying whole shares at the next session's price. Your numbers can differ slightly as EODHD revises its history. Past results say nothing about future returns.

# Survivorship bias on the Paris market

`ParisUniverse.py` holds, each month, every member of a point-in-time universe of the 250 most traded Paris stocks, equally weighted. It runs the same rule on two universes built by `eodhd-lean-lake universe`:

- **point-in-time**: every company listed at the time, including those that later disappeared (takeovers, mergers, nationalisation, failures);
- **survivors only**: companies still listed today, which is what most free or cheap datasets give you.

```bash
python -m eodhd_lean_lake build --market fr --start 1999-01-01 --out data-full      # whole exchange, about 4,700 API units
python -m eodhd_lean_lake universe --market fr --data data-full                       # monthly top 250 and the bias report
examples/run_lean.sh data-full examples/ParisUniverse.py universe=euronext-top250-all.json start=2014-01-01 end=2025-12-31
examples/run_lean.sh data-full examples/ParisUniverse.py universe=euronext-top250-survivors.json start=2014-01-01 end=2025-12-31
python -m eodhd_lean_lake report "Point-in-time=examples/results/ParisUniverse-universe_euronext-top250-all.json_start_2014-01-01_end_2025-12-31/ParisUniverse.json" \
  "Survivors only=examples/results/ParisUniverse-universe_euronext-top250-survivors.json_start_2014-01-01_end_2025-12-31/ParisUniverse.json" \
  --manifest data-full/equity/euronext/manifest.json --out survivorship.html
```

Our run, 2014 to 2025, 10 million EUR, with the fee assumption above: point-in-time **4.6% a year** (17.1 million), survivors only **6.3% a year** (20.8 million). Same rule, same costs: the survivors-only backtest overstates the annual return by 1.7 percentage points and the final wealth by 22%, because it never holds Alcatel-Lucent, Lafarge, Technip, Natixis, Suez, EDF and the other companies that left the market. The `universe` report measures the same gap without LEAN (monthly returns, no costs, `equal_weight` in `universes/euronext-top250-report.json`): 1.9 points a year with `--start 2014-01-01`.

How the comparison is kept fair, and its limits:

- Membership on the last trading day of each month uses only bars up to that day: at least 126 sessions of history, a close of at least 1 EUR, then the 250 highest medians of close x volume over the last 63 sessions. No lifetime statistic, so a company that fails next year is chosen exactly as an investor would have chosen it then.
- Why 2014: EODHD's Paris lists hold no company that left the market before 2013 (the earliest last bar is in 2010; Gaz de France, Arcelor, Aventis and AGF are missing). Over 2005 to 2025 the point-in-time side would only hold companies still listed in 2013, and the gap would be understated.
- Defects in the vendor data are repaired, not dropped (dropping them falls more often on dead companies and rebuilds the bias): see "What the build repairs" in the main README. A company with more than 5% of its bars repaired stays in the data but is never selected (13 on Paris). US lines that EODHD files under Paris codes (BP's New York line) are passed over by the universe's calendar check.
- A ticker later reused by another company is split into two LEAN securities (`<ticker>.1` for the earlier one), as in LEAN's own data. A renamed ticker that EODHD keeps as a delisted copy of the new code (same prices, same volumes) is counted once.
- LEAN sells a delisted holding at its last price. The `universe` report instead charges companies that delisted after collapsing 30% after their last close (Shumway 1997), so its point-in-time return is the more cautious of the two.
- Your figures will differ slightly as EODHD revises its history. A backtest is not a forecast.

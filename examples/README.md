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

On our build, LEAN ended at 349,721 EUR from 100,000. Recomputing the same portfolio directly from EODHD's adjusted closes gives 350,216 EUR: the 0.14% difference is the 48 EUR of fees and LEAN buying whole shares at the next session's price. Your numbers can differ slightly as EODHD revises its history. Past results say nothing about future returns.

# Survivorship bias on the Paris market

`ParisTopLiquid.py` holds, each January, the 50 most traded Paris stocks of the past year, equally weighted. It runs the same rule on two universes:

- **point-in-time**: every stock listed at the time, including those that later disappeared (takeovers, mergers, nationalisation, failures);
- **survivors only**: stocks still listed today, which is what most free or cheap datasets give you.

```bash
python -m eodhd_lean_lake build --market fr --start 2008-01-01 --out data-full     # whole exchange, about 4,700 API units
python -m eodhd_lean_lake select --market fr --data data-full --first 2010 --last 2024 --top 50
examples/run_lean.sh data-full examples/ParisTopLiquid.py selection=euronext-top50-all.json
examples/run_lean.sh data-full examples/ParisTopLiquid.py selection=euronext-top50-survivors.json
python -m eodhd_lean_lake report "Point-in-time=examples/results/ParisTopLiquid-selection_euronext-top50-all.json/ParisTopLiquid.json" \
  "Survivors only=examples/results/ParisTopLiquid-selection_euronext-top50-survivors.json/ParisTopLiquid.json" \
  --manifest data-full/equity/euronext/manifest.json --out survivorship.html
```

Our run, 2010 to 2024, 1,000,000 EUR: point-in-time 8.6% a year (3.45 million), survivors only 9.5% a year (3.92 million). Same rule, same costs: the survivors-only backtest overstates the annual return by about one percentage point and the final wealth by 14%, because it never holds Alcatel-Lucent, Lafarge, Technip, Natixis, Suez, EDF and the other names that left the market.

How the comparison is kept fair, and its limits:

- Selection uses only data available on 31 December of the previous year (median daily traded value over 252 sessions).
- Proceeds of a delisted stock are reinvested in the rest of the year's list the next session, so idle cash does not blur the comparison.
- A renamed ticker that EODHD keeps as a delisted copy of the new code (same prices, same volumes) is counted once. A rename whose history EODHD did not copy is treated as an exit and a later re-entry under the new code.
- 63 Paris tickers whose raw and adjusted prices disagree by more than 50% at EODHD are flagged in the manifest and left out of both universes.
- Your figures will differ slightly as EODHD revises its history. A backtest is not a forecast.

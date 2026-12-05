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

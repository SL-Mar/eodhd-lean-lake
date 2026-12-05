# eodhd-lean-lake

Survivorship-free equity data for [QuantConnect LEAN](https://github.com/QuantConnect/Lean), built from your own EODHD key, including markets LEAN does not ship data for, such as **Euronext Paris**.

QuantConnect's bundled data covers US equities. If you run LEAN yourself, you bring your own data, and most cheap sources leave out the companies that were delisted, which inflates every backtest that touches them. This tool downloads end-of-day bars, splits and dividends from [EODHD](https://eodhd.com/pricing?via=slmar), delisted tickers included, and writes them in LEAN's own format: daily zips, factor files and map files.

> **Disclosure:** links to EODHD in this README are affiliate links. If you subscribe through them, the author earns a commission. The tool works with any EODHD plan that includes the data you request.

## What you get

- LEAN daily bars (`equity/<market>/daily/*.zip`), factor files and map files, ready for a local LEAN backtest.
- **Delisted names included**, with their map files ending on the last trading day, so LEAN removes them from your universe when they really disappeared.
- A check per ticker: the split and dividend adjustment is recomputed and compared with EODHD's own adjusted closes. Tickers whose declared corporate actions disagree with the vendor's adjustment by more than 0.5% fall back to the vendor's adjustment and are flagged in `manifest.json`.
- Markets: `us` (LEAN market `usa`) and `fr` (Euronext Paris, registered in LEAN as market `euronext`, with its trading hours and holiday calendar).
- No dependencies beyond the Python standard library.

## Quick start

```bash
export EODHD_API_TOKEN=your_key            # no key yet: https://eodhd.com/pricing?via=slmar
python -m eodhd_lean_lake build --market fr --symbols MC TTE AIR BNP --start 2010-01-01 --out data
```

Without `--symbols` it builds the whole exchange, live and delisted common stocks. API usage is about three units per ticker (bars, splits, dividends); `--budget` caps a run.

## Run it in LEAN

```bash
python -m eodhd_lean_lake build --market fr --symbols MC TTE AIR BNP ABIO --start 2014-01-01 --out data
examples/run_lean.sh
```

A ten-year buy and hold of Paris stocks on the official `quantconnect/lean` Docker image, offline, including a stock delisted in 2022. See [examples/README.md](examples/README.md) for what the script does and the three settings a non-US strategy needs.

## Survivorship bias, measured on Paris

Same strategy, same rule, two universes, run in LEAN on data built by this tool: the 50 most traded Paris stocks each year returned **8.6% a year** from 2010 to 2024 when every stock listed at the time is included, and **9.5% a year** when only today's survivors are used. The survivors-only backtest overstates final wealth by 14%. Method and limits in [examples/README.md](examples/README.md#survivorship-bias-on-the-paris-market).

## Reports

`python -m eodhd_lean_lake report results.json` turns LEAN's result JSON into one self-contained HTML page: equity and drawdown curves with delistings marked, statistics, yearly returns, trades, and a data-quality panel built from the manifest. Several result files are drawn on the same charts.

## Status

Version 0.1: daily data, US and Paris. Not yet: minute data, other European exchanges, fundamentals. Nothing here is investment advice, and no backtest result in this repository is a promise of future returns.

## Licence

MIT.

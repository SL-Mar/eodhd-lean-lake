# eodhd-lean-lake

Survivorship-free equity data for [QuantConnect LEAN](https://github.com/QuantConnect/Lean), built from your own EODHD key, including markets LEAN does not ship data for, such as **Euronext Paris**.

QuantConnect's bundled data covers US equities. If you run LEAN yourself, you bring your own data, and most cheap sources leave out the companies that were delisted, which inflates every backtest that touches them. This tool downloads end-of-day bars, splits and dividends from [EODHD](https://eodhd.com/pricing?via=slmar), delisted tickers included, and writes them in LEAN's own format: daily zips, factor files and map files.

> **Disclosure:** links to EODHD in this README are affiliate links. If you subscribe through them, the author earns a commission. The tool works with any EODHD plan that includes the data you request.

## What you get

- LEAN daily bars (`equity/<market>/daily/*.zip`), factor files and map files, ready for a local LEAN backtest.
- **Delisted names included**, with their map files ending on the last trading day, so LEAN removes them from your universe when they really disappeared.
- **Defects repaired, not dropped** (see below), and every repair counted in `manifest.json`.
- **Point-in-time universes**: the most traded companies at each month-end, chosen from data available that day, as a JSON file a LEAN algorithm reads, with a report measuring the survivorship bias they remove.
- Prices adjusted from the declared splits and dividends. EODHD's own adjusted close is only compared, in the manifest: on Paris the two differ by more than 0.5% on one ticker in five.
- Markets: `us` (LEAN market `usa`) and `fr` (Euronext Paris, registered in LEAN as market `euronext`, with its trading hours and holiday calendar).
- A raw cache of every EODHD response (`--raw`), so an interrupted build resumes and a rebuild costs no API units.
- No dependencies beyond the Python standard library.

## Quick start

```bash
export EODHD_API_TOKEN=your_key            # no key yet: https://eodhd.com/pricing?via=slmar
python -m eodhd_lean_lake build --market fr --symbols MC TTE AIR BNP --start 2010-01-01 --out data
```

Without `--symbols` it builds the whole exchange, live and delisted common stocks (for `us`: NYSE, NASDAQ, NYSE American, NYSE Arca and Cboe BZX listings, no OTC). API usage is about three units per ticker (bars, splits, dividends); `--budget` caps a run. Then:

```bash
python -m eodhd_lean_lake universe --market fr --data data        # monthly top 250 (us: top 1000)
```

writes `data/universes/euronext-top250-all.json` (every company listed at the time), `-survivors.json` (only today's survivors, for comparison) and `-report.json` (the bias between them).

## What the build repairs

Dropping a stock because its data looks wrong is not neutral: on EODHD's US data such exclusions fall on delisted companies 2.5 times as often as on live ones, which rebuilds the survivorship bias. So the build repairs each defect, counts it in the manifest, and keeps the company:

| Defect | Repair |
|---|---|
| Placeholder bars (999999.9999) | dropped |
| Declared split with no matching price jump | ignored |
| Split dated more than a year after the last bar | ignored |
| Ticker reused by another company after a gap of a year or more | the earlier company becomes its own LEAN security (`<ticker>.1`), as in LEAN's data |
| Bad print, or a run of prices in the wrong unit, undone within 60 sessions | those bars dropped |
| Remaining one-day jump beyond x50 | an adjustment event in the factor file, so it adds no return |
| Volume already split-adjusted by the vendor | restored to shares traded that day |
| Open, high or low outside sane bounds | capped, or widened to contain open and close |

A company with more than 5% of its bars repaired stays in the data but is never selected into a universe.

## Run it in LEAN

```bash
python -m eodhd_lean_lake build --market fr --symbols MC TTE AIR BNP ABIO --start 2014-01-01 --out data
examples/run_lean.sh
```

A ten-year buy and hold of Paris stocks on the official `quantconnect/lean` Docker image, offline, including a stock delisted in 2022. See [examples/README.md](examples/README.md) for what the script does and the three settings a non-US strategy needs.

## Survivorship bias, measured on Paris

Same strategy, same rule, two universes, run in LEAN on data built by this tool: the 250 most traded Paris stocks each month, equally weighted, returned **6.0% a year** from 2005 to 2025 when every company listed at the time is included, and **7.3% a year** when only today's survivors are used. The survivors-only backtest overstates final wealth by 30%. Method and limits in [examples/README.md](examples/README.md#survivorship-bias-on-the-paris-market).

## Reports

`python -m eodhd_lean_lake report results.json` turns LEAN's result JSON into one self-contained HTML page: equity and drawdown curves with delistings marked, statistics, yearly returns, trades, and a data-quality panel built from the manifest. Several result files are drawn on the same charts.

## Status

Version 0.2: daily data, US and Paris, point-in-time universes. Not yet: minute data, other European exchanges, fundamentals. Nothing here is investment advice, and no backtest result in this repository is a promise of future returns.

## Licence

MIT.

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

On US data, the universe also passes over a month whose value traded cannot be real. EODHD files some home-market lines under US codes (HSBC's London line in pence as HSBA, Sberbank's Moscow line in roubles as SBER), whose value traded is in the wrong currency and can rank first: such a line misses its home market's holidays, so a month with four or more short gaps in trading over the last year, while the company already traded at its current level, is skipped. So is a month whose value traded exceeds 1,000 times the 500th company's (the Nasdaq Composite index is filed as a stock; no real company has exceeded 303 times). On Paris, where the top 250 reaches small caps that do not trade every day, the gaps alone do not mark a foreign line: EODHD also files US lines under Paris codes (BP's New York line ranked first in 2010), and a month is skipped when such a line also traded on two or more days Paris was closed in the last two years. All checks use only bars up to the decision day and the same rule for listed and delisted companies; the report lists the companies passed over.

## Run it in LEAN

```bash
python -m eodhd_lean_lake build --market fr --symbols MC TTE AIR BNP ABIO --start 2014-01-01 --out data
examples/run_lean.sh
```

A ten-year buy and hold of Paris stocks on the official `quantconnect/lean` Docker image, offline, including a stock delisted in 2022. See [examples/README.md](examples/README.md) for what the script does and the three settings a non-US strategy needs.

## Run it on QuantConnect's cloud

QuantConnect's cloud has no Paris equities, and it cannot read a data folder you built. It can read your organization's Object Store. `qc-export` writes, for every company that was ever a member of a universe, one zipped CSV of daily bars adjusted for splits and dividends, plus the universe file; `--upload` sends them with the LEAN CLI.

Once, set up the LEAN CLI: `pip install lean`, then `lean login` (your QuantConnect user id and API token, from your account page), then `lean init` in an empty folder. That folder is the `--workspace` below; the files go to the organization chosen during `lean init`.

```bash
python -m eodhd_lean_lake qc-export --market fr --data data \
    --universe data/universes/euronext-top250-all.json --since 2015-01-01 \
    --upload --workspace ~/my-lean-folder          # a folder where `lean init` was run
```

The Paris top 250 since 2015 is about 600 companies, 20 MB, a few minutes to upload. To check what arrived, run `lean cloud object-store ls eodhd/euronext` from the workspace: one `.zip` per company and `universe.json`. After a rebuild, run the same command again: it overwrites the same keys. Wait a minute after an upload before starting a backtest, as a backtest launched seconds after it may not see the last files. Then create a cloud project with [examples/qc/ParisCloud.py](examples/qc/ParisCloud.py): it reads the bars as custom data, rebalances monthly and sells a company at its last close when it delists. The files go to **your own** Object Store only: EODHD data is licensed to the key holder, so do not share or publish them.

Checked on an earlier build of the data: on the Paris top 250 from 2015 to 2025, with 10 basis points of fees per trade, the cloud run and a local LEAN run on the same files gave the same result to the cent (2.342% a year, 5,504 orders). This is a check of the export, not a strategy result.

Custom data is not equity data: LEAN sees adjusted prices only (no split events, no raw prices), and an order fills on the next bar.

### Use it in your own QuantConnect algorithm

**1. What is uploaded.** In your organization's Object Store, under `eodhd/<lean market>/` (`eodhd/euronext/` for Paris):

| Key | Content |
|---|---|
| `<COMPANY>.zip` | one file `<COMPANY>.csv`, one line per trading day: `yyyymmdd,open,high,low,close,volume`, prices adjusted for splits and dividends, volume in shares adjusted for splits |
| `universe.json` | `members`: each month-end decision date with its list of company ids; `companies`: for each id, `ticker`, `first` and `last` bar, and `alive` (still listed) |

A company id is the ticker in capitals (`MC`). An earlier company that used a ticker now held by another gets a suffix (`RE.1`), so each company keeps its own history.

**2. Read the bars.** A custom data class pointing at the Object Store, then `add_data` with a company id:

```python
from AlgorithmImports import *

class EodhdBar(PythonData):
    def get_source(self, config, date, is_live):
        key = f"eodhd/euronext/{config.symbol.value}.zip"
        return SubscriptionDataSource(key, SubscriptionTransportMedium.OBJECT_STORE, FileFormat.CSV)

    def reader(self, config, line, date, is_live):
        if not line or not line[0].isdigit():
            return None
        day, o, h, low, c, v = line.split(",")
        bar = EodhdBar()
        bar.symbol = config.symbol
        bar.time = datetime.strptime(day, "%Y%m%d")
        bar.end_time = bar.time + timedelta(1)
        bar.value = float(c)
        bar["open"], bar["high"], bar["low"], bar["close"], bar["volume"] = float(o), float(h), float(low), float(c), float(v)
        return bar

class MyParisAlgorithm(QCAlgorithm):
    def initialize(self):
        self.set_start_date(2020, 1, 1)
        self.set_account_currency("EUR")
        self.set_cash(100_000)
        self.lvmh = self.add_data(EodhdBar, "MC", Resolution.DAILY).symbol

    def on_data(self, data):
        if data.contains_key(self.lvmh) and not self.portfolio.invested:
            self.set_holdings(self.lvmh, 1.0)   # data[self.lvmh].close, ["volume"], ... are the bar's fields
```

Keep the key in the form `eodhd/euronext/{config.symbol.value}.zip`: the file name is the company id.

**3. Read the universe.** `json.loads(self.object_store.read("eodhd/euronext/universe.json"))` gives the monthly members; `add_data` each id you need. [examples/qc/ParisCloud.py](examples/qc/ParisCloud.py) does this for the whole top 250.

**4. Run it.** On quantconnect.com, create a Python project, paste your algorithm (or `ParisCloud.py`) into `main.py`, and press Backtest. Parameters are set in the project's parameter panel.

Three things differ from QuantConnect's US equities:

- **Delistings are yours to handle.** Custom data stops at the company's last bar and LEAN does not sell the position. Sell when the date passes the company's `last` in the universe file, as `ParisCloud.py` does.
- **Currency and fees.** Set the account currency to EUR; no Euronext fee model is applied, so set your own (`ParisCloud.py` charges 10 basis points of each trade).
- **Orders fill on the next bar,** so a rebalance that buys before its sales have filled may see a few top-ups rejected for lack of cash (about 1% of orders in `ParisCloud.py`).

## Checked against QuantConnect's own data

The same algorithm was run in QuantConnect's cloud on QuantConnect's US data and in local LEAN on US data built by this tool ([examples/validation/VALIDATION.md](examples/validation/VALIDATION.md)):

![Equity of the same three algorithms on QuantConnect's US data and on US data built from EODHD](docs/images/validation-us.png)

| Test, 2016 to 2025 unless stated | QuantConnect | eodhd-lean-lake |
|---|---|---|
| 50 large US companies, equal weight, monthly | 15.64% a year | 15.67% a year |
| Point-in-time top 1000, 50 best 12-1 month performers, monthly | 21.06% a year | 20.44% a year |
| Four failed or acquired companies (SVB, First Republic, Twitter, Activision) and four survivors, 2021 to 2024 | 7.48% a year | 8.06% a year |

Every gap is traced in the report. In the third test almost all of it is one price: First Republic's exit, where EODHD repeats the last close after trading stopped.

## Limits of EODHD's data

- **Spin-offs** are not in EODHD's splits or dividends, so their value is missing from adjusted prices and from a holder's return (AT&T and WarnerMedia in 2022: 12.6%).
- **Some failed companies are missing**: Signature Bank (2023) is in none of EODHD's lists, and Bed Bath & Beyond's history was replaced by Overstock's when Overstock took the ticker.
- A company's **last bars** can repeat its final close after trading stopped (First Republic).
- EODHD files about 1,000 US warrants, rights and units as common stock, and keeps about 1,500 earlier holders of reused tickers under `<code>_old`: the build handles both.
- **Paris has no company that left the market before 2013**: the earliest last bar among EODHD's delisted Paris stocks is in 2010, and Gaz de France, Arcelor, Aventis, AGF, Club Med and Rhodia are in none of its lists. Before 2013, a Paris universe holds only companies still listed in 2013, so the bias measured there is a minimum; the Paris figures below start in 2014.
- **Volume is split-adjusted for most companies but raw for many delisted ones.** The build reads which from the volume jump at each split; on distressed companies with repeated reverse splits and share issuance the jump misleads it, and some dead US companies (Windstream, DryShips, Stone Energy) keep a volume many times too large, which lifts their rank in the universe. Settling it would take shares outstanding from EODHD's fundamentals, which this tool does not use.
- **A few foreign lines escape the universe checks**: some Vietnamese lines under US codes, whose value traded jumps a hundredfold, still reach the US top 30 for 8 to 20 months each.

## Survivorship bias, measured on Paris

Same strategy, same rule, two universes, run in LEAN on data built by this tool: the 250 most traded Paris stocks each month, equally weighted, returned **4.6% a year** from 2014 to 2025 when every company listed at the time is included, and **6.3% a year** when only today's survivors are used. The survivors-only backtest overstates final wealth by 22%. The comparison starts in 2014 because EODHD has no Paris company that left the market before 2013. Method and limits in [examples/README.md](examples/README.md#survivorship-bias-on-the-paris-market).

On the US top 1000 from 2006 to 2026 (equal weight, monthly, no costs), today's survivors return 11.0% a year against 8.5% with every company listed at the time: 2.5 points a year.

## Reports

`python -m eodhd_lean_lake report results.json` turns LEAN's result JSON into one self-contained HTML page: equity and drawdown curves with delistings marked, statistics, yearly returns, trades, and a data-quality panel built from the manifest. Several result files are drawn on the same charts.

## Status

Version 0.1: daily data, US and Paris, point-in-time universes, export to your QuantConnect Object Store, checked against QuantConnect's US data. Not yet: minute data, other European exchanges, fundamentals. Nothing here is investment advice, and no backtest result in this repository is a promise of future returns.

## Licence

MIT.

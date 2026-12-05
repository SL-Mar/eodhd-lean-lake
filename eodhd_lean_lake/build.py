"""Fetch one market's tickers from EODHD and write them in LEAN's equity format, delisted names included."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import lean_format as lf
from .client import Client
from .events import build_events, derive_adjusted, series_from_payloads


TOLERANCE = 0.005
SUSPECT = 0.5  # beyond this, even EODHD's own raw and adjusted prices disagree: keep the data, flag it
RECENT_BARS = 5


@dataclass(frozen=True)
class Market:
    key: str          # our name: us, fr
    exchange: str     # EODHD exchange code
    lean: str         # LEAN market folder and Market name
    currency: str


MARKETS = {
    "us": Market("us", "US", "usa", "USD"),
    "fr": Market("fr", "PA", "euronext", "EUR"),
}


def listing(client: Client, market: Market, delisted: bool) -> dict[str, dict]:
    """Common stocks of the exchange, keyed by code. EODHD lists delisted names separately."""
    rows = client.get(f"exchange-symbol-list/{market.exchange}", **({"delisted": 1} if delisted else {}))
    return {r["Code"]: r for r in rows if isinstance(r, dict) and r.get("Type") == "Common Stock" and isinstance(r.get("Code"), str)}


def build_ticker(client: Client, market: Market, code: str, root: Path, delisted_on: str | None = None,
                 start: str = "2000-01-01") -> dict:
    """Write daily zip, factor file and map file for one ticker; returns a small report."""
    symbol = f"{code}.{market.exchange}"
    bars = client.get(f"eod/{symbol}", **{"from": start, "period": "d", "order": "a"})
    splits = client.get(f"splits/{symbol}", **{"from": start})
    dividends = client.get(f"div/{symbol}", **{"from": start})
    s = series_from_payloads(symbol, bars, splits, dividends)
    if not s.dates:
        return dict(symbol=symbol, status="no_bars")
    base = root / "equity" / market.lean
    ticker = code.lower()
    events = build_events(s)
    adjusted = derive_adjusted(s.dates, s.closes, events)
    gaps = [abs(a / v - 1) for a, v in zip(adjusted, s.vendor_adjusted) if v > 0]
    # The vendor can lag a fresh ex-date by a bar or two, so the newest bars do not count against the check.
    worst = max(gaps[:-RECENT_BARS] or gaps or [0.0])
    method = "events"
    rows = lf.factor_rows(s.dates, s.closes, events)
    if worst > TOLERANCE:
        method = "vendor"
        rows = lf.vendor_factor_rows(s.dates, s.closes, s.vendor_adjusted)
        s.notes.append(f"declared splits and dividends differ from EODHD's adjustment by up to {worst:.1%}; factors follow EODHD's adjusted closes")
    lf.write_daily_zip(base / "daily", ticker, s)
    lf.write_factor_file(base / "factor_files", ticker, lf.with_start_row(rows, s.dates[0], s.closes[0]))
    lf.write_map_file(base / "map_files", ticker, s.dates[0], s.dates[-1] if delisted_on else None)
    dropped = sum(n.startswith("placeholder bar") for n in s.notes)
    notes = [n for n in s.notes if not n.startswith("placeholder bar")] + ([f"{dropped} placeholder bars dropped"] if dropped else [])
    return dict(symbol=symbol, status="ok", bars=len(s.dates), first=s.dates[0], last=s.dates[-1],
                delisted=bool(delisted_on), events=len(events), adjustment=method,
                worst_vs_vendor=round(worst, 6), suspect=worst > SUSPECT, notes=notes)


def build(client: Client, market_key: str, root: Path, codes: list[str] | None = None,
          include_delisted: bool = True, start: str = "2000-01-01") -> list[dict]:
    """Build the given codes (or the whole exchange) and write a manifest next to the data."""
    market = MARKETS[market_key]
    live = listing(client, market, delisted=False)
    dead = listing(client, market, delisted=True) if include_delisted else {}
    wanted = codes or sorted(set(live) | set(dead))
    reports = []
    for code in wanted:
        try:
            reports.append(build_ticker(client, market, code, root, delisted_on="yes" if code in dead and code not in live else None, start=start))
        except ValueError as e:
            reports.append(dict(symbol=f"{code}.{market.exchange}", status="error", error=str(e)))
    manifest = root / "equity" / market.lean / "manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    # A partial rebuild updates its tickers and keeps the others' entries.
    previous = json.loads(manifest.read_text()).get("tickers", []) if manifest.exists() else []
    merged = {r["symbol"]: r for r in previous} | {r["symbol"]: r for r in reports}
    manifest.write_text(json.dumps(dict(market=market.key, lean_market=market.lean, source="EODHD",
                                        tickers=sorted(merged.values(), key=lambda r: r["symbol"])), indent=1))
    return reports

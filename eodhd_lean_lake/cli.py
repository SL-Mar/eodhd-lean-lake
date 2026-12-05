"""Command line: python -m eodhd_lean_lake build --market fr --symbols MC TTE --out data"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .build import MARKETS, build
from .client import BudgetExceeded, Client, KeyRefused, MissingKey
from .lean_config import install_market


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="eodhd-lean-lake", description="Build LEAN equity data from your EODHD key, delisted names included.")
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="Download from EODHD and write LEAN daily, factor and map files.")
    b.add_argument("--market", choices=sorted(MARKETS), required=True)
    b.add_argument("--symbols", nargs="*", help="EODHD codes without the exchange suffix (default: the whole exchange).")
    b.add_argument("--no-delisted", action="store_true", help="Skip delisted tickers (reintroduces survivorship bias).")
    b.add_argument("--start", default="2000-01-01")
    b.add_argument("--out", type=Path, default=Path("data"))
    b.add_argument("--budget", type=int, default=10_000, help="Maximum EODHD API units for this run.")
    c = sub.add_parser("lean-config", help="Register the market in a LEAN Data folder (market hours, symbol properties).")
    c.add_argument("--market", choices=sorted(MARKETS), required=True)
    c.add_argument("--lean-data", type=Path, required=True, help="A LEAN Data folder holding market-hours/ and symbol-properties/.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "lean-config":
        print(json.dumps(install_market(args.market, args.lean_data)))
        return 0
    try:
        client = Client.from_env(args.budget)
        reports = build(client, args.market, args.out, args.symbols, not args.no_delisted, args.start)
    except (MissingKey, KeyRefused, BudgetExceeded) as e:
        print(str(e), file=sys.stderr)
        return 1
    ok = [r for r in reports if r["status"] == "ok"]
    print(json.dumps(dict(market=args.market, tickers=len(reports), written=len(ok),
                          delisted=sum(r["delisted"] for r in ok), units=client.used,
                          worst_vs_vendor=max((r["worst_vs_vendor"] for r in ok), default=None)), indent=1))
    return 0 if ok else 1

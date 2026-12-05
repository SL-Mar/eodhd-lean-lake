"""Command line: python -m eodhd_lean_lake build --market fr --symbols MC TTE --out data"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .build import MARKETS, build
from .client import BudgetExceeded, Client, KeyRefused, MissingKey
from .lean_config import install_market
from .report import write_report
from .selection import write_selections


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
    r = sub.add_parser("report", help="One HTML report from LEAN result files (several files are compared on the same charts).")
    r.add_argument("results", nargs="+", help="LEAN result JSON files, optionally LABEL=path.json")
    r.add_argument("--out", type=Path, default=Path("report.html"))
    r.add_argument("--title", default="LEAN backtest")
    r.add_argument("--manifest", type=Path, help="manifest.json written by build, for the data-quality panel")
    r.add_argument("--note", default="")
    s = sub.add_parser("select", help="Yearly point-in-time top-N selections (all names, and today's survivors only).")
    s.add_argument("--market", choices=sorted(MARKETS), required=True)
    s.add_argument("--data", type=Path, default=Path("data"))
    s.add_argument("--first", type=int, required=True)
    s.add_argument("--last", type=int, required=True)
    s.add_argument("--top", type=int, default=50)
    return p


def _labelled(arg: str) -> tuple[Path, str | None]:
    label, sep, path = arg.partition("=")
    return (Path(path), label) if sep and not Path(arg).exists() else (Path(arg), None)


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "select":
        paths = write_selections(args.data, MARKETS[args.market].lean, args.first, args.last, args.top)
        print(json.dumps({k: str(v) for k, v in paths.items()}))
        return 0
    if args.command == "report":
        print(write_report([_labelled(a) for a in args.results], args.out, args.title, args.manifest, args.note))
        return 0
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

"""Command line: python -m eodhd_lean_lake build --market fr --symbols MC TTE --out data"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .build import MARKETS, build
from .client import BudgetExceeded, Client, KeyRefused, MissingKey
from .lean_config import install_market
from .qc_export import export, upload
from .report import write_report
from .store import RawStore
from .universe import build_universe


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
    b.add_argument("--raw", type=Path, help="Raw EODHD cache (default: <out>/raw/<market>). Cached tickers cost no units; no key is needed if all are cached.")
    u = sub.add_parser("universe", help="Monthly point-in-time top-N universes from built data, with the survivorship bias they remove.")
    u.add_argument("--market", choices=sorted(MARKETS), required=True)
    u.add_argument("--data", type=Path, default=Path("data"))
    u.add_argument("--top", type=int, help="Members each month (default: 1000 for us, 250 for fr).")
    u.add_argument("--start", default="2000-01-01", help="First month-end decision.")
    u.add_argument("--workers", type=int, default=8)
    q = sub.add_parser("qc-export", help="Files for your own QuantConnect Object Store: adjusted bars of every universe member, and the universe.")
    q.add_argument("--market", choices=sorted(MARKETS), required=True)
    q.add_argument("--data", type=Path, default=Path("data"))
    q.add_argument("--universe", type=Path, required=True, help="A universe file written by the universe command.")
    q.add_argument("--since", default="2015-01-01", help="First month-end decision kept (bars start a year earlier).")
    q.add_argument("--out", type=Path, default=Path("qc-export"))
    q.add_argument("--upload", action="store_true", help="Send the files with the LEAN CLI you are logged in with (lean login).")
    q.add_argument("--workspace", type=Path, default=Path("."), help="A LEAN workspace folder (holding lean.json) to run the LEAN CLI from.")
    c = sub.add_parser("lean-config", help="Register the market in a LEAN Data folder (market hours, symbol properties).")
    c.add_argument("--market", choices=sorted(MARKETS), required=True)
    c.add_argument("--lean-data", type=Path, required=True, help="A LEAN Data folder holding market-hours/ and symbol-properties/.")
    r = sub.add_parser("report", help="One HTML report from LEAN result files (several files are compared on the same charts).")
    r.add_argument("results", nargs="+", help="LEAN result JSON files, optionally LABEL=path.json")
    r.add_argument("--out", type=Path, default=Path("report.html"))
    r.add_argument("--title", default="LEAN backtest")
    r.add_argument("--manifest", type=Path, help="manifest.json written by build, for the data-quality panel")
    r.add_argument("--note", default="")
    return p


def _labelled(arg: str) -> tuple[Path, str | None]:
    label, sep, path = arg.partition("=")
    return (Path(path), label) if sep and not Path(arg).exists() else (Path(arg), None)


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "universe":
        top = args.top or (1000 if args.market == "us" else 250)
        paths = build_universe(args.data, MARKETS[args.market].lean, top, args.start, args.workers)
        print(json.dumps({k: str(v) for k, v in paths.items()}))
        return 0
    if args.command == "qc-export":
        files = export(args.data, MARKETS[args.market].lean, args.universe, args.since, args.out)
        size = sum(p.stat().st_size for _, p in files)
        print(json.dumps(dict(files=len(files), megabytes=round(size / 1e6, 1), folder=str(args.out),
                              universe_key=files[-1][0]), indent=1))
        if args.upload:
            print(f"uploaded {upload(files, args.workspace)} files to your Object Store")
        return 0
    if args.command == "report":
        print(write_report([_labelled(a) for a in args.results], args.out, args.title, args.manifest, args.note))
        return 0
    if args.command == "lean-config":
        print(json.dumps(install_market(args.market, args.lean_data)))
        return 0
    try:
        client = Client.from_env(args.budget)
    except MissingKey:
        client = None  # fine while everything needed is cached
    store = RawStore(args.raw or args.out / "raw" / args.market, client)
    try:
        reports = build(store, args.market, args.out, args.symbols, not args.no_delisted, args.start)
    except (MissingKey, KeyRefused, BudgetExceeded) as e:
        print(str(e), file=sys.stderr)
        return 1
    ok = [r for r in reports if r["status"] == "ok"]
    print(json.dumps(dict(market=args.market, tickers=len(reports), written=len(ok),
                          delisted=sum(r["delisted"] for r in ok), units=client.used if client else 0, reused_tickers=sum(len(r.get("companies", [])) > 1 for r in ok),
                          unreliable=sum(bool(r.get("unreliable")) for r in ok),
                          differ_from_eodhd_adjusted_close=sum(r["worst_vs_vendor"] > 0.005 for r in ok)), indent=1))
    return 0 if ok else 1

"""Export a built market for QuantConnect's cloud: your own data, into your own Object Store.

QuantConnect's cloud cannot read a LEAN data folder you built, but an algorithm can read custom data
from the organization's Object Store. For every company that is ever a member of a universe file,
this writes one zipped CSV of daily bars, adjusted for splits and dividends (as LEAN adjusts by
default), plus the universe file itself:

  <prefix>/<market>/<COMPANY ID>.zip   one member <COMPANY ID>.csv: yyyymmdd,open,high,low,close,volume
  <prefix>/<market>/universe.json      the universe file, its members limited to the export window

The bars are cut to the export window, with a year before it for indicators. The files are for the
key holder's own Object Store: EODHD data is licensed to the key holder and is not redistributed.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import zipfile
from pathlib import Path

from . import lean_format as lf

LOOKBACK_DAYS = 400  # calendar days of bars before the first decision, for 12-month indicators


def _raw_bars(daily_dir: Path, ticker: str) -> list[list[str]]:
    t = ticker.lower()
    with zipfile.ZipFile(daily_dir / f"{t}.zip") as zf:
        return [line.split(",") for line in zf.read(f"{t}.csv").decode().splitlines() if line]


def company_csv(base: Path, company_id: str, ticker: str, first: str, last: str) -> str:
    """Adjusted daily bars of one company between first and last (ISO dates)."""
    rows = lf.read_factor_file(base / "factor_files", company_id.lower())
    out = []
    for r in _raw_bars(base / "daily", ticker):
        day = r[0].split(" ")[0]
        iso = f"{day[:4]}-{day[4:6]}-{day[6:]}"
        if not first <= iso <= last:
            continue
        i = next(k for k, row in enumerate(rows) if row[0] >= day)
        price_factor, split_factor = rows[i][1], rows[i][2]
        o, h, low, c = (int(x) / lf.PRICE_SCALE * price_factor * split_factor for x in r[1:5])
        volume = round(int(r[5]) / split_factor)
        out.append(f"{day},{o:.6g},{h:.6g},{low:.6g},{c:.6g},{volume}")
    return "\n".join(out) + "\n"


def export(root: Path, lean_market: str, universe: Path, since: str, out: Path, prefix: str = "eodhd") -> list[tuple[str, Path]]:
    """Write the files to upload under out/; returns (Object Store key, local path) pairs."""
    base = root / "equity" / lean_market
    u = json.loads(universe.read_text())
    members = {d: ids for d, ids in u["members"].items() if d >= since}
    if not members:
        raise ValueError(f"no decision on or after {since} in {universe}")
    ids = sorted({c for ids in members.values() for c in ids})
    start = (dt.date.fromisoformat(min(members)) - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    folder = out / prefix / lean_market
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for cid in ids:
        c = u["companies"][cid]
        path = folder / f"{cid}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            info = zipfile.ZipInfo(f"{cid}.csv", date_time=lf.ZIP_STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, company_csv(base, cid, c["ticker"], max(start, c["first"]), c["last"]))
        files.append((f"{prefix}/{lean_market}/{cid}.zip", path))
    trimmed = dict(u, members=members, companies={cid: u["companies"][cid] for cid in ids},
                   object_store=dict(prefix=f"{prefix}/{lean_market}", bars="adjusted for splits and dividends",
                                     bars_from=start))
    path = folder / "universe.json"
    path.write_text(json.dumps(trimmed))
    files.append((f"{prefix}/{lean_market}/universe.json", path))
    return files


def upload(files: list[tuple[str, Path]], workspace: Path) -> int:
    """Send the files to the organization's Object Store with the LEAN CLI you are logged in with.
    The CLI must run from a LEAN workspace (a folder holding lean.json). Returns the count sent."""
    if not (workspace / "lean.json").exists():
        raise ValueError(f"{workspace} is not a LEAN workspace (no lean.json): run `lean init` there or pass --workspace")
    for n, (key, path) in enumerate(files, start=1):
        subprocess.run(["lean", "cloud", "object-store", "set", key, str(path.resolve())], cwd=workspace, check=True,
                       stdout=subprocess.DEVNULL)
        if n % 50 == 0:
            print(f"  {n}/{len(files)} uploaded", flush=True)
    return len(files)

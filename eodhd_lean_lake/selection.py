"""Yearly point-in-time selections from built LEAN data: the most traded names, using only past bars.

`all` ranks every ticker that was trading at the time, including names delisted later.
`survivors` ranks only tickers still listed today: the survivorship-biased universe most datasets give.
"""
from __future__ import annotations

import bisect
import datetime as dt
import json
import statistics
from pathlib import Path

from .lean_format import FAR_FUTURE, read_daily_bars

LOOKBACK = 252
MIN_BARS = 200


def load_market(root: Path, lean_market: str) -> dict[str, dict]:
    """Every built ticker except those the manifest flags as suspect."""
    base = root / "equity" / lean_market
    manifest = base / "manifest.json"
    suspect = {r["symbol"].split(".")[0].lower() for r in json.loads(manifest.read_text()).get("tickers", [])
               if r.get("suspect")} if manifest.exists() else set()
    out = {}
    for z in sorted((base / "daily").glob("*.zip")):
        t = z.stem
        if t in suspect:
            continue
        dates, closes, volumes = read_daily_bars(base / "daily", t)
        last_map = (base / "map_files" / f"{t}.csv").read_text().split()[-1].split(",")[0]
        out[t] = dict(dates=dates, value=[c * v for c, v in zip(closes, volumes)], live=last_map == FAR_FUTURE)
    return out


def rank_at(market: dict[str, dict], cutoff: str, top: int, survivors_only: bool) -> list[str]:
    """Top names by median daily traded value over the LOOKBACK sessions up to cutoff (inclusive)."""
    scores = []
    for t, s in market.items():
        if survivors_only and not s["live"]:
            continue
        dates = s["dates"]
        hi = _upto(dates, cutoff)
        if hi == 0 or dates[hi - 1] < _minus_days(cutoff, 10):  # not trading at the cutoff
            continue
        window = s["value"][max(0, hi - LOOKBACK):hi]
        if len(window) >= MIN_BARS:
            # A renamed ticker can survive in EODHD as a delisted copy of the new one: same bars, same volume.
            fingerprint = tuple(round(v) for v in window[-20:])
            scores.append((statistics.median(window), s["live"], t, fingerprint))
    chosen, seen = [], set()
    for _, _, t, fingerprint in sorted(scores, reverse=True):  # live ticker first among identical copies
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        chosen.append(t.upper())
        if len(chosen) == top:
            break
    return chosen


def _upto(dates: list[str], cutoff: str) -> int:
    return bisect.bisect_right(dates, cutoff)


def _minus_days(iso: str, days: int) -> str:
    return (dt.date.fromisoformat(iso) - dt.timedelta(days=days)).isoformat()


def yearly(root: Path, lean_market: str, first: int, last: int, top: int, survivors_only: bool) -> dict[str, list[str]]:
    market = load_market(root, lean_market)
    return {str(y): rank_at(market, f"{y - 1}-12-31", top, survivors_only) for y in range(first, last + 1)}


def write_selections(root: Path, lean_market: str, first: int, last: int, top: int) -> dict[str, Path]:
    folder = root / "selections"
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, surv in (("all", False), ("survivors", True)):
        path = folder / f"{lean_market}-top{top}-{name}.json"
        path.write_text(json.dumps(dict(market=lean_market, top=top, rule="median daily traded value, past 252 sessions",
                                        universe=name, years=yearly(root, lean_market, first, last, top, surv)), indent=1))
        paths[name] = path
    return paths

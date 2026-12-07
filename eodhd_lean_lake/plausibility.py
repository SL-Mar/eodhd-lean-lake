"""Is a company's value traded believable at a month-end? Two checks for the universe ranking.

EODHD's US list holds lines whose value traded is not what a US investor could have traded:
  * home-market data filed under a US code: HSBC's London line in pence as HSBA, Sberbank's
    Moscow line in roubles as SBER, Vietnamese and Korean lines whose prices run in the tens of
    thousands. The value traded is in another currency, up to 20,000 times too large, and ranked
    first in some months. Such a line has no trade on its home market's holidays, which are US
    trading days: several short gaps a year (the London exchange has four holidays the US market
    does not). A US-listed company liquid enough to rank has none, apart from a halt or a vendor gap.
  * a value traded far above any real company's: a market index filed as a stock (the Nasdaq
    Composite as COMP), or volume on a wrong scale.
A month that fails either check is not selectable; the company's other months are untouched.
Both checks use only bars up to the decision day and the same rule for every company, listed
or delisted, so they cannot rebuild the survivorship bias. A company that is only illiquid is
not caught: a gap counts only when the company already traded at a tenth of its current value
traded before it (a SPAC shell's quiet days before its merger do not count).

The ceiling is measured against the 500th company's median value traded that month (the last
of the top quarter in a smaller market): from 2005 to 2026 no real US company exceeded 303
times it (Nvidia, May 2024).
"""
from __future__ import annotations

import statistics
from bisect import bisect_left, bisect_right
from collections import Counter

HOLIDAY_GAP = 5          # market days without a trade that can be one home-market holiday
HOLIDAY_WINDOW = 252     # market days looked back
HOLIDAY_GAPS = 4         # gaps in the window that make a month implausible
HOLIDAY_LIQUID = 0.1     # a gap counts if the value traded before it was at least this share of today's
CEILING = 1000.0         # times the reference company's value traded
REFERENCE_RANK = 500
MARKET_DAY_SHARE = 0.5   # a market day has bars from at least half the usual number of companies
NEIGHBOURS = 10          # days each side giving the usual number


def market_days(counts: Counter) -> list[str]:
    """Days the market traded: bars from at least MARKET_DAY_SHARE of the usual number of companies.
    A day only a few home-market lines trade (a US holiday) is not one."""
    days = sorted(counts)
    out = []
    for i, d in enumerate(days):
        usual = statistics.median(counts[x] for x in days[max(0, i - NEIGHBOURS):i + NEIGHBOURS + 1])
        if counts[d] >= MARKET_DAY_SHARE * usual:
            out.append(d)
    return out


def gaps(dates: list[str], values: list[float], days: list[str], window: int) -> tuple[list[int], list[float]]:
    """Each run of at most HOLIDAY_GAP market days without a trade (no bar, or a bar with no volume)
    between two traded bars: the market-day index of its first day, and the median value traded of
    the `window` traded bars before it."""
    traded = []
    for d, v in zip(dates, values):
        k = bisect_left(days, d)
        if v > 0 and k < len(days) and days[k] == d:
            traded.append((k, v))
    starts, before = [], []
    for j in range(1, len(traded)):
        missed = traded[j][0] - traded[j - 1][0] - 1
        if 0 < missed <= HOLIDAY_GAP:
            starts.append(traded[j - 1][0] + 1)
            before.append(statistics.median(v for _, v in traded[max(0, j - window):j]))
    return starts, before


def holiday_gaps(starts: list[int], before: list[float], day: int, dvol: float) -> int:
    """Gaps starting in the HOLIDAY_WINDOW market days up to `day` while the company was already
    liquid; counting stops at HOLIDAY_GAPS."""
    n = 0
    for b in before[bisect_right(starts, day - HOLIDAY_WINDOW):bisect_right(starts, day)]:
        if b >= HOLIDAY_LIQUID * dvol:
            n += 1
            if n >= HOLIDAY_GAPS:
                break
    return n


def implausible(starts: list[int], before: list[float], day: int, dvol: float, limit: float) -> str | None:
    """Why a month's value traded is not believable, or None."""
    if dvol > limit:
        return "ceiling"
    if holiday_gaps(starts, before, day, dvol) >= HOLIDAY_GAPS:
        return "holidays"
    return None


def ceiling(ranked_dvols: list[float]) -> float:
    """Highest believable value traded given the month's eligible values traded, largest first."""
    if not ranked_dvols:
        return float("inf")
    rank = min(REFERENCE_RANK, max(1, len(ranked_dvols) // 4))
    return CEILING * ranked_dvols[rank - 1]


def summary(skipped: dict[str, list], alive: dict[str, bool]) -> dict:
    """Companies passed over at least once, by reason: how many are still listed, months skipped, ids."""
    out = {}
    for reason in ("holidays", "ceiling"):
        names = sorted(n for n, v in skipped.items() if any(r == reason for r, _ in v))
        out[reason] = dict(companies=len(names), still_listed=sum(alive[n] for n in names),
                           months=sum(sum(r == reason for r, _ in skipped[n]) for n in names),
                           ids=[n.upper() for n in names])
    return out

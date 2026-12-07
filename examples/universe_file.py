# Read a universe file written by `eodhd-lean-lake universe` and subscribe its companies.
import json
from datetime import datetime

from AlgorithmImports import *


def load_universe(path: str) -> tuple[list[tuple[str, list[str]]], dict]:
    """([(decision date, [company ids])...] sorted, {company id: {ticker, first, last, alive}})."""
    with open(path) as f:
        u = json.load(f)
    return sorted(u["members"].items()), u["companies"]


def company_symbol(algorithm: QCAlgorithm, company: dict, market: str, resolution=Resolution.DAILY) -> Symbol:
    """A company still trading is found by its ticker (LEAN maps renames backwards). A company that
    has gone is found by its ticker as of its last bar: a bare ticker resolves to whoever holds it
    today, which for a reused ticker (BBBY, for example) is another company."""
    if company["alive"]:
        return algorithm.add_equity(company["ticker"], resolution, market).symbol
    when = datetime.strptime(company["last"], "%Y-%m-%d")
    sid = SecurityIdentifier.generate_equity(company["ticker"], market, True, None, when)
    return algorithm.add_security(Symbol(sid, company["ticker"]), resolution).symbol

# Each January, hold the 50 most traded Paris stocks of the past year, equally weighted.
# The list comes from a selection file (see `eodhd-lean-lake select`): run it once with the
# point-in-time universe and once with today's survivors to measure survivorship bias.
import json

from AlgorithmImports import *
from euronext import euro_defaults


class ParisTopLiquid(QCAlgorithm):
    def initialize(self) -> None:
        euro_defaults(self)
        self.set_start_date(2010, 1, 1)
        self.set_end_date(2024, 12, 31)
        self.set_cash(1_000_000)
        name = self.get_parameter("selection", "euronext-top50-all.json")
        with open(f"{Globals.data_folder}/selections/{name}") as f:
            self.years = json.load(f)["years"]
        # Subscribe to every name the file ever selects, so LEAN delivers data from day one.
        self.symbols = {t: self.add_equity(t, Resolution.DAILY, "euronext").symbol
                        for t in sorted({t for names in self.years.values() for t in names})}
        self.year = None
        self.pending: list[Symbol] = []

    def on_data(self, data: Slice) -> None:
        if self.time.year != self.year and str(self.time.year) in self.years:
            self.year = self.time.year
            chosen = {self.symbols[t] for t in self.years[str(self.year)]}
            for held in [s for s, h in self.portfolio.items() if h.invested and s not in chosen]:
                self.liquidate(held, "dropped from selection")
            self.pending = sorted(chosen)
            return
        if self.pending:
            ready = [s for s in self.pending if self.securities[s].price > 0]
            for s in ready:
                self.set_holdings(s, 0.99 / len(ready))
            self.pending = []

    def on_delistings(self, delistings: Delistings) -> None:
        # Reinvest the proceeds of a delisted name in the rest of this year's list, so idle cash does not
        # blur the comparison: the difference between universes is then the delisted names' own returns.
        if any(d.type == DelistingType.DELISTED for d in delistings.values()):
            gone = {s for s, d in delistings.items() if d.type == DelistingType.DELISTED}
            self.pending = [s for s, h in self.portfolio.items() if h.invested and s not in gone]

    def on_end_of_algorithm(self) -> None:
        self.debug(f"FINAL equity EUR {self.portfolio.total_portfolio_value:,.0f}")

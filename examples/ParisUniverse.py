# Each month-end, hold every member of a point-in-time Paris universe, equally weighted.
# The members come from `eodhd-lean-lake universe --market fr`: run once with the file of every
# company listed at the time (default) and once with today's survivors to see the bias in LEAN.
#   parameters: universe=euronext-top250-all.json  fees=on|off  start=2005-01-01  end=2025-12-31
from AlgorithmImports import *
from euronext import euro_defaults
from universe_file import company_symbol, load_universe


class ParisUniverse(QCAlgorithm):
    def initialize(self) -> None:
        euro_defaults(self)
        if self.get_parameter("fees", "on") == "off":
            self.set_security_initializer(lambda security: security.set_fee_model(ConstantFeeModel(0, "EUR")))
        start = self.get_parameter("start", "2005-01-01")
        end = self.get_parameter("end", "2025-12-31")
        self.set_start_date(*map(int, start.split("-")))
        self.set_end_date(*map(int, end.split("-")))
        self.set_cash(10_000_000)
        name = self.get_parameter("universe", "euronext-top250-all.json")
        decisions, self.companies = load_universe(f"{Globals.data_folder}/universes/{name}")
        # A decision on the last trading day of a month is acted on with the next bar.
        self.decisions = [(d, ids) for d, ids in decisions if start <= d <= end]
        self.next = 0
        self.pending: list[Symbol] = []
        # LEAN ends a backtest that has no subscription, so start with the first month's members.
        for c in self.decisions[0][1]:
            company_symbol(self, self.companies[c], "euronext")

    def on_data(self, data: Slice) -> None:
        today = self.time.date().isoformat()  # daily bars arrive at the end of their day
        chosen = None
        while self.next < len(self.decisions) and self.decisions[self.next][0] < today:
            chosen = self.decisions[self.next][1]
            self.next += 1
        if chosen is not None:
            wanted = {company_symbol(self, self.companies[c], "euronext") for c in chosen}
            for held in [s for s, h in self.portfolio.items() if h.invested and s not in wanted]:
                self.liquidate(held, "left the universe")
            self.pending = sorted(wanted)
            return
        if self.pending:
            ready = [s for s in self.pending if self.securities[s].price > 0]
            for s in ready:
                self.set_holdings(s, 0.99 / len(ready))
            self.pending = []

    def on_end_of_algorithm(self) -> None:
        self.debug(f"FINAL equity EUR {self.portfolio.total_portfolio_value:,.0f}")

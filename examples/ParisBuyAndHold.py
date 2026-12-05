# Equal-weight buy and hold of Paris stocks built by eodhd-lean-lake, including a delisted name.
from AlgorithmImports import *
from euronext import euro_defaults

PARIS = ["MC", "TTE", "AIR", "BNP", "ABIO"]  # ABIO (Albioma) was delisted in 2022


class ParisBuyAndHold(QCAlgorithm):
    def initialize(self) -> None:
        euro_defaults(self)
        self.set_start_date(2015, 1, 1)
        self.set_end_date(2024, 12, 31)
        self.set_cash(100_000)
        self.stocks = [self.add_equity(t, Resolution.DAILY, "euronext").symbol for t in PARIS]
        self.invested = False

    def on_data(self, data: Slice) -> None:
        if not self.invested and all(data.contains_key(s) for s in self.stocks):
            for s in self.stocks:
                self.set_holdings(s, 1 / len(self.stocks))
            self.invested = True

    def on_end_of_algorithm(self) -> None:
        self.debug(f"FINAL equity EUR {self.portfolio.total_portfolio_value:,.0f}")

# Equal-weight buy and hold of Paris stocks built by eodhd-lean-lake, including a delisted name.
# LEAN does not know the Euronext market name, so it is registered once before any symbol is created.
from AlgorithmImports import *

PARIS = ["MC", "TTE", "AIR", "BNP", "ABIO"]  # ABIO (Albioma) was delisted in 2022


def register_euronext(algorithm: QCAlgorithm) -> None:
    """LEAN reads its databases before the algorithm starts and skips markets it does not know yet,
    so register the market name, then copy its entries in from the files eodhd-lean-lake installed."""
    if Market.encode("euronext") is None:
        Market.add("euronext", 401)
    folder = Globals.data_folder
    hours = MarketHoursDatabase.from_file(f"{folder}/market-hours/market-hours-database.json")
    entry = hours.get_entry("euronext", None, SecurityType.EQUITY)
    algorithm.market_hours_database.set_entry("euronext", None, SecurityType.EQUITY, entry.exchange_hours, entry.data_time_zone)
    # Euros, price tick 0.01, lot of 1 share (same values as the installed symbol-properties row).
    SymbolPropertiesDatabase.from_data_folder().set_entry(
        "euronext", None, SecurityType.EQUITY, SymbolProperties("Euronext equity", "EUR", 1, 0.01, 1, ""))


class EuronextFeeModel(FeeModel):
    """Assumption: Interactive Brokers fixed pricing for Euronext, 0.05% of trade value, minimum 3 EUR."""

    def get_order_fee(self, parameters: OrderFeeParameters) -> OrderFee:
        value = abs(parameters.order.get_value(parameters.security))
        return OrderFee(CashAmount(max(3.0, 0.0005 * value), "EUR"))


class ParisBuyAndHold(QCAlgorithm):
    def initialize(self) -> None:
        register_euronext(self)
        self.set_start_date(2015, 1, 1)
        self.set_end_date(2024, 12, 31)
        self.set_account_currency("EUR")
        self.set_cash(100_000)
        self.set_security_initializer(lambda security: security.set_fee_model(EuronextFeeModel()))
        # LEAN's bundled risk-free rate is the US one; a euro portfolio needs its own, so state it explicitly.
        self.set_risk_free_interest_rate_model(ConstantRiskFreeRateInterestRateModel(0.0))
        self.set_benchmark(lambda time: 1.0)  # flat benchmark: the default SPY is a US symbol
        self.stocks = [self.add_equity(t, Resolution.DAILY, "euronext").symbol for t in PARIS]
        self.invested = False

    def on_data(self, data: Slice) -> None:
        if not self.invested and all(data.contains_key(s) for s in self.stocks):
            for s in self.stocks:
                self.set_holdings(s, 1 / len(self.stocks))
            self.invested = True

    def on_securities_changed(self, changes: SecurityChanges) -> None:
        for removed in changes.removed_securities:
            self.debug(f"{self.time:%Y-%m-%d} removed {removed.symbol.value}")

    def on_delistings(self, delistings: Delistings) -> None:
        for symbol, d in delistings.items():
            self.debug(f"{self.time:%Y-%m-%d} delisting {symbol.value}: {d.type}")

    def on_end_of_algorithm(self) -> None:
        self.debug(f"FINAL equity EUR {self.portfolio.total_portfolio_value:,.0f}")

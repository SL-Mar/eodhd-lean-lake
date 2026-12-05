# Shared helpers for strategies on Euronext data built by eodhd-lean-lake.
from AlgorithmImports import *


def register_euronext(algorithm: QCAlgorithm) -> None:
    """LEAN reads its databases before the algorithm starts and skips markets it does not know yet,
    so register the market name, then copy its entries in from the files eodhd-lean-lake installed."""
    if Market.encode("euronext") is None:
        Market.add("euronext", 401)
    hours = MarketHoursDatabase.from_file(f"{Globals.data_folder}/market-hours/market-hours-database.json")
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


def euro_defaults(algorithm: QCAlgorithm) -> None:
    """EUR account, Euronext fees, and no US benchmark or US risk-free rate."""
    register_euronext(algorithm)
    algorithm.set_account_currency("EUR")
    algorithm.set_security_initializer(lambda security: security.set_fee_model(EuronextFeeModel()))
    algorithm.set_risk_free_interest_rate_model(ConstantRiskFreeRateInterestRateModel(0.0))
    algorithm.set_benchmark(lambda time: 1.0)

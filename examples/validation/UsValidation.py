# Three US checks run twice: on QuantConnect's cloud with its own data, and in local LEAN on data
# built by eodhd-lean-lake. Same code, same rules; only the data differs.
#   test=large     50 large companies listed throughout, equal weight, rebalanced monthly
#   test=universe  each month, the 50 best 12-1 month performers of the point-in-time top 1000
#   test=delist    companies that failed or were taken over in 2022-2023, with four survivors
# The membership file comes from `eodhd-lean-lake universe --market us`: in the cloud, upload it to
# the Object Store under the key in the `universe` parameter; locally it is read from data/universes.
# A "Coverage" chart counts members without a price at each rebalance (names the data cannot find).
# `skip` (comma-separated tickers) leaves out companies one data source does not have, so both runs
# hold the same names: EODHD has neither Signature Bank nor Bed Bath & Beyond (test=delist).
# The equity after each daily bar is saved to the Object Store as validation/<test>-equity.json, so
# both runs are compared at the same moment of each day (charts are resampled by the cloud).
import json

from AlgorithmImports import *
from universe_file import company_symbol, load_universe

LARGE = ["AAPL", "MSFT", "AMZN", "GOOGL", "JPM", "JNJ", "XOM", "PG", "V", "UNH", "HD", "MA", "BAC", "PFE", "KO",
         "PEP", "MRK", "CVX", "ABBV", "WMT", "CSCO", "INTC", "ORCL", "DIS", "VZ", "T", "CMCSA", "ADBE", "CRM",
         "NFLX", "NKE", "MCD", "COST", "TXN", "QCOM", "HON", "IBM", "AMGN", "MDT", "LLY", "BMY", "GILD", "UNP",
         "UPS", "CAT", "GS", "MS", "BA", "LOW", "SBUX"]
# Gone companies are resolved as of their last trading day (see universe_file.company_symbol).
DELIST = [dict(ticker="SIVB", alive=False, last="2023-03-09"), dict(ticker="FRC", alive=False, last="2023-04-28"),
          dict(ticker="SBNY", alive=False, last="2023-03-10"), dict(ticker="BBBY", alive=False, last="2023-05-02"),
          dict(ticker="TWTR", alive=False, last="2022-10-27"), dict(ticker="ATVI", alive=False, last="2023-10-12"),
          dict(ticker="AAPL", alive=True), dict(ticker="MSFT", alive=True), dict(ticker="JPM", alive=True),
          dict(ticker="XOM", alive=True)]
MOMENTUM_TOP = 50


class BpsFee(FeeModel):
    """5 basis points of trade value, the same assumption on both sides."""

    def get_order_fee(self, parameters: OrderFeeParameters) -> OrderFee:
        return OrderFee(CashAmount(abs(parameters.order.get_value(parameters.security)) * 0.0005, "USD"))


class UsValidation(QCAlgorithm):
    def initialize(self) -> None:
        self.test = self.get_parameter("test", "large")
        start, end = (("2021-01-04", "2024-12-31") if self.test == "delist" else ("2016-01-04", "2025-12-31"))
        start, end = self.get_parameter("start", start), self.get_parameter("end", end)
        self.set_start_date(*map(int, start.split("-")))
        self.set_end_date(*map(int, end.split("-")))
        self.set_cash(10_000_000)
        self.set_benchmark(lambda time: 1.0)
        self.set_risk_free_interest_rate_model(ConstantRiskFreeRateInterestRateModel(0.0))
        self.set_security_initializer(lambda security: security.set_fee_model(BpsFee()))
        self.pending: list[Symbol] = []
        self.month = None
        self.daily: dict[str, float] = {}
        if self.test == "universe":
            self.decisions, self.companies = load_universe(self._universe_path(self.get_parameter("universe", "usa-top1000-all.json")))
            self.decisions = [(d, ids) for d, ids in self.decisions if start <= d <= end]
            self.next = 0
            for c in self.decisions[0][1]:
                company_symbol(self, self.companies[c], Market.USA)
        else:
            names = [dict(ticker=t, alive=True) for t in LARGE] if self.test == "large" else DELIST
            skip = {t.strip().upper() for t in self.get_parameter("skip", "").split(",") if t.strip()}
            names = [c for c in names if c["ticker"] not in skip]
            self.fixed = [company_symbol(self, c, Market.USA) for c in names]

    def _universe_path(self, name: str) -> str:
        if self.object_store.contains_key(name):
            return self.object_store.get_file_path(name)
        return f"{Globals.data_folder}/universes/{name}"

    def on_data(self, data: Slice) -> None:
        self.daily[self.time.date().isoformat()] = self.portfolio.total_portfolio_value
        if self.pending:
            ready = [s for s in self.pending if self.securities[s].price > 0 and self.securities[s].is_tradable]
            self.plot("Coverage", "members without a price", len(self.pending) - len(ready))
            for held in [s for s, h in self.portfolio.items() if h.invested and s not in ready]:
                self.liquidate(held)
            for s in ready:
                self.set_holdings(s, 0.99 / len(ready))
            self.pending = []
            return
        today = self.time.date().isoformat()
        if self.test == "universe":
            chosen = None
            while self.next < len(self.decisions) and self.decisions[self.next][0] < today:
                chosen = self.decisions[self.next][1]
                self.next += 1
            if chosen is not None:
                members = [company_symbol(self, self.companies[c], Market.USA) for c in chosen]
                self.pending = self._momentum(members)
                keep = set(self.pending)
                for s in members:  # release members not picked and not held, so subscriptions stay bounded
                    if s not in keep and not self.portfolio[s].invested:
                        self.remove_security(s)
        elif self.time.month != self.month:
            self.month = self.time.month
            self.pending = [s for s in self.fixed if self.securities[s].is_tradable]

    def _momentum(self, members: list[Symbol]) -> list[Symbol]:
        """12-1 month return: close 21 sessions ago over close 252 sessions ago, from adjusted daily closes."""
        closes = self.history(members, 253, Resolution.DAILY)
        if closes.empty:
            return []
        closes = closes["close"].unstack(level=0)
        scores = {}
        for s in members:
            col = closes.get(s)
            if col is not None and col.dropna().size >= 253:
                col = col.dropna()
                scores[s] = col.iloc[-22] / col.iloc[0] - 1
        return sorted(scores, key=scores.get, reverse=True)[:MOMENTUM_TOP]

    def on_end_of_algorithm(self) -> None:
        self.object_store.save(f"validation/{self.test}-equity.json", json.dumps(self.daily))
        self.debug(f"FINAL {self.test} equity USD {self.portfolio.total_portfolio_value:,.0f}")

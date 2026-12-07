# Paris on QuantConnect's cloud, from your own EODHD data in your own Object Store.
# Upload first:  eodhd-lean-lake qc-export --market fr --data data \
#                  --universe data/universes/euronext-top250-all.json --upload --workspace <lean folder>
# Each month-end, hold every member of the point-in-time Paris top 250, equally weighted.
# Bars are adjusted for splits and dividends; a company that delists is sold at its last close.
#   parameters: prefix=eodhd/euronext  start=2015-02-01  end=2025-12-31  fee_bps=10
import json

from AlgorithmImports import *

PREFIX = "eodhd/euronext"


class EodhdBar(PythonData):
    """Daily bar of one company, read from <prefix>/<COMPANY ID>.zip in the Object Store."""

    def get_source(self, config: SubscriptionDataConfig, date: datetime, is_live: bool) -> SubscriptionDataSource:
        return SubscriptionDataSource(f"{PREFIX}/{config.symbol.value}.zip", SubscriptionTransportMedium.OBJECT_STORE, FileFormat.CSV)

    def reader(self, config: SubscriptionDataConfig, line: str, date: datetime, is_live: bool) -> BaseData | None:
        if not line or not line[0].isdigit():
            return None
        day, o, h, low, c, v = line.split(",")
        bar = EodhdBar()
        bar.symbol = config.symbol
        bar.time = datetime.strptime(day, "%Y%m%d")
        bar.end_time = bar.time + timedelta(1)
        bar.value = float(c)
        bar["open"], bar["high"], bar["low"], bar["close"], bar["volume"] = float(o), float(h), float(low), float(c), float(v)
        return bar


class BpsFee(FeeModel):
    def __init__(self, bps: float) -> None:
        super().__init__()
        self.rate = bps / 10_000

    def get_order_fee(self, parameters: OrderFeeParameters) -> OrderFee:
        return OrderFee(CashAmount(abs(parameters.order.get_value(parameters.security)) * self.rate, "EUR"))


class ParisCloud(QCAlgorithm):
    def initialize(self) -> None:
        global PREFIX
        PREFIX = self.get_parameter("prefix", PREFIX)
        start, end = self.get_parameter("start", "2015-02-01"), self.get_parameter("end", "2025-12-31")
        self.set_start_date(*map(int, start.split("-")))
        self.set_end_date(*map(int, end.split("-")))
        self.set_account_currency("EUR")
        self.set_cash(10_000_000)
        self.set_benchmark(lambda time: 1.0)
        fee = float(self.get_parameter("fee_bps", "10"))
        self.set_security_initializer(lambda security: security.set_fee_model(BpsFee(fee)))
        u = json.loads(self.object_store.read(f"{PREFIX}/universe.json"))
        self.companies = u["companies"]
        # A decision on the last trading day of a month is acted on with the next bar.
        self.decisions = sorted((d, ids) for d, ids in u["members"].items() if start <= d <= end)
        self.next = 0
        self.symbols: dict[str, Symbol] = {}
        self.pending: list[Symbol] = []
        for c in self.decisions[0][1]:  # LEAN ends a backtest that has no subscription
            self._symbol(c)

    def _symbol(self, company: str) -> Symbol:
        if company not in self.symbols:
            self.symbols[company] = self.add_data(EodhdBar, company, Resolution.DAILY).symbol
        return self.symbols[company]

    def on_data(self, data: Slice) -> None:
        today = self.time.date().isoformat()  # daily bars arrive at the end of their day
        for company, s in self.symbols.items():  # a company past its last bar has delisted
            if self.portfolio[s].invested and self.companies[company]["last"] < today:
                self.liquidate(s, "delisted: sold at the last close")
        chosen = None
        while self.next < len(self.decisions) and self.decisions[self.next][0] < today:
            chosen = self.decisions[self.next][1]
            self.next += 1
        if chosen is not None:
            wanted = {self._symbol(c) for c in chosen}
            for held in [s for s, h in self.portfolio.items() if h.invested and s not in wanted]:
                self.liquidate(held, "left the universe")
            self.pending = sorted(wanted)
            return
        if self.pending:
            ready = [s for s in self.pending if self.securities[s].price > 0]
            for s in ready:  # custom data fills on the next bar: a few top-ups (about 1%) find no cash yet
                self.set_holdings(s, 0.99 / len(ready))
            self.pending = []

    def on_end_of_algorithm(self) -> None:
        self.debug(f"FINAL equity EUR {self.portfolio.total_portfolio_value:,.0f}")

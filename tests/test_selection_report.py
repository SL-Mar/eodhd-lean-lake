import json

from eodhd_lean_lake import lean_format as lf
from eodhd_lean_lake.events import Series
from eodhd_lean_lake.report import load_run, render, yearly_returns, write_report
from eodhd_lean_lake.selection import rank_at, write_selections


def bars(tmp_path, ticker, dates, value, delisted=None):
    base = tmp_path / "equity" / "euronext"
    s = Series(ticker, dates=dates, opens=[10.0] * len(dates), highs=[10.0] * len(dates), lows=[10.0] * len(dates),
               closes=[10.0] * len(dates), volumes=[value] * len(dates))
    lf.write_daily_zip(base / "daily", ticker, s)
    lf.write_map_file(base / "map_files", ticker, dates[0], delisted)


def days(n, start=1):
    import datetime as dt
    d0 = dt.date(2019, 1, 1)
    return [(d0 + dt.timedelta(days=i)).isoformat() for i in range(start, start + n)]


def test_selection_is_point_in_time_and_survivor_variant_drops_dead_names(tmp_path):
    bars(tmp_path, "big", days(400), 1000)
    bars(tmp_path, "dead", days(400), 5000, delisted=days(400)[-1])
    bars(tmp_path, "late", days(100, 300), 9000)  # too few bars before the cutoff
    paths = write_selections(tmp_path, "euronext", 2020, 2020, 2)
    all_ = json.loads(paths["all"].read_text())["years"]["2020"]
    surv = json.loads(paths["survivors"].read_text())["years"]["2020"]
    assert all_ == ["DEAD", "BIG"] and surv == ["BIG"]


def test_names_not_trading_at_the_cutoff_are_excluded(tmp_path):
    bars(tmp_path, "gone", days(300), 1000, delisted=days(300)[-1])
    from eodhd_lean_lake.selection import load_market
    market = load_market(tmp_path, "euronext")
    assert rank_at(market, "2019-10-28", 5, False) == ["GONE"] and rank_at(market, "2020-06-30", 5, False) == []


def lean_json(tmp_path, name, closes, tag="Liquidate from delisting"):
    values = [[1577836800 + i * 86400, c, c, c, c] for i, c in enumerate(closes)]
    orders = {"1": dict(status=3, symbol=dict(value="A<b>"), quantity=-5, price=10.0, priceCurrency="EUR",
                        lastFillTime="2020-01-02T16:30:00Z", tag=tag)}
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(dict(charts={"Strategy Equity": {"series": {"Equity": {"values": values}}}},
                                    orders=orders, statistics={"Net Profit": "10%"})))
    return path


def test_report_has_drawdown_yearly_returns_delisting_marker_and_escapes_text(tmp_path):
    run = load_run(lean_json(tmp_path, "r", [100, 120, 90, 110]), "Run <1>")
    assert [round(v) for _, v in run["drawdown"]] == [0, 0, -25, -8]
    assert yearly_returns(run["equity"]) == {2020: 10.000000000000009}
    html = render([run], "T & co")
    assert ">A&lt;b&gt;</text>" in html and "Run &lt;1&gt;" in html and "T &amp; co" in html and "<b>" not in html
    assert "affiliate" in html


def test_report_compares_runs_and_reads_manifest(tmp_path):
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps(dict(tickers=[dict(symbol="X.PA", status="ok", adjustment="vendor", delisted=True)])))
    out = write_report([(lean_json(tmp_path, "a", [1, 2]), "all"), (lean_json(tmp_path, "b", [1, 3]), "survivors")],
                       tmp_path / "r.html", "Compare", manifest)
    html = out.read_text()
    assert html.count("<polyline") == 4 and "X.PA" in html and "1 of them delisted" in html


def test_a_renamed_ticker_copied_under_its_old_code_counts_once(tmp_path):
    bars(tmp_path, "new", days(400), 7000)
    bars(tmp_path, "old", days(400), 7000, delisted=days(400)[-1])  # same bars: EODHD's copy under the old code
    bars(tmp_path, "other", days(400), 3000)
    paths = write_selections(tmp_path, "euronext", 2020, 2020, 2)
    assert json.loads(paths["all"].read_text())["years"]["2020"] == ["NEW", "OTHER"]

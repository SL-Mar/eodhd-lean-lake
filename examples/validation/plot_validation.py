"""Draw the validation gate: equity of the same algorithm on QuantConnect's data and on EODHD data.

  python examples/validation/plot_validation.py OUT.png TITLE=QC_CHART.json:LEAN_RESULT.json [...]

QC_CHART.json is a "Strategy Equity" chart read from a QuantConnect cloud backtest; LEAN_RESULT.json is
the result file of the local LEAN run. Each pair is one panel, equity indexed to 1 at the start.
Only backtest results are drawn, never market data.
"""
from __future__ import annotations

import datetime as dt
import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

QC, EODHD = "#257de0", "#f47230"   # categorical slots 1 and 2, validated for colour-vision deficiency
INK, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"


def equity(path: str) -> tuple[list[dt.datetime], list[float]]:
    obj = json.load(open(path))
    series = obj["chart"]["series"] if "chart" in obj else obj["charts"]["Strategy Equity"]["series"]
    points = sorted((v[0], v[4]) for v in series["Equity"]["values"])
    days, values = {}, {}
    for t, v in points:  # one point per day: the last of the day
        d = dt.datetime.fromtimestamp(t, dt.timezone.utc).date()
        days[d], values[d] = d, v
    keys = sorted(days)
    first = values[keys[0]]
    return [dt.datetime.combine(k, dt.time()) for k in keys], [values[k] / first for k in keys]


def panel(ax, title: str, qc_path: str, lean_path: str) -> None:
    curves = [(*equity(qc_path), QC, "QuantConnect"), (*equity(lean_path), EODHD, "EODHD")]
    for dates, wealth, colour, _ in curves:
        ax.plot(dates, wealth, color=colour, linewidth=1.6, solid_capstyle="round")
    # direct labels at the right end, the higher curve's label above the lower one's so they never collide
    for rank, (dates, wealth, colour, label) in enumerate(sorted(curves, key=lambda c: -c[1][-1])):
        ax.annotate(label, xy=(dates[-1], wealth[-1]), xytext=(6, 7 if rank == 0 else -7),
                    textcoords="offset points", va="center", fontsize=9, color=INK)
    ax.set_title(title, loc="left", fontsize=11, color=INK, pad=8)
    ax.set_ylabel("equity, start = 1", fontsize=9, color=MUTED)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))


def main(out: str, specs: list[str]) -> None:
    fig, axes = plt.subplots(len(specs), 1, figsize=(10, 3.0 * len(specs)), squeeze=False)
    for ax, spec in zip(axes[:, 0], specs):
        title, _, paths = spec.partition("=")
        qc_path, _, lean_path = paths.partition(":")
        panel(ax, title, qc_path, lean_path)
    handles = [plt.Line2D([], [], color=c, linewidth=2) for c in (QC, EODHD)]
    fig.legend(handles, ["QuantConnect cloud, QuantConnect's US data", "Local LEAN, US data built by eodhd-lean-lake from EODHD"],
               loc="lower center", ncol=2, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 0.93, 1))
    fig.savefig(out, dpi=150, facecolor="white")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])

import json
import zipfile

import pytest

from eodhd_lean_lake.build import build
from eodhd_lean_lake.qc_export import export, upload
from eodhd_lean_lake.universe import build_universe
from test_repairs_universe import DAYS, offline, write_lists, write_raw


def market(tmp_path):
    raw = tmp_path / "raw"
    n = len(DAYS)
    write_raw(raw, "BIG", [50.0 + 0.05 * i for i in range(n)], 9e6, splits=[(DAYS[450], "2.000000/1.000000")])
    write_raw(raw, "MID", [30.0] * n, 5e6)
    write_raw(raw, "DEAD", [40.0] * 400, 2e7, dates=DAYS[:400])
    write_lists(raw, ["BIG", "MID"], ["DEAD"])
    build(offline(tmp_path), "fr", tmp_path)
    return build_universe(tmp_path, "euronext", 2, "2018-01-01", workers=1)["all"]


def bars(path, cid):
    with zipfile.ZipFile(path) as zf:
        return [line.split(",") for line in zf.read(f"{cid}.csv").decode().splitlines()]


def test_export_writes_each_member_once_with_adjusted_bars_and_a_trimmed_universe(tmp_path):
    universe = market(tmp_path)
    since = sorted(json.loads(universe.read_text())["members"])[3]
    files = dict(export(tmp_path, "euronext", universe, since, tmp_path / "out"))
    u = json.loads(files["eodhd/euronext/universe.json"].read_text())
    assert min(u["members"]) == since and set(files) == {f"eodhd/euronext/{c}.zip" for c in u["companies"]} | {"eodhd/euronext/universe.json"}
    big = bars(files["eodhd/euronext/BIG.zip"], "BIG")
    closes = [float(r[4]) for r in big]
    assert max(abs(b / a - 1) for a, b in zip(closes, closes[1:])) < 0.01   # the 2:1 split is adjusted away
    assert all(float(r[3]) <= float(r[4]) <= float(r[2]) for r in big)      # low <= close <= high
    assert big[0][0] >= u["object_store"]["bars_from"].replace("-", "")


def test_delisted_member_ends_at_its_last_bar(tmp_path):
    universe = market(tmp_path)
    files = dict(export(tmp_path, "euronext", universe, "2018-01-01", tmp_path / "out"))
    assert bars(files["eodhd/euronext/DEAD.zip"], "DEAD")[-1][0] == DAYS[399].replace("-", "")


def test_window_without_decisions_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no decision"):
        export(tmp_path, "euronext", market(tmp_path), "2099-01-01", tmp_path / "out")


def test_upload_needs_a_lean_workspace(tmp_path):
    with pytest.raises(ValueError, match="lean.json"):
        upload([("k", tmp_path / "f")], tmp_path)

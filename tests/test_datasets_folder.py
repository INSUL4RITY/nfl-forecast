"""The datasets/ folder: a local library of the nflverse data, apart from the live forecast. No network is used here."""
import hashlib
import importlib.util
import io
import re

import polars as pl
import pytest

from nflcast.config import ROOT

spec = importlib.util.spec_from_file_location("nfl_datasets_tool", ROOT / "datasets" / "datasets.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)


@pytest.fixture
def store(tmp_path, monkeypatch):
    for name, sub in (("STORE", "nflverse"), ("EXPORTS", "exports"), ("PACK", "pack")):
        monkeypatch.setattr(D, name, tmp_path / sub)
    monkeypatch.setattr(D, "INDEX", tmp_path / "nflverse" / "index.json")
    return tmp_path


def _file(df: pl.DataFrame, monkeypatch, **over) -> dict:
    buf = io.BytesIO()
    df.write_parquet(buf)
    raw = buf.getvalue()
    monkeypatch.setattr(D, "_get", lambda url, **kw: type("R", (), {"content": raw})())
    return {"file": "games.parquet", "url": "x", "digest": "sha256:" + hashlib.sha256(raw).hexdigest(), "version": "v",
            "path": "schedules/games.parquet", **over}


def test_catalogue_is_complete_and_described_in_the_guide():
    cat = D.catalogue()
    names = [d["name"] for d in cat]
    assert len(names) == len(set(names)) == 25
    guide = (ROOT / "datasets" / "README.md").read_text(encoding="utf-8")
    assert [n for n in names if f"| `{n}` |" not in guide] == []
    assert all(d["what"] and d["tables"] and d["source"] in {**D.RELEASES, **D.FILES_REPO} for d in cat)


def test_file_patterns_pick_the_right_files():
    assert D.pattern("snap_counts_{season}").match("snap_counts_2025.parquet")[1] == "2025"
    assert not D.pattern("snap_counts_{season}").match("snap_counts_new_2025.parquet")
    assert not D.pattern("pbp_participation_{season}").match("pbp_participation_old_2023.parquet")
    assert not D.pattern("games").match("games.csv")


def test_price_columns_are_never_saved(store, monkeypatch):
    f = _file(pl.DataFrame({"game_id": ["a"], "spread_line": [3.0], "home_moneyline": [-150], "over_odds": [-110]}), monkeypatch)
    meta = D._save(f)
    assert pl.read_parquet(store / "nflverse/schedules/games.parquet").columns == ["game_id", "spread_line"]
    assert sorted(meta["price_columns_removed"]) == ["home_moneyline", "over_odds"] and meta["rows"] == 1


def test_a_damaged_download_is_refused(store, monkeypatch):
    f = _file(pl.DataFrame({"game_id": ["a"]}), monkeypatch, digest="sha256:" + "0" * 64)
    with pytest.raises(ValueError):
        D._save(f)
    assert not (store / "nflverse/schedules/games.parquet").exists()


def test_team_filter_knows_other_sites_codes(store, monkeypatch):
    teams = pl.DataFrame({"team_abbr": ["NE", "GB"], "team_nick": ["Patriots", "Packers"],
                          "team_name": ["New England Patriots", "Green Bay Packers"]})
    monkeypatch.setattr(D, "load", lambda *a, **k: teams)
    df = pl.DataFrame({"team": ["NE", "NWE", "IND/NE", "Patriots", "GB", None]})
    assert D.for_team(df, "NE").height == 4


def test_standalone_copy_stays_outside_and_does_not_need_the_project(tmp_path):
    with pytest.raises(SystemExit):
        D.standalone(str(ROOT / "datasets" / "copy"))
    D.standalone(str(tmp_path / "lib"))
    lib = tmp_path / "lib"
    assert {"README.md", "AGENTS.md", "datasets.py", "price_policy.py", "get-data.cmd", "catalogue.yaml", "auto-update.ps1"} <= {p.name for p in lib.iterdir()}
    assert not re.search(r"^\s*(from|import) nflcast", (lib / "price_policy.py").read_text(encoding="utf-8"), re.M)
    assert str(ROOT) not in "".join(p.read_text(encoding="utf-8") for p in lib.rglob("*") if p.is_file())


def test_the_live_forecast_does_not_read_this_folder():
    code = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "src").rglob("*.py")) + (ROOT / "scripts" / "operate.ps1").read_text(encoding="utf-8")
    assert "datasets/nflverse" not in code and '"datasets"' not in code and "datasets\\" not in code

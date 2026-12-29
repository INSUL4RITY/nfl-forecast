"""A local library of every nflverse dataset, for looking things up by hand and for research.

    get-data.cmd                                        menu: pick a dataset, get a CSV
    get-data.cmd list                                   what there is and what is saved here
    get-data.cmd update [name ...]                      download new or changed files (all datasets if no name)
    get-data.cmd export pbp --season 2026 --team DEN    write a CSV that opens in Excel
    get-data.cmd columns pbp --find epa                 what the columns mean (the nflverse data dictionary)
    get-data.cmd pack                                   this season as small CSVs in ready-to-upload/ (for ChatGPT and others)
    get-data.cmd packages                               install the nflverse packages for Python and R in packages/
    get-data.cmd standalone <folder>                    make or refresh a separate copy that does not need this project

The live forecast never reads this folder: it keeps its own dated snapshots in data/raw/. Here only the newest copy
of each file is kept. Price columns are removed before anything is saved, by the same rule as the forecast's data
(nflcast.data.policy). Downloads from the nflverse are checked against the SHA-256 that GitHub publishes for the file.
A standalone copy has its own price_policy.py and its own Python in packages/python, and imports nothing from nflcast.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import polars as pl
import requests
import yaml

try:
    from price_policy import banned_columns, strip_banned             # a standalone copy
except ImportError:
    from nflcast.data.policy import banned_columns, strip_banned      # inside the forecast project

HERE = Path(__file__).resolve().parent
STORE, EXPORTS, PACKAGES = HERE / "nflverse", HERE / "exports", HERE / "packages"
INDEX = STORE / "index.json"
PACK = HERE / "ready-to-upload"
RELEASES = {"nflverse": "nflverse/nflverse-data", "ffopportunity": "ffverse/ffopportunity"}
FILES_REPO = {"dynastyprocess": "dynastyprocess/data"}
DICTIONARY_URL = "https://raw.githubusercontent.com/nflverse/dictionary/HEAD/data-dict.yaml"
# Tables whose name in the data dictionary differs from the dataset's name.
DICTIONARY_NAMES = {("rosters_weekly", "rosters"): "rosters", ("player_stats", "week"): "player_stats_week",
                    ("team_stats", "week"): "team_stats_week", ("nextgen_stats", "passing"): "ngs_passing",
                    ("nextgen_stats", "receiving"): "ngs_receiving", ("nextgen_stats", "rushing"): "ngs_rushing",
                    ("pfr_advstats", "week_passing"): "pfr_passing", ("ff_opportunity", "week"): "ff_opportunity_weekly",
                    ("ff_opportunity", "passes"): "ff_opportunity_pbp_pass", ("ff_opportunity", "rushes"): "ff_opportunity_pbp_rush",
                    **{("player_stats", t): "player_stats_reg" for t in ("regular_season", "playoffs", "whole_season")},
                    **{("team_stats", t): "team_stats_reg" for t in ("regular_season", "playoffs", "whole_season")}}
# Tables in the ready-to-upload pack, this season only. The full play-by-play is too big to upload, so it gets the main columns.
PACK_TABLES = [("schedules", "games"), ("team_stats", "week"), ("player_stats", "week"), ("injuries", "injuries"),
               ("rosters", "rosters"), ("snap_counts", "snaps"), ("officials", "officials"), ("transactions", "transactions"),
               ("espn_qbr", "week"), ("nextgen_stats", "passing"), ("nextgen_stats", "receiving"), ("nextgen_stats", "rushing"),
               ("ftn_charting", "plays"), ("pbp", "plays")]
PBP_MAIN = ["game_id", "play_id", "season", "week", "season_type", "game_date", "home_team", "away_team", "posteam", "defteam",
            "qtr", "time", "down", "ydstogo", "yardline_100", "play_type", "desc", "yards_gained", "epa", "wp", "wpa", "success",
            "qb_dropback", "pass_attempt", "rush_attempt", "complete_pass", "air_yards", "yards_after_catch", "cpoe", "xpass",
            "pass_oe", "sack", "interception", "fumble_lost", "touchdown", "first_down", "penalty", "passer_player_name",
            "rusher_player_name", "receiver_player_name", "total_home_score", "total_away_score", "spread_line", "total_line"]
EXCEL_ROWS = 1_048_576
TEAM_COLUMNS = ("team", "posteam", "defteam", "home_team", "away_team", "recent_team", "opponent_team", "opponent",
                "team_abbr", "club_code", "from_team", "to_team", "gave", "received", "tm", "draft_team", "latest_team",
                "possession_team")
# Codes other sites use for a team, next to the nflverse code.
OTHER_CODES = {"LA": ["LAR", "RAM", "STL", "St. Louis Rams"], "LAC": ["SDG", "SD", "SDC", "San Diego Chargers"],
               "LV": ["LVR", "OAK", "RAI", "Oakland Raiders"], "GB": ["GNB", "GBP"], "KC": ["KAN", "KCC"],
               "NE": ["NWE", "NEP"], "NO": ["NOR", "NOS"], "SF": ["SFO"], "TB": ["TAM", "TBB"], "JAX": ["JAC"],
               "ARI": ["ARZ", "AZ", "CRD"], "BAL": ["BLT", "RAV"], "CLE": ["CLV"], "HOU": ["HST", "HTX"], "IND": ["CLT"],
               "TEN": ["OTI"], "WAS": ["Washington Football Team", "Washington Redskins", "Redskins"]}


def catalogue() -> list[dict]:
    return yaml.safe_load((HERE / "catalogue.yaml").read_text(encoding="utf-8"))


def find(name: str) -> dict:
    for d in catalogue():
        if d["name"] == name:
            return d
    raise SystemExit(f"No dataset called '{name}'. Names: {', '.join(d['name'] for d in catalogue())}")


def pattern(p: str) -> re.Pattern:
    """A table's file pattern as a regular expression; group 1 is the season when the file is one season."""
    stem = p if p.endswith((".csv", ".parquet")) else p + ".parquet"
    return re.compile(re.escape(stem).replace(re.escape("{season}"), r"(\d{4})") + "$")


def _get(url: str, **kw) -> requests.Response:
    r = requests.get(url, headers={"User-Agent": "nflcast-portfolio/0.1 (+nflverse data consumer)"}, timeout=180, **kw)
    r.raise_for_status()
    return r


def remote_files(datasets: list[dict]) -> list[dict]:
    """Every published file the datasets need: one listing request per GitHub project."""
    found: list[dict] = []
    for src in sorted({d["source"] for d in datasets}):
        if src in RELEASES:
            rels = _get(f"https://api.github.com/repos/{RELEASES[src]}/releases?per_page=100").json()
            by_tag = {r["tag_name"]: [{"file": a["name"], "url": a["browser_download_url"], "size": a["size"],
                                       "digest": a.get("digest"), "version": a.get("digest") or a["updated_at"]}
                                      for a in r["assets"]] for r in rels}
        else:
            by_tag = {None: [{"file": f["name"], "url": f["download_url"], "size": f["size"], "digest": None, "version": f["sha"]}
                             for f in _get(f"https://api.github.com/repos/{FILES_REPO[src]}/contents/files").json()]}
        for d in (d for d in datasets if d["source"] == src):
            for table, p in d["tables"].items():
                rx = pattern(p)
                hits = [(a, m) for a in by_tag.get(d.get("tag"), []) if (m := rx.match(a["file"]))]
                if not hits:
                    print(f"  ! {d['name']} / {table}: no file found at the source (it may have been renamed)")
                for a, m in hits:
                    season = int(m[1]) if m.groups() else None
                    found.append({**a, "dataset": d["name"], "table": table, "season": season,
                                  "path": f"{d['name']}/{table}{f'_{season}' if season else ''}.parquet"})
    return found


def _save(f: dict) -> dict:
    raw = _get(f["url"]).content
    if f["digest"] and "sha256:" + hashlib.sha256(raw).hexdigest() != f["digest"]:
        raise ValueError("the download does not match the published SHA-256")
    dropped: list[str] = []
    if f["file"].endswith(".csv"):
        df, dropped = strip_banned(pl.read_csv(io.BytesIO(raw), infer_schema_length=None, null_values=["NA", ""]))
    elif banned_columns(list(pl.read_parquet_schema(io.BytesIO(raw)))):
        df, dropped = strip_banned(pl.read_parquet(io.BytesIO(raw)))
    else:
        df = None                                                     # nothing to remove: keep the published bytes
    out = STORE / f["path"]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    df.write_parquet(tmp) if df is not None else tmp.write_bytes(raw)
    rows = pl.scan_parquet(tmp).select(pl.len()).collect().item()
    os.replace(tmp, out)
    return {"version": f["version"], "url": f["url"], "rows": rows, "price_columns_removed": dropped,
            "saved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}


def update(names: list[str]) -> int:
    chosen = [find(n) for n in names] if names else catalogue()
    have, files = index(), remote_files(chosen)
    todo = [f for f in files if have.get(f["path"], {}).get("version") != f["version"] or not (STORE / f["path"]).exists()]
    print(f"{len(files)} files published, {len(todo)} new or changed ({sum(f['size'] for f in todo) / 1e6:.0f} MB to download)")
    failed = []

    def one(f: dict):
        try:
            return f, _save(f), None
        except Exception as e:                                        # one bad file must not stop the others
            return f, None, f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(6) as pool:
        for i, (f, meta, err) in enumerate(pool.map(one, todo), 1):
            if err:
                failed.append(f["path"])
                print(f"  FAILED {f['path']}: {err}")
            else:
                have[f["path"]] = meta
            if i % 100 == 0:
                print(f"  {i} of {len(todo)}")
    if todo:
        STORE.mkdir(parents=True, exist_ok=True)
        INDEX.write_text(json.dumps(have, indent=1, sort_keys=True), encoding="utf-8")
    if not names:
        dictionary(refresh=True)
        if PACK.exists() and not failed:
            pack()                                                    # keep an existing pack in step with the data
    print(f"Saved {len(todo) - len(failed)}, failed {len(failed)}." + (" Run update again to retry." if failed else ""))
    return 1 if failed else 0


def saved(name: str, table: str) -> dict[int | None, Path]:
    """Saved files of one table: season -> file (None for a table that is a single file)."""
    out = {}
    for p in (STORE / name).glob("*.parquet"):
        if m := re.fullmatch(re.escape(table) + r"(?:_(\d{4}))?", p.stem):
            out[int(m[1]) if m[1] else None] = p
    return dict(sorted(out.items(), key=lambda kv: kv[0] or 0))


def seasons_of(name: str, table: str) -> list[int]:
    files = saved(name, table)
    if None not in files:
        return list(files)
    if "season" not in pl.read_parquet_schema(files[None]):
        return []
    return sorted(pl.read_parquet(files[None], columns=["season"])["season"].cast(pl.Int64, strict=False).drop_nulls().unique())


def load(name: str, table: str | None = None, seasons: list[int] | None = None) -> pl.DataFrame:
    """One table as a Polars data frame; seasons=None loads everything."""
    table = table or next(iter(find(name)["tables"]))
    files = saved(name, table)
    if not files:
        raise SystemExit(f"{name} / {table} is not saved yet. Run: get-data.cmd update {name}")
    if None in files:
        df = pl.read_parquet(files[None])
        if seasons and "season" not in df.columns:
            print(f"  {name} / {table} has no season column, so every row is included")
            return df
        return df.filter(pl.col("season").cast(pl.Int64, strict=False).is_in(seasons)) if seasons else df
    missing = [s for s in seasons or [] if s not in files]
    if missing:
        print(f"  no {name} file for {missing}; saved seasons are {min(files)}-{max(files)}")
    keep = [p for s, p in files.items() if not seasons or s in seasons]
    if not keep:
        raise SystemExit("Nothing to load.")
    return pl.concat([pl.read_parquet(p) for p in keep], how="diagonal_relaxed")


def team_names(team: str) -> list[str]:
    row = load("teams").filter(pl.col("team_abbr") == team)
    if row.is_empty():
        raise SystemExit(f"'{team}' is not a team code (examples: DEN, KC, LA, LAC).")
    return [team, *OTHER_CODES.get(team, []), row["team_nick"][0], row["team_name"][0]]


def for_team(df: pl.DataFrame, team: str) -> pl.DataFrame:
    cols = [c for c in TEAM_COLUMNS if c in df.columns and df.schema[c] == pl.String]
    if not cols:
        raise SystemExit("This table has no team column, so it cannot be cut to one team.")
    names = team_names(team)
    # A player who changed teams can be listed as "IND/NE", so each part is compared.
    return df.filter(pl.any_horizontal([pl.col(c).str.split("/").list.eval(pl.element().is_in(names)).list.any() for c in cols]))


def flat(df: pl.DataFrame) -> pl.DataFrame:
    """CSV cannot hold lists: a list column is written as JSON text."""
    nested = [c for c, t in df.schema.items() if t.is_nested()]
    return df.with_columns([pl.col(c).map_elements(lambda v: json.dumps(v.to_list() if isinstance(v, pl.Series) else v, default=str),
                                                   return_dtype=pl.String) for c in nested])


def export(name: str, table: str | None, seasons: list[int] | None, team: str | None) -> Path:
    table = table or next(iter(find(name)["tables"]))
    if table not in find(name)["tables"]:
        raise SystemExit(f"{name} has these tables: {', '.join(find(name)['tables'])}")
    df = load(name, table, seasons)
    if team:
        df = for_team(df, team.upper())
    label = "all" if not seasons else str(seasons[0]) if len(seasons) == 1 else f"{min(seasons)}-{max(seasons)}"
    out = EXPORTS / ("_".join(x for x in (name, table if table != name else None, label, team and team.upper()) if x) + ".csv")
    EXPORTS.mkdir(exist_ok=True)
    flat(df).write_csv(out, include_bom=True)                          # the BOM makes Excel read accents correctly
    print(f"{df.height:,} rows, {df.width} columns -> {out}")
    if df.height >= EXCEL_ROWS:
        print(f"  Excel shows only the first {EXCEL_ROWS:,} rows: choose fewer seasons or one team.")
    return out


def dictionary(refresh: bool = False) -> pl.DataFrame:
    """The nflverse data dictionary as one table (table, column, type, description); also saved as a CSV."""
    out = STORE / "dictionary.csv"
    if refresh or not out.exists():
        doc = yaml.safe_load(_get(DICTIONARY_URL).content)
        rows = [{"table": t["name"], "column": c["name"], "type": str(c.get("type", "")),
                 "description": " ".join(str(c.get("description", "")).split())}
                for t in doc["tables"] for c in t.get("columns", []) if not banned_columns([c["name"]])]
        STORE.mkdir(parents=True, exist_ok=True)
        pl.DataFrame(rows).write_csv(out, include_bom=True)
    return pl.read_csv(out)


def columns(name: str, table: str | None, find_text: str | None) -> None:
    table = table or next(iter(find(name)["tables"]))
    files = saved(name, table)
    if not files:
        raise SystemExit(f"{name} / {table} is not saved yet. Run: get-data.cmd update {name}")
    schema = pl.read_parquet_schema(list(files.values())[-1])
    known = dictionary().filter(pl.col("table") == DICTIONARY_NAMES.get((name, table), name))
    text = dict(known.select("column", "description").iter_rows())
    for c, t in schema.items():
        line = f"{c}: {text.get(c) or 'not described in the dictionary'} [{t}]"
        if not find_text or find_text.lower() in line.lower():
            print(line)


def pack() -> None:
    """The latest season of the most useful tables as CSVs small enough to upload to an AI tool."""
    season = max(saved("pbp", "plays"))
    PACK.mkdir(exist_ok=True)
    for name, table in PACK_TABLES:
        df = load(name, table, [season])
        if name == "pbp":
            df = df.select([c for c in PBP_MAIN if c in df.columns])
        out = PACK / f"{name}{'' if len(find(name)['tables']) == 1 else '_' + table}.csv"
        flat(df).write_csv(out, include_bom=True)
        print(f"  {out.name}: {df.height:,} rows, {out.stat().st_size / 1e6:.1f} MB")
    dictionary()
    shutil.copyfile(STORE / "dictionary.csv", PACK / "dictionary.csv")
    print(f"Season {season}, written to {PACK}")


def standalone(target: str) -> None:
    """Copy this tool (not the data) to a folder of its own, with nothing that points back at the forecast project."""
    dest = Path(target).resolve()
    project = HERE.parent
    if dest == project or project in dest.parents:
        raise SystemExit("Choose a folder outside the forecast project.")
    (dest / "packages").mkdir(parents=True, exist_ok=True)
    for rel in ("datasets.py", "catalogue.yaml", "get-data.cmd", "packages/requirements.txt", "packages/install.R",
                "packages/examples.py", "packages/examples.R"):
        shutil.copyfile(HERE / rel, dest / rel)
    for rel, out in (("standalone/README.md", "README.md"), ("standalone/README.md", "AGENTS.md"),
                     ("standalone/auto-update.ps1", "auto-update.ps1")):
        shutil.copyfile(HERE / rel, dest / out)                       # AGENTS.md is the file AI coding tools read first
    import nflcast.data.policy as policy
    shutil.copyfile(policy.__file__, dest / "price_policy.py")
    print(f"Tool copied to {dest}. Next, from that folder: get-data.cmd packages, then get-data.cmd update")


def packages() -> int:
    """Python and R packages in packages/, apart from the forecast's own environment and the PC's own R library."""
    env = PACKAGES / "python"
    py = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.exists():
        subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
    rc = subprocess.run([str(py), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--upgrade",
                         "-r", str(PACKAGES / "requirements.txt")]).returncode
    rscript = shutil.which("Rscript") or next((str(p) for p in sorted(Path("C:/Program Files/R").glob("R-*/bin/Rscript.exe"), reverse=True)), None)
    if rscript:
        rc = subprocess.run([rscript, "--vanilla", "install.R", "r-library"], cwd=PACKAGES).returncode or rc
    else:
        print("R is not installed, so only the Python package was installed.")
    return rc


def show() -> None:
    have, group = index(), None
    for i, d in enumerate(catalogue(), 1):
        if d["group"] != group:
            group = d["group"]
            print(f"\n{group}")
        mine = [v for k, v in have.items() if k.startswith(d["name"] + "/")]
        state = f"{sum(v['rows'] for v in mine):,} rows, saved {max(v['saved_at_utc'] for v in mine)[:10]}" if mine else "not saved"
        print(f" {i:>2}  {d['name']:<16}{d['seasons']:<7}{d['what']}  [{state}]")


def menu() -> None:
    show()
    items = catalogue()
    pick = input("\nNumber or name of the dataset (Enter to leave): ").strip()
    if not pick:
        return
    d = items[int(pick) - 1] if pick.isdigit() and 0 < int(pick) <= len(items) else find(pick)
    table = next(iter(d["tables"]))
    if len(d["tables"]) > 1:
        table = input(f"Which table? {', '.join(d['tables'])} (Enter for {table}): ").strip() or table
    if input("Check for newer data first? (y/N): ").strip().lower() == "y":
        update([d["name"]])
    if not saved(d["name"], table):
        raise SystemExit(f"Not saved yet. Run: get-data.cmd update {d['name']}")
    have, seasons = seasons_of(d["name"], table), None
    if have:
        s = input(f"Season {min(have)}-{max(have)}, or 'all' (Enter for {max(have)}): ").strip().lower()
        seasons = None if s == "all" else [int(s)] if s.isdigit() else [max(have)]
    team = input("Team code such as DEN (Enter for every team): ").strip() or None
    out = export(d["name"], table, seasons, team)
    if sys.stdin.isatty() and os.name == "nt":
        os.startfile(out.parent)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="get-data.cmd", description="Every nflverse dataset, saved locally.")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("list", help="what there is and what is saved here")
    u = sub.add_parser("update", help="download new or changed files")
    u.add_argument("names", nargs="*")
    e = sub.add_parser("export", help="write a CSV that opens in Excel")
    e.add_argument("name")
    e.add_argument("--table")
    e.add_argument("--season", type=int, nargs="*", help="one or more seasons (default: all)")
    e.add_argument("--team")
    c = sub.add_parser("columns", help="what the columns of a dataset mean")
    c.add_argument("name")
    c.add_argument("--table")
    c.add_argument("--find", help="only columns that mention this text")
    sub.add_parser("pack", help="this season as small CSVs for uploading to an AI tool")
    sub.add_parser("packages", help="install the nflverse packages for Python and R")
    st = sub.add_parser("standalone", help="make or refresh a separate copy outside the project")
    st.add_argument("folder")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        show()
    elif a.cmd == "update":
        return update(a.names)
    elif a.cmd == "export":
        export(a.name, a.table, a.season or None, a.team)
    elif a.cmd == "columns":
        columns(a.name, a.table, a.find)
    elif a.cmd == "pack":
        pack()
    elif a.cmd == "packages":
        return packages()
    elif a.cmd == "standalone":
        standalone(a.folder)
    else:
        menu()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())

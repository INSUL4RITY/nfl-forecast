"""Referee crews: accepted penalties per game in games each referee worked (crew = the referee's crew).

The referee for each game already played comes from the nflverse officials file, which nflverse rebuilt from the NFL
game books in December 2026 (every played game back to 2001, updated daily). A game it does not have takes the name in
the nflverse schedules (`referee`), which are complete for 2023-25 and, this season, stop after week 5. Until 29 December
2026 it was the other way round, the schedule first; the two differ in four games of 2024-25, and in three of them the
schedule is wrong (it has one referee at two games in the same week, and the rest of the crew is the other referee's), so
the record made after the game now leads and every such game is listed in the build's data notes (disagreements()). The
officials file spells a few names differently ("Ronald Torbert" for the schedule's "Ron Torbert"); the schedule's spelling
is kept, learnt from the games both sources name (spelling()). This week's assignments are in neither source, because game books exist
only after a game: they are read from the hand-kept referees_<season>.json (same pattern as win_rates_<season>.json,
with source and date) or shown as "assignment not loaded". Penalty counts use the same rules as the team tables: one
penalty per play (nflfastR), declined and offsetting penalties excluded.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

POOL = (2024, 2025)
REFEREE = "Referee"                    # the crew chief's position in the officials file
SPELLING_MIN_GAMES, SPELLING_MIN_SHARE = 5, 0.8


def spelling(sched_ref: pd.Series, off_ref: pd.Series) -> dict:
    """officials-file name -> the schedule's spelling of the same referee, from the games both sources name.

    A name is mapped only when the two sources pair it with one schedule name in at least SPELLING_MIN_SHARE of at least
    SPELLING_MIN_GAMES shared games, so an occasional real disagreement about who worked a game maps nothing."""
    both = pd.DataFrame({"s": sched_ref, "o": off_ref}).dropna()
    out = {}
    for name, g in both.groupby("o"):
        top = g.s.value_counts()
        if len(g) >= SPELLING_MIN_GAMES and top.iloc[0] / len(g) >= SPELLING_MIN_SHARE and top.index[0] != name:
            out[name] = top.index[0]
    return out


def named(sched_all: pd.DataFrame, officials: pd.DataFrame | None = None, seasons=None) -> pd.DataFrame:
    """Per game_id: `referee` and its `source` ("officials", or "schedule" where the officials file has no referee).

    `seasons`: learn the schedule's spelling from these seasons only. The schedule itself changed some spellings over the
    years ("Ronald Torbert" until 2022, "Ron Torbert" since), so the seasons the report uses are the ones to follow."""
    ref = sched_all.drop_duplicates("game_id").set_index("game_id").referee
    ref = ref.where(ref.map(lambda r: isinstance(r, str) and bool(r.strip())))
    out = pd.DataFrame({"referee": ref.map(lambda r: r.strip() if isinstance(r, str) else r)})
    out["source"] = out.referee.map(lambda r: "schedule" if isinstance(r, str) else None)
    need = {"game_id", "position", "official_name"}
    if officials is None or not need <= set(officials.columns):
        return out
    o = officials[(officials.position == REFEREE) & officials.official_name.notna()].drop_duplicates("game_id")
    o = o.set_index("game_id").official_name.str.strip()
    recent = out.index if seasons is None else sched_all[sched_all.season.isin(list(seasons))].game_id
    alias = spelling(out.referee[out.index.isin(recent)], o)
    book = out.index[out.index.isin(o.index)]
    name = pd.Series([alias.get(n, n) for n in o.reindex(book)], index=book, dtype=object)
    was = out.referee.reindex(book)
    other = book[(was.notna() & (was != name)).values]
    out.loc[book, "referee"] = name
    out.loc[book, "source"] = "officials"
    out.attrs["spelling"] = alias
    out.attrs["differ"] = {g: {"schedule": was[g], "officials": name[g]} for g in other}
    return out


def disagreements(names: pd.DataFrame, sched_all: pd.DataFrame, seasons) -> list[dict]:
    """The games of `seasons` in which the schedule names another referee than the officials file, whose name is used."""
    keep = set(sched_all[sched_all.season.isin(list(seasons))].game_id)
    return [{"game_id": g, **d} for g, d in sorted(names.attrs.get("differ", {}).items()) if g in keep]


def differ_text(differ: list[dict]) -> str:
    """'NO at DAL, week 2 2024: Adrian Hill in the schedule, Shawn Smith in the game book' for each game, in plain words."""
    out = []
    for d in differ:
        y, w, a, h = d["game_id"].split("_")
        out.append(f"{a} at {h}, week {int(w)} {y}: {d['schedule']} in the schedule, {d['officials']} in the game book")
    return "; ".join(out)


def weeks_text(weeks) -> str:
    """[1, 2, 3, 5] -> '1-3, 5'."""
    w = sorted(set(int(x) for x in weeks))
    runs, i = [], 0
    while i < len(w):
        j = i
        while j + 1 < len(w) and w[j + 1] == w[j] + 1:
            j += 1
        runs.append(str(w[i]) if i == j else f"{w[i]}-{w[j]}")
        i = j + 1
    return ", ".join(runs)


def assignments(sched_all: pd.DataFrame, season: int, week: int) -> dict:
    """Next week's referee per game: the hand-kept file first, then the schedule's own column if nflverse adds it."""
    f = Path(__file__).resolve().parent / f"referees_{season}.json"
    hand = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    assign = dict((hand.get("weeks") or {}).get(str(week + 1), {}))
    nxt = sched_all[(sched_all.season == season) & (sched_all.week == week + 1)]
    for gid, r in zip(nxt.game_id, nxt.referee):
        if gid not in assign and isinstance(r, str) and r:
            assign[gid] = r
    return {"assign": assign, "assign_source": hand.get("source") if assign else None, "assign_loaded": bool(assign)}


def qc_tail(R: dict, week: int) -> str:
    return f"week {week + 1} assignments {'loaded for ' + str(len(R['assign'])) + ' games' if R['assign_loaded'] else 'not loaded'}."


def game_penalties(p: pd.DataFrame, presnap: set) -> pd.DataFrame:
    x = p[(p.penalty == 1) & p.penalty_team.notna()].copy()
    desc = x.desc.fillna("")
    x = x[~desc.str.contains(r"PENALTY on [^,]+, [^,]+, declined", case=False, regex=True) & ~desc.str.contains("offsetting", case=False)]
    games = p.groupby("game_id").agg(home=("home_team", "first"))
    g = pd.DataFrame(index=games.index)
    g["total"] = x.groupby("game_id").size()
    g["off_holding"] = x[x.penalty_type == "Offensive Holding"].groupby("game_id").size()
    g["dpi"] = x[x.penalty_type == "Defensive Pass Interference"].groupby("game_id").size()
    g["presnap"] = x[x.penalty_type.isin(presnap)].groupby("game_id").size()
    g["on_home"] = x[x.penalty_team == x.home_team].groupby("game_id").size()
    g["on_away"] = x[x.penalty_team != x.home_team].groupby("game_id").size()
    g["yards"] = x.groupby("game_id").penalty_yards.sum()
    return g.fillna(0)


def build(seasons_pbp: dict, sched_all: pd.DataFrame, season: int, week: int, presnap: set,
          officials: pd.DataFrame | None = None) -> dict:
    names = named(sched_all, officials, set(POOL) | {season})
    ref = names.referee
    rows = []
    for s in list(POOL) + [season]:
        if s not in seasons_pbp:
            continue
        g = game_penalties(seasons_pbp[s], presnap)
        g["referee"] = g.index.map(ref)
        g["season"] = s
        rows.append(g.dropna(subset=["referee"]))
    G = pd.concat(rows)
    cols = ["total", "off_holding", "dpi", "presnap", "on_home", "on_away", "yards"]
    pool = G[G.season.isin(POOL)]
    cur = G[G.season == season]
    by = pool.groupby("referee")[cols].mean()
    by["games"] = pool.groupby("referee").size()
    by["games_cur"] = cur.groupby("referee").size().reindex(by.index).fillna(0).astype(int)
    by["total_cur"] = cur.groupby("referee").total.mean().reindex(by.index)
    for r in set(cur.referee) - set(by.index):      # a referee new in this season
        by.loc[r, ["games", "games_cur", "total_cur"]] = [0, int((cur.referee == r).sum()), cur[cur.referee == r].total.mean()]
    by["home_minus_away"] = by.on_home - by.on_away
    league = {c: float(pool[c].mean()) for c in cols}
    league["total_cur"] = float(cur.total.mean()) if len(cur) else None
    sched_cur = sched_all[(sched_all.season == season) & (sched_all.game_type == "REG") & (sched_all.week <= week)]
    cur_named = names.reindex(sched_cur.game_id)
    has = cur_named.referee.notna().values
    out_rows = [{"referee": r, **{k: (None if pd.isna(v) else (int(v) if k.startswith("games") else float(v))) for k, v in x.items()}}
                for r, x in by.sort_values("total", ascending=False).iterrows()]
    return {"refs": out_rows, "league": league, "pool": f"{POOL[0]}-{str(POOL[1])[-2:]}", "season": season,
            "cur_games_with_ref": int(has.sum()), "cur_games": int(len(sched_cur)),
            "cur_games_from_schedule": int((cur_named.source == "schedule").sum()),
            "cur_games_from_officials": int((cur_named.source == "officials").sum()),
            "cur_weeks_with_ref": sorted(int(w) for w in sched_cur[has].week.unique()),
            "cur_weeks_text": weeks_text(sched_cur[has].week.unique()),
            "officials_loaded": officials is not None, "spelling": names.attrs.get("spelling", {}),
            "differ": disagreements(names, sched_all, set(POOL) | {season}),
            **assignments(sched_all, season, week)}

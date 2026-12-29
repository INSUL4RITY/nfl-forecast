"""Team analytics after nflverse's late-2026 rebuild: one pass-rate model per season, drive-start EP on the original
valuation, and referee names taken from the rebuilt officials file."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1] / "scripts" / "team_analytics"
sys.path.insert(0, str(HERE))
import ep_harmonise as EH  # noqa: E402
import ep_state as ES  # noqa: E402
import referees as RF  # noqa: E402

CFG = {"season": 2026, "reference_snapshot": "ref.parquet", "reference_file_sha256": "x",
       "maps": {"pass": [0.0, 1.25], "run": [0.0, 1.25]}, "check": {"team_error_sd_max": 0.015, "team_error_mean_max": 0.01}}
TEAMS = ["AAA", "BBB", "CCC", "DDD"]


# ------------------------------------------------------------------ pass rate over expected: one model per season
def _plays(n_per_team, game, seed, start_id=1):
    rng = np.random.default_rng(seed)
    rows, pid = [], start_id
    for t in TEAMS:
        for i in range(n_per_team):
            rows.append({"game_id": game, "play_id": float(pid), "posteam": t, "defteam": "ZZZ", "play_type": "pass" if i % 2 else "run",
                         "desc": f"play {pid}", "down": 1.0, "ydstogo": 10.0, "yardline_100": 75.0, "yards_gained": float(i % 7), "qtr": 1.0,
                         "game_seconds_remaining": 3600.0 - pid, "touchdown": 0.0, "penalty": 0.0, "fumble_lost": 0.0, "interception": 0.0,
                         "sack": 0.0, "two_point_attempt": 0.0, "epa": float(rng.normal(0, 1.2)), "ep": 2.0, "wp": 0.5,
                         "two_point_conversion_prob": 0.4735, "xpass": 0.60, "pass_oe": 40.0 if i % 2 else -60.0, "cpoe": 1.0})
            pid += 1
    df = pd.DataFrame(rows)
    df["qb_epa"], df["success"] = df.epa, (df.epa > 0).astype(float)
    return df


def _revise(old):
    """The same plays as nflverse publishes them now: revised EP scale and a rebuilt expected-dropback model."""
    new = old.copy()
    new["epa"] = old.epa / 1.25
    new["qb_epa"], new["success"] = new.epa, (new.epa > 0).astype(float)
    new["ep"], new["wp"], new["two_point_conversion_prob"], new["cpoe"] = 1.6, 0.51, 0.49, 3.0
    new["xpass"] = 0.55
    new["pass_oe"] = np.where(old.play_type == "pass", 45.0, -55.0)
    return new


@pytest.fixture()
def ref(monkeypatch):
    r = _plays(40, "2026_10_AAA_BBB", 1)
    monkeypatch.setattr(EH, "config", lambda: CFG)
    monkeypatch.setattr(EH, "_reference", lambda: r)
    return r


def test_pass_rate_columns_stay_as_published_for_every_play(ref):
    later = _plays(10, "2026_11_CCC_DDD", 2, start_id=1000)
    new = pd.concat([_revise(ref), _revise(later)], ignore_index=True)
    out = EH.harmonise(new, 2026)
    old = out[out.ep_scale == "old"]
    assert len(old) == len(ref) and np.allclose(old.ep, 2.0) and np.allclose(old.cpoe, 1.0)     # archived valuation restored
    assert np.allclose(out.xpass, 0.55)                                                         # never the archived 0.60
    assert set(out.pass_oe.unique()) == {45.0, -55.0}
    assert EH.STATUS["as_published"] == ["xpass", "pass_oe"]
    assert "Pass rate over expected is the exception" in EH.qc_line(EH.STATUS)
    assert not [c for c in out.columns if c.endswith("_ref")]


# ------------------------------------------------------------------ EP at drive start on the original valuation
def _true_ep(x):
    return 6.0 - 0.065 * x.yardline_100 - 0.4 * (x.down - 1) + 0.0002 * x.half_seconds_remaining


def _state(n, season, seed, games=8):
    rng = np.random.default_rng(seed)
    g = rng.integers(0, games, n)
    df = pd.DataFrame({
        "game_id": [f"{season}_01_G{i:02d}" for i in g], "play_id": np.arange(n, dtype=float), "fixed_drive": rng.integers(1, 12, n).astype(float),
        "posteam": rng.choice(TEAMS, n), "defteam": rng.choice(TEAMS, n), "home_team": rng.choice(TEAMS, n),
        "down": rng.integers(1, 5, n).astype(float), "ydstogo": rng.integers(1, 15, n).astype(float),
        "yardline_100": rng.integers(1, 100, n).astype(float), "half_seconds_remaining": rng.integers(0, 1801, n).astype(float),
        "posteam_timeouts_remaining": rng.integers(0, 4, n).astype(float), "defteam_timeouts_remaining": rng.integers(0, 4, n).astype(float),
        "roof": rng.choice(["outdoors", "dome", "closed"], n), "play_type": rng.choice(["pass", "run"], n),
        "two_point_conversion_prob": 0.4735, "epa": rng.normal(0, 1, n)})
    df["ep"] = _true_ep(df)
    return df


def _season_2026():
    p = _state(4000, 2026, 7)
    p["ep_scale"] = np.where(np.arange(len(p)) < 3000, "old", "converted")
    conv = p.ep_scale == "converted"
    p.loc[conv, "ep"] = p.loc[conv, "ep"] * 0.78 - 0.1                                           # as published: rebuilt model, reads lower
    nodown = p.index[conv][:25]                                                                 # kick-offs and the like
    p.loc[nodown, "down"] = np.nan
    return p, conv, nodown


def test_later_plays_get_ep_rebuilt_from_the_game_state():
    p, conv, nodown = _season_2026()
    hist = {s: _state(6000, s, s) for s in (2024, 2025)}
    out = ES.restore(p, 2026, lambda: hist)
    assert out is not p and list(out.columns) == list(p.columns)
    assert out.loc[~conv, "ep"].equals(p.loc[~conv, "ep"])                                      # archived values untouched
    assert out.loc[nodown, "ep"].equals(p.loc[nodown, "ep"])                                    # no down: left as published
    rebuilt = conv & p.down.notna()
    err = out.loc[rebuilt, "ep"] - _true_ep(p[rebuilt])
    assert abs(err.mean()) < 0.05 and err.std() < 0.25                                          # back on the original function
    assert (p.loc[rebuilt, "ep"] - _true_ep(p[rebuilt])).mean() < -0.5                          # published values were far off
    st = ES.STATUS
    assert st["applied"] and st["ok"] and st["plays_rebuilt"] == int(rebuilt.sum()) and st["train_seasons"] == [2024, 2025]
    assert st["rebuilt_start_mean"] > st["published_start_mean"]
    line = ES.qc_line(st)
    assert line.startswith("EP at drive start:") and "within the limits" in line and ES.warning(st) is None


def test_nothing_to_rebuild_means_no_fit_and_no_status():
    def boom():
        raise AssertionError("history must not be loaded")
    plain = _state(200, 2025, 3)
    assert ES.restore(plain, 2025, boom) is plain and ES.STATUS == {} and ES.qc_line(ES.STATUS) == ""
    all_old = plain.assign(ep_scale="old")
    assert ES.restore(all_old, 2026, boom) is all_old


def test_history_on_the_revised_valuation_is_refused():
    p, conv, _ = _season_2026()
    bad = _state(3000, 2025, 5)
    bad["two_point_conversion_prob"] = 0.49                                                     # the rebuilt files' marker
    out = ES.restore(p, 2026, lambda: {2024: _state(3000, 2024, 4), 2025: bad})
    assert out is p and ES.STATUS["applied"] is False and "2025" in ES.STATUS["reason"]
    assert ES.qc_line(ES.STATUS).startswith("EP at drive start: WARNING") and "with care" in ES.warning(ES.STATUS)


def test_check_outside_limits_is_reported():
    p, conv, _ = _season_2026()
    wrong = {s: _state(6000, s, s).assign(ep=lambda x: x.ep + 0.5) for s in (2024, 2025)}        # history disagrees with the archive
    ES.restore(p, 2026, lambda: wrong)
    assert ES.STATUS["applied"] and not ES.STATUS["ok"] and ES.STATUS["check_error_mean"] > 0.3
    assert "OUTSIDE the limits" in ES.qc_line(ES.STATUS) and ES.warning(ES.STATUS)


# ------------------------------------------------------------------ referees from the officials file
def _sched():
    rows = []
    for s in (2024, 2025):
        for w in range(1, 9):
            rows.append({"game_id": f"{s}_{w:02d}_A_B", "season": s, "week": w, "game_type": "REG", "referee": "Ron Torbert"})
            rows.append({"game_id": f"{s}_{w:02d}_C_D", "season": s, "week": w, "game_type": "REG", "referee": "Shawn Hochuli"})
    for w in range(1, 7):
        rows.append({"game_id": f"2026_{w:02d}_A_B", "season": 2026, "week": w, "game_type": "REG", "referee": "Ron Torbert" if w <= 2 else None})
        rows.append({"game_id": f"2026_{w:02d}_C_D", "season": 2026, "week": w, "game_type": "REG", "referee": "Shawn Hochuli" if w <= 2 else ""})
    return pd.DataFrame(rows)


def _officials(sched):
    rows = []
    for g in sched.game_id:
        name = "Ronald Torbert" if g.endswith("A_B") else "Shawn Hochuli"
        if g == "2025_03_C_D":
            name = "Ronald Torbert"                                                              # a real disagreement between the sources
        if g == "2026_06_C_D":
            name = "Alex Moore"                                                                  # a referee new this season
        if g == "2026_05_A_B":
            continue                                                                             # game book not in yet
        rows += [{"game_id": g, "official_name": name, "position": "Referee"},
                 {"game_id": g, "official_name": "Some Umpire", "position": "Umpire"}]
    return pd.DataFrame(rows)


def test_officials_file_leads_in_the_schedules_spelling():
    s = _sched()
    n = RF.named(s, _officials(s))
    assert n.attrs["spelling"] == {"Ronald Torbert": "Ron Torbert"}                              # Hochuli is spelt the same: no entry
    assert n.loc["2026_03_A_B"].tolist() == ["Ron Torbert", "officials"]
    assert n.loc["2026_04_C_D"].tolist() == ["Shawn Hochuli", "officials"]                       # an empty string counts as blank
    assert n.loc["2026_06_C_D"].tolist() == ["Alex Moore", "officials"]
    assert n.loc["2026_01_A_B"].tolist() == ["Ron Torbert", "officials"]
    assert n.loc["2025_03_C_D"].tolist() == ["Ron Torbert", "officials"]                         # the game book's name replaces the schedule's
    assert n.attrs["differ"] == {"2025_03_C_D": {"schedule": "Shawn Hochuli", "officials": "Ron Torbert"}}     # a spelling is not a difference
    assert pd.isna(n.loc["2026_05_A_B", "referee"]) and pd.isna(n.loc["2026_05_A_B", "source"])


def test_the_schedule_fills_a_game_the_officials_file_does_not_have():
    s = _sched()
    off = _officials(s)
    n = RF.named(s, off[off.game_id != "2025_03_C_D"])
    assert n.loc["2025_03_C_D"].tolist() == ["Shawn Hochuli", "schedule"] and n.attrs["differ"] == {}
    no_ref = off[~((off.game_id == "2025_03_C_D") & (off.position == "Referee"))]                # the game is there, its referee is not
    assert RF.named(s, no_ref).loc["2025_03_C_D"].tolist() == ["Shawn Hochuli", "schedule"]


def test_disagreements_are_listed_for_the_reports_seasons_only():
    s = _sched()
    n = RF.named(s, _officials(s))
    assert RF.disagreements(n, s, {2026}) == [] and RF.disagreements(n, s, {2025}) == [
        {"game_id": "2025_03_C_D", "schedule": "Shawn Hochuli", "officials": "Ron Torbert"}]
    assert RF.differ_text(RF.disagreements(n, s, {2025})) == (
        "C at D, week 3 2025: Shawn Hochuli in the schedule, Ron Torbert in the game book")
    assert RF.differ_text([]) == ""


def test_without_a_usable_officials_file_only_the_schedule_is_used():
    s = _sched()
    for off in (None, pd.DataFrame({"game_id": ["2026_03_A_B"], "name": ["x"]})):
        n = RF.named(s, off)
        assert int(n.referee.notna().sum()) == 36 and set(n.source.dropna()) == {"schedule"}


def _pbp(sched, season):
    rows = []
    for g in sched[sched.season == season].game_id:
        for i in range(10 if g.endswith("A_B") else 14):
            rows.append({"game_id": g, "home_team": "B", "penalty": 1.0, "penalty_team": "A" if i % 2 else "B", "penalty_yards": 5.0,
                         "penalty_type": "False Start", "desc": "PENALTY on X, False Start, 5 yards, enforced"})
    return pd.DataFrame(rows)


def test_build_counts_every_played_game_this_season():
    s = _sched()
    frames = {y: _pbp(s, y) for y in (2024, 2025, 2026)}
    with_off = RF.build(frames, s, 2026, 6, {"False Start"}, _officials(s))
    assert (with_off["cur_games_with_ref"], with_off["cur_games"]) == (11, 12)
    assert (with_off["cur_games_from_schedule"], with_off["cur_games_from_officials"]) == (0, 11)
    assert [d["game_id"] for d in with_off["differ"]] == ["2025_03_C_D"]
    assert with_off["cur_weeks_text"] == "1-6" and with_off["officials_loaded"]
    rows = {r["referee"]: r for r in with_off["refs"]}
    assert rows["Ron Torbert"]["games_cur"] == 5 and rows["Ron Torbert"]["total_cur"] == 10.0
    assert rows["Shawn Hochuli"]["games_cur"] == 5 and rows["Alex Moore"]["games_cur"] == 1 and rows["Alex Moore"]["games"] == 0
    assert "Ronald Torbert" not in rows and (rows["Ron Torbert"]["games"], rows["Shawn Hochuli"]["games"]) == (17, 15)
    without = RF.build(frames, s, 2026, 6, {"False Start"})
    assert (without["cur_games_with_ref"], without["cur_games_from_officials"], without["cur_weeks_text"]) == (4, 0, "1-2")
    assert not without["officials_loaded"] and without["differ"] == []


def test_weeks_text():
    assert RF.weeks_text([1, 2, 3, 5, 9, 10]) == "1-3, 5, 9-10" and RF.weeks_text([]) == "" and RF.weeks_text([7]) == "7"


def test_spelling_follows_the_seasons_the_report_uses():
    s = _sched()
    older = pd.DataFrame([{"game_id": f"{y}_{w:02d}_A_B", "season": y, "week": w, "game_type": "REG", "referee": "Ronald Torbert"}
                          for y in (2019, 2020, 2021, 2022) for w in range(1, 18)])                # the schedule's own earlier spelling
    full = pd.concat([older, s], ignore_index=True)
    off = _officials(full)
    assert RF.named(full, off).attrs["spelling"] == {}                                           # all seasons: the old spelling wins
    n = RF.named(full, off, {2024, 2025, 2026})
    assert n.attrs["spelling"] == {"Ronald Torbert": "Ron Torbert"} and n.loc["2026_03_A_B", "referee"] == "Ron Torbert"
    out = RF.build({y: _pbp(s, y) for y in (2024, 2025, 2026)}, full, 2026, 6, {"False Start"}, off)
    assert out["spelling"] == {"Ronald Torbert": "Ron Torbert"} and "Ronald Torbert" not in {r["referee"] for r in out["refs"]}

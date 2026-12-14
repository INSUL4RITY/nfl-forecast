"""Re-check of the frozen EP-scale conversion after nflverse revised the 2026 play-by-play a second time (2026-12-14).

Read-only: changes no data, config, model or release. It measures
  1. when the published 2026 values changed (a fingerprint of the weeks 1-3 plays in every archived snapshot);
  2. the frozen line's own check (configs/ep_scale.yaml) on the first revised snapshot (17 November) and on the latest;
  3. how far the frozen line is from a line fitted to the current values (that line is a measurement only: it is not
     saved and nothing reads it), on the team inputs the model uses;
  4. whether other play-by-play inputs moved between the 17 November snapshot and the latest one.

Run from the project folder:  python reports/research/ep_scale_recheck.py [snapshot file name]
Writes reports/research/ep_scale_recheck_<date of the snapshot>.json next to this file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl

from nflcast.config import RAW_DIR
from nflcast.data import ep_scale as EPS

OUT_DIR = Path(__file__).resolve().parent
WP_COLS = ("wp", "cp")
SAME_COLS = ("qb_kneel", "qb_spike", "fixed_drive", "drive_time_of_possession", "air_yards", "success")


def fingerprint(path: Path, keys: pl.DataFrame) -> tuple:
    x = pl.read_parquet(path, columns=["game_id", "play_id", "ep", "epa", "wp", "two_point_conversion_prob", "play_type"])
    x = x.join(keys, on=["game_id", "play_id"], how="inner")
    two = sorted(set(x["two_point_conversion_prob"].drop_nulls().round(3).to_list()) - {0.0})
    return (x.height, round(x["ep"].mean(), 4), round(x["epa"].abs().mean(), 4), round(x["wp"].mean(), 5),
            round(x.filter(pl.col("play_type") == "kickoff")["epa"].mean(), 4), two)


def line_check(df: pl.DataFrame, ref: pl.DataFrame, maps: dict) -> dict:
    """The frozen line on the plays held in the reference snapshot: converted values against the archived ones."""
    m = EPS._matched(df, ref)
    m = m.with_columns(_grp=EPS.play_group(m)).with_columns(conv=EPS._convert(pl.col("epa"), maps)).drop_nulls(["conv", "epa_ref"])
    pr = m.filter(pl.col("play_type").is_in(["pass", "run"]))
    err = pl.col("conv") - pl.col("epa_ref")
    team = pr.group_by("posteam").agg(e=err.mean())
    game = pr.group_by("game_id", "posteam").agg(e=err.mean())
    return {"plays_matched": m.height, "team_error_sd": round(float(team["e"].std()), 4),
            "team_error_mean": round(float(team["e"].mean()), 4), "team_error_max": round(float(team["e"].abs().max()), 4),
            "team_game_error_sd": round(float(game["e"].std()), 4),
            "success_differs_share": round(float(((m["conv"] > 0) != (m["epa_ref"] > 0)).mean()), 4)}


def drift(df: pl.DataFrame, by: str, play_types: list[str]) -> dict:
    t = (df.filter(pl.col("play_type").is_in(play_types)).group_by(by)
         .agg(frozen=pl.col("epa").mean(), refit=pl.col("epa_refit").mean())
         .with_columns(d=pl.col("frozen") - pl.col("refit")))
    return {"teams": t.height, "mean": round(float(t["d"].mean()), 4), "sd": round(float(t["d"].std()), 4),
            "max_abs": round(float(t["d"].abs().max()), 4), "spread_of_stat_sd": round(float(t["refit"].std()), 3)}


def main() -> None:
    cfg = EPS.config()
    folder = RAW_DIR / "pbp" / str(cfg["season"])
    snaps = sorted(folder.glob(f"pbp_{cfg['season']}__observed_*.parquet"))
    latest_path = folder / sys.argv[1] if len(sys.argv) > 1 else snaps[-1]
    ref = pl.read_parquet(folder / cfg["reference_snapshot"])
    fit = pl.read_parquet(folder / cfg["fit_snapshot"])
    latest = pl.read_parquet(latest_path)
    maps = cfg["maps"]

    # 1. when the published values changed
    keys = fit.filter(pl.col("week") <= 3).select("game_id", "play_id")
    changes, last = [], None
    for p in snaps:
        if p.name < cfg["reference_snapshot"] or p.name > latest_path.name:
            continue
        f = fingerprint(p, keys)
        if f != last:
            changes.append({"snapshot": p.name, "plays": f[0], "mean_ep": f[1], "mean_abs_epa": f[2], "mean_wp": f[3],
                            "kickoff_epa": f[4], "two_point_probabilities": f[5]})
            last = f

    # 2. the frozen line's check, then and now
    check_then, check_now = line_check(fit, ref, maps), line_check(latest, ref, maps)
    EPS.harmonise(latest, cfg["season"])
    pipeline_status = EPS.status()

    # 3. frozen line against a line fitted to the current values (measurement only)
    refit, n_refit = EPS.fit_maps(ref, latest)
    h = EPS.harmonise(latest, cfg["season"])
    x = h.join(latest.select("game_id", "play_id", pl.col("epa").alias("epa_new")), on=["game_id", "play_id"])
    x = x.with_columns(_grp=EPS.play_group(x)).with_columns(
        epa_refit=pl.when(pl.col("ep_scale") == "old").then(pl.col("epa")).otherwise(EPS._convert(pl.col("epa_new"), refit)))
    x = x.filter(pl.col("epa").is_not_null())
    conv = x.filter(pl.col("ep_scale") == "converted")
    first_converted_week = int(conv.group_by("week").len().filter(pl.col("len") > 500)["week"].min())
    cw = x.filter(pl.col("week") >= first_converted_week)
    off, dfn = drift(x, "posteam", ["pass", "run"]), drift(x, "defteam", ["pass", "run"])
    o = (x.filter(pl.col("play_type").is_in(["pass", "run"])).group_by("posteam")
         .agg(d=(pl.col("epa") - pl.col("epa_refit")).mean()).rename({"posteam": "team", "d": "off"}))
    dd = (x.filter(pl.col("play_type").is_in(["pass", "run"])).group_by("defteam")
          .agg(d=(pl.col("epa") - pl.col("epa_refit")).mean()).rename({"defteam": "team", "d": "def"}))
    net = o.join(dd, on="team").with_columns(net=pl.col("off") - pl.col("def"))

    # 4. other inputs, same plays, 17 November against the latest
    j = latest.join(fit.select("game_id", "play_id", *[pl.col(c).alias(c + "_f") for c in WP_COLS + SAME_COLS]),
                    on=["game_id", "play_id"])
    moved = {}
    for c in WP_COLS:
        z = j.drop_nulls([c, c + "_f"])
        moved[c] = {"plays": z.height, "moved_more_than_0.001": int(((z[c] - z[c + "_f"]).abs() > 0.001).sum())}
    for c in SAME_COLS:
        moved[c] = {"plays": j.height, "differ": int((~j[c].eq_missing(j[c + "_f"])).sum())}

    out = {
        "what": "Re-check of the frozen EP-scale conversion (configs/ep_scale.yaml); read-only, nothing refitted or saved",
        "reference_snapshot": cfg["reference_snapshot"], "fit_snapshot": cfg["fit_snapshot"],
        "latest_snapshot": latest_path.name, "latest_plays": latest.height,
        "value_changes_weeks_1_3": changes,
        "limits": cfg["check"],
        "check_on_fit_snapshot": check_then, "check_on_latest_snapshot": check_now, "pipeline_status_latest": pipeline_status,
        "frozen_minus_refit": {
            "note": "refit = least squares on the latest values, same recipe as the frozen line; measurement only",
            "refit_plays": n_refit, "refit_maps": refit, "frozen_maps": maps,
            "converted_share_of_pass_run_plays": round(float((x.filter(pl.col("play_type").is_in(["pass", "run"]))["ep_scale"] == "converted").mean()), 3),
            "first_converted_week": first_converted_week,
            "converted_weeks": {"offence_epa_per_play": drift(cw, "posteam", ["pass", "run"]),
                                "defence_epa_per_play": drift(cw, "defteam", ["pass", "run"]),
                                "offence_pass_epa_per_play": drift(cw, "posteam", ["pass"]),
                                "offence_rush_epa_per_play": drift(cw, "posteam", ["run"])},
            "season_to_date": {"offence_epa_per_play": off, "defence_epa_per_play": dfn,
                               "net_epa_per_play": {"mean": round(float(net["net"].mean()), 4), "sd": round(float(net["net"].std()), 4),
                                                    "max_abs": round(float(net["net"].abs().max()), 4)}},
        },
        "other_inputs_fit_snapshot_vs_latest": {"plays_in_both": j.height, "overtime_plays": j.filter(pl.col("qtr") >= 5).height,
                                                "columns": moved},
    }
    stamp = latest_path.name.split("observed_")[1][:8]
    path = OUT_DIR / f"ep_scale_recheck_{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"wrote {path.name}")
    print(json.dumps({k: out[k] for k in ("latest_snapshot", "check_on_fit_snapshot", "check_on_latest_snapshot")}, indent=1))
    print(json.dumps(out["frozen_minus_refit"]["season_to_date"], indent=1))


if __name__ == "__main__":
    main()

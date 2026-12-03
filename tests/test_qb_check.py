"""Team analytics starting-QB check (scripts/team_analytics/qb_check.py; user request 2026-12-03)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "team_analytics"))
import qb_check as qc  # noqa: E402


def _row(name, status=None, report=None, latest=False, starts=0, dropbacks=0, now_team=None, news=False):
    return {"name": name, "roster_status": status, "report_status": report, "latest_starter": latest, "starts": starts,
            "dropbacks": dropbacks, "now_team": now_team, **({"news": True} if news else {})}


def test_colts_week12_released_starter_is_flagged():
    """Week 12 of 2026: the report named Daniel Jones (latest starter) after the Colts released him."""
    ctx = {"IND": {"qbs": [_row("Daniel Jones", status="CUT", latest=True, starts=11, dropbacks=430)]}}
    issues = qc.check(ctx, {"IND": {"qb_listed": "Anthony Richardson"}}, ["IND"])
    assert len(issues) == 1
    i = issues[0]
    assert i["team"] == "IND" and i["named"] == "Daniel Jones" and i["kind"] == "CUT"
    assert "Daniel Jones" in i["text"] and "released" in i["text"] and "Anthony Richardson" in i["text"]
    assert "Starting quarterback check failed" in qc.banner_html(issues) and "Daniel Jones" in qc.banner_html(issues)


def test_reserve_list_other_team_and_depth_chart_mismatch():
    ctx = {"AAA": {"qbs": [_row("Al Ace", status="RES", latest=True, starts=5)]},
           "BBB": {"qbs": [_row("Bo Back", latest=True, starts=3, now_team="CCC")]},
           "DDD": {"qbs": [_row("Dan Dee", status="ACT", latest=True, starts=8)]}}
    depth = {"AAA": {"qb_listed": "Al Ace"}, "BBB": {"qb_listed": "Ben Bee"}, "DDD": {"qb_listed": "Ed Eff"}}
    kinds = {i["team"]: i["kind"] for i in qc.check(ctx, depth, ["AAA", "BBB", "DDD"])}
    # AAA: reserve list; the rule falls back to the latest starter when nobody else is healthy, so he is still named
    assert kinds == {"AAA": "RES", "BBB": "other_team", "DDD": "not_listed_starter"}


def test_sourced_news_settles_a_depth_chart_difference_but_not_a_release():
    ctx = {"DDD": {"qbs": [_row("Dan Dee", status="ACT", latest=True, starts=8)]},
           "IND": {"qbs": [_row("Daniel Jones", status="CUT", latest=True, starts=11)]}}
    depth = {"DDD": {"qb_listed": "Ed Eff"}, "IND": {"qb_listed": "Daniel Jones"}}
    news = {"DDD": {"starter": "Dan Dee"}, "IND": {"starter": "Daniel Jones"}}
    issues = qc.check(ctx, depth, ["DDD", "IND"], news)
    assert [i["team"] for i in issues] == ["IND"]


def test_clean_team_and_name_suffixes():
    ctx = {"MIA": {"qbs": [_row("Joe Milton III", status="ACT", latest=True, starts=2)]}}
    assert qc.check(ctx, {"MIA": {"qb_listed": "Joe Milton"}}, ["MIA"]) == []


def test_publish_is_blocked_until_resolved(tmp_path):
    with pytest.raises(SystemExit):                    # the check never ran
        qc.assert_publishable(tmp_path)
    (tmp_path / qc.FILE).write_text(json.dumps({"issues": [{"text": "IND: the report names Daniel Jones ..."}]}))
    with pytest.raises(SystemExit) as e:
        qc.assert_publishable(tmp_path)
    assert "Daniel Jones" in str(e.value)
    (tmp_path / qc.FILE).write_text(json.dumps({"issues": []}))
    qc.assert_publishable(tmp_path)                    # resolved: no exception


def test_real_week12_report_files_flag_the_colts(tmp_path):
    """The actual week 12 build (context.json, depth.json, schedule): the check must catch Daniel Jones."""
    wk = ROOT / "reports" / "team_analytics" / "2026_week12"
    if not (wk / "context.json").exists():
        pytest.skip("week 12 report files not in this checkout")
    for f in ("context.json", "depth.json", "next_week_schedule.csv"):
        (tmp_path / f).write_bytes((wk / f).read_bytes())
    issues = qc.run(tmp_path, 2026, 12)
    ind = [i for i in issues if i["team"] == "IND"]
    assert ind and ind[0]["named"] == "Daniel Jones" and ind[0]["kind"] == "CUT"
    assert json.loads((tmp_path / qc.FILE).read_text())["issues"] == issues

"""Private trial recorder: GitHub hash-stamp fallback when FreeTSA fails (record_p1.gh_stamp / sweep_unstamped).
No real GitHub calls: the gh runner and the stamp function are fakes."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("record_p1", ROOT / "reports" / "research" / "private_trial" / "record_p1.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)


def _rec(tmp_path, name="p1_20261208T212353Z.json", body=b'{"games": []}'):
    p = tmp_path / name
    p.write_bytes(body)
    return p


def test_gh_stamp_sends_only_the_hash_and_finds_its_run(tmp_path):
    p = _rec(tmp_path)
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    calls = []

    def runner(args, **kw):
        calls.append(args)
        if args[1:3] == ["workflow", "run"]:
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        runs = [{"databaseId": 7, "createdAt": "2026-12-08T23:00:01Z", "url": "u", "displayTitle": f"Hash stamp {p.name} sha256:{sha}"}]
        return SimpleNamespace(returncode=0, stdout=json.dumps(runs), stderr="")

    ev = R.gh_stamp(p, runner=runner, wait=lambda s: None)
    assert ev["run_id"] == 7 and ev["github_run_created_at"] == "2026-12-08T23:00:01Z" and ev["sha256"] == sha
    sent = calls[0]
    assert f"sha256={sha}" in sent and f"label={p.name}" in sent
    assert not any('"games"' in a for a in sent)          # the file's contents are never sent


def test_gh_stamp_raises_when_dispatch_fails(tmp_path):
    p = _rec(tmp_path)
    runner = lambda args, **kw: SimpleNamespace(returncode=1, stdout="", stderr="HTTP 404")  # noqa: E731
    try:
        R.gh_stamp(p, runner=runner, wait=lambda s: None)
    except RuntimeError as e:
        assert "dispatch failed" in str(e)
    else:
        raise AssertionError("expected a failure")


def test_sweep_stamps_only_recordings_without_time_evidence(tmp_path, monkeypatch):
    logs = []
    monkeypatch.setattr(R, "REC", tmp_path)
    monkeypatch.setattr(R, "log", logs.append)
    now = R.datetime.now(R.timezone.utc)
    name = lambda h: f"p1_{(now - R.timedelta(hours=h)).strftime('%Y%m%dT%H%M%SZ')}.json"  # noqa: E731
    ok = _rec(tmp_path, name(1), b"a")
    (tmp_path / (ok.name + ".tsa.json")).write_text(json.dumps({"sha256": hashlib.sha256(b"a").hexdigest(), "verified": True}))
    rejected = _rec(tmp_path, name(2), b"b")          # FreeTSA rejection: a record exists but is not verified
    (tmp_path / (rejected.name + ".tsa.json")).write_text(json.dumps({"sha256": hashlib.sha256(b"b").hexdigest(), "verified": False}))
    missing = _rec(tmp_path, name(3), b"c")           # timestamp request failed: no record at all
    old = _rec(tmp_path, name(24 * 10), b"d")         # older than the sweep window
    stamped = []

    def stamp(p):
        stamped.append(p.name)
        return {"type": "github_hash_stamp", "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "run_id": 1,
                "github_run_created_at": "x"}

    assert R.sweep_unstamped(stamp=stamp) == 2
    assert sorted(stamped) == sorted([rejected.name, missing.name])
    assert (tmp_path / (missing.name + ".gh.json")).exists() and not (tmp_path / (old.name + ".gh.json")).exists()
    assert R.sweep_unstamped(stamp=stamp) == 0         # now evidenced: not stamped twice
    ok.write_bytes(b"changed")                           # evidence must match the exact bytes
    assert not R.has_time_evidence(ok)

"""Review fixes of 2026-12-12: evidence fingerprints are of the file's bytes; a failed push is retried."""
import hashlib
import subprocess

from nflcast.predict import operate as OP
from nflcast.predict import publication as PUB
from nflcast.predict import verify_claims as VC

RAW = b'{"a": 1}\r\n{"b": 2}\r\n'


def _ev(sha, **extra):
    return {"files": {"releases/2026/week_03/rel_x.json": {"commit_adding_file": "abc", "file_sha256_at_commit": sha, **extra}}}


def test_new_entries_must_match_the_file_bytes():
    good = _ev(hashlib.sha256(RAW).hexdigest(), sha256_of="file_bytes")
    assert all(ok for _, ok, _ in VC.evidence_hash_checks(good, blob=lambda c, p: RAW, corrections=[]))
    text_hash = _ev(hashlib.sha256(RAW.replace(b"\r\n", b"\n")).hexdigest(), sha256_of="file_bytes")
    assert not VC.evidence_hash_checks(text_hash, blob=lambda c, p: RAW, corrections=[])[0][1]


def test_older_text_based_entries_need_the_correction_record():
    old = _ev(hashlib.sha256(RAW.replace(b"\r\n", b"\n")).hexdigest())
    match, covered = VC.evidence_hash_checks(old, blob=lambda c, p: RAW, corrections=[])
    assert match[1] and not covered[1]
    match, covered = VC.evidence_hash_checks(old, blob=lambda c, p: RAW, corrections=[{"id": PUB.HASH_CORRECTION_ID}])
    assert match[1] and covered[1]
    wrong = _ev("0" * 64)
    assert not VC.evidence_hash_checks(wrong, blob=lambda c, p: RAW, corrections=[{"id": PUB.HASH_CORRECTION_ID}])[0][1]


def _fake_git(calls, dirty="", ahead="0", push_rc=0):
    def git(*args):
        calls.append(args)
        out, rc = "", 0
        if args[:2] == ("status", "--porcelain"):
            out = dirty
        elif args[0] == "rev-list":
            out = ahead
        elif args[0] == "push":
            rc = push_rc
        return subprocess.CompletedProcess(args, rc, stdout=out, stderr="")
    return git


def test_publish_retries_a_commit_whose_push_failed(monkeypatch):
    calls, logs = [], []
    monkeypatch.setattr(OP, "_git", _fake_git(calls, dirty="", ahead="2"))
    monkeypatch.setattr(OP, "_log", logs.append)
    assert OP.publish("x") is True
    assert ("push", "origin", "HEAD:main") in calls and not any(c[0] == "commit" for c in calls)
    assert "retried push of 2" in logs[-1]


def test_publish_does_nothing_when_clean_and_up_to_date(monkeypatch):
    calls, logs = [], []
    monkeypatch.setattr(OP, "_git", _fake_git(calls, dirty="", ahead="0"))
    monkeypatch.setattr(OP, "_log", logs.append)
    assert OP.publish("x") is False
    assert not any(c[0] == "push" for c in calls)


def test_publish_still_commits_and_pushes_new_output(monkeypatch):
    calls, logs = [], []
    monkeypatch.setattr(OP, "_git", _fake_git(calls, dirty=" M releases/x"))
    monkeypatch.setattr(OP, "_log", logs.append)
    assert OP.publish("x") is True
    assert [c[0] for c in calls if c[0] in ("add", "commit", "push")] == ["add", "commit", "push"]

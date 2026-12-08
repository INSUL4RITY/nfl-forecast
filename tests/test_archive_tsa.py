"""RFC 3161 timestamps: a TSA rejection is a failed attempt, never a token, and is retried until a real token arrives.

The real TSA is never called: a fake TSA either returns FreeTSA's actual rejection reply (seen since 2026-12-07) or signs
the query with a throwaway test CA made by openssl in a temporary folder, so the real verification code runs unchanged.
"""

import base64
import json
import subprocess
from types import SimpleNamespace

import pytest

from nflcast.predict import archive as A
from nflcast.predict import release as R
from nflcast.predict import verify_claims as V

# FreeTSA's reply of 2026-12-07 (HTTP 200): status rejection, "Error during serial number generation.", addInfoNotAvailable
REJECTION = base64.b64decode("MDUwMwIBAjAoDCZFcnJvciBkdXJpbmcgc2VyaWFsIG51bWJlciBnZW5lcmF0aW9uLgMEBgAAQA==")

CNF = """\
[ req ]
distinguished_name = dn
prompt = no
[ dn ]
CN = nflcast test
[ v3_ca ]
basicConstraints = critical,CA:TRUE
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
[ v3_tsa ]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature,nonRepudiation
extendedKeyUsage = critical,timeStamping
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
[ tsa ]
default_tsa = tsa_config1
[ tsa_config1 ]
serial = tsaserial
crypto_device = builtin
signer_cert = tsa.crt
certs = cacert.pem
signer_key = tsa.key
signer_digest = sha256
default_policy = 1.2.3.4.1
digests = sha256
accuracy = secs:1
ordering = yes
tsa_name = yes
ess_cert_id_chain = no
ess_cert_id_alg = sha256
"""


def _run(ca, *args):
    r = subprocess.run([A._openssl(), *args], cwd=ca, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r


@pytest.fixture(scope="module")
def test_ca(tmp_path_factory):
    """A throwaway CA and TSA certificate (relative paths only: Git's openssl splits arguments at spaces)."""
    if not A._openssl():
        pytest.skip("openssl not available")
    ca = tmp_path_factory.mktemp("fake_tsa")
    (ca / "t.cnf").write_text(CNF, encoding="utf-8")
    (ca / "tsaserial").write_text("01\n", encoding="utf-8")
    ec = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes"]
    _run(ca, "req", "-x509", *ec, "-keyout", "ca.key", "-out", "cacert.pem", "-days", "3", "-subj", "/CN=nflcast-test-CA",
         "-config", "t.cnf", "-extensions", "v3_ca")
    _run(ca, "req", "-new", *ec, "-keyout", "tsa.key", "-out", "tsa.csr", "-subj", "/CN=nflcast-test-TSA", "-config", "t.cnf")
    _run(ca, "x509", "-req", "-in", "tsa.csr", "-CA", "cacert.pem", "-CAkey", "ca.key", "-set_serial", "2", "-out", "tsa.crt",
         "-days", "3", "-extfile", "t.cnf", "-extensions", "v3_tsa")
    return ca


class FakeTSA:
    """Stands in for requests.post to the TSA. Each call takes the next planned answer: "reject" or "grant"."""

    def __init__(self, ca, plan):
        self.ca, self.plan, self.calls = ca, list(plan), 0

    def __call__(self, url, data=None, headers=None, timeout=None):
        assert url == A.TSA_URL
        self.calls += 1
        if not self.plan:
            raise AssertionError("unexpected TSA request")
        if self.plan.pop(0) == "reject":
            content = REJECTION
        else:
            (self.ca / "q.tsq").write_bytes(data)
            _run(self.ca, "ts", "-reply", "-queryfile", "q.tsq", "-config", "t.cnf", "-out", "r.tsr")
            content = (self.ca / "r.tsr").read_bytes()
        return SimpleNamespace(status_code=200, content=content, raise_for_status=lambda: None)


@pytest.fixture
def sandbox(tmp_path, monkeypatch, test_ca):
    rel_dir = tmp_path / "releases"
    monkeypatch.setattr(A, "ROOT", tmp_path)
    monkeypatch.setattr(A, "RELEASES_DIR", rel_dir)
    monkeypatch.setattr(A, "ARCHIVE_DIR", rel_dir / "archive")
    monkeypatch.setattr(R, "RELEASES_DIR", rel_dir)
    certs = rel_dir / "archive" / "tsa_certs"
    certs.mkdir(parents=True)
    for name in ("cacert.pem", "tsa.crt"):           # the test CA stands in for FreeTSA's certificates (no download)
        (certs / name).write_bytes((test_ca / name).read_bytes())

    def no_network(*a, **k):
        raise AssertionError("tests must never contact the network")
    monkeypatch.setattr(A.requests, "get", no_network)
    monkeypatch.setattr(A.requests, "post", no_network)
    rel = {"schema_version": 3, "run_id": "rel_20261207T121152Z", "season": 2026, "week": 13,
           "generated_at_utc": "2026-12-07T12:11:52+00:00", "information_cutoff_utc": "2026-12-07T12:11:52+00:00",
           "code_hash": "abc", "games": [{"game_id": "G1"}]}
    p = R.write_release(rel)
    return SimpleNamespace(root=tmp_path, release=p, evidence=A._paths(p)[1], certs=certs, ca=test_ca)


def _tsa(monkeypatch, sb, *plan):
    fake = FakeTSA(sb.ca, plan)
    monkeypatch.setattr(A.requests, "post", fake)
    return fake


def _check(sb):
    work = A.ARCHIVE_DIR / ".tmp"
    work.mkdir(exist_ok=True)
    return V.rfc3161_check(sb.release, A._evidence(sb.evidence), sb.certs, work)


def test_reads_freetsa_rejection_reply():
    st = A.tsa_reply_status(REJECTION)
    assert st == {"status": "rejection", "text": "Error during serial number generation.", "failure": ["addInfoNotAvailable"],
                  "has_token": False, "granted": False}
    for junk in (b"", b"<html>502 Bad Gateway</html>", b"\x30\x05\x30"):
        assert A.tsa_reply_status(junk)["granted"] is False
    assert not A.is_token({"type": "rfc3161_timestamp", "token_base64": base64.b64encode(REJECTION).decode()})
    assert not A.is_token({"type": "rfc3161_timestamp", "token_base64": "not base64!"})


def test_rejection_is_an_attempt_and_is_retried_until_a_token_arrives(sandbox, monkeypatch):
    sb = sandbox
    fake = _tsa(monkeypatch, sb, "reject", "grant")
    assert A.timestamp(sb.release) is None
    ev = A._evidence(sb.evidence)
    assert [e["type"] for e in ev] == ["attempt"]                     # not recorded as rfc3161_timestamp
    assert ev[0]["what"] == "rfc3161_timestamp" and ev[0]["tsa_status"] == "rejection"
    assert "Error during serial number generation." in ev[0]["error"] and ev[0]["tsa_failure"] == ["addInfoNotAvailable"]
    assert base64.b64decode(ev[0]["reply_base64"]) == REJECTION       # what the TSA said is kept for audit
    name, ok, detail = _check(sb)
    assert not ok and detail.startswith("no valid token yet (TSA rejected 1 request(s)")
    assert "Verification" not in detail and "openssl" not in detail.lower()

    rec = A.timestamp(sb.release)                                     # next cycle: a NEW request, and the TSA grants it
    assert fake.calls == 2 and rec["type"] == "rfc3161_timestamp" and rec["verified"] is True and rec["tsa_time"]
    assert rec["tsa_status"] == "granted" and A.is_token(rec)
    assert A.timestamp(sb.release) is None and fake.calls == 2         # once verified, never requested again
    name, ok, detail = _check(sb)
    assert ok and name.startswith("RFC 3161 token verifies against") and detail == rec["tsa_time"]


def test_legacy_rejection_record_no_longer_blocks_a_new_timestamp(sandbox, monkeypatch):
    """The 2026-12-07/08 files: a rejection stored as rfc3161_timestamp, then only re-verified each cycle."""
    sb = sandbox
    legacy = [{"proves": "the exact file bytes existed no later than tsa_time (not publication)",
               "query_base64": "MEMCAQEwMTANBglghkgBZQMEAgEFAAQg", "recorded_at_utc": "2026-12-07T12:12:06.410175+00:00",
               "sha256": "9ae375e3", "token_base64": base64.b64encode(REJECTION).decode(), "tsa": A.TSA_URL, "tsa_time": None,
               "type": "rfc3161_timestamp", "verified": False},
              {"recorded_at_utc": "2026-12-07T12:14:03.341035+00:00", "token_recorded_at_utc": "2026-12-07T12:12:06.410175+00:00",
               "tsa_time": None, "type": "rfc3161_verification", "verified": False}]
    sb.evidence.write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in legacy), encoding="utf-8")
    before = sb.evidence.read_bytes()
    name, ok, detail = _check(sb)
    assert not ok and "no valid token yet (TSA rejected 1 request(s); last 2026-12-07T12:12Z: rejection: Error during serial" in detail

    fake = _tsa(monkeypatch, sb, "reject")                            # FreeTSA still down: one more attempt, no token
    assert A.timestamp(sb.release) is None and fake.calls == 1
    assert A._evidence(sb.evidence)[-1]["type"] == "attempt"
    assert "TSA rejected 2 request(s)" in _check(sb)[2]

    fake = _tsa(monkeypatch, sb, "grant")                             # FreeTSA recovers
    rec = A.timestamp(sb.release)
    assert fake.calls == 1 and rec["verified"] is True and rec["tsa_time"]
    after = sb.evidence.read_bytes()
    assert after.startswith(before)                                   # append-only: earlier lines untouched
    assert [e["type"] for e in A._evidence(sb.evidence)] == ["rfc3161_timestamp", "rfc3161_verification", "attempt",
                                                              "rfc3161_timestamp"]
    assert A.timestamp(sb.release) is None                             # done; the fake would fail on another request
    assert _check(sb)[1] is True
    # the displayed time is the new token's own (later) time, never the rejected attempt's
    assert A.summary_for(sb.release.stem, 2026)["rfc3161_time"] == rec["tsa_time"]


def test_real_unverified_token_is_reverified_not_requested_again(sandbox, monkeypatch):
    """Unchanged rule: a granted token that failed verification keeps its time; it is re-verified, not replaced."""
    sb = sandbox
    _tsa(monkeypatch, sb, "grant")
    real_verify = A.verify_token
    monkeypatch.setattr(A, "verify_token", lambda tsr, tsq: False)    # e.g. certificates unavailable at the time
    rec = A.timestamp(sb.release)
    assert rec["type"] == "rfc3161_timestamp" and rec["verified"] is False and A.is_token(rec)
    monkeypatch.setattr(A, "verify_token", real_verify)
    fake = _tsa(monkeypatch, sb)                                       # any TSA request would now fail the test
    out = A.timestamp(sb.release)
    assert fake.calls == 0 and out["type"] == "rfc3161_verification" and out["verified"] is True
    stored = A._evidence(sb.evidence)[0]
    assert out["tsa_time"] == rec["tsa_time"] and out["token_recorded_at_utc"] == stored["recorded_at_utc"]


def test_verify_claims_checks_the_latest_valid_token(sandbox, monkeypatch):
    sb = sandbox
    _tsa(monkeypatch, sb, "grant")
    rec = A.timestamp(sb.release)
    with open(sb.evidence, "a", encoding="utf-8") as fh:              # a later stored rejection is not a token
        fh.write(json.dumps({"type": "rfc3161_timestamp", "token_base64": base64.b64encode(REJECTION).decode(),
                             "query_base64": "", "recorded_at_utc": "2026-12-09T00:00:00+00:00"}) + "\n")
    name, ok, detail = _check(sb)
    assert ok and detail == rec["tsa_time"]
    sb.release.write_text(sb.release.read_text(encoding="utf-8").replace("G1", "G2"), encoding="utf-8")
    assert _check(sb)[1] is False                                      # the token is checked against the file's bytes


def test_no_attempts_yet_and_http_errors_are_reported_plainly(sandbox):
    sb = sandbox
    assert _check(sb)[1:] == (False, "no token yet")
    A._append(sb.evidence, {"type": "attempt", "what": "rfc3161_timestamp",
                            "error": "500 Server Error: Internal Server Error for url: https://freetsa.org/tsr"})
    name, ok, detail = _check(sb)
    assert not ok and detail.startswith("no token yet (1 failed request(s); last ") and "500 Server Error" in detail

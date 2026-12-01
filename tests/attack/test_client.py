from __future__ import annotations

import threading

import pytest

from toride.attack.guard import GateError, LoopbackClient
from toride.attack.practice_app import make_server


@pytest.fixture
def vuln_server():
    httpd = make_server(fixed=False, port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def test_request_cap(vuln_server):
    client = LoopbackClient(max_requests=2, rate=0)
    client.get(vuln_server + "/")
    client.get(vuln_server + "/")
    with pytest.raises(GateError):
        client.get(vuln_server + "/")


def test_rate_limit_throttles():
    slept = []
    now = [0.0]
    client = LoopbackClient(rate=5, sleeper=lambda s: slept.append(s),
                            clock=lambda: now[0])
    # Throttle directly (no network): 2nd call at same clock must sleep ~1/5s.
    client._throttle()
    client._throttle()
    assert slept and abs(slept[0] - 0.2) < 1e-6


def test_pinned_connect_and_host_header(vuln_server):
    client = LoopbackClient(rate=0)
    resp = client.get(vuln_server + "/")
    assert resp.status == 200
    assert "practice" in resp.text()


def test_redirect_recorded_not_followed(vuln_server):
    client = LoopbackClient(rate=0)
    resp = client.get(vuln_server + "/redirect?to=http://evil.example/")
    assert resp.status == 302                 # returned as-is, not followed
    assert client.count == 1                  # no second request issued
    assert client.redirects_seen             # the redirect was recorded
    assert "evil.example" in client.redirects_seen[0][1]

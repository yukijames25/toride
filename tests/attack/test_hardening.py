"""Tests for the safety-review fixes: proof-of-control, (ip, port) binding,
POST SQLi probes, body cap, total deadline, Host header."""
from __future__ import annotations

import os
import socket
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from toride.attack import guard, scanner
from toride.attack.checks import sqli
from toride.attack.crawler import Endpoint
from toride.attack.guard import GateError, LoopbackClient, PrivateAllow, TransportError

PRIV = "10.0.0.5"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "_proof_store_dir", lambda: str(tmp_path / "proofs"))
    return tmp_path / "proofs"


def _server(handler_cls):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


@pytest.fixture
def proof_server():
    """A loopback server standing in for the 'private' host. state['body'] is
    what it serves at the proof path; it records every request it sees."""
    state = {"body": b"", "hits": [], "hosts": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            state["hits"].append(self.path)
            state["hosts"].append(self.headers.get("Host"))
            body = state["body"] if self.path == guard.PROOF_PATH else b"ok"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = _server(H)
    state["port"] = httpd.server_address[1]
    yield state
    httpd.shutdown(); httpd.server_close()


@pytest.fixture
def private_is_loopback(monkeypatch):
    """Route connects for the fake private IP to 127.0.0.1 (on top of the
    suite-wide guard, so real traffic still only goes to loopback)."""
    inner = socket.create_connection

    def remap(address, *a, **k):
        if address[0] == PRIV:
            address = ("127.0.0.1", address[1])
        return inner(address, *a, **k)

    monkeypatch.setattr(socket, "create_connection", remap)


# ---- 1. proof-of-control -------------------------------------------------
def test_issued_token_format_and_file_mode(store):
    tok = guard.issue_proof_token(PRIV, 8000)
    assert guard.TOKEN_RE.match(tok)
    path = store / f"{PRIV}_8000.token"
    assert path.read_text() == tok
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


@pytest.mark.parametrize("bad", ["ok", "", "toride-xyz", "toride-" + "A" * 32,
                                 "toride-" + "a" * 31, "toride-" + "a" * 33,
                                 "<html>", "toride-" + "a" * 32 + "\n"])
def test_bad_token_format_rejected_before_any_traffic(store, bad, proof_server):
    guard.issue_proof_token(PRIV, proof_server["port"])
    with pytest.raises(GateError):
        guard.verify_proof_of_control(PRIV, proof_server["port"], bad)
    assert proof_server["hits"] == []


def test_wellformed_but_not_issued_token_rejected(store, proof_server, private_is_loopback):
    forged = "toride-" + "0" * 32
    proof_server["body"] = forged.encode()        # the device "serves" it
    with pytest.raises(GateError):                # nothing issued at all
        guard.verify_proof_of_control(PRIV, proof_server["port"], forged)
    guard.issue_proof_token(PRIV, proof_server["port"])
    with pytest.raises(GateError):                # issued, but a different one
        guard.verify_proof_of_control(PRIV, proof_server["port"], forged)
    assert proof_server["hits"] == []


def test_token_bound_to_port(store, proof_server, private_is_loopback):
    tok = guard.issue_proof_token(PRIV, 9999)     # issued for another port
    proof_server["body"] = tok.encode()
    with pytest.raises(GateError):
        guard.verify_proof_of_control(PRIV, proof_server["port"], tok)
    assert proof_server["hits"] == []


@pytest.mark.parametrize("wrap,ok", [
    (lambda t: t, True),
    (lambda t: t + b"\n", True),
    (lambda t: t + b"\n\n", False),
    (lambda t: b" " + t, False),
    (lambda t: t + b" ", False),
    (lambda t: b"<html>" + t + b"</html>", False),
    (lambda t: t + b"\r\n", False),
    (lambda t: b"", False),
])
def test_proof_body_must_equal_token(store, proof_server, private_is_loopback, wrap, ok):
    port = proof_server["port"]
    tok = guard.issue_proof_token(PRIV, port)
    proof_server["body"] = wrap(tok.encode())
    if ok:
        allow = guard.verify_proof_of_control(PRIV, port, tok)
        assert allow == PrivateAllow(PRIV, port)
    else:
        with pytest.raises(GateError):
            guard.verify_proof_of_control(PRIV, port, tok)
    assert proof_server["hits"] == [guard.PROOF_PATH]   # exactly one fetch


def test_proof_only_for_rfc1918(store):
    for ip in ("8.8.8.8", "169.254.169.254", "127.0.0.1", "::1", "fd00::1", "0.0.0.0"):
        with pytest.raises(GateError):
            guard.issue_proof_token(ip, 80)
        with pytest.raises(GateError):
            guard.verify_proof_of_control(ip, 80, "toride-" + "a" * 32)


# ---- 2. allowance bound to (ip, port) ------------------------------------
def test_allow_private_is_per_port():
    allow = PrivateAllow(PRIV, 8000)
    assert guard.validate(f"http://{PRIV}:8000/x", allow_private=allow).pinned_ip == PRIV
    for url in (f"http://{PRIV}:9000/", f"http://{PRIV}/", f"https://{PRIV}/",
                f"http://{PRIV}:22/", "http://10.0.0.6:8000/", "http://8.8.8.8:8000/"):
        with pytest.raises(GateError):
            guard.validate(url, allow_private=allow)


def test_scan_refuses_other_port_for_login_and_profile(proof_server, private_is_loopback):
    port = proof_server["port"]
    allow = PrivateAllow(PRIV, port)
    other = f"http://{PRIV}:{port + 1}"
    res = scanner.scan(
        f"http://{PRIV}:{port}/", allow_private=allow, rate=0,
        login_url=f"{other}/login", user="u", password="p",
        profile={"accounts": [{"name": "b", "login_url": f"{other}/login",
                               "fields": {"name": "b", "pw": "p"}}],
                 "endpoints": [{"url": f"{other}/note", "params": ["id"]},
                               {"url": "http://192.168.1.1/x", "params": ["q"]}]})
    # Every request that was made went to the proven ip:port.
    assert proof_server["hosts"] and set(proof_server["hosts"]) == {f"{PRIV}:{port}"}
    assert all(e.url.startswith(f"http://{PRIV}:{port}/") for e in res.endpoints)
    assert sum(f.id == "ATTACK-SKIP-PROFILE" for f in res.findings) == 2


# ---- 3. SQLi: no boolean probe on POST by default ------------------------
class _FakeResp:
    status = 200

    def text(self, limit=0):
        return "ok"

    def header(self, name):
        return None


class _FakeClient:
    def __init__(self):
        self.sent = []

    def get(self, url, headers=None):
        self.sent.append(("GET", url))
        return _FakeResp()

    def post(self, url, body=b"", headers=None):
        self.sent.append(("POST", body if isinstance(body, str) else body.decode()))
        return _FakeResp()


def _payloads(client):
    from urllib.parse import unquote_plus
    return [unquote_plus(p) for _m, p in client.sent]


def test_post_gets_only_quote_probe():
    c = _FakeClient()
    sqli.run(c, "http://127.0.0.1/", [Endpoint("http://127.0.0.1/edit", "POST", {"v"})], {})
    sent = _payloads(c)
    assert len(sent) == 2 and not any(" OR " in p for p in sent)
    assert any(p.endswith("toridez'") for p in sent)


def test_post_boolean_is_explicit_opt_in():
    c = _FakeClient()
    sqli.run(c, "http://127.0.0.1/", [Endpoint("http://127.0.0.1/edit", "POST", {"v"})],
             {"sqli_post_boolean": True})
    assert any(" OR " in p for p in _payloads(c))


def test_get_still_gets_boolean_probe():
    c = _FakeClient()
    sqli.run(c, "http://127.0.0.1/", [Endpoint("http://127.0.0.1/s", "GET", {"q"})], {})
    assert any(" OR " in p for p in _payloads(c))


# ---- 4. body cap + total deadline ----------------------------------------
@pytest.fixture
def odd_server():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            try:
                if self.path == "/big":
                    self.send_response(200)
                    self.end_headers()
                    for _ in range(64):
                        self.wfile.write(b"x" * 65536)        # 4 MiB, no length
                elif self.path == "/drip":
                    self.send_response(200)
                    self.end_headers()
                    for _ in range(100):                      # ~10 s, never idle
                        self.wfile.write(b"y")
                        self.wfile.flush()
                        time.sleep(0.1)
                elif self.path == "/slowhead":
                    self.wfile.write(b"HTTP/1.1 200 OK\r\n")
                    for _ in range(100):
                        self.wfile.write(b"X-A: b\r\n")
                        self.wfile.flush()
                        time.sleep(0.1)
            except OSError:
                pass

    httpd = _server(H)
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown(); httpd.server_close()


def test_body_is_capped(odd_server):
    c = LoopbackClient(rate=0, max_body=100_000)
    r = c.get(odd_server + "/big")
    assert len(r.body) == 100_000 and r.truncated


def test_default_cap_is_2mb(odd_server):
    r = LoopbackClient(rate=0).get(odd_server + "/big")
    assert len(r.body) == 2 * 1024 * 1024 and r.truncated


@pytest.mark.parametrize("path", ["/drip", "/slowhead"])
def test_total_deadline(odd_server, path):
    c = LoopbackClient(rate=0, timeout=5, deadline=0.6)
    t0 = time.monotonic()
    with pytest.raises(TransportError):
        c.get(odd_server + path)
    assert time.monotonic() - t0 < 3.0


# ---- 6. Host header ------------------------------------------------------
def test_host_header_cannot_be_overridden(proof_server):
    port = proof_server["port"]
    c = LoopbackClient(rate=0)
    c.get(f"http://127.0.0.1:{port}/", headers={"Host": "evil.example", "hOsT": "evil2"})
    c.get(f"http://localhost:{port}/")
    assert proof_server["hosts"] == [f"127.0.0.1:{port}", f"localhost:{port}"]


def test_ipv6_host_header_is_bracketed():
    g = guard.validate("http://[::1]:8080/")
    assert guard._host_header(g) == "[::1]:8080"
    assert guard._host_header(guard.validate("http://[::1]/")) == "[::1]"
    assert guard._host_header(guard.validate("https://127.0.0.1/")) == "127.0.0.1"

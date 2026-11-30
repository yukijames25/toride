"""The guard rejects non-loopback / obfuscated targets WITHOUT any network
traffic, pins the validated IP, and never follows off-loopback redirects."""
from __future__ import annotations

import socket

import pytest

from toride.attack import guard
from toride.attack.guard import GateError

ACCEPT = [
    "http://127.0.0.1:8000/",
    "http://127.0.0.1/path?q=1",
    "http://localhost:8000/",
    "http://[::1]:8000/",
    "http://127.5.6.7/",
    "https://127.0.0.1:8443/",
]

# These must all be rejected before any socket is opened. Literal/encoded cases
# need no DNS; the hostname cases are covered by test_rejects_mixed_resolution.
REJECT = [
    "http://8.8.8.8/",
    "https://93.184.216.34/",
    "http://10.0.0.1/",
    "http://192.168.1.1/",
    "http://172.16.0.1/",
    "http://169.254.169.254/",      # link-local (cloud metadata)
    "http://0.0.0.0/",
    "http://2130706433/",           # decimal
    "http://0x7f000001/",           # hex
    "http://0177.0.0.1/",           # octal
    "http://127.0.0.1@evil.example/",  # userinfo trick
    "http://user:pw@127.0.0.1/",
    "http://127.0.0.1./",           # trailing dot
    "http://[::ffff:127.0.0.1]/",   # IPv4-mapped IPv6
    "http://[::ffff:8.8.8.8]/",
    "ftp://127.0.0.1/",             # non-http scheme
    "file:///etc/passwd",
    "gopher://127.0.0.1/",
    "http://例え.テスト/",            # IDN
    "",
    "http:///nohost",
]


@pytest.mark.parametrize("url", ACCEPT)
def test_accepts_loopback(url):
    res = guard.validate(url)
    assert guard._addr_is_loopback(res.pinned_ip)


@pytest.mark.parametrize("url", REJECT)
def test_rejects_non_loopback(url):
    with pytest.raises(GateError):
        guard.validate(url)


HOSTNAMES = [
    "http://sneaky.test/",
    "http://rebind.test:8000/",
    "http://localhost.evil.example/",
    "http://127.0.0.1.nip.io/",
    "http://localtest.me/",
    "http://xn--n3h.example/",
    "http://LOCALHOST.example/",
    "http://ip6-localhost/",
    "http://[::1%25lo]/",            # zone id
    "http://127.1/",                 # short numeric form
    "http://0/",
]


@pytest.mark.parametrize("url", HOSTNAMES + REJECT)
def test_rejected_without_any_resolution(url, monkeypatch):
    """Every non-literal host is refused before the resolver is consulted."""
    def boom(*a, **k):
        raise AssertionError(f"resolver called: {a!r}")
    for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
        monkeypatch.setattr(socket, name, boom)
    with pytest.raises(GateError):
        guard.validate(url)


@pytest.mark.parametrize("url", ACCEPT)
def test_accept_needs_no_resolution(url, monkeypatch):
    def boom(*a, **k):
        raise AssertionError(f"resolver called: {a!r}")
    monkeypatch.setattr(socket, "getaddrinfo", boom)
    guard.validate(url)


def test_localhost_mapped_in_process():
    res = guard.validate("http://localhost:1234/")
    assert res.pinned_ip == "127.0.0.1"
    assert res.host == "localhost"
    assert res.port == 1234


def test_no_resolver_hook_left():
    assert not hasattr(guard, "_resolve")


def test_redirect_to_external_flagged_not_followed():
    assert guard.redirect_leaves_loopback("http://evil.example/", "http://127.0.0.1/")
    assert guard.redirect_leaves_loopback("//evil.example/", "http://127.0.0.1/")
    assert not guard.redirect_leaves_loopback("/local/path", "http://127.0.0.1/")


def test_proxy_env_ignored(monkeypatch):
    """HTTP(S)_PROXY must not cause a connection to the proxy host."""
    monkeypatch.setenv("HTTP_PROXY", "http://8.8.8.8:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://8.8.8.8:3128")
    # validate still accepts loopback and the client (tested elsewhere) connects
    # straight to the pinned IP; here we just confirm validation is unaffected.
    res = guard.validate("http://127.0.0.1:8000/")
    assert res.pinned_ip.startswith("127.")

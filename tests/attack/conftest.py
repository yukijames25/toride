"""Suite-wide safety net: fail the test if anything ever opens a socket to a
non-loopback address. Applied to every test via an autouse fixture."""
from __future__ import annotations

import ipaddress
import socket

import pytest

_real_create_connection = socket.create_connection


def _is_loopback(host) -> bool:
    try:
        addr = ipaddress.ip_address(str(host).split("%", 1)[0])
    except ValueError:
        return str(host) in ("localhost",)
    if getattr(addr, "ipv4_mapped", None) is not None:
        return False
    if isinstance(addr, ipaddress.IPv4Address):
        return addr in ipaddress.ip_network("127.0.0.0/8")
    return addr == ipaddress.IPv6Address("::1")


@pytest.fixture(autouse=True)
def _no_external_connect(monkeypatch):
    def guarded(address, *args, **kwargs):
        host = address[0]
        assert _is_loopback(host), f"BLOCKED non-loopback connect to {address!r}"
        return _real_create_connection(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", guarded)
    # Also guard raw socket.connect.
    real_connect = socket.socket.connect

    def guarded_connect(self, address):
        if isinstance(address, tuple) and address:
            assert _is_loopback(address[0]), \
                f"BLOCKED non-loopback socket.connect to {address!r}"
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)

    # No DNS either: the resolver may only be handed literal loopback IPs
    # (numeric, so no query leaves the machine).
    real_gai = socket.getaddrinfo

    def guarded_gai(host, *args, **kwargs):
        try:
            ipaddress.ip_address(str(host))
            literal = True
        except ValueError:
            literal = False
        assert literal and _is_loopback(host), \
            f"BLOCKED name resolution of {host!r}"
        return real_gai(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", guarded_gai)
    yield

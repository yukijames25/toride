from __future__ import annotations

import pytest

from toride.attack.practice_app import make_server


def test_refuses_non_loopback_bind():
    for host in ("0.0.0.0", "10.0.0.1", "example.com"):
        with pytest.raises(ValueError):
            make_server(fixed=False, port=0, host=host)


def test_binds_loopback_only():
    httpd = make_server(fixed=False, port=0)
    try:
        assert httpd.server_address[0] == "127.0.0.1"
        assert httpd.server_address[1] > 0
    finally:
        httpd.server_close()


def test_refuses_name_localhost():
    with pytest.raises(ValueError):
        make_server(fixed=False, port=0, host="localhost")

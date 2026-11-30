from __future__ import annotations

import threading

import pytest

from toride.attack import scanner
from toride.attack.practice_app import make_server

CLASSES = {
    "sqli": "ATTACK-SQLI",
    "xss": "ATTACK-XSS",
    "traversal": "ATTACK-PATH",
    "access": "ATTACK-AUTHZ",
}


def _serve(fixed):
    httpd = make_server(fixed=fixed, port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/"


@pytest.fixture
def vuln():
    httpd, url = _serve(False)
    yield url
    httpd.shutdown(); httpd.server_close()


@pytest.fixture
def fixed():
    httpd, url = _serve(True)
    yield url
    httpd.shutdown(); httpd.server_close()


def _classes_found(findings):
    found = set()
    for f in findings:
        for cls, prefix in CLASSES.items():
            if f.id.startswith(prefix):
                found.add(cls)
    return found


def test_vulnerable_app_all_four_classes(vuln):
    res = scanner.scan(vuln, login_url=vuln + "login", user="alice",
                       password="alicepw", rate=0)
    assert _classes_found(res.findings) == set(CLASSES), \
        [f.id for f in res.findings]


def test_fixed_app_zero_high_medium_of_those_classes(fixed):
    res = scanner.scan(fixed, login_url=fixed + "login", user="alice",
                       password="alicepw", rate=0)
    offenders = [f for f in res.findings
                 if f.severity in ("high", "medium")
                 and any(f.id.startswith(p) for p in CLASSES.values())]
    assert offenders == [], [f.id for f in offenders]


def test_open_redirect_reported_on_vulnerable(vuln):
    res = scanner.scan(vuln, rate=0)
    assert any(f.id.startswith("ATTACK-OPENREDIR") for f in res.findings)

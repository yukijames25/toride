from __future__ import annotations

import argparse

import pytest

from toride.attack import plugin
from toride.core.result import PluginResult


def _args(**kw):
    ns = argparse.Namespace(
        target=None, profile=None, login_url=None, user=None, password=None,
        max_requests=2000, rate=0, max_depth=2, max_pages=40,
        allow_private=None, proof_token=None, demo=False)
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def test_demo_returns_valid_results():
    results = plugin.run(_args(demo=True))
    assert isinstance(results, list) and len(results) == 2
    for r in results:
        assert isinstance(r, PluginResult)
        assert r.plugin == "attack"
    vuln, fixed = results
    assert vuln.metrics["high"] >= 4         # all four classes
    assert not vuln.ok
    assert fixed.ok                          # nothing high/medium
    assert fixed.summary == plugin.NOTHING_FOUND


def test_run_requires_target_or_demo():
    with pytest.raises(SystemExit):
        plugin.run(_args())


def test_run_rejects_non_loopback_target():
    with pytest.raises(Exception):
        plugin.run(_args(target="http://8.8.8.8/"))


def test_allow_private_requires_proof_token():
    # Without a proof token, toride must refuse and print instructions (SystemExit).
    with pytest.raises(SystemExit):
        plugin.run(_args(target="http://10.0.0.5:8000/", allow_private="10.0.0.5"))


def test_contract_attributes():
    assert plugin.NAME == "attack"
    assert isinstance(plugin.HELP, str) and plugin.HELP
    assert hasattr(plugin, "add_arguments") and hasattr(plugin, "run")
    p = argparse.ArgumentParser()
    plugin.add_arguments(p)   # must not raise

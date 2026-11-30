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


@pytest.fixture
def store(tmp_path, monkeypatch):
    from toride.attack import guard
    monkeypatch.setattr(guard, "_proof_store_dir", lambda: str(tmp_path / "proofs"))
    return tmp_path / "proofs"


def test_allow_private_requires_proof_token(store):
    # Without a proof token, toride must refuse and print instructions (SystemExit),
    # after issuing and storing a token bound to ip:port.
    with pytest.raises(SystemExit) as ei:
        plugin.run(_args(target="http://10.0.0.5:8000/", allow_private="10.0.0.5"))
    issued = (store / "10.0.0.5_8000.token").read_text()
    assert issued in str(ei.value)


def test_allow_private_rejects_user_chosen_token(store):
    from toride.attack.guard import GateError
    for tok in ("ok", "toride-" + "0" * 32):
        with pytest.raises(GateError):
            plugin.run(_args(target="http://10.0.0.5:8000/", allow_private="10.0.0.5",
                             proof_token=tok))


def test_allow_private_ip_must_match_target(store):
    with pytest.raises(SystemExit):
        plugin.run(_args(target="http://10.0.0.6:8000/", allow_private="10.0.0.5"))
    assert not store.exists()


def test_contract_attributes():
    assert plugin.NAME == "attack"
    assert isinstance(plugin.HELP, str) and plugin.HELP
    assert hasattr(plugin, "add_arguments") and hasattr(plugin, "run")
    p = argparse.ArgumentParser()
    plugin.add_arguments(p)   # must not raise

import os
import stat

import pytest

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


@pytest.fixture
def fx():
    """Path of a fixture: fx("clean", "orig")."""
    def _fx(*parts):
        path = os.path.join(FIXTURES, *parts)
        assert os.path.exists(path), path
        return path
    return _fx


@pytest.fixture
def no_tools(tmp_path, monkeypatch):
    """PATH with neither bandit nor semgrep on it (simulates a machine without them)."""
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    return empty


@pytest.fixture
def fake_tool(tmp_path, monkeypatch):
    """Put a fake executable first on PATH: fake_tool("semgrep", "#!/bin/sh\\n...")."""
    bindir = tmp_path / "fake-bin"
    bindir.mkdir()
    monkeypatch.setenv("PATH", str(bindir))

    def _make(name, script):
        path = bindir / name
        path.write_text(script)
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return path
    return _make

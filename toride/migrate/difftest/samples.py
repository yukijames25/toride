"""Load sample inputs shipped with a program (the ``--samples`` layout).

    <prog>/sample/stdin.txt            <prog>/sample/files/*
    <prog>/samples_extra/<n>/stdin.txt <prog>/samples_extra/<n>/files/*

A directory that directly contains ``stdin.txt`` and/or ``files/`` is accepted
too, as are contract-2 ``*.json`` / ``*.jsonl`` files placed in it.
"""
from __future__ import annotations

import os

from .testcase import TestCase, load_cases


def _one(d: str, case_id: str) -> TestCase | None:
    stdin_path = os.path.join(d, "stdin.txt")
    files_dir = os.path.join(d, "files")
    if not os.path.isfile(stdin_path) and not os.path.isdir(files_dir):
        return None
    stdin = b""
    if os.path.isfile(stdin_path):
        with open(stdin_path, "rb") as fh:
            stdin = fh.read()
    files: dict[str, bytes] = {}
    if os.path.isdir(files_dir):
        for root, _dirs, names in os.walk(files_dir):
            for n in sorted(names):
                path = os.path.join(root, n)
                with open(path, "rb") as fh:
                    files[os.path.relpath(path, files_dir).replace(os.sep, "/")] = fh.read()
    return TestCase(id=case_id, origin="sample", stdin=stdin, files=files)


def _natural(name: str):
    return (0, int(name)) if name.isdigit() else (1, name)


def load_samples(directory: str | os.PathLike) -> list[TestCase]:
    """All sample cases under ``directory`` (empty list when there are none)."""
    directory = os.fspath(directory)
    out: list[TestCase] = []
    if not os.path.isdir(directory):
        return out
    for d, cid in ((os.path.join(directory, "sample"), "sample-main"), (directory, "sample-root")):
        c = _one(d, cid)
        if c is not None:
            out.append(c)
    extra = os.path.join(directory, "samples_extra")
    if os.path.isdir(extra):
        for n in sorted(os.listdir(extra), key=_natural):
            c = _one(os.path.join(extra, n), f"sample-extra-{n}")
            if c is not None:
                out.append(c)
    for n in sorted(os.listdir(directory)):
        if n.endswith((".json", ".jsonl")):
            try:
                out.extend(load_cases(os.path.join(directory, n)))
            except (ValueError, KeyError, OSError):
                continue
    return out

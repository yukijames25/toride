"""Robustness: garbage stdin / input files, cobc binary vs. generated Python, per dev program.

Default: 200 seeded variants per program (2400 runs of each side).  TORIDE_SWEEP=n adds n*500.
"""
import os

import pytest

import bp_util as U

SWEEP = int(os.environ.get("TORIDE_SWEEP", "0"))
COUNT = 200 + 500 * SWEEP


@pytest.mark.parametrize("name", U.dev_programs())
def test_garbage_inputs_agree_with_cobc(name):
    exe, mod = U.build_pair("dev_" + name, os.path.join(U.DEV, name, name + ".cob"))
    bad = []
    for k, (stdin, files) in enumerate(U.garbage_cases(name, COUNT, seed=20261201)):
        exp = U.run_cobol(exe, stdin, files)
        got = U.run_python(mod, stdin, files)
        if exp != got:
            bad.append(k)
    assert not bad, "%s: %d of %d garbage inputs disagree (cases %s)" % (name, len(bad), COUNT, bad[:10])


def test_ctrl_c_byte_in_accept_ends_the_run_like_cobc():
    """A 0x03 byte read by ACCEPT: libcob raises SIGINT -> exit code 2, earlier output kept."""
    name = "BANKBAT"
    exe, mod = U.build_pair("dev_" + name, os.path.join(U.DEV, name, name + ".cob"))
    stdin, files = U.case_inputs(U.dev_cases(name)[0])
    lines = stdin.split(b"\n")
    for at in (0, 1, 3):
        mutated = list(lines)
        mutated[at] = mutated[at][:2] + b"\x03" + mutated[at][2:]
        data = b"\n".join(mutated)
        exp = U.run_cobol(exe, data, files)
        assert exp[1] == 2
        assert U.run_python(mod, data, files) == exp

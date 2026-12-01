"""Shared helpers for the COBOL front-end tests (uniquely named on purpose:
the tests directories are not packages)."""
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "samples")
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))


def sample(name):
    return os.path.join(SAMPLES, name)


def need_cobc():
    exe = shutil.which("cobc")
    if not exe:
        pytest.skip("cobc (GnuCOBOL) is not installed")
    return exe


def compile_cobol(src, out):
    return subprocess.run([need_cobc(), "-x", "-o", out, src],
                          capture_output=True, text=True)


def wrap(body, data=""):
    """Minimal program around procedure-division ``body`` lines (already indented)."""
    return ("       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. T.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            + data +
            "       PROCEDURE DIVISION.\n"
            + body)

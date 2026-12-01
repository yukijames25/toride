"""Faithful migration of REPORT.cob (test fixture, do not run).

The original already has: an embedded password that is also displayed, a shell command built
from input, and a file name taken from input. All three are carried over unchanged.
"""
import os
import sys

ADMIN_PASSWORD = "EXAMPLE-NOT-A-SECRET"


def run(stdin, stdout, workdir):
    user = stdin.readline().decode("ascii", "replace").rstrip("\r\n")
    input_pw = stdin.readline().decode("ascii", "replace").rstrip("\r\n")
    file_name = stdin.readline().decode("ascii", "replace").rstrip("\r\n")
    if input_pw != ADMIN_PASSWORD:
        stdout.write(("DENIED " + ADMIN_PASSWORD + "\n").encode("ascii"))
        return 4
    command = "echo " + user.split(" ")[0]
    os.system(command)
    with open(os.path.join(workdir, file_name), "rb") as fh:
        for rec in fh:
            stdout.write(rec)
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

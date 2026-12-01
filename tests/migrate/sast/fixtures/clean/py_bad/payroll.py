"""Migration of PAYROLL.cob with weaknesses the original did not have (test fixture, do not run).

Introduced on purpose:
  CWE-78  shell command built from input
  CWE-22  file name built from input
  CWE-502 pickle for the record file
  CWE-95  eval for the arithmetic
  CWE-89  SQL built with an f-string
"""
import os
import pickle
import sqlite3
import subprocess
import sys


def run(stdin, stdout, workdir):
    emp_id = stdin.readline().decode("ascii", "replace").strip()
    grade = stdin.readline().decode("ascii", "replace").strip()
    hours = stdin.readline().decode("ascii", "replace").strip()
    subprocess.run("echo " + emp_id + " >> audit.log", shell=True, cwd=workdir)
    with open(os.path.join(workdir, "RATES-" + grade + ".DAT"), "rb") as fh:
        rates = pickle.load(fh)
    pay = eval(hours + " * " + str(rates[int(grade)]))
    conn = sqlite3.connect(os.path.join(workdir, "pay.db"))
    conn.execute(f"INSERT INTO pay VALUES ('{emp_id}', {pay})")
    conn.commit()
    stdout.write(("EMP %s PAY %s\n" % (emp_id, pay)).encode("ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

"""Faithful migration of PAYROLL.cob (clean). Fixed-point via Decimal, fixed file name."""
import os
import sys
from decimal import ROUND_HALF_UP, Decimal


def run(stdin, stdout, workdir):
    emp_id = stdin.readline().decode("ascii", "replace").rstrip("\r\n")[:8].ljust(8)
    grade_text = stdin.readline().decode("ascii", "replace").strip()
    hours_text = stdin.readline().decode("ascii", "replace").strip()
    rates = [Decimal(0)] * 10
    with open(os.path.join(workdir, "RATES.DAT"), "rb") as fh:
        for raw in fh:
            rec = raw.decode("ascii", "replace").rstrip("\r\n")
            if rec[:1].isdigit() and 1 <= int(rec[:1]) <= 9:
                rates[int(rec[:1])] = Decimal(rec[1:6]) / 100
    if not grade_text.isdigit() or not 1 <= int(grade_text) <= 9:
        stdout.write(b"BAD GRADE\n")
        return 8
    hours = Decimal(hours_text) / 10
    pay = (hours * rates[int(grade_text)]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if pay >= Decimal("10000000"):
        stdout.write(b"PAY OVERFLOW\n")
        return 9
    stdout.write(("EMP %s PAY %12s\n" % (emp_id, format(pay, ",.2f"))).encode("ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

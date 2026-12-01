#!/usr/bin/env python3
"""PAYROLL - weekly payroll register (translated from COBOL)."""
import os
import sys


def _accept(stdin, size):
    """ACCEPT into an alphanumeric group item of the given size."""
    line = stdin.readline(8191)
    if not line:
        return b" " * size
    if line.endswith(b"\n"):
        line = line[:-1]
    return line[:size].ljust(size, b" ")


def _is_numeric(b):
    if len(b) == 0:
        return False
    for c in b:
        if c < 0x30 or c > 0x39:
            return False
    return True


def _round_div(n, d):
    """n / d rounded half away from zero (d > 0)."""
    if n >= 0:
        return (2 * n + d) // (2 * d)
    return -((-2 * n + d) // (2 * d))


def _trunc_div(n, d):
    """n / d truncated toward zero (d > 0)."""
    if n >= 0:
        return n // d
    return -((-n) // d)


def _edit(pic, value):
    """MOVE numeric value (integer scaled to the picture's decimals) to a
    numeric-edited picture."""
    neg = value < 0
    mag = -value if neg else value
    suffix = ""
    body = pic
    if body.endswith("CR") or body.endswith("DB"):
        suffix = body[-2:] if neg else "  "
        body = body[:-2]
    elif len(body) > 1 and body[-1] in "+-" and body[-2] not in "+-":
        if body[-1] == "+":
            suffix = "-" if neg else "+"
        else:
            suffix = "-" if neg else " "
        body = body[:-1]
    flt = ""
    for c in "+-$":
        if body.count(c) > 1:
            flt = c
    fill = "*" if "*" in body else " "
    ndig = 0
    seen_flt = False
    for c in body:
        if c in "9Z*":
            ndig += 1
        elif flt and c == flt:
            if seen_flt:
                ndig += 1
            else:
                seen_flt = True
    mag %= 10 ** ndig
    digits = str(mag).rjust(ndig, "0")
    out = []
    di = 0
    suppress = True
    first_sig = -1
    seen_flt = False
    for i, c in enumerate(body):
        if flt and c == flt and not seen_flt:
            seen_flt = True
            out.append(" ")
        elif c == "9" or c == "Z" or c == "*" or (flt and c == flt):
            d = digits[di]
            di += 1
            if suppress and (c == "9" or d != "0"):
                suppress = False
                first_sig = i
            out.append(fill if suppress else d)
        elif c == ",":
            out.append(fill if suppress else ",")
        elif c == ".":
            if suppress:
                suppress = False
                first_sig = i
            out.append(".")
        elif c in "+-":
            out.append("-" if neg else ("+" if c == "+" else " "))
        else:
            out.append(c)
    if flt:
        if first_sig < 0:
            first_sig = len(body)
        if flt == "$":
            sym = "$"
        elif flt == "+":
            sym = "-" if neg else "+"
        else:
            sym = "-" if neg else " "
        out[first_sig - 1] = sym
    return ("".join(out) + suffix).encode("ascii")


def run(stdin, stdout, workdir):
    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    rc = 0
    line_count = 0
    paid_count = 0
    err_count = 0
    tot_gross = 0      # 9(6)V99 in cents
    tot_net = 0        # S9(7)V99 in cents

    def read_line():
        line = _accept(stdin, 40)
        eof = (line == b" " * 40) or (line[0:3] == b"END")
        return line, eof

    display(b"PAYROLL REGISTER")
    line, eof = read_line()
    while not (eof or line_count >= 50):
        line_count += 1

        in_id = line[0:5]
        in_type = line[5:6]
        hours_x = line[6:10]
        rate_x = line[10:16]
        dep_x = line[16:17]
        in_union = line[17:18]

        # ---- 2000-VALIDATE ----
        rec_ok = True
        if in_type not in (b"H", b"S", b"P"):
            display(in_id, b" ERROR: BAD TYPE [", in_type, b"]")
            rec_ok = False
        hours = 0
        rate = 0
        if not _is_numeric(hours_x) or not _is_numeric(rate_x):
            display(in_id, b" ERROR: HOURS/RATE NOT NUMERIC")
            rec_ok = False
        else:
            hours = int(hours_x)   # tenths of an hour
            rate = int(rate_x)     # cents
            if hours > 1680:
                display(in_id, b" ERROR: HOURS OVER 168")
                rec_ok = False
            if rate == 0:
                display(in_id, b" ERROR: ZERO RATE")
                rec_ok = False
        if dep_x == b" ":
            dep_x = b"0"
        if not _is_numeric(dep_x):
            display(in_id, b" ERROR: BAD DEPENDENTS")
            rec_ok = False
        if in_union not in (b"Y", b"N", b" "):
            display(in_id, b" ERROR: BAD UNION FLAG")
            rec_ok = False

        gross = 0
        ot_pct = 0
        if rec_ok:
            # ---- 3000-CALC-GROSS ----
            reg = 0
            ot1 = 0
            ot2 = 0
            ot_pct = 0
            if in_type == b"S":
                reg = 400
            elif in_type == b"P":
                if hours > 300:
                    display(in_id, b" WARNING: PART-TIME CAPPED AT 30")
                    reg = 300
                else:
                    reg = hours
            elif hours > 600:
                reg = 400
                ot1 = 200
                ot2 = hours - 600
            elif hours > 400:
                reg = 400
                ot1 = hours - 400
            else:
                reg = hours
            # value in units of 1/10000:
            #   reg/10 * rate/100            -> reg*rate*10   / 10000
            #   ot1/10 * rate/100 * 1.5      -> ot1*rate*15   / 10000
            #   ot2/10 * rate/100 * 2        -> ot2*rate*20   / 10000
            num = reg * rate * 10 + ot1 * rate * 15 + ot2 * rate * 20
            g = _round_div(num, 100)      # cents
            if g > 9999999:
                display(in_id, b" ERROR: GROSS PAY OVERFLOW")
                rec_ok = False
            else:
                gross = g
            if rec_ok and in_type == b"H" and hours > 0:
                ot_pct = ((ot1 + ot2) * 100) // hours
                ot_pct %= 1000

        if rec_ok:
            # ---- 4000-DEDUCTIONS ----
            dep = int(dep_x)
            if 0 <= gross <= 49999:
                tax_pct = 0
            elif 50000 <= gross <= 149999 and 0 <= dep <= 2:
                tax_pct = 100
            elif 50000 <= gross <= 149999 and 3 <= dep <= 9:
                tax_pct = 75
            elif 150000 <= gross <= 399999 and dep == 0:
                tax_pct = 200
            elif 150000 <= gross <= 399999 and 1 <= dep <= 4:
                tax_pct = 175
            elif 150000 <= gross <= 399999:
                tax_pct = 150
            else:
                tax_pct = 300
            # tax_pct is in tenths of a percent
            tax = (gross * tax_pct) // 1000
            pension = _round_div(gross * 915, 10000)
            if in_union == b"Y":
                dues = 1250
            else:
                dues = 0
            net = gross - tax - pension - dues
            paid_count = (paid_count + 1) % 1000
            tot_gross = (tot_gross + gross) % (10 ** 8)
            tot_net = tot_net + net

            # ---- 5000-PRINT-LINE ----
            display(in_id, b" ", in_type, b" GROSS ",
                    _edit("ZZ,ZZ9.99", gross),
                    b" TAX ", _edit("ZZ,ZZ9.99", tax),
                    b" PEN ", _edit("Z,ZZ9.99", pension),
                    b" NET ", _edit("---,--9.99", net),
                    b" OT% ", b"%03d" % ot_pct)
            if net < 0:
                a = -net
                display(in_id, b" WARNING: NEGATIVE NET PAY ",
                        b"-%05d.%02d" % ((a // 100) % 100000, a % 100))
        else:
            err_count = (err_count + 1) % 1000

        line, eof = read_line()

    # ---- 9000-TOTALS ----
    display(b"EMPLOYEES PAID: ", b"%03d" % paid_count,
            b"  REJECTED: ", b"%03d" % err_count)
    display(b"TOTAL GROSS: ", _edit("$$$$,$$9.99", tot_gross))
    display(b"TOTAL NET:   ", _edit("Z,ZZZ,ZZ9.99-", tot_net))
    if err_count > 0:
        rc = 4
    try:
        stdout.flush()
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

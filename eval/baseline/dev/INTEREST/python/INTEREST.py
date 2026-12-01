#!/usr/bin/env python3
"""INTEREST - simple and compound interest calculator (translated from COBOL)."""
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


_MAX11 = 10 ** 11 - 1     # 9(9)V99 in cents


def run(stdin, stdout, workdir):
    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    state = {"req": 0, "err": 0}

    def read_line():
        line = _accept(stdin, 30)
        eof = (line == b" " * 30) or (line[0:3] == b"END")
        return line, eof

    def req_no():
        return b"%03d" % state["req"]

    def extras(earned, rate):
        # 5000-EXTRAS
        legacy = earned % (10 ** 7)
        display(b"  LEGACY INTEREST FIELD ",
                b"%05d.%02d" % (legacy // 100, legacy % 100))
        if rate == 0:
            display(b"  RULE OF 72: NOT APPLICABLE")
        else:
            dbl = 72000 // rate
            if dbl > 999:
                dbl = 999
            display(b"  RULE OF 72 YEARS TO DOUBLE: ", b"%03d" % dbl)

    def process(line):
        in_kind = line[0:1]
        prin_x = line[1:10]
        rate_x = line[10:15]
        years_x = line[15:17]
        in_freq = line[17:18]

        if (not _is_numeric(prin_x) or not _is_numeric(rate_x)
                or not _is_numeric(years_x)):
            display(b"REQ ", req_no(), b": NON-NUMERIC INPUT")
            state["err"] = (state["err"] + 1) % 1000
            return
        prin = int(prin_x)     # cents
        rate = int(rate_x)     # thousandths of a percent
        years = int(years_x)
        if years < 1 or years > 50:
            display(b"REQ ", req_no(), b": YEARS MUST BE 01-50")
            state["err"] = (state["err"] + 1) % 1000
            return

        if in_kind == b"S":
            # 3000-SIMPLE
            ed_rate = _edit("Z9.999", rate)
            num = prin * rate * years
            int_r = _round_div(num, 100000) % (10 ** 11)
            int_t = (num // 100000) % (10 ** 11)
            display(b"REQ ", req_no(), b": SIMPLE ", ed_rate, b"% ",
                    years_x, b"Y")
            display(b"  INTEREST ROUNDED  ", _edit("ZZZ,ZZZ,ZZ9.99", int_r))
            display(b"  INTEREST TRUNCATED", _edit("ZZZ,ZZZ,ZZ9.99", int_t))
            extras(int_r, rate)
        elif in_kind == b"C":
            # 4000-COMPOUND
            if in_freq == b"A" or in_freq == b" ":
                per = 1
            elif in_freq == b"S":
                per = 2
            elif in_freq == b"Q":
                per = 4
            elif in_freq == b"M":
                per = 12
            else:
                display(b"REQ ", req_no(), b": BAD FREQUENCY, ANNUAL ASSUMED")
                per = 1
            periods = (years * per) % 1000
            # period rate, truncated to 6 decimals (scaled by 10**6)
            period_rate = ((rate * 10) // per) % (10 ** 7)
            bal_r = prin
            bal_t = prin
            overflowed = False
            p = 1
            while not (p > periods or overflowed):
                int_r = _round_div(bal_r * rate, 100000 * per) % (10 ** 11)
                int_t = ((bal_t * period_rate) // (10 ** 6)) % (10 ** 11)
                if bal_t + int_t > _MAX11:
                    overflowed = True
                else:
                    bal_t = bal_t + int_t
                if bal_r + int_r > _MAX11:
                    overflowed = True
                else:
                    bal_r = bal_r + int_r
                p += 1
            display(b"REQ ", req_no(), b": COMPOUND ", _edit("Z9.999", rate),
                    b"% ", years_x, b"Y PERIODS ", b"%03d" % periods)
            if overflowed:
                p -= 1
                display(b"  BALANCE OVERFLOW IN PERIOD ", b"%03d" % (p % 1000))
                state["err"] = (state["err"] + 1) % 1000
            else:
                diff = bal_r - bal_t
                display(b"  BALANCE ROUNDED   ",
                        _edit("ZZZ,ZZZ,ZZ9.99", bal_r))
                display(b"  BALANCE TRUNCATED ",
                        _edit("ZZZ,ZZZ,ZZ9.99", bal_t))
                display(b"  DIFFERENCE        ", _edit("+++,++9.99", diff))
                earned = abs(bal_r - prin) % (10 ** 11)
                extras(earned, rate)
        else:
            display(b"REQ ", req_no(), b": UNKNOWN KIND [", in_kind, b"]")
            state["err"] = (state["err"] + 1) % 1000

    line, eof = read_line()
    while not (eof or state["req"] >= 20):
        state["req"] += 1
        process(line)
        line, eof = read_line()

    display(b"REQUESTS: ", b"%03d" % state["req"],
            b" ERRORS: ", b"%03d" % state["err"])
    rc = 0
    if state["err"] > 0:
        rc = 4
    try:
        stdout.flush()
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

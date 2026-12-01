#!/usr/bin/env python3
"""BANKBAT - bank account batch (translated from COBOL)."""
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


_MAXB = 999999999      # S9(7)V99 in cents
_M9 = 10 ** 9


def _signed_bal(v):
    """DISPLAY of PIC S9(7)V99 SIGN LEADING SEPARATE."""
    a = -v if v < 0 else v
    a %= _M9
    return (b"-" if v < 0 else b"+") + (b"%07d.%02d" % (a // 100, a % 100))


def _unsigned_amt(v):
    """DISPLAY of PIC 9(7)V99."""
    return b"%07d.%02d" % (v // 100, v % 100)


def run(stdin, stdout, workdir):
    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    def finish(code):
        try:
            stdout.flush()
        except Exception:
            pass
        return code

    header = _accept(stdin, 30)
    hd_account = header[0:8]
    hd_sign = header[8:9]
    hd_bal_x = header[9:18]
    hd_limit_x = header[18:23]
    if (not _is_numeric(hd_bal_x) or not _is_numeric(hd_limit_x)
            or hd_sign not in (b"+", b"-")
            or hd_account == b" " * 8):
        display(b"INVALID HEADER RECORD")
        return finish(8)

    balance = int(hd_bal_x)
    if hd_sign == b"-":
        balance = -balance
    limit = int(hd_limit_x)
    display(b"ACCOUNT ", hd_account, b" OPENING ", _signed_bal(balance),
            b" LIMIT ", b"%05d" % limit)

    tran_no = 0
    rejects = 0
    od_count = 0
    tot_dep = 0
    tot_wd = 0

    def read_tran():
        line = _accept(stdin, 20)
        eof = (line == b" " * 20) or (line[0:3] == b"END")
        return line, eof

    line, eof = read_tran()
    while not (eof or tran_no >= 100):
        # ---- 2000-TRAN THRU 2999-TRAN-EXIT ----
        tran_no += 1
        tno = b"%03d" % (tran_no % 1000)
        result = b"OK"
        tx_code = line[0:1]
        tx_amt_x = line[1:10]
        do_log = False

        if not _is_numeric(tx_amt_x):
            display(tno, b" ", tx_code, b" REJECTED: AMOUNT [", tx_amt_x,
                    b"] NOT NUMERIC")
            rejects += 1
        else:
            amt = int(tx_amt_x)     # cents
            if tx_code == b"D":
                # 2100-DEPOSIT
                if abs(balance + amt) > _MAXB:
                    display(tno, b" D REJECTED: BALANCE OVERFLOW")
                    rejects += 1
                else:
                    balance = balance + amt
                    tot_dep = (tot_dep + amt) % _M9
                    do_log = True
            elif tx_code == b"I":
                # 2200-INTEREST
                if amt > 2000:
                    display(tno, b" I REJECTED: RATE OVER 20 PERCENT")
                    rejects += 1
                else:
                    if balance < 0:
                        interest = _trunc_div(balance * amt * 2, 10000)
                        result = b"OD INTEREST"
                    else:
                        interest = _round_div(balance * amt, 10000)
                    if abs(balance + interest) > _MAXB:
                        display(tno, b" I REJECTED: BALANCE OVERFLOW")
                        rejects += 1
                    else:
                        balance = balance + interest
                        do_log = True
            elif tx_code == b"F":
                if abs(balance - amt) > _MAXB:
                    result = b"FEE WAIVED"
                else:
                    balance = balance - amt
                do_log = True
            elif tx_code == b"W":
                # 2300-WITHDRAW
                test = balance - amt
                if test < 0 - limit * 100:
                    rejects += 1
                    result = b"NSF FEE 5.00"
                    if abs(balance - 500) > _MAXB:
                        result = b"NSF NO FEE"
                    else:
                        balance = balance - 500
                else:
                    balance = test
                    tot_wd = (tot_wd + amt) % _M9
                    if balance < 0:
                        od_count += 1
                        result = b"OVERDRAWN"
                do_log = True
            else:
                display(tno, b" ", tx_code, b" REJECTED: UNKNOWN CODE")
                rejects += 1

            if do_log:
                # 2900-LOG
                display(tno, b" ", tx_code, b" ",
                        _edit("Z,ZZZ,ZZ9.99", amt),
                        b" BAL ", _signed_bal(balance), b" ",
                        _edit("Z,ZZZ,ZZ9.99CR", balance), b" ",
                        result.ljust(12, b" "))

        line, eof = read_tran()

    # ---- 3000-SUMMARY ----
    display(b"CLOSING BALANCE ", _edit("$$,$$$,$$9.99DB", balance),
            b" (", _edit("+9999999.99", balance), b")")
    display(b"DEPOSITS ", _unsigned_amt(tot_dep),
            b" WITHDRAWALS ", _unsigned_amt(tot_wd))
    display(b"TRANSACTIONS ", b"%03d" % (tran_no % 1000),
            b" REJECTED ", b"%03d" % (rejects % 1000),
            b" OVERDRAFTS ", b"%03d" % (od_count % 1000))
    if rejects % 1000 > 0:
        rc = 4
    elif balance < 0:
        rc = 1
    else:
        rc = 0
    return finish(rc)


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

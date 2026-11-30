#!/usr/bin/env python3
"""INVOICE - invoice with consumption tax (translated from COBOL)."""
import os
import sys


def _accept(stdin, size):
    """ACCEPT into an alphanumeric item of the given size."""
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


def _read_line_sequential(path, size):
    """Return (status, records) for a LINE SEQUENTIAL input file."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return b"35", []
    except OSError:
        return b"37", []
    segs = data.split(b"\n")
    last = segs.pop()
    records = []
    for s in segs:
        s = s.replace(b"\r", b"")
        records.append(s[:size].ljust(size, b" "))
    last = last.replace(b"\r", b"")
    if len(last) > 0:
        records.append(last[:size].ljust(size, b" "))
    return b"00", records


_M9 = 10 ** 9


def run(stdin, stdout, workdir):
    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    def finish(code):
        try:
            stdout.flush()
        except Exception:
            pass
        return code

    options = bytearray(_accept(stdin, 10))
    if options[0:1] == b" ":
        options[0:1] = b"L"
    if options[1:2] == b" ":
        options[1:2] = b"D"
    options = bytes(options)
    basis = options[0:1]
    method = options[1:2]
    if basis not in (b"L", b"T") or method not in (b"D", b"R", b"U"):
        display(b"INVALID OPTIONS [", options, b"]")
        return finish(8)

    status, records = _read_line_sequential(
        os.path.join(workdir, "ITEMS.DAT"), 32)
    if status != b"00":
        display(b"CANNOT OPEN ITEMS.DAT STATUS ", status)
        return finish(8)

    try:
        inv = open(os.path.join(workdir, "INVOICE.OUT"), "wb")
    except OSError:
        inv = None

    def write_rec(data):
        if inv is None:
            return
        rec = data[:60].ljust(60, b" ")
        rec = rec.rstrip(b" ")
        inv.write(rec + b"\n")

    cl_rate = [0, 10, 8, 0]
    cl_base = [0, 0, 0, 0]
    cl_line_tax = [0, 0, 0, 0]
    cl_tot_tax = [0, 0, 0, 0]

    line_no = 0
    rejects = 0
    subtotal = 0
    total_overflow = False

    def calc_tax(base, rate):
        # 4000-CALC-TAX
        if method == b"R":
            tax = _round_div(base * rate, 100)
        elif method == b"D":
            tax = (base * rate) // 100
        else:
            prod = (base * rate) % (10 ** 11)
            tax = prod // 100
            rem = prod % 100
            if rem > 0:
                tax = tax + 1
        return tax % _M9

    for rec in records:
        line_no = (line_no + 1) % 10000
        it_code = rec[0:6]
        it_name = rec[6:22]
        qty_x = rec[22:25]
        price_x = rec[25:31]
        it_class = rec[31:32]

        # 2000-PROCESS-ITEM
        if it_class == b"S":
            c = 1
        elif it_class == b"R":
            c = 2
        elif it_class == b"E":
            c = 3
        else:
            c = 0
        if not _is_numeric(qty_x) or not _is_numeric(price_x):
            display(b"LINE ", b"%04d" % line_no, b" REJECTED: NOT NUMERIC")
            rejects = (rejects + 1) % 10000
            continue
        if c == 0:
            display(b"LINE ", b"%04d" % line_no, b" REJECTED: TAX CLASS [",
                    it_class, b"]")
            rejects = (rejects + 1) % 10000
            continue
        qty = int(qty_x)
        price = int(price_x)
        if qty == 0:
            display(b"LINE ", b"%04d" % line_no, b" SKIPPED: ZERO QTY")
            continue

        # 3000-ADD-ITEM
        amount = (qty * price) % _M9
        tax = calc_tax(amount, cl_rate[c])
        if subtotal + amount > _M9 - 1:
            display(b"LINE ", b"%04d" % line_no, b" SUBTOTAL OVERFLOW")
            total_overflow = True
        else:
            subtotal = subtotal + amount
            cl_base[c] = (cl_base[c] + amount) % _M9
            cl_line_tax[c] = (cl_line_tax[c] + tax) % _M9
        detail = (it_code + b" " + it_name[0:12] + b" "
                  + _edit("ZZ9", qty) + b" "
                  + _edit("ZZZ,ZZZ,ZZ9", amount) + b" "
                  + _edit("ZZ,ZZZ,ZZ9", tax) + b" "
                  + it_class)
        write_rec(detail)

    # 5000-TOTALS
    display(b"INVOICE BASIS ", basis, b" METHOD ", method,
            b" LINES ", b"%04d" % line_no, b" REJECTED ", b"%04d" % rejects)
    sum_line_tax = 0
    sum_tot_tax = 0
    for c in (1, 2, 3):
        tax = calc_tax(cl_base[c], cl_rate[c])
        cl_tot_tax[c] = tax
        sum_tot_tax = (sum_tot_tax + tax) % _M9
        sum_line_tax = (sum_line_tax + cl_line_tax[c]) % _M9
        display(b"RATE ", b"%02d" % cl_rate[c], b"% BASE ",
                _edit("ZZZ,ZZZ,ZZ9", cl_base[c]),
                b" TAX BY LINE ", _edit("ZZZ,ZZZ,ZZ9", cl_line_tax[c]),
                b" BY TOTAL ", _edit("ZZZ,ZZZ,ZZ9", cl_tot_tax[c]))
    tax_diff = sum_line_tax - sum_tot_tax
    display(b"LINE BASIS MINUS TOTAL BASIS: ", _edit("----,--9", tax_diff))
    if basis == b"L":
        tax_due = sum_line_tax
    else:
        tax_due = sum_tot_tax
    grand = (subtotal + tax_due) % (10 ** 10)

    pic_tot = "**,***,***,**9"
    write_rec(b"SUBTOTAL".ljust(22, b" ") + _edit(pic_tot, subtotal))
    write_rec(b"CONSUMPTION TAX".ljust(22, b" ") + _edit(pic_tot, tax_due))
    ot_amount = _edit(pic_tot, grand)
    write_rec(b"TOTAL DUE (YEN)".ljust(22, b" ") + ot_amount)
    display(b"TOTAL DUE ", ot_amount)

    if inv is not None:
        inv.close()

    rc = 0
    if total_overflow:
        rc = 12
    elif rejects > 0:
        rc = 4
    return finish(rc)


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

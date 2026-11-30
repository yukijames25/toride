import os
import sys


def _read_line_seq(data, recsize):
    """Split LINE SEQUENTIAL file data into fixed-size, space-padded
    records (GnuCOBOL: CR ignored, over-long lines truncated)."""
    recs = []
    buf = bytearray()
    for c in data:
        if c == 13:
            continue
        if c == 10:
            recs.append(bytes(buf).ljust(recsize, b" "))
            buf = bytearray()
            continue
        if len(buf) < recsize:
            buf.append(c)
    if len(buf) > 0:
        recs.append(bytes(buf).ljust(recsize, b" "))
    return recs


def _edit(pic, val, scale):
    """Numeric edited MOVE. pic is fully expanded; val is a scaled int."""
    src_neg = val < 0
    mag = abs(val)
    fl = None
    for c in "$+-":
        if pic.count(c) > 1:
            fl = c
            break
    body = pic
    tail_sym = None
    if body.endswith("CR") or body.endswith("DB"):
        tail_sym = body[-2:]
        body = body[:-2]
    nint = 0
    ndec = 0
    seen_point = False
    first_fl = True
    for c in body:
        if c == ".":
            seen_point = True
            continue
        isd = c in "9Z*"
        if fl is not None and c == fl:
            if first_fl:
                first_fl = False
            else:
                isd = True
        if isd:
            if seen_point:
                ndec += 1
            else:
                nint += 1
    if ndec >= scale:
        mag *= 10 ** (ndec - scale)
    else:
        mag //= 10 ** (scale - ndec)
    mag %= 10 ** (nint + ndec)
    neg = src_neg and mag != 0
    digs = str(mag).zfill(nint + ndec)
    fill = "*" if "*" in body else " "
    out = []
    di = 0
    suppress = True
    first_fl = True
    last_sup = -1
    for c in body:
        if c == "9":
            out.append(digs[di])
            di += 1
            suppress = False
        elif c == "Z" or c == "*":
            dg = digs[di]
            di += 1
            if suppress and dg == "0":
                out.append(fill)
            else:
                suppress = False
                out.append(dg)
        elif fl is not None and c == fl:
            if first_fl:
                first_fl = False
                out.append(" ")
                last_sup = len(out) - 1
            else:
                dg = digs[di]
                di += 1
                if suppress and dg == "0":
                    out.append(" ")
                    last_sup = len(out) - 1
                else:
                    suppress = False
                    out.append(dg)
        elif c == ",":
            if suppress:
                out.append(fill)
                if fl is not None:
                    last_sup = len(out) - 1
            else:
                out.append(",")
        elif c == ".":
            suppress = False
            out.append(".")
        elif c == "+":
            out.append("-" if neg else "+")
        elif c == "-":
            out.append("-" if neg else " ")
        else:
            out.append(c)
    if fl is not None and last_sup >= 0:
        if fl == "$":
            sym = "$"
        elif fl == "+":
            sym = "-" if neg else "+"
        else:
            sym = "-" if neg else " "
        out[last_sup] = sym
    if tail_sym is not None:
        out.append(tail_sym if neg else "  ")
    return "".join(out).encode("ascii")


def _num(v, digits):
    """Unsigned numeric field as displayed (digits only)."""
    return str(abs(v) % (10 ** digits)).zfill(digits).encode("ascii")


def _numv(v, idig, ddig):
    """Unsigned numeric field with implied decimal point as DISPLAYed
    (GnuCOBOL prints the decimal point)."""
    s = str(abs(v) % (10 ** (idig + ddig))).zfill(idig + ddig)
    return (s[:idig] + "." + s[idig:]).encode("ascii")


def _wrap_signed(v, digits):
    """Store into a signed field without SIZE ERROR (high-order
    truncation, sign kept)."""
    m = abs(v) % (10 ** digits)
    return -m if v < 0 else m


def run(stdin, stdout, workdir):
    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    def finish(rc):
        try:
            stdout.flush()
        except Exception:
            pass
        return rc

    sales_path = os.path.join(workdir, "SALES.DAT")
    status = b"00"
    data = b""
    try:
        if os.path.isdir(sales_path):
            status = b"37"
        else:
            with open(sales_path, "rb") as f:
                data = f.read()
    except FileNotFoundError:
        status = b"35"
    except PermissionError:
        status = b"37"
    except OSError:
        status = b"30"
    if status != b"00":
        display(b"CANNOT OPEN SALES.DAT STATUS ", status)
        return finish(8)

    records = _read_line_seq(data, 18)

    try:
        report = open(os.path.join(workdir, "REPORT.OUT"), "wb")
    except OSError:
        report = None

    def write_report(rec):
        if report is not None:
            rec = rec[:60]
            report.write(rec.rstrip(b" ") + b"\n")

    st = {
        "first": True,
        "overflow": False,
        "prev_region": b"  ",
        "rec_no": 0,
        "rejects": 0,
        "seq_errors": 0,
        "region_count": 0,
        "region_total": 0,   # S9(6)V99, cents
        "grand_total": 0,    # S9(7)V99, cents
        "comm_total": 0,     # 9(7)V99, cents
    }

    def region_break():
        """3000-REGION-BREAK THRU 3099-EXIT"""
        label = (b"REGION " + st["prev_region"]).ljust(12, b" ")
        tl = (label
              + _edit("$$$$,$$9.99CR", st["region_total"], 2)
              + b"  "
              + _edit("ZZ9", st["region_count"], 0)
              + b" ITEMS")
        write_report(tl)
        if st["region_total"] < 0:
            display(b"REGION ", st["prev_region"], b" NET NEGATIVE ",
                    b"-", _numv(st["region_total"], 6, 2))
        st["region_total"] = 0
        st["region_count"] = 0

    def record(rec):
        """2000-RECORD THRU 2999-EXIT"""
        st["rec_no"] = (st["rec_no"] + 1) % 10000
        no = _num(st["rec_no"], 4)
        region = rec[0:2]
        rep = rec[2:8]
        amt_x = bytearray(rec[8:17])
        typ = rec[17:18]

        if amt_x[0:1] == b" ":
            amt_x[0:1] = b"+"
        k = 1
        while k < 9 and amt_x[k] == 32:
            amt_x[k] = 48
            k += 1
        amt_x = bytes(amt_x)

        if (not amt_x[1:9].isdigit()) or not (amt_x[0:1] in (b"+", b"-")):
            display(b"RECORD ", no, b" REJECTED: BAD AMOUNT [", amt_x, b"]")
            st["rejects"] = (st["rejects"] + 1) % 10000
            return
        type_sale = typ == b"S"
        type_return = typ == b"R"
        if (not (type_sale or type_return)) or region == b"  ":
            display(b"RECORD ", no, b" REJECTED: BAD TYPE/REGION")
            st["rejects"] = (st["rejects"] + 1) % 10000
            return
        if st["first"]:
            st["first"] = False
            st["prev_region"] = region
        if region != st["prev_region"]:
            if region < st["prev_region"]:
                display(b"RECORD ", no, b" REGION ", region,
                        b" OUT OF SEQUENCE AFTER ", st["prev_region"])
                st["seq_errors"] = (st["seq_errors"] + 1) % 10000
            region_break()
            st["prev_region"] = region

        amount = int(amt_x[1:9])
        if amt_x[0:1] == b"-":
            amount = -amount

        if type_return:
            dl_type = b"RETURN"
            if amount > 0:
                amount = -amount
        else:
            dl_type = b"SALE  "

        # commission, ROUNDED to cents (amount is positive in these arms)
        if amount <= 0:
            commission = 0
        elif amount < 100000:
            commission = (2 * (amount * 2) + 100) // 200
        elif amount < 1000000:
            commission = (2 * (amount * 35) + 1000) // 2000
        else:
            commission = (2 * (amount * 5) + 100) // 200
        commission %= 10 ** 7

        st["region_count"] = (st["region_count"] + 1) % 1000
        st["region_total"] = _wrap_signed(st["region_total"] + amount, 8)
        st["comm_total"] = (st["comm_total"] + commission) % (10 ** 9)
        new_grand = st["grand_total"] + amount
        if abs(new_grand) >= 10 ** 9:
            display(b"RECORD ", no, b" GRAND TOTAL OVERFLOW")
            st["overflow"] = True
        else:
            st["grand_total"] = new_grand

        dl = (region + b"  " + rep + b"  "
              + _edit("ZZZ,ZZ9.99-", amount, 2) + b"  "
              + _edit("ZZ,ZZ9.99", commission, 2) + b"  "
              + dl_type)
        write_report(dl)

    write_report(b"RG  REP          AMOUNT  COMMISSION  TYPE")
    for rec in records:
        record(rec)

    if not st["first"]:
        region_break()

    # ---------------- 4000-GRAND-TOTAL ----------------
    gl_amount = _edit("*,***,**9.99-", st["grand_total"], 2)
    gl_signed = _edit("++,+++,++9.99", st["grand_total"], 2)
    gl_comm = _edit("Z,ZZZ,ZZ9.99DB", st["comm_total"], 2)
    gl = (b"GRAND TOTAL " + gl_amount + b"  " + gl_signed + b"  " + gl_comm)
    write_report(gl)
    display(b"RECORDS ", _num(st["rec_no"], 4), b" REJECTED ",
            _num(st["rejects"], 4), b" SEQUENCE ERRORS ",
            _num(st["seq_errors"], 4))
    display(b"GRAND TOTAL ", gl_signed, b" COMMISSION ", gl_comm)

    if report is not None:
        report.close()

    rc = 0
    if st["overflow"]:
        rc = 12
    elif st["rejects"] > 0 or st["seq_errors"] > 0:
        rc = 4
    return finish(rc)


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

import os
import sys


# ---------------------------------------------------------------------------
# Runtime helpers (GnuCOBOL semantics)
# ---------------------------------------------------------------------------
class _Input(object):
    """ACCEPT from standard input, one line per ACCEPT."""

    def __init__(self, stdin):
        data = stdin.read()
        self.data = data if data else b""
        self.pos = 0

    def accept(self, size):
        d = self.data
        p = self.pos
        n = len(d)
        buf = bytearray()
        while len(buf) < 8191:
            if p >= n:
                break
            c = d[p]
            p += 1
            if c == 10:
                break
            buf.append(c)
        self.pos = p
        if len(buf) == 0:
            return b" " * size
        return bytes(buf[:size]).ljust(size, b" ")


def _dec_mul(a, b):
    return (a[0] * b[0], a[1] + b[1])


def _dec_div(a, b):
    """cob_decimal_div; returns None on division by zero."""
    av, asc = a
    bv, bsc = b
    if bv == 0:
        return None
    if av == 0:
        return (0, 0)
    sc = asc - bsc
    shift = 38 + (-sc if sc < 0 else 0)
    av *= 10 ** shift
    sc += shift
    q = abs(av) // abs(bv)
    if (av < 0) != (bv < 0):
        q = -q
    return (q, sc)


def _store(d, digits, scale, signed, rounded=False, size_error=False):
    """Store decimal into a numeric field; returns scaled int, or None
    when ON SIZE ERROR applies and the value does not fit."""
    if d is None:
        return None
    v, sc = d
    neg = v < 0
    m = abs(v)
    if sc > scale:
        div = 10 ** (sc - scale)
        q, r = divmod(m, div)
        if rounded and r * 2 >= div:
            q += 1
        m = q
    elif sc < scale:
        m *= 10 ** (scale - sc)
    lim = 10 ** digits
    if m >= lim:
        if size_error:
            return None
        m %= lim
    if neg and signed:
        return -m
    return m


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


_RATE_VALUES = (b"JPY000100000" b"USD014925002" b"EUR016233502"
                b"GBP018912752" b"KRW000011050" b"BHD039601003"
                b"CNY002056302")


# ---------------------------------------------------------------------------
# CURRCONV
# ---------------------------------------------------------------------------
def run(stdin, stdout, workdir):
    inp = _Input(stdin)

    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    # rate table: index 1..7 -> (code, rate scaled 4, decimals)
    table = [None]
    for i in range(7):
        e = _RATE_VALUES[i * 12:(i + 1) * 12]
        table.append((e[0:3], int(e[3:11]), int(e[11:12])))

    req_no = 0
    errors = 0
    total_jpy = 0

    def read_line():
        line = inp.accept(30)
        eof = (line == b" " * 30) or (line[0:3] == b"END")
        return line, eof

    line, end_of_input = read_line()
    while not (end_of_input or req_no >= 40):
        req_no = (req_no + 1) % 100
        no = _num(req_no, 2)

        # ---------------- 2000-CONVERT ----------------
        head = bytes((c - 32) if 97 <= c <= 122 else c for c in line[0:10])
        line = head + line[10:]
        in_from = line[0:5]
        in_to = line[5:10]
        amt_x = line[10:19]
        in_mode = line[19:20]
        mode_round = in_mode in (b"R", b" ")
        mode_trunc = in_mode == b"T"

        wf = 0
        wt = 0
        for i in range(1, 8):
            padded = table[i][0] + b"  "
            if in_from == padded:
                wf = i
            if in_to == padded:
                wt = i

        if wf == 0:
            display(no, b" ERROR: UNKNOWN CURRENCY [", in_from, b"]")
            errors = (errors + 1) % 100
        elif wt == 0:
            display(no, b" ERROR: UNKNOWN CURRENCY [", in_to, b"]")
            errors = (errors + 1) % 100
        elif not amt_x.isdigit():
            display(no, b" ERROR: AMOUNT NOT NUMERIC")
            errors = (errors + 1) % 100
        elif not (mode_round or mode_trunc):
            display(no, b" ERROR: MODE MUST BE R OR T")
            errors = (errors + 1) % 100
        elif wf == wt:
            display(no, b" ", table[wf][0], b" NO CONVERSION NEEDED")
        else:
            # ---------------- 3000-CALCULATE ----------------
            amt = int(amt_x)                      # scale 2
            code_f, rate_f, _dec_f = table[wf]
            code_t, rate_t, dec_t = table[wt]
            jpy = _store((amt * rate_f, 6), 15, 4, False)   # scale 4
            quot = _dec_div((jpy, 4), (rate_t, 4))
            overflow = False
            r3 = 0                                # scale 3
            if dec_t == 0 and (mode_round or mode_trunc):
                r0 = _store(quot, 9, 0, False, rounded=mode_round,
                            size_error=True)
                if r0 is None:
                    overflow = True
                else:
                    r3 = r0 * 1000
            elif dec_t == 2 and (mode_round or mode_trunc):
                r2 = _store(quot, 11, 2, False, rounded=mode_round,
                            size_error=True)
                if r2 is None:
                    overflow = True
                else:
                    r3 = r2 * 10
            elif dec_t == 3 and mode_round:
                r = _store(quot, 12, 3, False, rounded=True,
                           size_error=True)
                if r is None:
                    overflow = True
                else:
                    r3 = r
            else:
                r = _store(quot, 12, 3, False, size_error=True)
                if r is None:
                    overflow = True
                else:
                    r3 = r

            if overflow:
                display(no, b" ERROR: RESULT TOO LARGE FOR ", code_t)
                errors = (errors + 1) % 100
            else:
                # ---------------- 4000-REPORT ----------------
                ed_amt = _edit("Z,ZZZ,ZZ9.99", amt, 2)
                cross = _store(_dec_div((rate_f, 4), (rate_t, 4)),
                               11, 6, False, rounded=True)
                ed_cross = _edit("ZZ,ZZ9.999999", cross, 6)
                fee = _store(
                    _dec_mul(_dec_div((r3, 3), (10000, 0)), (15, 0)),
                    10, 3, False, rounded=True)
                ed_fee = _edit("Z,ZZZ,ZZ9.999", fee, 3)
                if dec_t == 0:
                    ed_r = _edit("ZZZ,ZZZ,ZZ9", r3, 3)
                elif dec_t == 3:
                    ed_r = _edit("ZZZ,ZZZ,ZZ9.999", r3, 3)
                else:
                    ed_r = _edit("ZZZ,ZZZ,ZZ9.99", r3, 3)
                display(no, b" ", code_f, ed_amt, b" = ", code_t, b" ",
                        ed_r, b" ", in_mode)
                display(b"   CROSS RATE ", ed_cross, b" FEE ", ed_fee)
                total_jpy = _store((total_jpy * 10000 + jpy, 4),
                                   11, 0, False)

        line, end_of_input = read_line()

    display(b"REQUESTS ", _num(req_no, 2), b" ERRORS ", _num(errors, 2),
            b" TOTAL JPY VALUE ", _edit("ZZ,ZZZ,ZZZ,ZZ9", total_jpy, 0))
    rc = 0
    if errors > 0:
        rc = 4
    try:
        stdout.flush()
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

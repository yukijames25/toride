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


def _dec_add(a, b):
    av, asc = a
    bv, bsc = b
    if asc < bsc:
        av *= 10 ** (bsc - asc)
        asc = bsc
    elif bsc < asc:
        bv *= 10 ** (asc - bsc)
    return (av + bv, asc)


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


def _numv(v, idig, ddig):
    """Unsigned numeric field with implied decimal point as DISPLAYed
    (GnuCOBOL prints the decimal point)."""
    s = str(abs(v) % (10 ** (idig + ddig))).zfill(idig + ddig)
    return (s[:idig] + "." + s[idig:]).encode("ascii")


# ---------------------------------------------------------------------------
# LOANAMT
# ---------------------------------------------------------------------------
def run(stdin, stdout, workdir):
    inp = _Input(stdin)

    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    return_code = 0
    loan_no = 0
    errors = 0

    def read_line():
        line = inp.accept(30)
        eof = (line == b" " * 30) or (line[0:3] == b"END")
        return line, eof

    line, end_of_input = read_line()
    while not (end_of_input or loan_no >= 3):
        loan_no = (loan_no + 1) % 10
        no = _num(loan_no, 1)

        # ---------------- 2000-LOAN ----------------
        prin_x = line[0:9]
        rate_x = line[9:13]
        months_x = line[13:16]
        method = line[16:17]
        method_level = method == b"L"
        method_equal = method == b"P"
        loan_ok = True

        prin = 0
        rate = 0
        months = 0
        if not (prin_x.isdigit() and rate_x.isdigit() and months_x.isdigit()):
            display(b"LOAN ", no, b": NON-NUMERIC INPUT")
            loan_ok = False
        else:
            prin = int(prin_x)      # scale 2
            rate = int(rate_x)      # scale 2 (percent)
            months = int(months_x)
            if prin == 0:
                display(b"LOAN ", no, b": ZERO PRINCIPAL")
                loan_ok = False
            if months < 1 or months > 36:
                display(b"LOAN ", no, b": TERM MUST BE 1-36")
                loan_ok = False
        if not (method_level or method_equal):
            display(b"LOAN ", no, b": METHOD MUST BE L OR P")
            loan_ok = False

        balance = 0
        mrate = 0
        level_pay = 0
        fixed_part = 0
        tot_paid = 0
        tot_int = 0
        tot_alt = 0

        if loan_ok:
            balance = prin
            mrate = _store(_dec_div((rate, 2), (1200, 0)), 6, 6, False)
            tot_paid = 0
            tot_int = 0
            tot_alt = 0
            if method_level:
                # ------------- 3000-LEVEL-PAYMENT -------------
                if rate == 0:
                    level_pay = _store(_dec_div((prin, 2), (months, 0)),
                                       9, 2, False, rounded=True)
                else:
                    factor = 10 ** 9  # scale 9
                    for _ in range(months):
                        t = _dec_add((1, 0), _dec_div((rate, 2), (1200, 0)))
                        factor = _store(_dec_mul((factor, 9), t),
                                        12, 9, False, rounded=True)
                    num = _dec_mul(
                        _dec_mul((prin, 2), _dec_div((rate, 2), (1200, 0))),
                        (factor, 9))
                    den = _dec_add((factor, 9), (-1, 0))
                    res = _store(_dec_div(num, den), 9, 2, False,
                                 rounded=True, size_error=True)
                    if res is None:
                        display(b"LOAN ", no, b": PAYMENT OVERFLOW")
                        loan_ok = False
                    else:
                        level_pay = res
                if loan_ok:
                    display(b"LOAN ", no, b" LEVEL PAYMENT ",
                            _edit("Z,ZZZ,ZZ9.99", level_pay, 2))
            else:
                fixed_part = prin // months
                prin_rem = (prin - fixed_part * months) % 100000
                display(b"LOAN ", no, b" EQUAL PRINCIPAL ",
                        _numv(fixed_part, 7, 2), b" REMAINDER ",
                        _numv(prin_rem, 3, 2))

        if loan_ok:
            display(b" MO      PAYMENT     INTEREST     PRINCIPAL"
                    b"       BALANCE")
            m = 1
            while not (m > months or not loan_ok):
                # ------------- 4000-MONTH -------------
                interest = _store(
                    _dec_div((balance * rate, 4), (1200, 0)),
                    9, 2, False, rounded=True)
                int_alt = _store((balance * mrate, 8), 9, 2, False)
                if method_level:
                    prin_part = _store((level_pay - interest, 2),
                                       9, 2, True)
                else:
                    prin_part = fixed_part
                if m == months or prin_part > balance:
                    prin_part = balance
                payment = _store((prin_part + interest, 2), 9, 2, False,
                                 size_error=True)
                if payment is None:
                    display(b"LOAN ", no, b": PAYMENT OVERFLOW",
                            b" IN MONTH ", _num(m, 3))
                    loan_ok = False
                if loan_ok:
                    balance = _store((balance - prin_part, 2), 9, 2, True)
                    tot_paid = _store((tot_paid + payment, 2), 10, 2, False)
                    tot_int = _store((tot_int + interest, 2), 10, 2, False)
                    tot_alt = _store((tot_alt + int_alt, 2), 10, 2, False)
                    display(_edit("ZZ9", m, 0), b" ",
                            _edit("Z,ZZZ,ZZ9.99", payment, 2), b" ",
                            _edit("Z,ZZZ,ZZ9.99", interest, 2), b" ",
                            _edit("Z,ZZZ,ZZ9.99-", prin_part, 2), b" ",
                            _edit("Z,ZZZ,ZZ9.99", balance, 2))
                m += 1

        if loan_ok:
            # ------------- 5000-LOAN-TOTALS -------------
            display(b"TOTAL PAID      ",
                    _edit("ZZ,ZZZ,ZZ9.99", tot_paid, 2))
            display(b"TOTAL INTEREST  ",
                    _edit("ZZ,ZZZ,ZZ9.99", tot_int, 2))
            int_diff = _store((tot_int - tot_alt, 2), 10, 2, True)
            display(b"VS TRUNCATED MONTHLY RATE ", _numv(mrate, 0, 6), b": ",
                    _edit("+ZZ,ZZ9.99", int_diff, 2))
        else:
            errors = (errors + 1) % 10

        line, end_of_input = read_line()

    if loan_no == 0:
        display(b"NO LOAN REQUESTS")
        return_code = 8
    else:
        if errors > 0:
            return_code = 4
    try:
        stdout.flush()
    except Exception:
        pass
    return return_code


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

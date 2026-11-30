import os
import sys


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


_ITEM_VALUES = [
    b"A100000100125000500011000200000975",
    b"B200000100999900100095000100008800",
    b"C300001000004505000000405000000033",
    b"D400000125000000052400000020225000",
    b"E500000100000110000000019999000001",
]


def run(stdin, stdout, workdir):
    inp = _Input(stdin)

    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    # items[x] = (code, [(min, price_cents) x 3]); 1-based index
    items = [None]
    for v in _ITEM_VALUES:
        tiers = []
        for t in range(3):
            base = 4 + t * 10
            tiers.append((int(v[base:base + 4]), int(v[base + 4:base + 10])))
        items.append((v[0:4], tiers))

    line_no = 0
    errors = 0
    order_total = 0  # scale 2, PIC 9(8)V99

    def read_line():
        line = inp.accept(24)
        eof = (line == b" " * 24) or (line[0:3] == b"END")
        return line, eof

    def price(line):
        """2000-PRICE THRU 2999-EXIT. Returns (is_error, net_cents)."""
        no = _num(line_no, 2)
        in_class = line[0:1]
        in_item = line[1:5]
        qty_x = line[5:9]
        coupon = line[9:15]
        note = b""

        if in_class not in (b"R", b"W", b"V"):
            display(no, b" ERROR: BAD CLASS [", in_class, b"]")
            return True, 0
        if not qty_x.isdigit():
            display(no, b" ERROR: BAD QUANTITY [", qty_x, b"]")
            return True, 0
        qty = int(qty_x)
        wx = 0
        for i in range(1, 6):
            if items[i][0] == in_item:
                wx = i
        if wx == 0:
            display(no, b" ERROR: UNKNOWN ITEM [", in_item, b"]")
            return True, 0

        # ---------------- 2100-TIER ----------------
        tiers = items[wx][1]
        wt = 3
        while not (wt == 0 or qty >= tiers[wt - 1][0]):
            wt -= 1
        if wt == 0:
            display(no, b" ERROR: ", in_item, b" MINIMUM ORDER ",
                    _num(tiers[0][0], 4))
            return True, 0
        unit_price = tiers[wt - 1][1]
        ext = qty * unit_price          # scale 2
        if ext >= 10 ** 9:
            display(no, b" ERROR: ORDER VALUE TOO LARGE")
            return True, 0

        # ---------------- 2200-DISCOUNT ----------------
        # pct is PIC 99V9, held in tenths
        if in_class == b"V":
            pct = 150
        elif in_class == b"W" and 1 <= qty <= 99:
            pct = 50
        elif in_class == b"W" and 100 <= qty <= 999:
            pct = 85
        elif in_class == b"W" and 1000 <= qty <= 9999:
            pct = 125
        elif in_class == b"R" and 500 <= qty <= 9999:
            pct = 25
        else:
            pct = 0

        # ---------------- 2300-COUPON ----------------
        if coupon != b" " * 6:
            if coupon[0:2] != b"CP" or not coupon[2:4].isdigit():
                note = b"COUPON INVALID"
            else:
                cpn_pct = int(coupon[2:4])
                if cpn_pct < 1 or cpn_pct > 30:
                    note = b"COUPON RANGE"
                elif coupon[4:6] != b"**" and coupon[4:6] != in_item[0:2]:
                    note = b"COUPON MISMATCH"
                else:
                    pct = (pct + cpn_pct * 10) % 1000
                    note = b"COUPON APPLIED"
                    if pct > 250:
                        pct = 250
                        note = b"DISCOUNT CAPPED"

        # ---------------- 2400-NET ----------------
        # DISC ROUNDED = EXT * PCT / 100  (cents = ext * pct / 1000)
        n = ext * pct
        disc = (2 * n + 1000) // 2000
        disc %= 10 ** 9
        net = abs(ext - disc) % (10 ** 9)
        if net < 1000:
            net = (net + 250) % (10 ** 9)
        # UNIT-NET truncated to 4 decimals, PIC 9(4)V9(4)
        unit_net = ((net * 100) // qty) % (10 ** 8)
        display(no, b" ", in_item, b" X ", qty_x, b" TIER ", _num(wt, 1),
                b" @", _edit("Z,ZZ9.99", unit_price, 2),
                b" =", _edit("$$,$$$,$$9.99", ext, 2),
                b" -", _edit("Z9.9", pct, 1), b"% NET ",
                _edit("*,***,**9.99", net, 2))
        display(b"   UNIT NET ", _numv(unit_net, 4, 4), b" ",
                note.ljust(16, b" "))
        return False, net

    line, end_of_input = read_line()
    while not (end_of_input or line_no >= 40):
        line_no = (line_no + 1) % 100
        is_err, net = price(line)
        if is_err:
            errors = (errors + 1) % 100
        else:
            order_total = (order_total + net) % (10 ** 10)
        line, end_of_input = read_line()

    display(b"LINES ", _num(line_no, 2), b" ERRORS ", _num(errors, 2),
            b" ORDER TOTAL ", _edit("$$$,$$$,$$9.99", order_total, 2))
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

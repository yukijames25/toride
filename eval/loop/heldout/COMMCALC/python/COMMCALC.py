import os
import sys


# ---------------------------------------------------------------------------
# Runtime helpers (COBOL semantics)
# ---------------------------------------------------------------------------

def _expand_pic(pic):
    out = []
    i = 0
    n = len(pic)
    while i < n:
        c = pic[i]
        if i + 1 < n and pic[i + 1] == "(":
            j = pic.index(")", i)
            out.append(c * int(pic[i + 2:j]))
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _edit(pic, v):
    """Numeric-edited MOVE.  v is an integer already scaled to the number of
    decimal places of the picture (truncated by the caller)."""
    p = _expand_pic(pic)
    trailer = ""
    if p.endswith("CR") or p.endswith("DB"):
        trailer = p[-2:]
        p = p[:-2]
    neg = v < 0
    mag = -v if neg else v
    fc = None
    for c in "$+-":
        if p.count(c) > 1:
            fc = c
            break
    kinds = []
    seen_float = False
    after = False
    nint = 0
    nfrac = 0
    for c in p:
        if c == "V":
            after = True
            kinds.append("V")
            continue
        if c == ".":
            after = True
            kinds.append(".")
            continue
        if c in "9Z*":
            k = c
        elif fc is not None and c == fc:
            if not seen_float:
                seen_float = True
                kinds.append("F0")
                continue
            k = "F"
        elif c in "+-":
            kinds.append("S" + c)
            continue
        elif c == "$":
            kinds.append("$")
            continue
        else:
            kinds.append("I" + c)
            continue
        kinds.append(k)
        if after:
            nfrac += 1
        else:
            nint += 1
    total = nint + nfrac
    mag %= 10 ** total
    if mag == 0:
        neg = False
    digits = str(mag).rjust(total, "0")
    fill = "*" if "*" in kinds else " "
    if mag == 0 and "9" not in kinds:
        res = []
        for k in kinds:
            if k == "V":
                continue
            if k == "." and fill == "*":
                res.append(".")
            else:
                res.append(fill)
        return "".join(res) + (" " * len(trailer))
    out = []
    di = 0
    suppress = True
    first = None
    zs = False
    for k in kinds:
        if k == "V":
            if suppress:
                suppress = False
                first = len(out)
            continue
        if k == ".":
            if suppress:
                suppress = False
                first = len(out)
            out.append(".")
            continue
        if k == "9":
            if suppress:
                suppress = False
                first = len(out)
            out.append(digits[di])
            di += 1
        elif k in ("Z", "*", "F"):
            zs = True
            d = digits[di]
            di += 1
            if suppress and d == "0":
                out.append(fill)
            else:
                if suppress:
                    suppress = False
                    first = len(out)
                out.append(d)
        elif k == "F0":
            zs = True
            out.append(" ")
        elif k[0] == "S":
            if neg:
                out.append("-")
            else:
                out.append(" " if k[1] == "-" else "+")
        elif k == "$":
            out.append("$")
        else:
            c = k[1]
            if suppress and zs:
                out.append(fill)
            else:
                out.append(" " if c == "B" else c)
    if fc is not None:
        if fc == "$":
            sym = "$"
        elif fc == "-":
            sym = "-" if neg else " "
        else:
            sym = "-" if neg else "+"
        pos = (first - 1) if first is not None else (len(out) - 1)
        if pos >= 0:
            out[pos] = sym
    res = "".join(out)
    if trailer:
        res += trailer if neg else "  "
    return res


def _is_numeric(s):
    return len(s) > 0 and all("0" <= ch <= "9" for ch in s)


def _round_div(num, den):
    """num/den rounded to nearest integer, halves away from zero (den > 0)."""
    neg = num < 0
    a = -num if neg else num
    q = (2 * a + den) // (2 * den)
    return -q if neg else q


def _trunc_div(num, den):
    """num/den truncated toward zero (den > 0)."""
    neg = num < 0
    a = -num if neg else num
    q = a // den
    return -q if neg else q


def _trunc_signed(v, mod):
    if v < 0:
        return -((-v) % mod)
    return v % mod


_BRACKET_RAW = "100000002500" "300000004000" "700000006250" "999999908125"


def run(stdin, stdout, workdir):
    def display(s):
        stdout.write(s.encode("latin-1", "replace") + b"\n")

    return_code = 0

    brackets = []
    for i in range(4):
        seg = _BRACKET_RAW[i * 12:(i + 1) * 12]
        brackets.append((int(seg[0:7]), int(seg[7:12])))   # ceiling, percent in 1/1000

    # OPEN INPUT REP-FILE
    rep_path = os.path.join(workdir, "SALESREP.DAT")
    rep_status = "00"
    data = b""
    try:
        if os.path.isdir(rep_path):
            rep_status = "37"
        else:
            with open(rep_path, "rb") as fh:
                data = fh.read()
    except FileNotFoundError:
        rep_status = "35"
    except PermissionError:
        rep_status = "37"
    except OSError:
        rep_status = "30"
    if rep_status != "00":
        display("COMMCALC: CANNOT OPEN SALESREP.DAT, STATUS " + rep_status)
        stdout.flush()
        return 12

    data = data.replace(b"\r", b"")
    lines = data.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    line_idx = 0

    # OPEN OUTPUT PAY-FILE
    pay_fh = None
    try:
        pay_fh = open(os.path.join(workdir, "COMMPAY.DAT"), "wb")
    except OSError:
        pay_fh = None

    display("REP   NAME               SALES     ATT%" + "     COMMISSION FLG")

    recs_read = 0
    recs_bad = 0
    attain = 0           # tenths
    tot_sales = 0        # cents, signed
    tot_comm = 0         # cents, signed
    tot_overflow = "N"

    while True:
        # B000-READ-REP
        if line_idx >= len(lines):
            break
        raw = lines[line_idx].decode("latin-1")
        line_idx += 1
        rec = raw[:36].ljust(36)
        recs_read = (recs_read + 1) % 100000

        rep_id = rec[0:5]
        rep_name = rec[5:17]
        sales_digits = rec[17:26]
        sales_sign = rec[26:27]
        quota_x = rec[27:34]
        tenure_x = rec[34:36]

        # C000-PROCESS-REP
        if ((not _is_numeric(sales_digits))
                or (sales_sign != "+" and sales_sign != "-")
                or (not _is_numeric(quota_x))
                or (not _is_numeric(tenure_x))):
            display(rep_id + " *** INVALID RECORD SKIPPED ***")
            recs_bad = (recs_bad + 1) % 100000
            continue

        sales = int(sales_digits)          # cents
        if sales_sign == "-":
            sales = -sales
        quota = int(quota_x)
        tenure = int(tenure_x)
        flag_bonus = " "
        flag_cap = " "
        flag_claw = " "
        comm = 0        # cents, signed
        floor = 0

        if sales < 0:
            # D200-CLAWBACK
            comm = _trunc_signed(_trunc_div(sales * brackets[0][1], 100000), 10 ** 8)
            flag_claw = "R"
            attain = 0
        else:
            # D100-BRACKETS
            for b in range(4):
                ceiling, pct = brackets[b]
                if sales > floor * 100:
                    if sales > ceiling * 100:
                        slice_c = ceiling * 100 - floor * 100
                    else:
                        slice_c = sales - floor * 100
                    slice_c = _trunc_signed(slice_c, 10 ** 9)
                    slice_comm = _trunc_signed(_round_div(slice_c * pct, 100000), 10 ** 8)
                    comm = _trunc_signed(comm + slice_comm, 10 ** 8)
                floor = ceiling
            # D300-TENURE-AND-BONUS
            if 0 <= tenure <= 1:
                mult = 100
            elif 2 <= tenure <= 4:
                mult = 105
            elif 5 <= tenure <= 9:
                mult = 110
            else:
                mult = 115
            comm = _trunc_signed(_round_div(comm * mult, 100), 10 ** 8)
            if quota == 0:
                attain = 9999
            else:
                # sales * 100 / quota, to one decimal, rounded
                a = _round_div(sales * 10, quota)
                if a > 9999 or a < 0:
                    attain = 9999
                else:
                    attain = a
            if attain >= 1200 and quota > 0:
                comm = _trunc_signed(comm + 5000000, 10 ** 8)
                flag_bonus = "B"
            if comm > 50000000:
                comm = 50000000
                flag_cap = "C"

        # D400-WRITE-OUT
        flags = flag_bonus + flag_cap + flag_claw
        ws_line = (rep_id + " " + rep_name
                   + _edit("Z,ZZZ,ZZ9.99CR", sales)
                   + " " + _edit("ZZ9.9", attain)
                   + "% " + _edit("ZZZ,ZZ9.99DB", comm)
                   + " " + flags)
        display(ws_line)
        pay_amount = ("-" if comm < 0 else "+") + "%08d" % (abs(comm) % (10 ** 8))
        pay_rec = rep_id + pay_amount + "%04d" % attain + flags
        if pay_fh is not None:
            try:
                pay_fh.write(pay_rec.rstrip(" ").encode("latin-1", "replace") + b"\n")
            except OSError:
                pass
        tot_sales = _trunc_signed(tot_sales + sales, 10 ** 9)
        new_comm = tot_comm + comm
        if abs(new_comm) > 99999999:
            tot_overflow = "Y"
        else:
            tot_comm = new_comm

    # E000-FINISH
    if pay_fh is not None:
        try:
            pay_fh.close()
        except OSError:
            pass
    display("RECORDS READ    " + "%05d" % recs_read)
    display("RECORDS SKIPPED " + "%05d" % recs_bad)
    display("TOTAL SALES      " + _edit("--,---,--9.99", tot_sales))
    display("TOTAL COMMISSION " + _edit("--,---,--9.99", tot_comm))
    if tot_overflow == "Y":
        display("*** COMMISSION TOTAL OVERFLOWED ***")
        return_code = 8
    else:
        if recs_bad > 0:
            return_code = 4
    stdout.flush()
    return return_code


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

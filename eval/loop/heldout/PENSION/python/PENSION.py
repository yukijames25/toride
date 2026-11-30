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


def _trunc_signed(v, mod):
    if v < 0:
        return -((-v) % mod)
    return v % mod


def run(stdin, stdout, workdir):
    def display(s):
        stdout.write(s.encode("latin-1", "replace") + b"\n")

    def accept(size):
        line = stdin.readline()
        if not line:
            return " " * size
        if line.endswith(b"\n"):
            line = line[:-1]
        s = line.decode("latin-1")
        if len(s) == 0:
            return " " * size
        return s[:size].ljust(size)

    return_code = 0
    no_more = False
    read_cnt = 0
    bad_cnt = 0
    over_cnt = 0

    E8 = 10 ** 8
    MAX_BAL = 10 ** 11       # 9(9)V99 in cents

    while not (no_more or read_cnt >= 60):
        rec = accept(40)
        scn_id = rec[0:4]
        age_x = rec[4:6]
        retire_x = rec[6:8]
        balance_x = rec[8:17]
        contrib_x = rec[17:23]
        rate_x = rec[23:27]
        payout_x = rec[27:29]
        if rec == " " * 40 or scn_id == "9999":
            no_more = True
            continue
        read_cnt = (read_cnt + 1) % 1000

        # 0300-VALIDATE
        ok = True
        if (not _is_numeric(age_x) or not _is_numeric(retire_x)
                or not _is_numeric(balance_x) or not _is_numeric(contrib_x)
                or not _is_numeric(rate_x) or not _is_numeric(payout_x)):
            display("SCENARIO " + scn_id + ": NON-NUMERIC FIELD")
            ok = False
        else:
            age = int(age_x)
            retire = int(retire_x)
            rate = int(rate_x)        # 1/100 percent
            payout = int(payout_x)
            if age < 20 or age > 69:
                display("SCENARIO " + scn_id + ": AGE MUST BE 20-69")
                ok = False
            if (not (retire > age)) or retire > 75:
                display("SCENARIO " + scn_id + ": BAD RETIREMENT AGE")
                ok = False
            if rate > 1500:
                display("SCENARIO " + scn_id + ": RATE ABOVE 15.00")
                ok = False
            if payout < 5 or payout > 30:
                display("SCENARIO " + scn_id + ": PAYOUT MUST BE 5-30")
                ok = False

        if not ok:
            bad_cnt = (bad_cnt + 1) % 1000
            continue

        age = int(age_x)
        retire = int(retire_x)
        balance = int(balance_x)
        contrib = int(contrib_x)
        rate = int(rate_x)
        payout = int(payout_x)

        # 1000-ACCUMULATE
        overflow = False
        years = abs(retire - age) % 100
        bal_r = balance * 100     # cents
        bal_t = balance * 100
        monthly = contrib
        display("SCENARIO " + scn_id + " AGE " + age_x + " TO "
                + retire_x + " AT " + _edit("Z9.99", rate) + "%")
        yr = 1
        while not (yr > years):
            year_contrib = (monthly * 12) % (10 ** 8)
            # (bal + contrib / 2) * rate / 100
            base_r = bal_r + year_contrib * 50          # cents
            int_r = _round_div(base_r * rate, 10000) % MAX_BAL
            base_t = bal_t + year_contrib * 50
            int_t = ((base_t * rate) // 10000) % MAX_BAL
            bal_t = (bal_t + year_contrib * 100 + int_t) % MAX_BAL
            new_r = bal_r + year_contrib * 100 + int_r
            if new_r >= MAX_BAL:
                overflow = True
            else:
                bal_r = new_r
            if overflow:
                display("  YEAR " + "%02d" % yr + ": FUND EXCEEDS SYSTEM LIMIT")
                over_cnt = (over_cnt + 1) % 1000
                break
            rem = yr % 5
            if rem == 0 or yr == years:
                display("  YEAR " + "%02d" % yr + " PAID IN "
                        + _edit("ZZ,ZZZ,ZZ9", year_contrib)
                        + " FUND " + _edit("ZZZ,ZZZ,ZZ9.99", bal_r))
            monthly = ((monthly * 1025) // 1000) % (10 ** 7)
            yr += 1
        if not overflow:
            diff = _trunc_signed(bal_r - bal_t, 10 ** 9)
            display("  UNROUNDED LEDGER " + _edit("ZZZ,ZZZ,ZZ9.99", bal_t)
                    + " DIFFERENCE " + _edit("----,--9.99", diff))

        if overflow:
            continue

        # 2000-ANNUITISE
        months = (payout * 12) % 1000
        mrate = _round_div(rate * 10000, 12) % (10 ** 9)      # scale 10^8
        factor = 1 * E8                                         # scale 10^8
        for _ in range(months):
            factor = _round_div(factor * (E8 + mrate), E8) % (10 ** 11)
        denom = factor - E8
        size_error = False
        pension = 0
        if denom == 0:
            size_error = True
        else:
            num = bal_r * mrate * factor          # scale 10^18
            if denom < 0:
                num = -num
                denom = -denom
            p = _round_div(num, denom * E8)       # cents
            if p < 0 or p >= 10 ** 10:
                size_error = True
            else:
                pension = p
        if size_error:
            if months == 0:
                pension = 0
            else:
                pension = (bal_r // months) % (10 ** 10)
            display("  NO INTEREST IN PAYOUT - LEVEL SPLIT USED")
        bal_yen = bal_r // 100
        if months == 0:
            level = 0
            odd_yen = 0
        else:
            level = bal_yen // months
            odd_yen = (bal_yen - level * months) % 1000
        if pension >= 30000000:
            grade = "A"
        elif pension >= 15000000:
            grade = "B"
        elif pension >= 5000000:
            grade = "C"
        else:
            grade = "D"
        display("  MONTHLY PENSION " + _edit("ZZ,ZZZ,ZZ9.99", pension) + " FOR "
                + "%03d" % months + " MONTHS  GRADE " + grade)
        display("  CAPITAL ONLY    " + _edit("ZZZ,ZZZ,ZZ9", level) + " ODD YEN "
                + "%03d" % odd_yen + " FACTOR "
                + "%03d.%08d" % (factor // E8, factor % E8))

    display("SCENARIOS READ " + "%03d" % read_cnt
            + " REJECTED " + "%03d" % bad_cnt
            + " OVERFLOWED " + "%03d" % over_cnt)
    if bad_cnt > 0:
        return_code = 4
    if over_cnt > 0:
        return_code = 16
    stdout.flush()
    return return_code


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

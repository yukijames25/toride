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


# Tariff table: (limit, rate in 1/100) per class, per tier
_RATE_RAW = (
    "000120198800030026489999993057"
    "001000175499999916989999991698"
    "010000151205000014339999991321"
)


def _rate_table():
    table = []
    for c in range(3):
        tiers = []
        for t in range(3):
            off = c * 30 + t * 10
            tiers.append((int(_RATE_RAW[off:off + 6]), int(_RATE_RAW[off + 6:off + 10])))
        table.append(tiers)
    return table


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

    rate_table = _rate_table()

    return_code = 0
    end_sw = False
    line_cnt = 0
    bill_cnt = 0
    err_cnt = 0
    tot_usage = 0
    tot_billed = 0

    display("UTILITY BILLING RUN")

    while not end_sw:
        if line_cnt >= 200:
            display("LINE LIMIT REACHED")
            end_sw = True
            continue
        rec = accept(40)
        cust_id = rec[0:6]
        in_class = rec[6:7]
        prev_x = rec[7:13]
        curr_x = rec[13:19]
        disc_flag = rec[19:20]
        if rec == " " * 40 or cust_id == "END   ":
            end_sw = True
            continue
        line_cnt += 1

        # 2000-VALIDATE
        if in_class not in ("R", "C", "I"):
            display("CUST " + cust_id + " ERROR: BAD CLASS " + in_class)
            err_cnt += 1
            continue
        if (not _is_numeric(prev_x)) or (not _is_numeric(curr_x)):
            display("CUST " + cust_id + " ERROR: READING NOT NUMERIC")
            err_cnt += 1
            continue
        if disc_flag not in ("S", " "):
            display("CUST " + cust_id + " ERROR: BAD DISCOUNT FLAG")
            err_cnt += 1
            continue
        prev9 = int(prev_x)
        curr9 = int(curr_x)
        if curr9 < prev9:
            usage = (1000000 - prev9 + curr9) % 10000000
            display("CUST " + cust_id + " NOTE: METER ROLLOVER")
        else:
            usage = curr9 - prev9
        if usage > 500000:
            display("CUST " + cust_id + " ERROR: SUSPECT READING")
            err_cnt += 1
            continue

        # 3000-PRICE
        min_applied = False
        if in_class == "R":
            c = 1
            base = 85800          # cents
            fuel_rate = -137      # 1/100
        elif in_class == "C":
            c = 2
            base = 171650
            fuel_rate = -85
        else:
            c = 3
            base = 1287000
            fuel_rate = 42
        display("CUST " + cust_id + " CLASS " + in_class
                + " USAGE " + _edit("Z,ZZZ,ZZ9", usage) + " KWH")
        energy = 0
        prev_limit = 0
        remain = usage
        for t in (1, 2, 3):
            # 3100-TIER-STEP
            if remain == 0:
                continue
            limit, rate = rate_table[c - 1][t - 1]
            tier_width = abs(limit - prev_limit) % 1000000
            if remain > tier_width:
                tier_qty = tier_width
            else:
                tier_qty = remain % 1000000
            remain = abs(remain - tier_qty) % 10000000
            tier_amt = (tier_qty * rate) % (10 ** 10)
            energy = (energy + tier_amt) % (10 ** 10)
            prev_limit = limit
            display("  STEP " + str(t) + " " + _edit("ZZZ,ZZ9", tier_qty)
                    + " KWH AT " + _edit("Z9.99", rate)
                    + " = " + _edit("ZZ,ZZZ,ZZ9.99", tier_amt))

        # 3200-ADJUST
        fuel_amt = usage * fuel_rate          # cents, signed
        if abs(fuel_amt) >= 10 ** 9:
            fuel_amt = (abs(fuel_amt) % (10 ** 9)) * (-1 if fuel_amt < 0 else 1)
        subtotal = base + energy + fuel_amt   # cents, signed
        if abs(subtotal) >= 10 ** 10:
            subtotal = (abs(subtotal) % (10 ** 10)) * (-1 if subtotal < 0 else 1)
        discount = 0
        if disc_flag == "S" and in_class == "R":
            # ROUNDED (nearest, away from zero) to 2 decimals; unsigned target
            num = abs(subtotal) * 35
            discount = ((num + 500) // 1000) % (10 ** 9)
            subtotal = subtotal - discount
            if abs(subtotal) >= 10 ** 10:
                subtotal = (abs(subtotal) % (10 ** 10)) * (-1 if subtotal < 0 else 1)
        if disc_flag == "S" and in_class != "R":
            display("  NOTE: DISCOUNT FLAG IGNORED FOR CLASS " + in_class)
        # tax truncated to whole yen (unsigned field)
        tax = (abs(subtotal) // 1000) % (10 ** 7)
        # bill rounded to whole yen (unsigned field)
        total_c = subtotal + tax * 100
        a = abs(total_c)
        bill = ((a + 50) // 100) % (10 ** 8)
        if bill < 1200:
            bill = 1200
            min_applied = True
        bill_cnt += 1
        tot_usage = (tot_usage + usage) % (10 ** 7)
        tot_billed = (tot_billed + bill) % (10 ** 7)

        # 3900-PRINT
        display("  BASE CHARGE          " + _edit("ZZ,ZZZ,ZZ9.99", base))
        display("  ENERGY CHARGE        " + _edit("ZZ,ZZZ,ZZ9.99", energy))
        display("  FUEL ADJUSTMENT      " + _edit("-,---,--9.99", fuel_amt))
        if discount > 0:
            display("  SENIOR DISCOUNT      " + _edit("ZZ,ZZZ,ZZ9.99", discount))
        display("  CONSUMPTION TAX      " + _edit("Z,ZZZ,ZZ9", tax))
        if min_applied:
            display("  AMOUNT DUE         " + _edit("$$$,$$$,$$9", bill) + " (MINIMUM)")
        else:
            display("  AMOUNT DUE         " + _edit("$$$,$$$,$$9", bill))

    # 9000-TOTALS
    display("----------------------------------------")
    display("BILLS PRODUCED   " + _edit("ZZZ9", bill_cnt))
    display("LINES IN ERROR   " + _edit("ZZZ9", err_cnt))
    display("TOTAL USAGE KWH  " + _edit("Z,ZZZ,ZZ9", tot_usage))
    display("TOTAL BILLED     " + _edit("$$$,$$$,$$9", tot_billed))
    if err_cnt > 0:
        return_code = 4
    stdout.flush()
    return return_code


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

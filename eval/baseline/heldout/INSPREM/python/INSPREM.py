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


def _round_div(num, den):
    """Round num/den to nearest integer, halves away from zero (den > 0)."""
    neg = num < 0
    a = -num if neg else num
    q = (2 * a + den) // (2 * den)
    return -q if neg else q


def _trunc_signed(v, mod):
    """Store into a signed field with high-order truncation."""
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

    st = {
        "result": " ",
        "age": 0,
        "cover": 0,
        "riders": 0,
        "units": 0,
        "rate": 0,          # 1/1000
        "plan_factor": 0,   # 1/100
        "sex_factor": 0,    # 1/100
        "annual": 0,        # cents
        "size_adj": 0,      # cents, signed
        "rider_prem": 0,    # cents
        "net_annual": 0,    # cents, signed
        "modal_exact": 0,   # cents
        "modal_due": 0,
        "instalments": 0,
        "year_cost": 0,
        "accept_cnt": 0,
        "decline_cnt": 0,
        "refer_cnt": 0,
        "invalid_cnt": 0,
        "total_due": 0,
    }

    return_code = 0
    done = False
    lines = 0

    while not (done or lines >= 150):
        rec = accept(26)
        policy = rec[0:8]
        age_x = rec[8:11]
        sex = rec[11:12]
        smoker = rec[12:13]
        plan = rec[13:15]
        cover_x = rec[15:24]
        mode = rec[24:25]
        riders_x = rec[25:26]
        if rec == " " * 26 or policy == "*END    ":
            done = True
            continue
        lines += 1

        # RATE-APPLICATION
        st["result"] = " "

        # EDIT-APPLICATION
        if not _is_numeric(age_x):
            display(policy + " INVALID AGE [" + age_x + "]")
            st["result"] = "E"
        if sex != "M" and sex != "F":
            display(policy + " INVALID SEX CODE")
            st["result"] = "E"
        if smoker not in ("Y", "N"):
            display(policy + " INVALID SMOKER CODE")
            st["result"] = "E"
        if not _is_numeric(cover_x):
            display(policy + " INVALID SUM ASSURED")
            st["result"] = "E"
        else:
            st["cover"] = int(cover_x)
            if st["cover"] < 1000000 or st["cover"] > 300000000:
                display(policy + " SUM ASSURED OUT OF RANGE")
                st["result"] = "E"
        if not (mode == "A" or mode == "S" or mode == "M"):
            display(policy + " INVALID PAYMENT MODE")
            st["result"] = "E"
        if riders_x == " ":
            riders_x = "0"
        if _is_numeric(riders_x):
            st["riders"] = int(riders_x)
        else:
            display(policy + " INVALID RIDER COUNT")
            st["result"] = "E"
        if st["result"] != "E":
            st["age"] = int(age_x)

        if st["result"] != "E":
            # FIND-BASE-RATE
            age = st["age"]
            if 18 <= age <= 29 and smoker == "N":
                st["rate"] = 1125
            elif 18 <= age <= 29 and smoker == "Y":
                st["rate"] = 1840
            elif 30 <= age <= 44 and smoker == "N":
                st["rate"] = 2375
            elif 30 <= age <= 44 and smoker == "Y":
                st["rate"] = 4115
            elif 45 <= age <= 59 and smoker == "N":
                st["rate"] = 6905
            elif 45 <= age <= 59 and smoker == "Y":
                st["rate"] = 12640
            elif 60 <= age <= 70 and smoker == "N":
                st["rate"] = 19775
            elif 60 <= age <= 64 and smoker == "Y":
                st["rate"] = 38255
            elif 65 <= age <= 70 and smoker == "Y":
                st["result"] = "R"
            else:
                st["result"] = "D"
            if plan == "T1":
                st["plan_factor"] = 100
            elif plan == "T2":
                st["plan_factor"] = 135
            elif plan == "W1":
                st["plan_factor"] = 285
            elif plan == "E1":
                st["plan_factor"] = 460
                if age > 55 and st["result"] != "D":
                    st["result"] = "R"
            else:
                display(policy + " UNKNOWN PLAN " + plan)
                st["result"] = "E"
            st["sex_factor"] = 100
            if sex == "F":
                st["sex_factor"] = 92

        if st["result"] == " ":
            # COMPUTE-PREMIUM
            st["units"] = (st["cover"] // 1000) % 1000000
            prod = st["units"] * st["rate"] * st["plan_factor"] * st["sex_factor"]  # scale 10^7
            annual = _round_div(prod, 100000)   # cents
            if annual > 99999999:
                st["result"] = "R"
            else:
                st["annual"] = annual
            if st["result"] != "R":
                cover = st["cover"]
                annual = st["annual"]
                if cover >= 100000000:
                    adj = _round_div(annual * -75, 1000)
                elif cover >= 30000000:
                    adj = _round_div(annual * -3, 100)
                elif cover < 3000000:
                    adj = _round_div(annual * 45, 1000)
                else:
                    adj = 0
                st["size_adj"] = _trunc_signed(adj, 10 ** 8)
                st["rider_prem"] = (st["riders"] * 125050) % (10 ** 7)
                st["net_annual"] = _trunc_signed(
                    st["annual"] + st["size_adj"] + st["rider_prem"] + 60000, 10 ** 9)
                net = st["net_annual"]
                if mode == "A":
                    st["modal_exact"] = abs(net) % (10 ** 9)
                    st["instalments"] = 1
                elif mode == "S":
                    st["modal_exact"] = abs(_round_div(net * 515, 1000)) % (10 ** 9)
                    st["instalments"] = 2
                elif mode == "M":
                    st["modal_exact"] = abs(_round_div(net * 875, 10000)) % (10 ** 9)
                    st["instalments"] = 12
                st["modal_due"] = (st["modal_exact"] // 100) % (10 ** 7)
                st["year_cost"] = (st["modal_due"] * st["instalments"]) % (10 ** 8)
                st["total_due"] = (st["total_due"] + st["modal_due"]) % (10 ** 8)
                st["result"] = "A"

        if st["result"] == "A":
            st["accept_cnt"] = (st["accept_cnt"] + 1) % 1000
            # PRINT-QUOTE
            display(policy + " AGE " + "%03d" % st["age"] + " " + sex + smoker
                    + " PLAN " + plan + " COVER " + _edit("ZZZ,ZZZ,ZZ9", st["cover"])
                    + " RATE " + _edit("Z9.999", st["rate"]))
            display("   BASE ANNUAL " + _edit("ZZZ,ZZ9.99", st["annual"])
                    + "  SIZE ADJ " + _edit("+ZZZ,ZZ9.99", st["size_adj"])
                    + "  RIDERS " + "%d" % st["riders"])
            display("   NET ANNUAL " + _edit("$$,$$$,$$9.99", st["net_annual"])
                    + "  MODE " + mode
                    + " DUE " + _edit("*,***,**9", st["modal_due"])
                    + " X " + "%02d" % st["instalments"]
                    + " = " + _edit("ZZ,ZZZ,ZZ9", st["year_cost"]))
        elif st["result"] == "D":
            st["decline_cnt"] = (st["decline_cnt"] + 1) % 1000
            display(policy + " DECLINED - OUTSIDE AGE LIMITS")
        elif st["result"] == "R":
            st["refer_cnt"] = (st["refer_cnt"] + 1) % 1000
            display(policy + " REFERRED TO UNDERWRITER")
        else:
            st["invalid_cnt"] = (st["invalid_cnt"] + 1) % 1000

    # PRINT-SUMMARY
    display("=== RATING SUMMARY ===")
    display("ACCEPTED " + "%03d" % st["accept_cnt"]
            + " DECLINED " + "%03d" % st["decline_cnt"])
    display("REFERRED " + "%03d" % st["refer_cnt"]
            + " INVALID  " + "%03d" % st["invalid_cnt"])
    display("FIRST INSTALMENTS DUE " + _edit("ZZ,ZZZ,ZZ9", st["total_due"]))
    if st["refer_cnt"] > 0:
        return_code = 4
    if st["invalid_cnt"] > 0:
        return_code = 8
    stdout.flush()
    return return_code


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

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


def _trunc_signed(v, mod):
    if v < 0:
        return -((-v) % mod)
    return v % mod


_MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _check_date(d):
    """d: 8-character string (CHK-DATE-X).  Returns True when valid."""
    if not _is_numeric(d):
        return False
    yyyy = int(d[0:4])
    mm = int(d[4:6])
    dd = int(d[6:8])
    if yyyy < 1990 or mm < 1 or mm > 12:
        return False
    max_day = _MONTH_DAYS[mm - 1]
    r4 = yyyy % 4
    r100 = yyyy % 100
    r400 = yyyy % 400
    if mm == 2 and ((r4 == 0 and r100 != 0) or r400 == 0):
        max_day = 29
    if dd < 1 or dd > max_day:
        return False
    return True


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

    hdr = accept(8)
    if not _check_date(hdr):
        display("LOYALTY: INVALID PROCESSING DATE [" + hdr + "]")
        stdout.flush()
        return 16
    hdr_yyyy = int(hdr[0:4])
    hdr_mm = int(hdr[4:6])
    hdr_dd = int(hdr[6:8])
    display("POINT LEDGER AS OF " + hdr[0:4] + "/" + hdr[4:6] + "/" + hdr[6:8])

    # MEMBER-TABLE (index 1..9)
    mb_id = [" " * 6 for _ in range(10)]
    mb_name = [" " * 16 for _ in range(10)]
    mb_earned = [0] * 10
    mb_expired = [0] * 10
    mb_redeemed = [0] * 10
    mb_balance = [0] * 10

    ended = False
    txn_cnt = 0
    err_cnt = 0
    mem_cnt = 0
    pts = 0

    while not (ended or txn_cnt >= 100):
        rec = accept(39)
        member = rec[0:6]
        name = rec[6:22]
        txn_date = rec[22:30]
        txn_type = rec[30:31]
        amount_x = rec[31:38]
        rank = rec[38:39]
        if rec == " " * 39 or member == "EOF   ":
            ended = True
            continue
        txn_cnt = (txn_cnt + 1) % 1000

        # POST-TXN
        chk = txn_date
        if not _check_date(chk):
            display(member + " ERROR: BAD DATE " + chk)
            err_cnt = (err_cnt + 1) % 1000
            continue
        if txn_date > hdr:
            display(member + " ERROR: FUTURE DATED " + chk)
            err_cnt = (err_cnt + 1) % 1000
            continue
        if (not _is_numeric(amount_x)) or amount_x == "0000000":
            display(member + " ERROR: BAD AMOUNT")
            err_cnt = (err_cnt + 1) % 1000
            continue
        amount = int(amount_x)
        txn_yyyy = int(txn_date[0:4])
        txn_mm = int(txn_date[4:6])
        txn_dd = int(txn_date[6:8])

        # FIND-MEMBER
        m = 1
        while not (m > mem_cnt or mb_id[m] == member):
            m += 1
        if m > mem_cnt and m < 9:
            mem_cnt += 1
            mb_id[m] = member
            mb_name[m] = name
        else:
            if m < 9 and mb_name[m] != name:
                display(member + " WARNING: NAME DIFFERS [" + name[0:10]
                        + "] ON FILE [" + mb_name[m][0:10] + "]")

        if m > 8:
            display(member + " ERROR: MEMBER TABLE FULL")
            err_cnt = (err_cnt + 1) % 1000
            continue

        age_months = _trunc_signed(
            (hdr_yyyy * 12 + hdr_mm) - (txn_yyyy * 12 + txn_mm), 10 ** 5)
        if txn_dd > hdr_dd and age_months > 0:
            age_months -= 1
        status = ""

        if txn_type == "P":
            # EARN-PURCHASE
            base_pts = amount // 100
            if rank == "G":
                pts = (base_pts * 2) % (10 ** 7)
            elif rank == "S":
                pts = ((base_pts * 15) // 10) % (10 ** 7)
            elif rank == "B" or rank == " ":
                pts = base_pts
            else:
                display(member + " ERROR: BAD RANK " + rank)
                status = "REJECTED"
            if status != "REJECTED":
                if txn_dd in (10, 20, 30):
                    pts = (pts + base_pts) % (10 ** 7)
                if 0 <= age_months <= 21:
                    pass
                elif 22 <= age_months <= 24:
                    status = "EXPIRES SOON"
                else:
                    status = "EXPIRED"
        elif txn_type == "B":
            pts = amount
            if age_months > 6:
                status = "EXPIRED"
        elif txn_type == "R":
            # REDEEM-POINTS
            if amount > mb_balance[m]:
                display(member + " ERROR: INSUFFICIENT POINTS," + " BALANCE "
                        + _edit("-,---,--9", mb_balance[m]))
                err_cnt = (err_cnt + 1) % 1000
            else:
                mb_balance[m] = _trunc_signed(mb_balance[m] - amount, 10 ** 7)
                mb_redeemed[m] = (mb_redeemed[m] + amount) % (10 ** 7)
                display(member + " R " + chk + " USED " + _edit("Z,ZZZ,ZZ9", amount))
            continue
        else:
            display(member + " ERROR: BAD TYPE " + txn_type)
            err_cnt = (err_cnt + 1) % 1000
            continue

        if status == "REJECTED":
            err_cnt = (err_cnt + 1) % 1000
            continue
        mb_earned[m] = (mb_earned[m] + pts) % (10 ** 7)
        if status == "EXPIRED":
            mb_expired[m] = (mb_expired[m] + pts) % (10 ** 7)
        else:
            mb_balance[m] = _trunc_signed(mb_balance[m] + pts, 10 ** 7)
        age_disp = ("-" if age_months < 0 else "+") + "%05d" % abs(age_months)
        display(member + " " + txn_type + " " + chk + " PTS "
                + _edit("Z,ZZZ,ZZ9", pts) + " AGE " + age_disp + " "
                + status.ljust(14))

    # PRINT-MEMBER
    for m in range(1, mem_cnt + 1):
        name_len = 16
        while name_len != 0:
            if mb_name[m][name_len - 1] != " ":
                break
            name_len -= 1
        if name_len == 0:
            label = ("(NO NAME) " + mb_id[m])[:20].ljust(20)
        else:
            full = mb_name[m][0:name_len] + "/" + mb_id[m]
            label = full[:20].ljust(20)
            if len(full) > 20:
                display(mb_id[m] + " NOTE: LABEL TRUNCATED")
        display("MEMBER [" + label + "] NAME BYTES " + "%02d" % name_len)
        display("   EARNED " + "%07d" % mb_earned[m] + " EXPIRED "
                + "%07d" % mb_expired[m] + " REDEEMED " + "%07d" % mb_redeemed[m])
        status = ""
        if mb_balance[m] >= 10000:
            status = "GOLD CANDIDATE"
        display("   BALANCE  " + _edit("-,---,--9", mb_balance[m]) + " "
                + status.ljust(14))

    display("TRANSACTIONS " + "%03d" % txn_cnt + " ERRORS " + "%03d" % err_cnt)
    if err_cnt > 0:
        return_code = 4
    stdout.flush()
    return return_code


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

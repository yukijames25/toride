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


_VMOD = 10 ** 11      # S9(9)V99 in cents


def run(stdin, stdout, workdir):
    def display(s):
        stdout.write(s.encode("latin-1", "replace") + b"\n")

    return_code = 0

    # OPEN INPUT TRANS-FILE
    path = os.path.join(workdir, "TRANS.DAT")
    fs_trans = "00"
    data = b""
    try:
        if os.path.isdir(path):
            fs_trans = "37"
        else:
            with open(path, "rb") as fh:
                data = fh.read()
    except FileNotFoundError:
        fs_trans = "35"
    except PermissionError:
        fs_trans = "37"
    except OSError:
        fs_trans = "30"
    if fs_trans != "00":
        display("STOCKVAL: TRANS.DAT NOT AVAILABLE (" + fs_trans + ")")
        stdout.flush()
        return 12

    data = data.replace(b"\r", b"")
    lines = data.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    line_idx = 0

    # OPEN OUTPUT REPORT-FILE
    rpt = None
    try:
        rpt = open(os.path.join(workdir, "STOCK.RPT"), "wb")
    except OSError:
        rpt = None

    def write_report(text):
        rec = text[:72].ljust(72)
        if rpt is not None:
            try:
                rpt.write(rec.rstrip(" ").encode("latin-1", "replace") + b"\n")
            except OSError:
                pass

    # ITEM-TABLE (index 1..11)
    it_code = [" " * 6 for _ in range(12)]
    it_qty = [0] * 12
    it_avg = [0] * 12       # cents
    it_value = [0] * 12     # cents, signed

    seq = 0
    rejects = 0
    item_count = 0
    grand_value = 0
    grand_qty = 0
    bl_value_edit = " " * 15

    def new_average(i):
        # DIVIDE IT-VALUE BY IT-QTY GIVING IT-AVG ROUNDED ON SIZE ERROR ...
        if it_qty[i] == 0:
            it_avg[i] = 0
            it_value[i] = 0
            return
        q = abs(_round_div(it_value[i], it_qty[i]))
        if q > 9999999:
            it_avg[i] = 0
            it_value[i] = 0
        else:
            it_avg[i] = q

    while True:
        # 1000-READ-NEXT
        if line_idx >= len(lines):
            break
        raw = lines[line_idx].decode("latin-1")
        line_idx += 1
        rec = raw[:19].ljust(19)
        tr_type = rec[0:1]
        tr_item = rec[1:7]
        qty_x = rec[7:12]
        cost_x = rec[12:19]

        if seq == 9999:
            display("STOCKVAL: TRANSACTION LIMIT REACHED")
            break
        seq += 1

        reason = None
        move_value = 0
        i = 0
        tr_qty = 0

        if not _is_numeric(qty_x):
            reason = "QUANTITY NOT NUMERIC"
        else:
            tr_qty = int(qty_x)
            if tr_qty == 0 and tr_type != "C":
                reason = "ZERO QUANTITY"

        if reason is None:
            # 0600-FIND-ITEM
            i = 1
            while not (i > item_count or it_code[i] == tr_item):
                i += 1

            if tr_type == "R":
                # 2000-RECEIPT
                if not _is_numeric(cost_x):
                    reason = "COST NOT NUMERIC"
                else:
                    if i > item_count:
                        if item_count == 10:
                            reason = "ITEM TABLE FULL"
                        else:
                            item_count += 1
                            it_code[i] = tr_item
                    if reason is None:
                        tr_cost = int(cost_x)
                        move_value = _trunc_signed(tr_qty * tr_cost, _VMOD)
                        it_value[i] = _trunc_signed(it_value[i] + move_value, _VMOD)
                        new_qty = it_qty[i] + tr_qty
                        if new_qty > 999999:
                            it_value[i] = _trunc_signed(it_value[i] - move_value, _VMOD)
                            reason = "QUANTITY OVERFLOW"
                        else:
                            it_qty[i] = new_qty
                            new_average(i)
            elif tr_type == "I":
                # 3000-ISSUE
                if i > item_count:
                    reason = "ITEM NOT ON FILE"
                elif tr_qty > it_qty[i]:
                    reason = "INSUFFICIENT STOCK"
                else:
                    move_value = _trunc_signed(tr_qty * it_avg[i], _VMOD)
                    it_qty[i] = it_qty[i] - tr_qty
                    it_value[i] = _trunc_signed(it_value[i] - move_value, _VMOD)
                    move_value = _trunc_signed(0 - move_value, _VMOD)
                    if it_qty[i] == 0 and it_value[i] != 0:
                        dust = it_value[i]
                        display("ITEM " + tr_item + " ROUNDING WRITTEN OFF "
                                + _edit("+ZZ,ZZ9.99", dust))
                        it_value[i] = 0
            elif tr_type == "T":
                # 4000-RETURN
                if i > item_count:
                    reason = "ITEM NOT ON FILE"
                elif not _is_numeric(cost_x):
                    reason = "COST NOT NUMERIC"
                elif tr_qty > it_qty[i]:
                    reason = "INSUFFICIENT STOCK"
                else:
                    tr_cost = int(cost_x)
                    move_value = _trunc_signed(0 - (tr_qty * tr_cost), _VMOD)
                    it_value[i] = _trunc_signed(it_value[i] + move_value, _VMOD)
                    it_qty[i] = it_qty[i] - tr_qty
                    new_average(i)
            elif tr_type == "C":
                # 5000-COUNT
                if i > item_count:
                    reason = "ITEM NOT ON FILE"
                else:
                    count_diff = _trunc_signed(tr_qty - it_qty[i], 10 ** 6)
                    display("ITEM " + tr_item + " COUNT VARIANCE "
                            + _edit("+ZZZ,ZZ9", count_diff))
                    move_value = _trunc_signed(count_diff * it_avg[i], _VMOD)
                    it_qty[i] = tr_qty
                    it_value[i] = _trunc_signed(it_qty[i] * it_avg[i], _VMOD)
            else:
                reason = "UNKNOWN TRANSACTION TYPE"

        if reason is not None:
            # 1900-REJECT
            rejects = (rejects + 1) % 10000
            display("REJECT " + "%04d" % seq + " [" + tr_type + "] " + tr_item + " "
                    + reason[:24].ljust(24))
            continue

        # 6000-POST
        ledger = ("%04d" % seq + " " + tr_type + " " + tr_item
                  + _edit("ZZ,ZZ9", tr_qty)
                  + _edit("ZZZ,ZZZ,ZZ9.99-", move_value)
                  + _edit("ZZZ,ZZ9", it_qty[i])
                  + _edit("ZZ,ZZ9.99", it_avg[i])
                  + _edit("ZZZ,ZZZ,ZZ9.99-", it_value[i]))
        write_report(ledger)

    # 8000-END-OF-FILE
    for i in range(1, item_count + 1):
        bl_value_edit = _edit("ZZZ,ZZZ,ZZ9.99-", it_value[i])
        line = ("BALANCE " + it_code[i] + _edit("ZZZ,ZZ9", it_qty[i]) + " @ "
                + _edit("ZZ,ZZ9.99", it_avg[i]) + " = " + bl_value_edit)
        write_report(line)
        grand_qty = (grand_qty + it_qty[i]) % (10 ** 7)
        grand_value = _trunc_signed(grand_value + it_value[i], _VMOD)
    bl_value_edit = _edit("ZZZ,ZZZ,ZZ9.99-", grand_value)
    line = ("BALANCE " + "TOTAL " + _edit("ZZZ,ZZ9", grand_qty) + " @ "
            + _edit("ZZ,ZZ9.99", 0) + " = " + bl_value_edit)
    write_report(line)
    if rpt is not None:
        try:
            rpt.close()
        except OSError:
            pass
    display("TRANSACTIONS " + "%04d" % seq + " REJECTED " + "%04d" % rejects
            + " ITEMS " + "%02d" % item_count)
    display("STOCK VALUE" + bl_value_edit)
    if rejects > 0:
        return_code = 4
    stdout.flush()
    return return_code


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

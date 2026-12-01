import os
import sys

_DIGITS = "0123456789"


def _is_numeric(s):
    return len(s) > 0 and all(c in _DIGITS for c in s)


def _strunc(v, digits):
    m = 10 ** digits
    if v < 0:
        return -((-v) % m)
    return v % m


def _div_round(n, d):
    """n / d rounded half away from zero (d != 0)."""
    neg = (n < 0) != (d < 0)
    n = abs(n)
    d = abs(d)
    q = (2 * n + d) // (2 * d)
    return -q if neg else q


def _zed(n, digits, width):
    n = abs(n) % (10 ** digits)
    return "{:,}".format(n).rjust(width)


def _overpunch(v, digits):
    s = "%0*d" % (digits, abs(v) % (10 ** digits))
    if v < 0:
        s = s[:-1] + chr(ord("p") + int(s[-1]))
    return s


def _read_records(path, size):
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n")
    last_unterminated = True
    if parts and parts[-1] == b"":
        parts.pop()
        last_unterminated = False
    recs = []
    for idx, p in enumerate(parts):
        p = p.replace(b"\r", b"")
        if idx == len(parts) - 1 and last_unterminated and p == b"":
            continue
        s = p.decode("latin-1")
        recs.append(s[:size].ljust(size))
    return recs


def run(stdin, stdout, workdir):
    def display(s):
        stdout.write(s.encode("latin-1") + b"\n")

    in_path = os.path.join(workdir, "SALESTX.DAT")
    out_path = os.path.join(workdir, "SUMMARY.DAT")

    try:
        records = _read_records(in_path, 34)
    except FileNotFoundError:
        display("SALESAGG: NO INPUT FILE, STATUS 35")
        return 12
    except OSError:
        display("SALESAGG: NO INPUT FILE, STATUS 37")
        return 12

    st = {
        "first": True,
        "line": 0,
        "errors": 0,
        "prev_region": "  ",
        "prev_branch": "    ",
        "br_name": " " * 10,
        "br_qty": 0,
        "br_amt": 0,
        "br_returns": 0,
        "rg_qty": 0,
        "rg_amt": 0,
        "rg_branches": 0,
        "gr_qty": 0,
        "gr_amt": 0,
    }
    share = []
    rc = 0

    with open(out_path, "wb") as out:

        def branch_break():
            amt = st["br_amt"]
            qty = st["br_qty"]
            if qty == 0:
                avg = 0
            else:
                avg = _div_round(amt * 100, qty)
                if abs(avg) > 99999999:
                    avg = 0
            a = abs(avg)
            avg_ed = ("{:,}".format(a // 100) + "." + "%02d" % (a % 100)).rjust(10)
            avg_ed += "-" if avg < 0 else " "
            line = ("  " + st["prev_region"] + "-" + st["prev_branch"] + " "
                    + st["br_name"]
                    + _zed(qty, 6, 7)
                    + _zed(amt, 10, 12) + ("-" if amt < 0 else " ")
                    + avg_ed
                    + " RET "
                    + str(st["br_returns"]).rjust(3))
            display(line)
            sm = (st["prev_region"] + st["prev_branch"] + st["br_name"]
                  + "%06d" % qty
                  + _overpunch(amt, 9)
                  + "%03d" % st["br_returns"])
            out.write(sm.rstrip(" ").encode("latin-1") + b"\n")
            if len(share) < 20:
                share.append((st["prev_region"] + st["prev_branch"],
                              st["br_name"], amt))
            st["rg_qty"] = (st["rg_qty"] + qty) % (10 ** 7)
            st["rg_amt"] = _strunc(st["rg_amt"] + amt, 9)
            st["rg_branches"] = (st["rg_branches"] + 1) % 1000
            st["br_qty"] = 0
            st["br_amt"] = 0
            st["br_returns"] = 0

        def region_break():
            amt = st["rg_amt"]
            line = ("* REGION " + st["prev_region"] + " BRANCHES "
                    + str(st["rg_branches"]).rjust(3)
                    + _zed(st["rg_qty"], 7, 9)
                    + "{:,}".format(abs(amt)).rjust(12, "*")
                    + ("CR" if amt < 0 else "  "))
            display(line)
            st["gr_qty"] = (st["gr_qty"] + st["rg_qty"]) % (10 ** 8)
            st["gr_amt"] = _strunc(st["gr_amt"] + amt, 10)
            st["rg_qty"] = 0
            st["rg_amt"] = 0
            st["rg_branches"] = 0

        display("SALES SUMMARY BY REGION AND BRANCH")

        for rec in records:
            st["line"] = (st["line"] + 1) % 100000
            region = rec[0:2]
            branch = rec[2:6]
            key = rec[0:6]
            br_name = rec[6:16]
            product = rec[16:21]
            qty_x = rec[21:25]
            sign = rec[25]
            amt_x = rec[26:34]

            if not _is_numeric(qty_x) or not _is_numeric(amt_x):
                display("LINE " + "%05d" % st["line"] + " INVALID DATA - SKIPPED")
                st["errors"] = (st["errors"] + 1) % 100000
                continue
            if sign != "+" and sign != "-" and sign != " ":
                display("LINE " + "%05d" % st["line"] + " INVALID SIGN - SKIPPED")
                st["errors"] = (st["errors"] + 1) % 100000
                continue

            new_key = False
            if st["first"]:
                st["first"] = False
                new_key = True
            else:
                prev_key = st["prev_region"] + st["prev_branch"]
                if key < prev_key:
                    display("LINE " + "%05d" % st["line"]
                            + " OUT OF SEQUENCE - SKIPPED")
                    st["errors"] = (st["errors"] + 1) % 100000
                    continue
                if key != prev_key:
                    if region != st["prev_region"]:
                        branch_break()
                        region_break()
                    else:
                        branch_break()
                    new_key = True
            if new_key:
                st["prev_region"] = region
                st["prev_branch"] = branch
                st["br_name"] = br_name

            qty = int(qty_x)
            amt = int(amt_x)
            if product != "MISC " and product != "SVC  ":
                st["br_qty"] = (st["br_qty"] + qty) % (10 ** 6)
            if sign == "-":
                st["br_amt"] = _strunc(st["br_amt"] - amt, 9)
                st["br_returns"] = (st["br_returns"] + 1) % 1000
            else:
                st["br_amt"] = _strunc(st["br_amt"] + amt, 9)

        if st["first"]:
            display("NO VALID SALES DATA")
            rc = 2
        else:
            branch_break()
            region_break()
            gr_amt = st["gr_amt"]
            gl_amt = "{:,}".format(abs(gr_amt))
            if gr_amt < 0:
                gl_amt = "-" + gl_amt
            display("** GRAND TOTAL".ljust(24)
                    + _zed(st["gr_qty"], 8, 10)
                    + gl_amt.rjust(13))
            for key, name, amt in share:
                size_error = False
                r = 0
                if gr_amt == 0:
                    size_error = True
                else:
                    r = _div_round(amt * 1000, gr_amt)
                    if abs(r) > 9999:
                        size_error = True
                if size_error:
                    display("SHARE " + key + " " + name[0:6] + "   N/A")
                    continue
                a = abs(r)
                ed = str(a // 10) + "." + str(a % 10)
                if r < 0:
                    ed = "-" + ed
                display("SHARE " + key + " " + name[0:6] + ed.rjust(6) + "%")
            if st["errors"] > 0:
                display("LINES SKIPPED " + "%05d" % st["errors"])
                rc = 4

    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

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


def _before_space(s):
    i = s.find(" ")
    return len(s) if i < 0 else i


def _fit(s, size):
    return s[:size].ljust(size)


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


def _region(n):
    if n == 1:
        return "HOKKAIDO"
    if 2 <= n <= 7:
        return "TOHOKU"
    if 8 <= n <= 14:
        return "KANTO"
    if 15 <= n <= 23:
        return "CHUBU"
    if 24 <= n <= 30:
        return "KINKI"
    if 31 <= n <= 35:
        return "CHUGOKU"
    if 36 <= n <= 39:
        return "SHIKOKU"
    if 40 <= n <= 47:
        return "KYUSHU"
    return None


def run(stdin, stdout, workdir):
    def display(s):
        stdout.write(s.encode("latin-1") + b"\n")

    in_path = os.path.join(workdir, "CUSTIN.DAT")
    out_path = os.path.join(workdir, "CUSTOUT.DAT")

    try:
        records = _read_records(in_path, 80)
    except FileNotFoundError:
        display("REFORMAT: CUSTIN.DAT NOT FOUND, STATUS 35")
        return 12
    except OSError:
        display("REFORMAT: CUSTIN.DAT NOT FOUND, STATUS 37")
        return 12

    state = {
        "line_no": 0,
        "written": 0,
        "rejected": 0,
        "skipped": 0,
        "truncated": 0,
        "hash": 0,
    }

    def edit(rec):
        """Returns (reason, None) on reject or (None, (host_record, balance))."""
        parts = rec.split(",")
        if len(parts) > 1 and parts[-1] == "":
            # source exhausted right after the last delimiter
            parts.pop()
        sizes = [8, 24, 4, 10, 12, 4, 10]
        fields = [" " * sz for sz in sizes]
        cnt = 0
        for i in range(min(len(parts), 7)):
            fields[i] = _fit(parts[i], sizes[i])
            cnt += 1
        f_id, f_name, f_pref, f_postal, f_bal, f_status, _f_extra = fields
        if cnt != 6:
            return ("WRONG FIELD COUNT", None)

        # EDIT-ID
        wlen = _before_space(f_id)
        if wlen == 0 or wlen > 6:
            return ("ID LENGTH", None)
        id_rj = f_id[:wlen].rjust(6)
        # replace leading spaces by zero
        stripped = id_rj.lstrip(" ")
        id_rj = "0" * (6 - len(stripped)) + stripped
        if not _is_numeric(id_rj):
            return ("ID NOT NUMERIC", None)
        hr_id = id_rj

        # EDIT-NAME
        wlen = len(f_name.rstrip(" "))
        if wlen == 0:
            return ("NAME MISSING", None)
        hr_name = f_name[:12]
        hr_cut = " "
        if wlen > 12:
            hr_cut = "T"
            state["truncated"] = (state["truncated"] + 1) % 10000

        # EDIT-PREFECTURE
        if not _is_numeric(f_pref[0:2]) or f_pref[2:4] != "  ":
            return ("PREFECTURE CODE", None)
        region = _region(int(f_pref[0:2]))
        if region is None:
            return ("PREFECTURE RANGE", None)
        hr_region = region.ljust(8)

        # EDIT-POSTAL
        hyphens = f_postal.count("-")
        post1 = " " * 5
        post2 = " " * 5
        if hyphens == 0:
            post1 = _fit(f_postal[0:3], 5)
            post2 = _fit(f_postal[3:8], 5)
        else:
            pp = f_postal.split("-")
            post1 = _fit(pp[0], 5)
            if len(pp) > 1:
                if not (len(pp) == 2 and pp[1] == ""):
                    post2 = _fit(pp[1], 5)
        if (_is_numeric(post1[0:3]) and post1[3:5] == "  "
                and _is_numeric(post2[0:4]) and post2[4] == " "
                and hyphens < 2 and f_postal[8:10] == "  "):
            hr_postal = post1[0:3] + "-" + post2[0:4]
        else:
            return ("POSTAL CODE", None)

        # EDIT-BALANCE
        wlen = _before_space(f_bal)
        start = 1
        if f_bal[0] == "-":
            start = 2
            wlen -= 1
        if wlen == 0 or wlen > 9:
            return ("BALANCE LENGTH", None)
        bal_rj = f_bal[start - 1:start - 1 + wlen].rjust(9)
        stripped = bal_rj.lstrip(" ")
        bal_rj = "0" * (9 - len(stripped)) + stripped
        if not _is_numeric(bal_rj):
            return ("BALANCE NOT NUMERIC", None)
        if start == 2:
            balance = -int(bal_rj)
        else:
            balance = int(bal_rj)

        # EDIT-STATUS
        conv = {"a": "A", "s": "S", "c": "C"}
        f_status = "".join(conv.get(c, c) for c in f_status)
        hr_status = f_status[0]
        if f_status[1:4] != "   " or hr_status not in ("A", "S", "C"):
            return ("STATUS CODE", None)
        if hr_status == "C" and balance != 0:
            display("LINE " + "%04d" % state["line_no"]
                    + " WARNING - CLOSED ACCOUNT WITH BALANCE")

        host = (hr_id + hr_name + hr_region + hr_postal
                + "%09d" % abs(balance) + ("-" if balance < 0 else "+")
                + hr_status + hr_cut)
        return (None, (host, balance))

    with open(out_path, "wb") as out:
        def write_rec(s):
            s = _fit(s, 46).rstrip(" ")
            out.write(s.encode("latin-1") + b"\n")

        for rec in records:
            state["line_no"] = (state["line_no"] + 1) % 10000
            if rec[0] == "#":
                state["skipped"] = (state["skipped"] + 1) % 10000
                continue
            reason, result = edit(rec)
            if reason is not None:
                state["rejected"] = (state["rejected"] + 1) % 10000
                display("LINE " + "%04d" % state["line_no"] + " REJECTED - "
                        + reason[:22].ljust(22) + " [" + rec[0:24] + "]")
            else:
                host, balance = result
                write_rec(host)
                state["written"] = (state["written"] + 1) % 1000000
                state["hash"] = _strunc(state["hash"] + balance, 11)

        h = state["hash"]
        trailer = ("999999" + "*TRAILER*".ljust(12)
                   + "%06d" % state["written"]
                   + "%011d" % abs(h) + ("-" if h < 0 else "+")
                   + " " * 10)
        write_rec(trailer)

    display("LINES READ     " + "%04d" % state["line_no"])
    display("COMMENTS       " + "%04d" % state["skipped"])
    display("WRITTEN        " + "%06d" % state["written"])
    display("REJECTED       " + "%04d" % state["rejected"])
    display("NAMES CUT      " + "%04d" % state["truncated"])
    h = state["hash"]
    ed = "{:,}".format(abs(h))
    if h < 0:
        ed = "-" + ed
    display("BALANCE TOTAL " + ed.rjust(15))
    rc = 0
    if state["rejected"] > 0:
        rc = 4
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

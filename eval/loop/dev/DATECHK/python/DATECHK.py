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


def _num(v, digits):
    """Unsigned numeric field as displayed (digits only)."""
    return str(abs(v) % (10 ** digits)).zfill(digits).encode("ascii")


def _edit_diff(val):
    """PIC +ZZZ,ZZ9"""
    mag = abs(val) % 1000000
    neg = val < 0 and mag != 0
    digs = str(mag).zfill(6)
    out = ["-" if neg else "+"]
    suppress = True
    pic = "ZZZ,ZZ9"
    di = 0
    for c in pic:
        if c == "Z":
            dg = digs[di]
            di += 1
            if suppress and dg == "0":
                out.append(" ")
            else:
                suppress = False
                out.append(dg)
        elif c == ",":
            out.append(" " if suppress else ",")
        else:
            out.append(digs[di])
            di += 1
            suppress = False
    return "".join(out).encode("ascii")


_DIM = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
_DOW = [b"MON", b"TUE", b"WED", b"THU", b"FRI", b"SAT", b"SUN"]


def run(stdin, stdout, workdir):
    inp = _Input(stdin)

    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    state = {"line_no": 0, "errors": 0, "serial": 0}

    def check_date(date_x):
        """3000-CHECK-DATE. Returns True when the date is valid."""
        no = _num(state["line_no"], 2)
        valid = True
        leap = False
        year = month = day = 0
        if not date_x.isdigit():
            display(no, b" [", date_x, b"] NOT NUMERIC")
            valid = False
        else:
            year = int(date_x[0:4])
            month = int(date_x[4:6])
            day = int(date_x[6:8])
            if year < 1900 or year > 2099:
                display(no, b" [", date_x, b"] BAD YEAR")
                valid = False
            else:
                if not (1 <= month <= 12):
                    display(no, b" [", date_x, b"] BAD MONTH")
                    valid = False
        if valid:
            r4 = year % 4
            r100 = year % 100
            r400 = year % 400
            if r4 == 0 and (r100 != 0 or r400 == 0):
                leap = True
            max_day = _DIM[month - 1]
            if leap and month == 2:
                max_day += 1
            if day < 1 or day > max_day:
                display(no, b" [", date_x, b"] BAD DAY, MAX ",
                        _num(max_day, 2))
                valid = False
        if valid:
            # ------------- 4000-SERIAL-AND-REPORT -------------
            y1 = year - 1
            l4 = y1 // 4
            l100 = y1 // 100
            l400 = y1 // 400
            serial = ((year - 1900) * 365 + l4 - l100 + l400 - 460 + day)
            serial = abs(serial) % 1000000
            m = 1
            while not (m >= month):
                serial = (serial + _DIM[m - 1]) % 1000000
                m += 1
            if leap and month > 2:
                serial = (serial + 1) % 1000000
            dow_ix = ((serial - 1) % 7) + 1
            if month == 1 and 1 <= day <= 3:
                text = b"NEW YEAR"
            elif month == 5 and 3 <= day <= 5:
                text = b"GOLDEN WK"
            elif month == 12 and 29 <= day <= 31:
                text = b"YEAR END"
            elif month == 2 and day == 29:
                text = b"LEAP DAY"
            else:
                if dow_ix in (6, 7):
                    text = b"WEEKEND"
                else:
                    text = b"BUSINESS"
            state["serial"] = serial
            display(no, b" ", date_x[0:4], b"/", date_x[4:6], b"/",
                    date_x[6:8], b" ", _DOW[dow_ix - 1], b" SERIAL ",
                    _num(serial, 6), b" ", text.ljust(10, b" "))
        else:
            state["errors"] = (state["errors"] + 1) % 100
        return valid

    def pair(line):
        """2000-PAIR"""
        in_date1 = line[0:8]
        in_date2 = line[8:16]
        if not check_date(in_date1):
            return
        serial_1 = state["serial"]
        if in_date2 == b" " * 8:
            return
        if not check_date(in_date2):
            return
        diff = state["serial"] - serial_1
        abs_diff = abs(diff)
        weeks = (abs_diff // 7) % 100000
        days = abs_diff % 7
        if diff == 0:
            note = b"SAME DAY"
        elif diff > 0 and abs_diff > 365:
            note = b"OVER A YEAR ON"
        elif diff > 0 and abs_diff <= 365:
            note = b"LATER"
        elif diff < 0 and abs_diff > 365:
            note = b"OVER A YEAR BACK"
        else:
            note = b"EARLIER"
        signed_disp = (b"-" if diff < 0 else b"+") + _num(diff, 6)
        display(b"  DAYS ", _edit_diff(diff), b" (", signed_disp, b") = ",
                _num(weeks, 5), b" WEEKS ", _num(days, 1), b" DAYS ",
                note.ljust(16, b" "))

    def read_line():
        line = inp.accept(24)
        eof = (line == b" " * 24) or (line[0:3] == b"END")
        return line, eof

    line, end_of_input = read_line()
    while not (end_of_input or state["line_no"] >= 30):
        state["line_no"] = (state["line_no"] + 1) % 100
        pair(line)
        line, end_of_input = read_line()

    display(b"LINES ", _num(state["line_no"], 2), b" INVALID DATES ",
            _num(state["errors"], 2))
    rc = 0
    if state["errors"] > 0:
        rc = 4
    try:
        stdout.flush()
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

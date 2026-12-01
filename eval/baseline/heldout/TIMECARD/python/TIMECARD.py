import os
import sys

_DIGITS = "0123456789"
_DAY_ABBR = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def _is_numeric(s):
    return len(s) > 0 and all(c in _DIGITS for c in s)


def _div_round(n, d):
    """Non-negative n / positive d, rounded half up."""
    return (2 * n + d) // (2 * d)


def _zed(n, digits, width):
    n = n % (10 ** digits)
    return "{:,}".format(n).rjust(width)


def _time_ed(hh, mm):
    return str(hh % 100).rjust(2) + ":" + "%02d" % (mm % 100)


def _hours_ed(cents):
    cents = cents % 100000
    return str(cents // 100).rjust(3) + "." + "%02d" % (cents % 100)


def run(stdin, stdout, workdir):
    def display(s):
        stdout.write(s.encode("latin-1") + b"\n")

    def accept(size):
        line = stdin.readline()
        if not line:
            return " " * size
        if line.endswith(b"\n"):
            line = line[:-1]
        s = line.decode("latin-1")
        return s[:size].ljust(size)

    st = {
        "open": False,
        "cur_emp": " " * 5,
        "cur_rate": 0,
        "lines": 0,
        "errors": 0,
        "emp_count": 0,
        "reg": 0,
        "ot": 0,
        "hol": 0,
        "days": 0,
    }
    wd_used = ["N"] * 8
    wd_worked = [0] * 8

    def card_no():
        return "%03d" % st["lines"]

    def week_summary():
        if st["days"] == 0:
            display("  NO DAYS WORKED FOR " + st["cur_emp"])
            return
        if st["reg"] > 2400:
            st["ot"] = (st["ot"] + st["reg"] - 2400) % 100000
            st["reg"] = 2400
            display("  WEEKLY 40 HOUR LIMIT APPLIED")
        total = st["reg"] + st["ot"] + st["hol"]
        days = st["days"]
        rate = st["cur_rate"]
        hours_t = (total * 100 // (60 * days)) % 100000
        hours_r = _div_round(total * 100, 60 * days) % 100000
        reg_pay = _div_round(st["reg"] * rate, 60) % 10000000
        ot_pay = _div_round(st["ot"] * rate * 125, 6000) % 10000000
        hol_pay = _div_round(st["hol"] * rate * 135, 6000) % 10000000
        gross = (reg_pay + ot_pay + hol_pay) % 10000000
        display("  DAYS " + str(days) + " AVG HOURS " + _hours_ed(hours_t)
                + " (ROUNDED " + _hours_ed(hours_r) + ")")
        display("  MINUTES REG " + "%05d" % st["reg"] + " OT " + "%05d" % st["ot"]
                + " HOL " + "%05d" % st["hol"])
        display("  REGULAR PAY  " + _zed(reg_pay, 7, 9))
        display("  OVERTIME PAY " + _zed(ot_pay, 7, 9))
        display("  HOLIDAY PAY  " + _zed(hol_pay, 7, 9))
        display("  GROSS PAY    " + _zed(gross, 7, 9))

    def employee(body):
        emp_id = body[0:5]
        rate_x = body[5:9]
        if st["open"]:
            week_summary()
        st["open"] = False
        if not _is_numeric(rate_x):
            display("CARD " + card_no() + ": RATE NOT NUMERIC FOR " + emp_id)
            st["errors"] = (st["errors"] + 1) % 1000
            return
        if int(rate_x) < 900:
            display("CARD " + card_no() + ": RATE BELOW MINIMUM FOR " + emp_id)
            st["errors"] = (st["errors"] + 1) % 1000
            return
        st["open"] = True
        st["cur_emp"] = emp_id
        st["cur_rate"] = int(rate_x)
        st["emp_count"] = (st["emp_count"] + 1) % 1000
        st["reg"] = 0
        st["ot"] = 0
        st["hol"] = 0
        st["days"] = 0
        for i in range(7):
            wd_used[i] = "N"
            wd_worked[i] = 0
        display("EMPLOYEE " + st["cur_emp"] + " RATE " + "%04d" % st["cur_rate"])

    def day(body):
        """Returns True when the card was posted, False on error."""
        day_name = body[0:3]
        in_x = body[3:7]
        out_x = body[7:11]
        break_x = body[11:14]
        flag = body[14]
        if not st["open"]:
            display("CARD " + card_no() + ": NO EMPLOYEE FOR DAY CARD")
            return False
        dx = 1
        while not (dx > 7 or _DAY_ABBR[dx - 1] == day_name):
            dx += 1
        if dx > 7:
            display("CARD " + card_no() + ": BAD DAY [" + day_name + "]")
            return False
        if wd_used[dx - 1] == "Y":
            display("CARD " + card_no() + ": DUPLICATE " + day_name)
            return False
        if break_x == "   ":
            break_x = "000"
        if (not _is_numeric(in_x) or not _is_numeric(out_x)
                or not _is_numeric(break_x)):
            display("CARD " + card_no() + ": TIME NOT NUMERIC")
            return False
        hh, mm = divmod(int(in_x), 100)
        if hh > 23 or mm > 59:
            display("CARD " + card_no() + ": BAD CLOCK-IN " + in_x)
            return False
        in_min = hh * 60 + mm
        hh, mm = divmod(int(out_x), 100)
        if hh > 23 or mm > 59:
            display("CARD " + card_no() + ": BAD CLOCK-OUT " + out_x)
            return False
        out_min = hh * 60 + mm
        note = ""
        q, r = divmod(in_min, 15)
        if r > 0:
            in_min = (q + 1) * 15
        q, r = divmod(out_min, 15)
        out_min = q * 15
        if out_min <= in_min:
            out_min += 1440
            note = "OVERNIGHT"
        span = out_min - in_min
        brk = int(break_x)
        if brk > span:
            display("CARD " + card_no() + ": BREAK EXCEEDS SHIFT")
            return False
        if span > 480 and brk < 60:
            brk = 60
            note = "BREAK SET TO 60"
        elif span > 360 and brk < 45:
            brk = 45
            note = "BREAK SET TO 45"
        worked = span - brk
        if worked > 960:
            display("CARD " + card_no() + ": SHIFT OVER 16 HOURS")
            return False

        # 3300-POST-DAY
        wd_used[dx - 1] = "Y"
        wd_worked[dx - 1] = worked
        st["days"] = (st["days"] + 1) % 10
        if flag == "H" or day_name == "SUN":
            st["hol"] = (st["hol"] + worked) % 100000
        elif worked > 480:
            st["reg"] = (st["reg"] + 480) % 100000
            st["ot"] = (st["ot"] + worked - 480) % 100000
        else:
            st["reg"] = (st["reg"] + worked) % 100000
        time_in = _time_ed(in_min // 60, in_min % 60)
        time_worked = _time_ed(worked // 60, worked % 60)
        display("  " + day_name + " IN " + time_in + " WORKED " + time_worked
                + " " + flag + " " + note.ljust(16))
        return True

    while st["lines"] < 150:
        card = accept(30)
        if card == " " * 30 or card[0:3] == "END":
            break
        st["lines"] += 1
        ctype = card[0]
        body = card[1:30]
        if ctype == "E":
            employee(body)
        elif ctype == "D":
            if not day(body):
                st["errors"] = (st["errors"] + 1) % 1000
        else:
            display("CARD " + card_no() + ": UNKNOWN CARD TYPE")
            st["errors"] = (st["errors"] + 1) % 1000

    if st["open"]:
        week_summary()
    display("EMPLOYEES " + "%03d" % st["emp_count"] + " CARDS " + "%03d" % st["lines"]
            + " ERRORS " + "%03d" % st["errors"])
    rc = 0
    if st["errors"] > 0:
        rc = 4
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

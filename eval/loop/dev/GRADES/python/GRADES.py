#!/usr/bin/env python3
"""GRADES - exam score statistics and ranking table (translated from COBOL)."""
import os
import sys


def _accept(stdin, size):
    """ACCEPT into an alphanumeric group item of the given size."""
    line = stdin.readline(8191)
    if not line:
        return b" " * size
    if line.endswith(b"\n"):
        line = line[:-1]
    return line[:size].ljust(size, b" ")


def _is_numeric(b):
    if len(b) == 0:
        return False
    for c in b:
        if c < 0x30 or c > 0x39:
            return False
    return True


def _round_div(n, d):
    """n / d rounded half away from zero (n >= 0, d > 0)."""
    return (2 * n + d) // (2 * d)


def _zz9(v):
    """PIC ZZ9."""
    return (b"%3d" % (v % 1000))


def _z9(v):
    """PIC Z9."""
    return (b"%2d" % (v % 100))


def _zz9_9(tenths):
    """PIC ZZ9.9 from a value in tenths."""
    tenths %= 10000
    return (b"%3d" % (tenths // 10)) + b"." + (b"%d" % (tenths % 10))


def run(stdin, stdout, workdir):
    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    def finish(code):
        try:
            stdout.flush()
        except Exception:
            pass
        return code

    table = []          # entries: (name, score, grade)
    line_count = 0
    absent = 0
    errors = 0
    total = 0
    passed = 0

    def read_line():
        line = _accept(stdin, 20)
        eof = (line == b" " * 20) or (line[0:3] == b"END")
        return line, eof

    line, eof = read_line()
    while not (eof or line_count >= 30):
        line_count += 1
        lno = b"%02d" % line_count
        in_name = line[0:10]
        score_x = line[10:13]

        # ---- 2000-STORE ----
        if score_x == b"ABS":
            absent += 1
        elif score_x == b"   ":
            display(b"LINE ", lno, b" ", in_name, b" ERROR: MISSING SCORE")
            errors += 1
        else:
            # INSPECT ... REPLACING LEADING SPACE BY "0"
            n = 0
            while n < 3 and score_x[n:n + 1] == b" ":
                n += 1
            score_x = b"0" * n + score_x[n:]
            if not _is_numeric(score_x):
                display(b"LINE ", lno, b" ", in_name,
                        b" ERROR: SCORE NOT NUMERIC")
                errors += 1
            else:
                score = int(score_x)
                if score > 100:
                    display(b"LINE ", lno, b" ", in_name,
                            b" ERROR: SCORE OVER 100")
                    errors += 1
                elif len(table) >= 20:
                    display(b"LINE ", lno, b" ", in_name,
                            b" IGNORED: TABLE FULL")
                else:
                    total += score
                    if 90 <= score <= 100:
                        grade = b"A"
                    elif 80 <= score <= 89:
                        grade = b"B"
                    elif 70 <= score <= 79:
                        grade = b"C"
                    elif 60 <= score <= 69:
                        grade = b"D"
                    else:
                        grade = b"F"
                    table.append((in_name, score, grade))
                    if grade in (b"A", b"B", b"C", b"D"):
                        passed += 1

        line, eof = read_line()

    count = len(table)
    if count == 0:
        display(b"NO VALID SCORES")
        return finish(8)

    # ---- 3000-SORT (bubble sort, descending score) ----
    i = 1
    while not (i >= count):
        j = 1
        while not (j > count - i):
            if table[j - 1][1] < table[j][1]:
                table[j - 1], table[j] = table[j], table[j - 1]
            j += 1
        i += 1

    # ---- 4000-RANKING ----
    display(b"RK  SHORT NAME       SCR G KEY   BAR")
    rank = 0
    for idx in range(count):
        name, score, grade = table[idx]
        if idx == 0:
            rank = 1
        elif score != table[idx - 1][1]:
            rank = idx + 1
        short = name[4:10]
        key = (b"%03d" % score).ljust(5, b" ")
        bar_len = score // 10
        if bar_len == 0:
            display(_z9(rank), b" ", short, b" ", name, b" ", _zz9(score),
                    b" ", grade, b" ", key)
        else:
            display(_z9(rank), b" ", short, b" ", name, b" ", _zz9(score),
                    b" ", grade, b" ", key, b" ", b"*" * bar_len)

    # ---- 5000-STATISTICS ----
    avg_int = (total // count) % 1000
    avg_rem = (total % count) % 100
    avg_r = _round_div(total * 10, count) % 10000
    avg_t = ((total * 10) // count) % 10000
    half = count // 2
    odd = count % 2
    if odd == 1:
        median = table[half][1] * 10
    else:
        median = (table[half - 1][1] + table[half][1]) * 5
    pass_pct = _round_div(passed * 1000, count) % 10000

    display(b"STUDENTS ", b"%02d" % count, b" ABSENT ", b"%02d" % absent,
            b" ERRORS ", b"%02d" % errors)
    display(b"SUM ", b"%05d" % total, b" QUOTIENT ", b"%03d" % avg_int,
            b" REMAINDER ", b"%02d" % avg_rem)
    display(b"AVERAGE ROUNDED   ", _zz9_9(avg_r))
    display(b"AVERAGE TRUNCATED ", _zz9_9(avg_t))
    display(b"MEDIAN            ", _zz9_9(median))
    display(b"PASS RATE PERCENT ", _zz9_9(pass_pct))
    high = table[0][1]
    low = table[count - 1][1]
    spread = high - low
    display(b"HIGH ", b"%03d" % high, b" LOW ", b"%03d" % low,
            b" SPREAD ", b"%03d" % spread)

    rc = 0
    if errors > 0:
        rc = 4
    return finish(rc)


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

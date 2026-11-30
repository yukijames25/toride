import os
import sys

_DIGITS = "0123456789"
_BANK_WEIGHTS = [3, 1, 3, 1, 3, 1]


def _is_numeric(s):
    return len(s) > 0 and all(c in _DIGITS for c in s)


def _upper(s):
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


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

    lines = 0
    valid_cnt = 0
    invalid_cnt = 0
    format_cnt = 0

    while lines < 200:
        rec = accept(40)
        in_scheme = rec[0:5]
        in_sep = rec[5]
        in_number = rec[6:30]
        if rec == " " * 40 or in_scheme == "QUIT ":
            break
        lines += 1
        scheme = _upper(in_scheme)
        is_mod11 = scheme == "MOD11"

        error_text = None
        digits = ""
        hyphens = 0
        expected = " "

        # C-EXTRACT-DIGITS
        if in_sep != " " or in_number[0] == " ":
            error_text = "NUMBER MUST START IN COLUMN 7"
        else:
            idx = in_number.find(" ")
            if idx < 0:
                part1 = in_number
                part2 = ""
            else:
                part1 = in_number[:idx]
                rest = in_number[idx:].lstrip(" ")
                if rest:
                    j = rest.find(" ")
                    part2 = rest if j < 0 else rest[:j]
                else:
                    part2 = ""
            part1 = part1.ljust(24)
            if part2.strip(" ") != "":
                error_text = "EMBEDDED BLANK IN NUMBER"
            else:
                hyphens = part1.count("-")
                for p in range(1, 25):
                    ch = part1[p - 1]
                    if ch == "-" or ch == " ":
                        pass
                    elif ch in _DIGITS or ((ch == "X" or ch == "x") and is_mod11):
                        if len(digits) == 20:
                            error_text = "MORE THAN 20 DIGITS"
                        else:
                            digits += ch
                    else:
                        error_text = "BAD CHARACTER AT POSITION " + "%02d" % p
                    if error_text is not None:
                        break
                digits = digits.replace("x", "X")

        wlen = len(digits)

        if error_text is None:
            if scheme == "LUHN ":
                if wlen < 12 or wlen > 19:
                    error_text = "LUHN NEEDS 12-19 DIGITS"
                else:
                    total = 0
                    double = True
                    p = wlen - 1
                    while p != 0:
                        d = int(digits[p - 1])
                        if double:
                            product = d * 2
                            if product > 9:
                                product -= 9
                            double = False
                        else:
                            product = d
                            double = True
                        total += product
                        p -= 1
                    rem = total % 10
                    check_n = 10 - rem
                    if check_n == 10:
                        check_n = 0
                    expected = str(check_n % 10)
            elif scheme == "MOD11":
                if wlen != 10:
                    error_text = "MOD11 NEEDS 10 CHARACTERS"
                elif not _is_numeric(digits[0:9]):
                    error_text = "X ALLOWED ONLY AS CHECK DIGIT"
                else:
                    total = 0
                    for p in range(1, 10):
                        d = int(digits[p - 1])
                        total += d * (11 - p)
                    rem = total % 11
                    check_n = 11 - rem
                    if check_n == 11:
                        expected = "0"
                    elif check_n == 10:
                        expected = "X"
                    else:
                        expected = str(check_n % 10)
            elif scheme == "BANK7":
                if wlen != 7:
                    error_text = "BANK7 NEEDS 7 DIGITS"
                else:
                    total = 0
                    for p in range(1, 7):
                        d = int(digits[p - 1])
                        total += d * _BANK_WEIGHTS[p - 1]
                    rem = total % 10
                    if rem == 0:
                        expected = "0"
                    else:
                        expected = str(10 - rem)
            else:
                error_text = "UNKNOWN SCHEME"

        if error_text is not None:
            format_cnt += 1
            display(in_scheme + " [" + in_number + "] FORMAT ERROR: "
                    + error_text[:30].ljust(30))
        else:
            actual = digits[wlen - 1]
            mask = ("*" * (wlen - 4) + digits[wlen - 4:wlen]).ljust(20)
            head = (scheme + " " + mask + " LEN " + "%02d" % wlen
                    + " HYPHENS " + "%02d" % hyphens)
            if actual == expected:
                valid_cnt += 1
                display(head + " VALID")
            else:
                invalid_cnt += 1
                display(head + " INVALID - CHECK DIGIT " + actual
                        + " EXPECTED " + expected)

    display("VALID " + "%03d" % valid_cnt + " INVALID " + "%03d" % invalid_cnt
            + " FORMAT ERRORS " + "%03d" % format_cnt)
    rc = 0
    if format_cnt > 0:
        rc = 8
    elif invalid_cnt > 0:
        rc = 4
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

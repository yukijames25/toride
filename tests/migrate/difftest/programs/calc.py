"""Hand-written faithful Python equivalent of calc.cob (contract 3)."""
import os
import sys

ROUND_HALF_UP = "half-up"
ROUND_HALF_EVEN = "half-even"
ROUNDING = ROUND_HALF_UP
AMOUNT_MODULUS = 10 ** 9       # PIC 9(7)V99 keeps 9 digits (high-order truncation)
FEE_LIMIT_INCLUSIVE = True     # WS-AMOUNT >= 1000


def accept(stdin, size):
    """ACCEPT into a group item: one line, cut at NUL, space padded / truncated."""
    line = stdin.readline()
    if line.endswith(b"\n"):
        line = line[:-1]
    nul = line.find(b"\x00")
    if nul >= 0:
        line = line[:nul]
    return line[:size].ljust(size, b" ")


def div_round(num, den, mode):
    q, r = divmod(num, den)
    twice = 2 * r
    if twice > den or (twice == den and (mode == ROUND_HALF_UP or q % 2 == 1)):
        q += 1
    return q


def edit(value, int_width):
    return b"%*d.%02d" % (int_width, value // 100, value % 100)


def run(stdin, stdout, workdir):
    total = 0
    count = 0
    errors = 0
    lines = 0

    def read():
        nonlocal lines
        lines = (lines + 1) % 10000
        return accept(stdin, 17)

    rec = read()
    while not (rec[0:3] == b"END" or rec == b" " * 17 or lines >= 2000):
        code, qty, price, rate = rec[0:3], rec[3:6], rec[6:13], rec[13:17]
        if not (qty.isdigit() and price.isdigit() and rate.isdigit()):
            errors = (errors + 1) % 10000
            stdout.write(b"ERR " + code + b"\n")
        else:
            amount = (int(qty) * int(price)) % AMOUNT_MODULUS
            tax = div_round(amount * int(rate), 1000, ROUNDING) % 10 ** 9
            if amount >= 1000000:
                fee = 0
            elif amount >= 100000 if FEE_LIMIT_INCLUSIVE else amount > 100000:
                fee = 50
            else:
                fee = 100
            detail = edit(amount, 7) + b" " + edit(tax, 7) + b" %03d\n" % fee
            if code == b"ADD":
                total = (total + amount + tax) % 10 ** 11
                count = (count + 1) % 10000
                stdout.write(b"ADD " + detail)
            elif code == b"SUB":
                if amount > total:
                    stdout.write(b"SUB UNDERFLOW\n")
                    errors = (errors + 1) % 10000
                else:
                    total -= amount
                    count = (count + 1) % 10000
                    stdout.write(b"SUB " + detail)
            elif code == b"RST":
                total = 0
                stdout.write(b"RST\n")
            else:
                stdout.write(b"UNKNOWN " + code + b"\n")
        rec = read()
    stdout.write(b"TOTAL " + edit(total, 9) + b" COUNT %04d ERRORS %04d\n" % (count, errors))
    return 4 if errors > 0 else 0


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

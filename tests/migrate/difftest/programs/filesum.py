"""Hand-written faithful Python equivalent of filesum.cob (contract 3)."""
import os
import sys

NAME_WIDTH = 8                 # MOVE S-NAME (X(10)) TO O-NAME (X(8)) truncates
LIMIT_EXCLUSIVE = True         # S-AMOUNT > WS-LIMIT
ROUND_AWAY = "half-away-from-zero"
ROUND_EVEN = "half-even"
ROUNDING = ROUND_AWAY


def accept(stdin, size):
    line = stdin.readline()
    if line.endswith(b"\n"):
        line = line[:-1]
    return line[:size].ljust(size, b" ")


def trunc(value, modulus):
    """Store into a signed field: high-order digits are lost, the sign is kept."""
    return -(-value % modulus) if value < 0 else value % modulus


def div_round(num, den, mode):
    """num / den (den > 0) rounded to an integer."""
    q, r = divmod(abs(num), den)
    twice = 2 * r
    if twice > den or (twice == den and (mode == ROUND_AWAY or q % 2 == 1)):
        q += 1
    return -q if num < 0 else q


def edit(value, scale, width):
    """Floating minus sign picture, e.g. -(5)9.99."""
    a = abs(value)
    s = b"%d.%0*d" % (a // 10 ** scale, scale, a % 10 ** scale)
    if value < 0:
        s = b"-" + s
    return s.rjust(width)


def read_records(path, size):
    """LINE SEQUENTIAL READ as GnuCOBOL 3.1.2 does it: every CR byte is dropped,
    records are space padded / truncated to the record length."""
    with open(path, "rb") as fh:
        data = fh.read().replace(b"\r", b"")
    lines = data.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    for line in lines:
        yield line[:size].ljust(size, b" ")


def run(stdin, stdout, workdir):
    parm = accept(stdin, 5)
    limit = int(parm) if parm.isdigit() else 1000
    path = os.path.join(workdir, "SALES.DAT")
    if not os.path.isfile(path):
        stdout.write(b"NO INPUT FILE\n")
        return 8
    count = 0
    big = 0
    total = 0
    avg = 0
    with open(os.path.join(workdir, "REPORT.DAT"), "wb") as report:
        for rec in read_records(path, 24):
            sid, name, kind, amt = rec[0:5], rec[5:15], rec[15:16], rec[16:24]
            if not (amt[0:1] in (b"+", b"-") and amt[1:].isdigit()):
                stdout.write(b"BAD " + sid + b"\n")
                continue
            amount = int(amt[1:]) * (-1 if amt[0:1] == b"-" else 1)
            if kind == b"C":
                total = trunc(total + amount, 10 ** 9)
            elif kind == b"D":
                total = trunc(total - amount, 10 ** 9)
            else:
                stdout.write(b"KIND? " + sid + b"\n")
                continue
            count = (count + 1) % 100000
            if amount > limit * 100 if LIMIT_EXCLUSIVE else amount >= limit * 100:
                flag = b"*"
                big = (big + 1) % 100000
            else:
                flag = b" "
            line = sid + b" " + name[:NAME_WIDTH].ljust(8) + b" " + edit(amount, 2, 9) + b" " + flag
            report.write(line.rstrip(b" ") + b"\n")
    if count > 0:
        avg = trunc(div_round(total, 10 * count, ROUNDING), 10 ** 8)
    stdout.write(b"COUNT %05d TOTAL " % count + edit(total, 2, 11) + b" AVG " + edit(avg, 1, 10)
                 + b" BIG %05d\n" % big)
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

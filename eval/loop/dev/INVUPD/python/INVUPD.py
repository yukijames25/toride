#!/usr/bin/env python3
"""INVUPD - inventory master update (translated from COBOL)."""
import os
import sys


def _is_numeric(b):
    if len(b) == 0:
        return False
    for c in b:
        if c < 0x30 or c > 0x39:
            return False
    return True


def _edit(pic, value):
    """MOVE numeric value (integer scaled to the picture's decimals) to a
    numeric-edited picture."""
    neg = value < 0
    mag = -value if neg else value
    suffix = ""
    body = pic
    if body.endswith("CR") or body.endswith("DB"):
        suffix = body[-2:] if neg else "  "
        body = body[:-2]
    elif len(body) > 1 and body[-1] in "+-" and body[-2] not in "+-":
        if body[-1] == "+":
            suffix = "-" if neg else "+"
        else:
            suffix = "-" if neg else " "
        body = body[:-1]
    flt = ""
    for c in "+-$":
        if body.count(c) > 1:
            flt = c
    fill = "*" if "*" in body else " "
    ndig = 0
    seen_flt = False
    for c in body:
        if c in "9Z*":
            ndig += 1
        elif flt and c == flt:
            if seen_flt:
                ndig += 1
            else:
                seen_flt = True
    mag %= 10 ** ndig
    digits = str(mag).rjust(ndig, "0")
    out = []
    di = 0
    suppress = True
    first_sig = -1
    seen_flt = False
    for i, c in enumerate(body):
        if flt and c == flt and not seen_flt:
            seen_flt = True
            out.append(" ")
        elif c == "9" or c == "Z" or c == "*" or (flt and c == flt):
            d = digits[di]
            di += 1
            if suppress and (c == "9" or d != "0"):
                suppress = False
                first_sig = i
            out.append(fill if suppress else d)
        elif c == ",":
            out.append(fill if suppress else ",")
        elif c == ".":
            if suppress:
                suppress = False
                first_sig = i
            out.append(".")
        elif c in "+-":
            out.append("-" if neg else ("+" if c == "+" else " "))
        else:
            out.append(c)
    if flt:
        if first_sig < 0:
            first_sig = len(body)
        if flt == "$":
            sym = "$"
        elif flt == "+":
            sym = "-" if neg else "+"
        else:
            sym = "-" if neg else " "
        out[first_sig - 1] = sym
    return ("".join(out) + suffix).encode("ascii")


def _read_line_sequential(path, size):
    """Return (status, records) for a LINE SEQUENTIAL input file."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return b"35", []
    except OSError:
        return b"37", []
    segs = data.split(b"\n")
    last = segs.pop()
    records = []
    for s in segs:
        s = s.replace(b"\r", b"")
        records.append(s[:size].ljust(size, b" "))
    last = last.replace(b"\r", b"")
    if len(last) > 0:
        records.append(last[:size].ljust(size, b" "))
    return b"00", records


def run(stdin, stdout, workdir):
    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    def finish(code):
        try:
            stdout.flush()
        except Exception:
            pass
        return code

    # table entries: [item, desc, qty, reord, status]
    table = []
    tran_count = 0
    rejects = 0
    units_moved = 0

    # ---- 1000-LOAD-MASTER ----
    status, masters = _read_line_sequential(
        os.path.join(workdir, "MASTER.DAT"), 27)
    if status != b"00":
        display(b"CANNOT OPEN MASTER.DAT STATUS ", status)
        return finish(8)
    for rec in masters:
        mr_item = rec[0:6]
        mr_desc = rec[6:18]
        mr_qty_x = rec[18:23]
        mr_reord_x = rec[23:27]
        if not _is_numeric(mr_qty_x) or not _is_numeric(mr_reord_x):
            display(b"MASTER ", mr_item, b" IGNORED: NOT NUMERIC")
        elif len(table) >= 20:
            display(b"MASTER ", mr_item, b" IGNORED: TABLE FULL")
        else:
            table.append([mr_item, mr_desc, int(mr_qty_x), int(mr_reord_x),
                          b" "])

    # ---- transactions ----
    status, transactions = _read_line_sequential(
        os.path.join(workdir, "TRANS.DAT"), 28)
    if status != b"00":
        display(b"NO TRANS.DAT - MASTER COPIED UNCHANGED")
    else:
        for rec in transactions:
            # 2000-APPLY-TRANS
            tran_count = (tran_count + 1) % 10000
            tno = b"%04d" % tran_count
            tr_type = rec[0:1]
            tr_item = rec[1:7]
            tr_data = rec[7:28]
            if tr_item == b"TEST  ":
                display(b"TRANS ", tno, b" TEST RECORD SKIPPED")
                continue
            # 2100-FIND-ITEM
            found = 0
            for i in range(len(table)):
                if table[i][0] == tr_item and table[i][4] != b"D":
                    found = i + 1
                    break

            if tr_type == b"N" and found == 0:
                # 3000-NEW-ITEM
                tr_desc = tr_data[0:12]
                tr_new_qty = tr_data[12:17]
                tr_new_reord = tr_data[17:21]
                if (not _is_numeric(tr_new_qty)
                        or not _is_numeric(tr_new_reord)
                        or len(table) >= 20):
                    display(b"TRANS ", tno, b" ", tr_item,
                            b" REJECTED: BAD NEW ITEM OR TABLE FULL")
                    rejects = (rejects + 1) % 10000
                else:
                    table.append([tr_item, tr_desc, int(tr_new_qty),
                                  int(tr_new_reord), b" "])
                    display(b"TRANS ", tno, b" ", tr_item, b" ADDED")
            elif tr_type == b"N":
                display(b"TRANS ", tno, b" ", tr_item,
                        b" REJECTED: ALREADY EXISTS")
                rejects = (rejects + 1) % 10000
            elif tr_type in (b"R", b"I", b"A") and 1 <= found <= 20:
                # 4000-QUANTITY
                tr_sign = tr_data[0:1]
                tr_qty_x = tr_data[1:6]
                entry = table[found - 1]
                if (not _is_numeric(tr_qty_x)
                        or tr_sign not in (b"+", b"-", b" ")):
                    display(b"TRANS ", tno, b" ", tr_item,
                            b" REJECTED: BAD QUANTITY")
                    rejects = (rejects + 1) % 10000
                else:
                    tr_qty = int(tr_qty_x)
                    delta = tr_qty
                    if tr_type == b"I" or (tr_type == b"A"
                                           and tr_sign == b"-"):
                        delta = -delta
                    new_qty = entry[2] + delta
                    if new_qty < 0:
                        display(b"TRANS ", tno, b" ", tr_item,
                                b" REJECTED: INSUFFICIENT STOCK ",
                                b"-%06d" % ((-new_qty) % 1000000))
                        rejects = (rejects + 1) % 10000
                    elif new_qty > 99999:
                        display(b"TRANS ", tno, b" ", tr_item,
                                b" REJECTED: QUANTITY OVERFLOW")
                        rejects = (rejects + 1) % 10000
                    else:
                        entry[2] = new_qty
                        display(b"TRANS ", tno, b" ", tr_item, b" ", tr_type,
                                b" ", _edit("+ZZ,ZZ9", delta),
                                b" ON HAND ", _edit("ZZ,ZZ9", entry[2]))
                        units_moved = (units_moved + tr_qty) % 100000
            elif tr_type == b"D" and 1 <= found <= 20:
                # 4500-DELETE
                entry = table[found - 1]
                if entry[2] != 0:
                    display(b"TRANS ", tno, b" ", tr_item,
                            b" REJECTED: STOCK NOT ZERO")
                    rejects = (rejects + 1) % 10000
                else:
                    entry[4] = b"D"
                    display(b"TRANS ", tno, b" ", tr_item, b" DELETED")
            elif tr_type in (b"R", b"I", b"A", b"D") and found == 0:
                display(b"TRANS ", tno, b" ", tr_item,
                        b" REJECTED: UNKNOWN ITEM")
                rejects = (rejects + 1) % 10000
            else:
                display(b"TRANS ", tno, b" REJECTED: BAD TYPE [", tr_type,
                        b"]")
                rejects = (rejects + 1) % 10000

    # ---- 5000-WRITE-MASTER ----
    try:
        newf = open(os.path.join(workdir, "NEWMAST.DAT"), "wb")
    except OSError:
        newf = None
    for entry in table:
        if entry[4] != b"D":
            rec = (entry[0] + entry[1] + (b"%05d" % entry[2])
                   + (b"%04d" % entry[3]))
            rec = rec[:27].ljust(27, b" ").rstrip(b" ")
            if newf is not None:
                newf.write(rec + b"\n")
            if entry[2] < entry[3]:
                display(b"REORDER ", entry[0], b" ", entry[1], b" ON HAND ",
                        _edit("ZZ,ZZ9", entry[2]))
    if newf is not None:
        newf.close()

    display(b"TRANSACTIONS ", b"%04d" % tran_count, b" REJECTED ",
            b"%04d" % rejects, b" UNITS MOVED ", b"%05d" % units_moved)
    rc = 0
    if rejects > 0:
        rc = 4
    return finish(rc)


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

import os
import sys


def _read_line_seq(data, recsize):
    """Split LINE SEQUENTIAL file data into fixed-size, space-padded
    records (GnuCOBOL: CR ignored, over-long lines truncated)."""
    recs = []
    buf = bytearray()
    for c in data:
        if c == 13:
            continue
        if c == 10:
            recs.append(bytes(buf).ljust(recsize, b" "))
            buf = bytearray()
            continue
        if len(buf) < recsize:
            buf.append(c)
    if len(buf) > 0:
        recs.append(bytes(buf).ljust(recsize, b" "))
    return recs


def _num(v, digits):
    return str(abs(v) % (10 ** digits)).zfill(digits).encode("ascii")


def _move(src, size):
    """Alphanumeric MOVE (left justified, space padded / truncated)."""
    return src[:size].ljust(size, b" ")


def _string_into(dst_size, start_ptr, pieces):
    """STRING ... INTO dst WITH POINTER. Returns (dst, ptr, overflow)."""
    dst = bytearray(b" " * dst_size)
    overflow = False
    if start_ptr < 1 or start_ptr > dst_size:
        return bytes(dst), start_ptr, True
    off = start_ptr - 1
    for p in pieces:
        if overflow:
            break
        room = dst_size - off
        if len(p) <= room:
            dst[off:off + len(p)] = p
            off += len(p)
        else:
            dst[off:off + room] = p[:room]
            off += room
            overflow = True
    return bytes(dst), off + 1, overflow


def _delim(src, d):
    i = src.find(d)
    if i < 0:
        return src
    return src[:i]


def run(stdin, stdout, workdir):
    def display(*parts):
        stdout.write(b"".join(parts) + b"\n")

    def finish(rc):
        try:
            stdout.flush()
        except Exception:
            pass
        return rc

    cust_path = os.path.join(workdir, "CUST.DAT")
    status = b"00"
    data = b""
    try:
        if os.path.isdir(cust_path):
            status = b"37"
        else:
            with open(cust_path, "rb") as f:
                data = f.read()
    except FileNotFoundError:
        status = b"35"
    except PermissionError:
        status = b"37"
    except OSError:
        status = b"30"
    if status != b"00":
        display(b"CANNOT OPEN CUST.DAT STATUS ", status)
        return finish(8)

    records = _read_line_seq(data, 100)

    label_file = None
    try:
        label_file = open(os.path.join(workdir, "LABELS.OUT"), "wb")
    except OSError:
        label_file = None

    def write_label(rec):
        if label_file is not None:
            label_file.write(rec.rstrip(b" ") + b"\n")

    rec_no = 0
    labels = 0
    rejects = 0

    for rec in records:
        # ---------------- 2000-CUSTOMER ----------------
        rec_no = (rec_no + 1) % 10000
        recno_d = _num(rec_no, 4)
        sizes = [5, 20, 8, 8, 30, 13, 4]
        vals = [b" " * s for s in sizes]
        note = bytearray(b" " * 24)
        field_count = 0
        extra = False

        off = 0
        for i in range(7):
            if off >= 100:
                break
            j = rec.find(b",", off)
            if j >= 0:
                piece = rec[off:j]
                off = j + 1
            else:
                piece = rec[off:]
                off = 100
            size = sizes[i]
            if i == 0:
                # JUSTIFIED RIGHT
                if len(piece) == 0:
                    vals[i] = b" " * size
                elif len(piece) >= size:
                    vals[i] = piece[len(piece) - size:]
                else:
                    vals[i] = piece.rjust(size, b" ")
            else:
                vals[i] = _move(piece, size)
            field_count += 1
        uptr = off + 1

        if uptr <= 100:
            extra = True

        if field_count < 6:
            display(recno_d, b" REJECTED: ONLY ", _num(field_count, 2),
                    b" FIELDS")
            rejects = (rejects + 1) % 10000
            continue

        ws_id, ws_name, ws_zip, ws_pref, ws_addr, ws_tel, ws_class = vals

        # INSPECT WS-ID REPLACING LEADING SPACE BY "0"
        k = 0
        while k < len(ws_id) and ws_id[k:k + 1] == b" ":
            k += 1
        ws_id = b"0" * k + ws_id[k:]
        if not ws_id.isdigit():
            display(recno_d, b" REJECTED: BAD ID [", ws_id, b"]")
            rejects = (rejects + 1) % 10000
            continue

        # ---------------- 2100-ZIP ----------------
        if ws_zip[3:4] == b"-":
            zip7 = ws_zip[0:3] + ws_zip[4:8]
        else:
            zip7 = ws_zip[0:7]
            if ws_zip[7:8] != b" ":
                zip7 = b"BAD    "
        if not zip7.isdigit():
            display(recno_d, b" REJECTED: BAD ZIP [", ws_zip, b"]")
            rejects = (rejects + 1) % 10000
            continue

        # ---------------- 2200-NAME ----------------
        name_len = 20
        while not (name_len == 0
                   or ws_name[name_len - 1:name_len] != b" "):
            name_len -= 1
        if name_len == 0:
            display(recno_d, b" REJECTED: NO NAME")
            rejects = (rejects + 1) % 10000
            continue
        label_name = ws_name[0:14]
        if name_len > 14:
            note = bytearray(_move(b"NAME CUT", 24))

        # ---------------- 2300-CLASS-AND-TEL ----------------
        ws_class = bytes(
            (c - 32) if 97 <= c <= 122 else c for c in ws_class)
        mark = b" "
        if ws_class == b"VIP ":
            mark = b"*"
        ws_tel = ws_tel.replace(b"(", b" ").replace(b")", b"-")
        digits = 0
        for c in ws_tel:
            if 48 <= c <= 57:
                digits += 1
        if digits < 10 or digits > 11:
            ws_tel = _move(b"NO TEL", 13)

        # ---------------- 2400-WRITE-LABEL ----------------
        lrec, _p, _o = _string_into(32, 1, [
            mark, ws_id, b" ", zip7[0:3], b"-", zip7[3:7], b"  ", ws_tel])
        write_label(lrec)

        lrec, ws_ptr, ovf = _string_into(32, 1, [
            _delim(ws_pref, b" "), b" ", _delim(ws_addr, b"  ")])
        if ovf:
            note[9:20] = b"ADDRESS CUT"
        write_label(lrec)

        if ws_class == b"CO  ":
            suffix = b" ONCHU"
        else:
            suffix = b" SAMA"
        lrec, _p, _o = _string_into(32, 1, [
            _delim(label_name, b"  "), suffix])
        write_label(lrec)

        write_label(b"-" * 32)
        labels = (labels + 1) % 10000
        if extra:
            mark = b"+"
        display(recno_d, b" OK ", ws_id, mark, b" NAME BYTES ",
                _num(name_len, 2), b" ADDR END ", _num(ws_ptr, 2), b" ",
                bytes(note))

    if label_file is not None:
        label_file.close()

    display(b"RECORDS ", _num(rec_no, 4), b" LABELS ", _num(labels, 4),
            b" REJECTED ", _num(rejects, 4))
    rc = 0
    if rejects > 0:
        rc = 4
    return finish(rc)


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

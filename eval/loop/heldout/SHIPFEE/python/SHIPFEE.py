import os
import sys

_DIGITS = "0123456789"

_TARIFF_DATA = [
    "008000100001300017000220003100",
    "009000115001500019500250003500",
    "011000140001800023500300004200",
    "014000175002250029000370005100",
    "020000260003400045000580007900",
]
_BAND_DATA = "02051020305099"


def _is_numeric(s):
    return len(s) > 0 and all(c in _DIGITS for c in s)


def _zed(n, digits, width):
    """Zero-suppressed edit with comma insertion (ZZ,ZZ9 style)."""
    n = n % (10 ** digits)
    return "{:,}".format(n).rjust(width)


def run(stdin, stdout, workdir):
    tariff = [[int(row[i * 5:i * 5 + 5]) for i in range(6)] for row in _TARIFF_DATA]
    band = [int(_BAND_DATA[i * 2:i * 2 + 2]) for i in range(7)]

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

    line_no = 0
    quoted = 0
    refused = 0
    run_total = 0

    def process(ord_no, zone, weight_x, dims_x, service, insured_x):
        """Returns ('R', why) or ('Q', quote_line, gross)."""
        if not _is_numeric(weight_x) or not _is_numeric(dims_x):
            return ("R", "WEIGHT OR SIZE NOT NUMERIC")
        if insured_x == " " * 7:
            insured_x = "0" * 7
        if not _is_numeric(insured_x):
            return ("R", "INSURED VALUE NOT NUMERIC")
        z = "ABCDE".find(zone)
        if z < 0:
            return ("R", "UNKNOWN ZONE")
        z += 1
        weight = int(weight_x)
        if weight == 0:
            return ("R", "ZERO WEIGHT")
        dims = [int(dims_x[i * 3:i * 3 + 3]) for i in range(3)]
        girth = 0
        zero_dim = False
        for d in dims:
            if d == 0:
                zero_dim = True
            girth += d
        if zero_dim:
            return ("R", "ZERO DIMENSION")
        if girth > 260:
            return ("R", "OVERSIZE (L+W+H OVER 260)")
        vol_g = (dims[0] * dims[1] * dims[2] // 5) % 100000000
        if vol_g > weight:
            chg_g = vol_g
            vol_mark = "V"
        else:
            chg_g = weight
            vol_mark = " "
        chg_kg = chg_g // 1000
        odd_g = chg_g % 1000
        if odd_g > 0:
            chg_kg += 1
        if chg_kg > 50:
            return ("R", "OVER 50 KG CHARGEABLE")
        b = 1
        while not (b > 6 or chg_kg <= band[b - 1]):
            b += 1
        base = tariff[z - 1][b - 1]

        surcharge = 0
        if service == "S":
            svc_name = "STANDARD"
        elif service == "E":
            if zone == "E":
                return ("R", "NO EXPRESS TO ZONE E")
            surcharge = (base * 275 + 500) // 1000
            svc_name = "EXPRESS"
        elif service == "C" and 1 <= b <= 2:
            surcharge = 220
            svc_name = "COOL"
        elif service == "C" and 3 <= b <= 4:
            surcharge = 440
            svc_name = "COOL"
        elif service == "C":
            return ("R", "COOL LIMITED TO 20 KG")
        else:
            return ("R", "UNKNOWN SERVICE")

        ins_fee = 0
        insured = int(insured_x)
        if insured > 300000:
            excess = insured - 300000
            ins_units = (excess * 4 // 10000) % 100000
            ins_fee = (ins_units * 10) % 1000000
        fuel = ((base + surcharge) * 35 // 1000) % 100000
        net = (base + surcharge + ins_fee + fuel) % 10000000
        gross = ((net * 110 + 50) // 100) % 10000000

        ql = (ord_no + " Z-" + zone + str(chg_kg % 100000).rjust(5) + "KG "
              + vol_mark
              + _zed(base, 5, 6)
              + _zed(surcharge, 5, 6)
              + _zed(ins_fee, 6, 7)
              + _zed(fuel, 5, 6)
              + _zed(gross, 7, 9)
              + " "
              + svc_name.rjust(8))
        return ("Q", ql, gross)

    display("ORDER  ZONE   WT V  BASE SURCH    INS  FUEL" + "     TOTAL  SERVICE")

    while line_no != 120:
        rec = accept(40)
        ord_no = rec[0:6]
        if rec == " " * 40 or ord_no == "//    ":
            break
        line_no += 1
        zone = rec[6]
        weight_x = rec[7:13]
        dims_x = rec[13:22]
        service = rec[22]
        insured_x = rec[23:30]
        if zone in "abcde":
            zone = zone.upper()
        if service in "sec":
            service = service.upper()

        res = process(ord_no, zone, weight_x, dims_x, service, insured_x)
        if res[0] == "Q":
            display(res[1])
            quoted = (quoted + 1) % 1000
            run_total = (run_total + res[2]) % 100000000
        else:
            display(ord_no + " REFUSED: " + res[1][:28].ljust(28))
            refused = (refused + 1) % 1000

    display("QUOTED " + "%03d" % quoted + " REFUSED " + "%03d" % refused
            + " VALUE " + _zed(run_total, 8, 10))
    rc = 0
    if refused > 0:
        rc = 4
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

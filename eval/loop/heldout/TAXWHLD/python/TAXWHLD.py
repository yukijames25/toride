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


def _zed(n, digits, width):
    n = n % (10 ** digits)
    return "{:,}".format(n).rjust(width)


def _float_sign(n, width, plus):
    s = "{:,}".format(abs(n))
    if n < 0:
        s = "-" + s
    elif plus:
        s = "+" + s
    return s.rjust(width)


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


def run(stdin, stdout, workdir):
    def display(s):
        stdout.write(s.encode("latin-1") + b"\n")

    in_path = os.path.join(workdir, "PAYROLL.DAT")
    out_path = os.path.join(workdir, "PAYSLIP.DAT")

    try:
        records = _read_records(in_path, 39)
    except FileNotFoundError:
        display("TAXWHLD: PAYROLL.DAT OPEN FAILED 35")
        return 16
    except OSError:
        display("TAXWHLD: PAYROLL.DAT OPEN FAILED 37")
        return 16

    in_cnt = 0
    out_cnt = 0
    err_cnt = 0
    neg_cnt = 0
    tot_gross = 0
    tot_tax = 0
    tot_net = 0

    with open(out_path, "wb") as out:
        for rec in records:
            in_cnt = (in_cnt + 1) % 100000
            emp = rec[0:6]
            name = rec[6:20]
            gross_x = rec[20:28]
            deps_x = rec[28:30]
            adj_sign = rec[30]
            adj_digits = rec[31:38]
            status = rec[38]

            if adj_sign == " ":
                adj_sign = "+"
            if adj_digits == " " * 7:
                adj_digits = "0" * 7

            if not (_is_numeric(gross_x) and _is_numeric(deps_x)
                    and _is_numeric(adj_digits)):
                display(emp + " ** NON-NUMERIC DATA **")
                err_cnt = (err_cnt + 1) % 100000
                continue
            if adj_sign != "+" and adj_sign != "-":
                display(emp + " ** BAD ADJUSTMENT SIGN **")
                err_cnt = (err_cnt + 1) % 100000
                continue
            if status not in ("R", "P", "X"):
                display(emp + " ** UNKNOWN STATUS " + status + " **")
                err_cnt = (err_cnt + 1) % 100000
                continue
            gross = int(gross_x)
            deps = int(deps_x)
            if deps > 15:
                display(emp + " ** TOO MANY DEPENDENTS **")
                err_cnt = (err_cnt + 1) % 100000
                continue
            adj = int(adj_digits)
            if adj_sign == "-":
                adj = -adj

            # 3000-SOCIAL-INSURANCE (soc_raw held in units of 0.00001)
            if status == "R":
                soc_raw = (gross * 14385) % (10 ** 12)
            elif status == "P":
                soc_raw = (gross * 600) % (10 ** 12)
            else:
                soc_raw = 0
            soc = soc_raw // 100000
            soc_frac = soc_raw % 100000
            if soc_frac > 50000:
                soc = (soc + 1) % 10000000

            # 4000-INCOME-TAX
            dep_ded = (deps * 31667) % 10000000
            taxable = _strunc(gross - soc - dep_ded, 8)
            if taxable < 0:
                taxable = 0
            thousands = (taxable // 1000) % 100000
            taxable = _strunc(thousands * 1000, 8)

            # base tax held in units of 0.01
            if status == "X":
                bracket = 0
                base_c = 0
            elif taxable <= 162000:
                bracket = 1
                base_c = taxable * 5
            elif taxable <= 275000:
                bracket = 2
                base_c = taxable * 10 - 812500
            elif taxable <= 579000:
                bracket = 3
                base_c = taxable * 20 - 3562500
            elif taxable <= 750000:
                bracket = 4
                base_c = taxable * 23 - 5300000
            elif taxable <= 1500000:
                bracket = 5
                base_c = taxable * 33 - 12800000
            else:
                bracket = 6
                base_c = taxable * 40 - 23300000
            base_c = _strunc(base_c, 10)
            # tax = base * 1.021 truncated; base_c * 1021 is in units of 0.00001
            prod = base_c * 1021
            tax = (abs(prod) // 100000) % 10000000

            net = _strunc(gross - soc - tax + adj, 8)
            if net < 0:
                neg_cnt = (neg_cnt + 1) % 100000
                display(emp + " WARNING: NET PAY IS NEGATIVE")

            # effective rate, 99V9 rounded, size error -> zero
            if gross == 0:
                eff = 0
            else:
                eff = (tax * 1000 * 2 + gross) // (2 * gross)
                if eff > 999:
                    eff = 0

            # 5000-OUTPUT
            detail = (emp + " " + name
                      + _zed(gross, 8, 10)
                      + _zed(soc, 7, 9)
                      + _zed(tax, 7, 9)
                      + " " + str(bracket)
                      + _float_sign(adj, 10, True)
                      + _float_sign(net, 11, False)
                      + " "
                      + str(eff // 10).rjust(2) + "." + str(eff % 10)
                      + "%")
            display(detail)

            slip = (emp + name
                    + "%08d" % gross
                    + "%07d" % soc
                    + "%07d" % tax
                    + ("-" if net < 0 else "+") + "%08d" % abs(net)
                    + "%03d" % eff)
            out.write(slip.rstrip(" ").encode("latin-1") + b"\n")

            out_cnt = (out_cnt + 1) % 100000
            tot_gross = (tot_gross + gross) % (10 ** 10)
            tot_tax = (tot_tax + tax) % (10 ** 9)
            tot_net = _strunc(tot_net + net, 9)

    display("RECORDS IN " + "%05d" % in_cnt + " OUT " + "%05d" % out_cnt
            + " ERRORS " + "%05d" % err_cnt)
    display("GROSS CONTROL TOTAL " + "%010d" % tot_gross)
    display("TAX CONTROL TOTAL   " + "%09d" % tot_tax)
    display("NET CONTROL TOTAL   " + ("-" if tot_net < 0 else "+")
            + "%09d" % abs(tot_net))
    rc = 0
    if err_cnt > 0:
        rc = 8
    elif neg_cnt > 0:
        rc = 4
    return rc


if __name__ == "__main__":
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, os.getcwd()))

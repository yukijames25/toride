import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;

public class Main {
    private static final Charset L1 = StandardCharsets.ISO_8859_1;

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Paths.get("."));
        System.out.flush();
        System.exit(rc);
    }

    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        try {
            int rc = doRun(stdout, workDir);
            stdout.flush();
            return rc;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    // ---- helpers -------------------------------------------------------

    private static void emit(PrintStream out, String s) {
        byte[] b = (s + "\n").getBytes(L1);
        out.write(b, 0, b.length);
    }

    private static String fit(String s, int n) {
        if (s.length() >= n) {
            return s.substring(0, n);
        }
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < n) {
            sb.append(' ');
        }
        return sb.toString();
    }

    private static boolean isSpaces(String s) {
        for (int i = 0; i < s.length(); i++) {
            if (s.charAt(i) != ' ') {
                return false;
            }
        }
        return true;
    }

    private static boolean isNumeric(String s) {
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c < '0' || c > '9') {
                return false;
            }
        }
        return true;
    }

    private static long pow10(int digits) {
        long mod = 1;
        for (int i = 0; i < digits; i++) {
            mod *= 10;
        }
        return mod;
    }

    private static String num(long v, int digits) {
        long x = Math.abs(v) % pow10(digits);
        String s = Long.toString(x);
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < digits; i++) {
            sb.append('0');
        }
        sb.append(s);
        return sb.toString();
    }

    /** Store into a signed field of the given digit count (high-order truncation). */
    private static long truncSigned(long v, int digits) {
        long m = Math.abs(v) % pow10(digits);
        return v < 0 ? -m : m;
    }

    /** Zero-suppression editing for pictures made of Z * 9 , . */
    private static String editZ(long v, String pic) {
        int nd = 0;
        char fill = ' ';
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == 'Z' || c == '9' || c == '*') {
                nd++;
            }
            if (c == '*') {
                fill = '*';
            }
        }
        String d = num(v, nd);
        StringBuilder sb = new StringBuilder();
        boolean sup = true;
        int k = 0;
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == 'Z' || c == '*') {
                char x = d.charAt(k++);
                if (sup && x == '0') {
                    sb.append(fill);
                } else {
                    sup = false;
                    sb.append(x);
                }
            } else if (c == '9') {
                sup = false;
                sb.append(d.charAt(k++));
            } else if (c == ',') {
                sb.append(sup ? fill : ',');
            } else {
                sup = false;
                sb.append(c);
            }
        }
        return sb.toString();
    }

    /** Floating sign editing: pictures like ++,+++,++9 or ---,---,--9 or ---9.9 */
    private static String editFloat(long absVal, boolean neg, String pic, char fc) {
        int nd = 0;
        boolean first = true;
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == fc) {
                if (first) {
                    first = false;
                } else {
                    nd++;
                }
            } else if (c == '9') {
                nd++;
            }
        }
        String d = num(absVal, nd);
        // A zero value is never shown as negative (e.g. an input of -0000000).
        boolean allZero = true;
        for (int i = 0; i < d.length(); i++) {
            if (d.charAt(i) != '0') {
                allZero = false;
            }
        }
        if (allZero) {
            neg = false;
        }
        char[] o = new char[pic.length()];
        boolean started = false;
        first = true;
        int k = 0;
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == fc) {
                if (first) {
                    first = false;
                    o[i] = ' ';
                } else {
                    char x = d.charAt(k++);
                    if (started || x != '0') {
                        started = true;
                        o[i] = x;
                    } else {
                        o[i] = ' ';
                    }
                }
            } else if (c == '9') {
                started = true;
                o[i] = d.charAt(k++);
            } else if (c == ',') {
                o[i] = started ? ',' : ' ';
            } else {
                started = true;
                o[i] = c;
            }
        }
        int idx = 0;
        while (idx < o.length && o[idx] == ' ') {
            idx++;
        }
        char sign;
        if (fc == '+') {
            sign = neg ? '-' : '+';
        } else {
            sign = neg ? '-' : ' ';
        }
        if (idx > 0) {
            o[idx - 1] = sign;
        }
        return new String(o);
    }

    /** LINE SEQUENTIAL read: null at end of file. */
    private static String readRecord(InputStream in, int max) throws IOException {
        StringBuilder sb = new StringBuilder();
        int i = 0;
        while (true) {
            int n = in.read();
            if (n < 0) {
                if (i == 0) {
                    return null;
                }
                break;
            }
            if (n == '\r') {
                continue;
            }
            if (n == '\n') {
                break;
            }
            if (i < max) {
                sb.append((char) n);
                i++;
            }
        }
        return fit(sb.toString(), max);
    }

    /** LINE SEQUENTIAL write: trailing spaces removed, newline appended. */
    private static void writeRecord(OutputStream os, String rec) throws IOException {
        int end = rec.length();
        while (end > 0 && rec.charAt(end - 1) == ' ') {
            end--;
        }
        os.write(rec.substring(0, end).getBytes(L1));
        os.write('\n');
    }

    // ---- program -------------------------------------------------------

    private static int doRun(PrintStream out, Path workDir) throws IOException {
        Path inPath = workDir.resolve("PAYROLL.DAT");
        InputStream in = null;
        String fs = "00";
        if (!Files.exists(inPath)) {
            fs = "35";
        } else if (Files.isDirectory(inPath) || !Files.isReadable(inPath)) {
            fs = "37";
        } else {
            try {
                in = new BufferedInputStream(Files.newInputStream(inPath));
            } catch (IOException e) {
                fs = "37";
            }
        }
        if (!fs.equals("00")) {
            emit(out, "TAXWHLD: PAYROLL.DAT OPEN FAILED " + fs);
            return 16;
        }

        OutputStream slip = new BufferedOutputStream(
                Files.newOutputStream(workDir.resolve("PAYSLIP.DAT")));

        long inCnt = 0;
        long outCnt = 0;
        long errCnt = 0;
        long negCnt = 0;
        long totGross = 0;
        long totTax = 0;
        long totNet = 0;
        int returnCode = 0;

        try {
            while (true) {
                String rec = readRecord(in, 39);
                if (rec == null) {
                    break;
                }
                inCnt = (inCnt + 1) % 100000L;

                String emp = rec.substring(0, 6);
                String name = rec.substring(6, 20);
                String grossX = rec.substring(20, 28);
                String depsX = rec.substring(28, 30);
                char adjSign = rec.charAt(30);
                String adjDigits = rec.substring(31, 38);
                char status = rec.charAt(38);

                if (adjSign == ' ') {
                    adjSign = '+';
                }
                if (isSpaces(adjDigits)) {
                    adjDigits = "0000000";
                }
                if (!(isNumeric(grossX) && isNumeric(depsX) && isNumeric(adjDigits))) {
                    emit(out, emp + " ** NON-NUMERIC DATA **");
                    errCnt = (errCnt + 1) % 100000L;
                    continue;
                }
                if (adjSign != '+' && adjSign != '-') {
                    emit(out, emp + " ** BAD ADJUSTMENT SIGN **");
                    errCnt = (errCnt + 1) % 100000L;
                    continue;
                }
                if (!(status == 'R' || status == 'P' || status == 'X')) {
                    emit(out, emp + " ** UNKNOWN STATUS " + status + " **");
                    errCnt = (errCnt + 1) % 100000L;
                    continue;
                }
                long deps = Long.parseLong(depsX);
                if (deps > 15) {
                    emit(out, emp + " ** TOO MANY DEPENDENTS **");
                    errCnt = (errCnt + 1) % 100000L;
                    continue;
                }
                long gross = Long.parseLong(grossX);
                long adjAbs = Long.parseLong(adjDigits);
                boolean adjNeg = adjSign == '-';
                long adj = adjNeg ? -adjAbs : adjAbs;

                // 3000-SOCIAL-INSURANCE (WS-SOC-RAW is 9(7)V9(5), held in 1/100000 units)
                long socRaw;
                if (status == 'R') {
                    socRaw = (gross * 14385L) % 1000000000000L;
                } else if (status == 'P') {
                    socRaw = (gross * 600L) % 1000000000000L;
                } else {
                    socRaw = 0;
                }
                long soc = socRaw / 100000L;
                long socFrac = socRaw % 100000L;
                if (socFrac > 50000L) {
                    soc = (soc + 1) % 10000000L;
                }

                // 4000-INCOME-TAX
                long depDed = (deps * 31667L) % 10000000L;
                long taxable = truncSigned(gross - soc - depDed, 8);
                if (taxable < 0) {
                    taxable = 0;
                }
                long thousands = (taxable / 1000) % 100000L;
                taxable = thousands * 1000;
                int bracket;
                long baseTax;
                if (status == 'X') {
                    bracket = 0;
                    baseTax = 0;
                } else if (taxable <= 162000) {
                    bracket = 1;
                    baseTax = taxable * 5 / 100;
                } else if (taxable <= 275000) {
                    bracket = 2;
                    baseTax = taxable * 10 / 100 - 8125;
                } else if (taxable <= 579000) {
                    bracket = 3;
                    baseTax = taxable * 20 / 100 - 35625;
                } else if (taxable <= 750000) {
                    bracket = 4;
                    baseTax = taxable * 23 / 100 - 53000;
                } else if (taxable <= 1500000) {
                    bracket = 5;
                    baseTax = taxable * 33 / 100 - 128000;
                } else {
                    bracket = 6;
                    baseTax = taxable * 40 / 100 - 233000;
                }
                baseTax = truncSigned(baseTax, 8);
                long tax = (Math.abs(baseTax) * 1021L / 1000L) % 10000000L;

                long net = truncSigned(gross - soc - tax + adj, 8);
                if (net < 0) {
                    negCnt = (negCnt + 1) % 100000L;
                    emit(out, emp + " WARNING: NET PAY IS NEGATIVE");
                }
                long effRate;
                if (gross == 0) {
                    effRate = 0;
                } else {
                    effRate = (tax * 1000L * 2 + gross) / (2 * gross);
                    if (effRate > 999) {
                        effRate = 0;
                    }
                }

                // 5000-OUTPUT
                StringBuilder dt = new StringBuilder();
                dt.append(emp);
                dt.append(' ');
                dt.append(name);
                dt.append(editZ(gross, "ZZ,ZZZ,ZZ9"));
                dt.append(editZ(soc, "Z,ZZZ,ZZ9"));
                dt.append(editZ(tax, "Z,ZZZ,ZZ9"));
                dt.append(' ');
                dt.append((char) ('0' + bracket));
                dt.append(editFloat(adjAbs, adjNeg, "++,+++,++9", '+'));
                dt.append(editFloat(Math.abs(net), net < 0, "---,---,--9", '-'));
                dt.append(' ');
                String r = num(effRate, 3);
                dt.append(r.charAt(0) == '0' ? ' ' : r.charAt(0));
                dt.append(r.charAt(1));
                dt.append('.');
                dt.append(r.charAt(2));
                dt.append('%');
                emit(out, dt.toString());

                StringBuilder ps = new StringBuilder();
                ps.append(emp);
                ps.append(name);
                ps.append(num(gross, 8));
                ps.append(num(soc, 7));
                ps.append(num(tax, 7));
                ps.append(net < 0 ? '-' : '+');
                ps.append(num(net, 8));
                ps.append(num(effRate, 3));
                writeRecord(slip, ps.toString());

                outCnt = (outCnt + 1) % 100000L;
                totGross = (totGross + gross) % 10000000000L;
                totTax = (totTax + tax) % 1000000000L;
                totNet = truncSigned(totNet + net, 9);
            }
        } finally {
            in.close();
            slip.close();
        }

        emit(out, "RECORDS IN " + num(inCnt, 5) + " OUT " + num(outCnt, 5)
                + " ERRORS " + num(errCnt, 5));
        emit(out, "GROSS CONTROL TOTAL " + num(totGross, 10));
        emit(out, "TAX CONTROL TOTAL   " + num(totTax, 9));
        emit(out, "NET CONTROL TOTAL   " + (totNet < 0 ? "-" : "+") + num(totNet, 9));
        if (errCnt > 0) {
            returnCode = 8;
        } else if (negCnt > 0) {
            returnCode = 4;
        }
        return returnCode;
    }
}

import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;

/** Translation of COBOL program PAYROLL (GnuCOBOL 3.1.2 semantics). */
public class Main {

    static final Charset CS = StandardCharsets.ISO_8859_1;
    static final BigDecimal HUNDRED = new BigDecimal(100);

    // ---------- runtime helpers ----------

    /** ACCEPT from stdin: one line, without the newline; EOF gives "". */
    static String acceptLine(InputStream in) throws IOException {
        StringBuilder sb = new StringBuilder();
        while (true) {
            int c = in.read();
            if (c < 0 || c == '\n') {
                break;
            }
            sb.append((char) c);
        }
        return sb.toString();
    }

    static String fit(String s, int n) {
        if (s.length() >= n) {
            return s.substring(0, n);
        }
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < n) {
            sb.append(' ');
        }
        return sb.toString();
    }

    static boolean allSpaces(String s) {
        for (int i = 0; i < s.length(); i++) {
            if (s.charAt(i) != ' ') {
                return false;
            }
        }
        return true;
    }

    static boolean isNumeric(String s) {
        if (s.length() == 0) {
            return false;
        }
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c < '0' || c > '9') {
                return false;
            }
        }
        return true;
    }

    static void display(PrintStream out, String s) {
        byte[] b = (s + "\n").getBytes(CS);
        out.write(b, 0, b.length);
    }

    /** COBOL decimal division: at least 38 extra digits, truncated. */
    static BigDecimal div(BigDecimal a, BigDecimal b) {
        if (a.signum() == 0) {
            return BigDecimal.ZERO;
        }
        int s = a.scale() - b.scale();
        if (s < 0) {
            s = 0;
        }
        return a.divide(b, s + 38, RoundingMode.DOWN);
    }

    /** Store without SIZE ERROR: high-order digits are lost. */
    static BigDecimal wrap(BigDecimal v, int total, int scale) {
        BigInteger u = v.setScale(scale, RoundingMode.DOWN).unscaledValue();
        BigInteger r = u.abs().mod(BigInteger.TEN.pow(total));
        if (u.signum() < 0) {
            r = r.negate();
        }
        return new BigDecimal(r, scale);
    }

    static String digits(BigDecimal v, int total, int scale) {
        String u = v.abs().setScale(scale, RoundingMode.DOWN).unscaledValue().toString();
        StringBuilder sb = new StringBuilder();
        for (int i = u.length(); i < total; i++) {
            sb.append('0');
        }
        sb.append(u);
        String s = sb.toString();
        if (s.length() > total) {
            s = s.substring(s.length() - total);
        }
        return s;
    }

    /** DISPLAY of a numeric (non-edited) field. */
    static String pretty(BigDecimal v, int total, int scale, boolean signed) {
        String d = digits(v, total, scale);
        StringBuilder sb = new StringBuilder();
        if (signed) {
            sb.append(v.signum() < 0 ? '-' : '+');
        }
        if (scale > 0) {
            sb.append(d.substring(0, total - scale)).append('.').append(d.substring(total - scale));
        } else {
            sb.append(d);
        }
        return sb.toString();
    }

    static String num3(int n) {
        String s = Integer.toString(n % 1000);
        while (s.length() < 3) {
            s = "0" + s;
        }
        return s;
    }

    /** MOVE numeric TO numeric-edited (pic fully expanded). */
    static String edit(String pic, BigDecimal value, int srcDigits, int srcScale) {
        boolean neg = value.signum() < 0;
        String src = digits(value, srcDigits, srcScale);
        int n = pic.length();
        int count = 0;
        boolean countSign = true;
        boolean countCurr = true;
        for (int i = 0; i < n; i++) {
            char c = pic.charAt(i);
            if (c == '9' || c == 'Z' || c == '*') {
                count++;
                countSign = false;
                countCurr = false;
            } else if (countCurr && c == '$') {
                count++;
            } else if (countSign && (c == '+' || c == '-')) {
                count++;
            } else if (c == '.') {
                break;
            }
        }
        int si = src.length() - srcScale - count;
        char[] out = new char[n];
        java.util.Arrays.fill(out, ' ');
        int end = n;
        boolean isZero = true;
        boolean suppress = true;
        boolean trailingSign = false;
        boolean trailingCurr = false;
        char pad = ' ';
        char signSymbol = 0;
        char currSymbol = 0;
        boolean signFirst = false;
        for (int d = 0; d < n; d++) {
            char c = pic.charAt(d);
            if (c == '9') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                out[d] = x;
                if (x != '0') {
                    isZero = false;
                }
                suppress = false;
                trailingSign = true;
                trailingCurr = true;
            } else if (c == '.') {
                out[d] = '.';
            } else if (c == ',') {
                out[d] = suppress ? pad : ',';
            } else if (c == 'C' || c == 'D') {
                end = d;
                if (neg && !isZero) {
                    out[d] = c;
                    if (d + 1 < n) {
                        out[d + 1] = (c == 'C') ? 'R' : 'B';
                    }
                } else {
                    out[d] = ' ';
                    if (d + 1 < n) {
                        out[d + 1] = ' ';
                    }
                }
                d++;
            } else if (c == 'Z' || c == '*') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                pad = (c == '*') ? '*' : ' ';
                out[d] = suppress ? pad : x;
                trailingSign = true;
                trailingCurr = true;
            } else if (c == '+' || c == '-') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                if (trailingSign) {
                    if (neg && !isZero) {
                        out[d] = '-';
                    } else if (c == '+') {
                        out[d] = '+';
                    } else {
                        out[d] = ' ';
                    }
                    end--;
                } else if (d == 0 || suppress) {
                    out[d] = pad;
                    signSymbol = c;
                    if (currSymbol == 0) {
                        signFirst = true;
                    }
                } else {
                    out[d] = x;
                }
            } else if (c == '$') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                if (trailingCurr) {
                    out[d] = '$';
                    end--;
                } else if (d == 0 || suppress) {
                    out[d] = pad;
                    currSymbol = '$';
                } else {
                    out[d] = x;
                }
            } else {
                out[d] = '?';
            }
        }
        if (signSymbol != 0) {
            if (neg && !isZero) {
                signSymbol = '-';
            } else if (signSymbol != '+') {
                signSymbol = ' ';
            }
        }
        if (suppress) {
            for (int d = 0; d < n; d++) {
                if (pad == ' ' || out[d] != '.') {
                    out[d] = pad;
                }
            }
        }
        if (signSymbol != 0 || currSymbol != 0) {
            int d = end - 1;
            for (; d > 0; d--) {
                if (out[d] == ' ') {
                    break;
                }
            }
            if (d < 0) {
                d = 0;
            }
            if (signSymbol != 0 && currSymbol != 0) {
                if (signFirst) {
                    out[d] = currSymbol;
                    if (d - 1 >= 0) {
                        out[d - 1] = signSymbol;
                    }
                } else {
                    out[d] = signSymbol;
                    if (d - 1 >= 0) {
                        out[d - 1] = currSymbol;
                    }
                }
            } else if (signSymbol != 0) {
                out[d] = signSymbol;
            } else {
                out[d] = currSymbol;
            }
        }
        return new String(out);
    }

    // ---------- program ----------

    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        try {
            return runProgram(stdin, stdout);
        } catch (IOException e) {
            return 1;
        } finally {
            stdout.flush();
        }
    }

    static boolean endOfInput(String line) {
        return allSpaces(line) || line.startsWith("END");
    }

    static int runProgram(InputStream stdin, PrintStream out) throws IOException {
        InputStream in = new BufferedInputStream(stdin);
        int lineCount = 0;
        int paidCount = 0;
        int errCount = 0;
        BigDecimal gross = new BigDecimal("0.00");
        BigDecimal totGross = new BigDecimal("0.00");
        BigDecimal totNet = new BigDecimal("0.00");
        int returnCode = 0;

        display(out, "PAYROLL REGISTER");
        String line = fit(acceptLine(in), 40);
        boolean eof = endOfInput(line);
        while (!eof && lineCount < 50) {
            lineCount++;
            String id = line.substring(0, 5);
            char type = line.charAt(5);
            String hoursX = line.substring(6, 10);
            String rateX = line.substring(10, 16);
            char dep = line.charAt(16);
            char union = line.charAt(17);

            // 2000-VALIDATE
            boolean ok = true;
            if (!(type == 'H' || type == 'S' || type == 'P')) {
                display(out, id + " ERROR: BAD TYPE [" + type + "]");
                ok = false;
            }
            BigDecimal hours = BigDecimal.ZERO;
            BigDecimal rate = BigDecimal.ZERO;
            if (!isNumeric(hoursX) || !isNumeric(rateX)) {
                display(out, id + " ERROR: HOURS/RATE NOT NUMERIC");
                ok = false;
            } else {
                hours = new BigDecimal(new BigInteger(hoursX), 1);
                rate = new BigDecimal(new BigInteger(rateX), 2);
                if (hours.compareTo(new BigDecimal("168.0")) > 0) {
                    display(out, id + " ERROR: HOURS OVER 168");
                    ok = false;
                }
                if (rate.signum() == 0) {
                    display(out, id + " ERROR: ZERO RATE");
                    ok = false;
                }
            }
            if (dep == ' ') {
                dep = '0';
            }
            if (dep < '0' || dep > '9') {
                display(out, id + " ERROR: BAD DEPENDENTS");
                ok = false;
            }
            if (!(union == 'Y' || union == 'N' || union == ' ')) {
                display(out, id + " ERROR: BAD UNION FLAG");
                ok = false;
            }

            int otPct = 0;
            if (ok) {
                // 3000-CALC-GROSS
                BigDecimal reg = new BigDecimal("0.0");
                BigDecimal ot1 = new BigDecimal("0.0");
                BigDecimal ot2 = new BigDecimal("0.0");
                if (type == 'S') {
                    reg = new BigDecimal("40.0");
                } else if (type == 'P') {
                    if (hours.compareTo(new BigDecimal(30)) > 0) {
                        display(out, id + " WARNING: PART-TIME CAPPED AT 30");
                        reg = new BigDecimal("30.0");
                    } else {
                        reg = hours;
                    }
                } else if (hours.compareTo(new BigDecimal(60)) > 0) {
                    reg = new BigDecimal("40.0");
                    ot1 = new BigDecimal("20.0");
                    ot2 = hours.subtract(new BigDecimal(60)).setScale(1, RoundingMode.DOWN);
                } else if (hours.compareTo(new BigDecimal(40)) > 0) {
                    reg = new BigDecimal("40.0");
                    ot1 = hours.subtract(new BigDecimal(40)).setScale(1, RoundingMode.DOWN);
                } else {
                    reg = hours;
                }
                BigDecimal g = reg.multiply(rate)
                        .add(ot1.multiply(rate).multiply(new BigDecimal("1.5")))
                        .add(ot2.multiply(rate).multiply(new BigDecimal(2)));
                g = g.setScale(2, RoundingMode.HALF_UP);
                if (g.compareTo(new BigDecimal(100000)) >= 0) {
                    display(out, id + " ERROR: GROSS PAY OVERFLOW");
                    ok = false;
                } else {
                    gross = g;
                }
                if (ok && type == 'H' && hours.signum() > 0) {
                    BigDecimal p = div(ot1.add(ot2), hours).multiply(HUNDRED)
                            .setScale(0, RoundingMode.DOWN);
                    otPct = p.toBigInteger().mod(BigInteger.valueOf(1000)).intValue();
                }
            }

            if (ok) {
                // 4000-DEDUCTIONS
                int depN = dep - '0';
                BigDecimal taxPct;
                if (gross.compareTo(new BigDecimal(500)) < 0) {
                    taxPct = new BigDecimal("0.0");
                } else if (gross.compareTo(new BigDecimal(1500)) < 0) {
                    if (depN <= 2) {
                        taxPct = new BigDecimal("10.0");
                    } else {
                        taxPct = new BigDecimal("7.5");
                    }
                } else if (gross.compareTo(new BigDecimal(4000)) < 0) {
                    if (depN == 0) {
                        taxPct = new BigDecimal("20.0");
                    } else if (depN <= 4) {
                        taxPct = new BigDecimal("17.5");
                    } else {
                        taxPct = new BigDecimal("15.0");
                    }
                } else {
                    taxPct = new BigDecimal("30.0");
                }
                BigDecimal tax = div(gross.multiply(taxPct), HUNDRED).setScale(2, RoundingMode.DOWN);
                BigDecimal pension = gross.multiply(new BigDecimal("0.0915"))
                        .setScale(2, RoundingMode.HALF_UP);
                BigDecimal dues = (union == 'Y') ? new BigDecimal("12.50") : new BigDecimal("0.00");
                BigDecimal net = gross.subtract(tax).subtract(pension).subtract(dues)
                        .setScale(2, RoundingMode.DOWN);
                paidCount = (paidCount + 1) % 1000;
                totGross = wrap(totGross.add(gross), 8, 2);
                totNet = wrap(totNet.add(net), 9, 2);

                // 5000-PRINT-LINE
                display(out, id + " " + type + " GROSS " + edit("ZZ,ZZ9.99", gross, 7, 2)
                        + " TAX " + edit("ZZ,ZZ9.99", tax, 7, 2)
                        + " PEN " + edit("Z,ZZ9.99", pension, 7, 2)
                        + " NET " + edit("---,--9.99", net, 7, 2)
                        + " OT% " + num3(otPct));
                if (net.signum() < 0) {
                    display(out, id + " WARNING: NEGATIVE NET PAY " + pretty(net, 7, 2, true));
                }
            } else {
                errCount = (errCount + 1) % 1000;
            }

            line = fit(acceptLine(in), 40);
            eof = endOfInput(line);
        }

        // 9000-TOTALS
        display(out, "EMPLOYEES PAID: " + num3(paidCount) + "  REJECTED: " + num3(errCount));
        display(out, "TOTAL GROSS: " + edit("$$$$,$$9.99", totGross, 8, 2));
        display(out, "TOTAL NET:   " + edit("Z,ZZZ,ZZ9.99-", totNet, 9, 2));
        if (errCount > 0) {
            returnCode = 4;
        }
        return returnCode;
    }

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Paths.get("").toAbsolutePath());
        System.out.flush();
        System.exit(rc);
    }
}

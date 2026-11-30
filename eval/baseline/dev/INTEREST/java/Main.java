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

/** Translation of COBOL program INTEREST (GnuCOBOL 3.1.2 semantics). */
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

    static final BigDecimal LIMIT = new BigDecimal("1000000000");

    /** 5000-EXTRAS */
    static void extras(PrintStream out, BigDecimal earned, BigDecimal rate) {
        BigDecimal legacy = wrap(earned, 7, 2);
        display(out, "  LEGACY INTEREST FIELD " + pretty(legacy, 7, 2, false));
        if (rate.signum() == 0) {
            display(out, "  RULE OF 72: NOT APPLICABLE");
        } else {
            int doubleYrs;
            BigDecimal q = div(new BigDecimal(72), rate).setScale(0, RoundingMode.DOWN);
            if (q.compareTo(new BigDecimal(1000)) >= 0) {
                doubleYrs = 999;
            } else {
                doubleYrs = q.intValue();
            }
            display(out, "  RULE OF 72 YEARS TO DOUBLE: " + num3(doubleYrs));
        }
    }

    static int runProgram(InputStream stdin, PrintStream out) throws IOException {
        InputStream in = new BufferedInputStream(stdin);
        int reqCount = 0;
        int errCount = 0;
        int returnCode = 0;

        String line = fit(acceptLine(in), 30);
        boolean eof = endOfInput(line);
        while (!eof && reqCount < 20) {
            reqCount++;
            char kind = line.charAt(0);
            String prinX = line.substring(1, 10);
            String rateX = line.substring(10, 15);
            String yearsX = line.substring(15, 17);
            char freq = line.charAt(17);
            String req = "REQ " + num3(reqCount);

            // 2000-PROCESS
            if (!isNumeric(prinX) || !isNumeric(rateX) || !isNumeric(yearsX)) {
                display(out, req + ": NON-NUMERIC INPUT");
                errCount++;
            } else {
                int years = Integer.parseInt(yearsX);
                BigDecimal prin = new BigDecimal(new BigInteger(prinX), 2);
                BigDecimal rate = new BigDecimal(new BigInteger(rateX), 3);
                if (years < 1 || years > 50) {
                    display(out, req + ": YEARS MUST BE 01-50");
                    errCount++;
                } else if (kind == 'S') {
                    // 3000-SIMPLE
                    String edRate = edit("Z9.999", rate, 5, 3);
                    BigDecimal full = div(prin.multiply(rate), HUNDRED).multiply(new BigDecimal(years));
                    BigDecimal intR = wrap(full.setScale(2, RoundingMode.HALF_UP), 11, 2);
                    BigDecimal intT = wrap(full.setScale(2, RoundingMode.DOWN), 11, 2);
                    display(out, req + ": SIMPLE " + edRate + "% " + yearsX + "Y");
                    display(out, "  INTEREST ROUNDED  " + edit("ZZZ,ZZZ,ZZ9.99", intR, 11, 2));
                    display(out, "  INTEREST TRUNCATED" + edit("ZZZ,ZZZ,ZZ9.99", intT, 11, 2));
                    extras(out, intR, rate);
                } else if (kind == 'C') {
                    // 4000-COMPOUND
                    int perYear;
                    if (freq == 'A' || freq == ' ') {
                        perYear = 1;
                    } else if (freq == 'S') {
                        perYear = 2;
                    } else if (freq == 'Q') {
                        perYear = 4;
                    } else if (freq == 'M') {
                        perYear = 12;
                    } else {
                        display(out, req + ": BAD FREQUENCY, ANNUAL ASSUMED");
                        perYear = 1;
                    }
                    BigDecimal perYearBD = new BigDecimal(perYear);
                    int periods = (years * perYear) % 1000;
                    BigDecimal periodRate = wrap(
                            div(div(rate, HUNDRED), perYearBD).setScale(6, RoundingMode.DOWN), 7, 6);
                    BigDecimal balR = prin;
                    BigDecimal balT = prin;
                    boolean overflowed = false;
                    int p = 1;
                    while (!(p > periods || overflowed)) {
                        BigDecimal intR = wrap(
                                div(div(balR.multiply(rate), HUNDRED), perYearBD)
                                        .setScale(2, RoundingMode.HALF_UP), 11, 2);
                        BigDecimal intT = wrap(
                                balT.multiply(periodRate).setScale(2, RoundingMode.DOWN), 11, 2);
                        BigDecimal t = balT.add(intT);
                        if (t.compareTo(LIMIT) >= 0) {
                            overflowed = true;
                        } else {
                            balT = t;
                        }
                        BigDecimal r = balR.add(intR);
                        if (r.compareTo(LIMIT) >= 0) {
                            overflowed = true;
                        } else {
                            balR = r;
                        }
                        p++;
                    }
                    String edRate = edit("Z9.999", rate, 5, 3);
                    display(out, req + ": COMPOUND " + edRate + "% " + yearsX + "Y PERIODS "
                            + num3(periods));
                    if (overflowed) {
                        p = p - 1;
                        display(out, "  BALANCE OVERFLOW IN PERIOD " + num3(p));
                        errCount++;
                    } else {
                        BigDecimal diff = balR.subtract(balT);
                        display(out, "  BALANCE ROUNDED   " + edit("ZZZ,ZZZ,ZZ9.99", balR, 11, 2));
                        display(out, "  BALANCE TRUNCATED " + edit("ZZZ,ZZZ,ZZ9.99", balT, 11, 2));
                        display(out, "  DIFFERENCE        " + edit("+++,++9.99", diff, 11, 2));
                        BigDecimal earned = balR.subtract(prin).abs();
                        extras(out, earned, rate);
                    }
                } else {
                    display(out, req + ": UNKNOWN KIND [" + kind + "]");
                    errCount++;
                }
            }

            line = fit(acceptLine(in), 30);
            eof = endOfInput(line);
        }

        display(out, "REQUESTS: " + num3(reqCount) + " ERRORS: " + num3(errCount));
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

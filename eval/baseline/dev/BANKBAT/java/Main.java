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

/** Translation of COBOL program BANKBAT (GnuCOBOL 3.1.2 semantics). */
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

    static final BigDecimal MAX_BAL = new BigDecimal("9999999.99");

    static boolean balOverflow(BigDecimal v) {
        return v.abs().compareTo(MAX_BAL) > 0;
    }

    static int runProgram(InputStream stdin, PrintStream out) throws IOException {
        InputStream in = new BufferedInputStream(stdin);

        String header = fit(acceptLine(in), 30);
        String hdAccount = header.substring(0, 8);
        char hdSign = header.charAt(8);
        String hdBalX = header.substring(9, 18);
        String hdLimitX = header.substring(18, 23);
        if (!isNumeric(hdBalX) || !isNumeric(hdLimitX)
                || !(hdSign == '+' || hdSign == '-')
                || allSpaces(hdAccount)) {
            display(out, "INVALID HEADER RECORD");
            return 8;
        }
        BigDecimal balance = new BigDecimal(new BigInteger(hdBalX), 2);
        if (hdSign == '-') {
            balance = balance.negate();
        }
        BigDecimal limit = new BigDecimal(new BigInteger(hdLimitX), 0);
        display(out, "ACCOUNT " + hdAccount + " OPENING " + pretty(balance, 9, 2, true)
                + " LIMIT " + hdLimitX);

        int tranNo = 0;
        int rejects = 0;
        int odCount = 0;
        BigDecimal totDep = new BigDecimal("0.00");
        BigDecimal totWd = new BigDecimal("0.00");
        BigDecimal nsfFee = new BigDecimal("5.00");

        String line = fit(acceptLine(in), 20);
        boolean eof = endOfInput(line);
        while (!eof && tranNo < 100) {
            // 2000-TRAN THRU 2999-TRAN-EXIT
            tranNo++;
            String tn = num3(tranNo);
            String result = "OK";
            char code = line.charAt(0);
            String amtX = line.substring(1, 10);
            boolean log = false;

            if (!isNumeric(amtX)) {
                display(out, tn + " " + code + " REJECTED: AMOUNT [" + amtX + "] NOT NUMERIC");
                rejects++;
            } else {
                BigDecimal amt = new BigDecimal(new BigInteger(amtX), 2);
                if (code == 'D') {
                    // 2100-DEPOSIT
                    BigDecimal t = balance.add(amt);
                    if (balOverflow(t)) {
                        display(out, tn + " D REJECTED: BALANCE OVERFLOW");
                        rejects++;
                    } else {
                        balance = t;
                        totDep = wrap(totDep.add(amt), 9, 2);
                        log = true;
                    }
                } else if (code == 'I') {
                    // 2200-INTEREST
                    if (amt.compareTo(new BigDecimal(20)) > 0) {
                        display(out, tn + " I REJECTED: RATE OVER 20 PERCENT");
                        rejects++;
                    } else {
                        BigDecimal interest;
                        if (balance.signum() < 0) {
                            interest = div(balance.multiply(amt).multiply(new BigDecimal(2)), HUNDRED)
                                    .setScale(2, RoundingMode.DOWN);
                            result = "OD INTEREST";
                        } else {
                            interest = div(balance.multiply(amt), HUNDRED)
                                    .setScale(2, RoundingMode.HALF_UP);
                        }
                        interest = wrap(interest, 9, 2);
                        BigDecimal t = balance.add(interest);
                        if (balOverflow(t)) {
                            display(out, tn + " I REJECTED: BALANCE OVERFLOW");
                            rejects++;
                        } else {
                            balance = t;
                            log = true;
                        }
                    }
                } else if (code == 'F') {
                    BigDecimal t = balance.subtract(amt);
                    if (balOverflow(t)) {
                        result = "FEE WAIVED";
                    } else {
                        balance = t;
                    }
                    log = true;
                } else if (code == 'W') {
                    // 2300-WITHDRAW
                    BigDecimal test = balance.subtract(amt);
                    if (test.compareTo(limit.negate()) < 0) {
                        rejects++;
                        result = "NSF FEE 5.00";
                        BigDecimal t = balance.subtract(nsfFee);
                        if (balOverflow(t)) {
                            result = "NSF NO FEE";
                        } else {
                            balance = t;
                        }
                    } else {
                        balance = wrap(test, 9, 2);
                        totWd = wrap(totWd.add(amt), 9, 2);
                        if (balance.signum() < 0) {
                            odCount++;
                            result = "OVERDRAWN";
                        }
                    }
                    log = true;
                } else {
                    display(out, tn + " " + code + " REJECTED: UNKNOWN CODE");
                    rejects++;
                }

                if (log) {
                    // 2900-LOG
                    display(out, tn + " " + code + " " + edit("Z,ZZZ,ZZ9.99", amt, 9, 2)
                            + " BAL " + pretty(balance, 9, 2, true)
                            + " " + edit("Z,ZZZ,ZZ9.99CR", balance, 9, 2)
                            + " " + fit(result, 12));
                }
            }

            line = fit(acceptLine(in), 20);
            eof = endOfInput(line);
        }

        // 3000-SUMMARY
        display(out, "CLOSING BALANCE " + edit("$$,$$$,$$9.99DB", balance, 9, 2)
                + " (" + edit("+9999999.99", balance, 9, 2) + ")");
        display(out, "DEPOSITS " + pretty(totDep, 9, 2, false)
                + " WITHDRAWALS " + pretty(totWd, 9, 2, false));
        display(out, "TRANSACTIONS " + num3(tranNo) + " REJECTED " + num3(rejects)
                + " OVERDRAFTS " + num3(odCount));
        int returnCode;
        if (rejects > 0) {
            returnCode = 4;
        } else if (balance.signum() < 0) {
            returnCode = 1;
        } else {
            returnCode = 0;
        }
        return returnCode;
    }

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Paths.get("").toAbsolutePath());
        System.out.flush();
        System.exit(rc);
    }
}

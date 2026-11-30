import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;

/** Translation of COBOL program LOANAMT. */
public class Main {

    // ===================== runtime helpers =====================

    private final BufferedInputStream in;
    private final PrintStream out;
    @SuppressWarnings("unused")
    private final Path dir;

    private Main(InputStream stdin, PrintStream stdout, Path workDir) {
        this.in = new BufferedInputStream(stdin);
        this.out = stdout;
        this.dir = workDir;
    }

    private void display(String s) {
        byte[] b = (s + "\n").getBytes(StandardCharsets.ISO_8859_1);
        out.write(b, 0, b.length);
    }

    /** ACCEPT into an alphanumeric item of the given size. */
    private String accept(int size) throws IOException {
        StringBuilder sb = new StringBuilder();
        while (sb.length() < 8191) {
            int c = in.read();
            if (c < 0) {
                if (sb.length() == 0) {
                    sb.append(' ');
                }
                break;
            }
            if (c == '\n') {
                break;
            }
            sb.append((char) (c & 0xFF));
        }
        return fix(sb.toString(), size);
    }

    private static String sp(int n) {
        StringBuilder sb = new StringBuilder(n);
        for (int i = 0; i < n; i++) {
            sb.append(' ');
        }
        return sb.toString();
    }

    private static String fix(String s, int n) {
        if (s.length() >= n) {
            return s.substring(0, n);
        }
        return s + sp(n - s.length());
    }

    private static boolean num(String s) {
        if (s.isEmpty()) {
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

    private static boolean blank(String s) {
        for (int i = 0; i < s.length(); i++) {
            if (s.charAt(i) != ' ') {
                return false;
            }
        }
        return true;
    }

    private static String padDigits(String s, int n) {
        if (s.length() > n) {
            return s.substring(s.length() - n);
        }
        StringBuilder sb = new StringBuilder(n);
        for (int i = s.length(); i < n; i++) {
            sb.append('0');
        }
        return sb.append(s).toString();
    }

    private static String z(long v, int n) {
        return padDigits(Long.toString(Math.abs(v)), n);
    }

    /** cob_decimal_div: quotient truncated with 38 extra digits. */
    private static BigDecimal div(BigDecimal a, BigDecimal b) {
        if (a.signum() == 0) {
            return BigDecimal.ZERO;
        }
        int sc = a.scale() - b.scale();
        int shift = 38 + (sc < 0 ? -sc : 0);
        return a.divide(b, sc + shift, RoundingMode.DOWN);
    }

    /** Store without SIZE ERROR: high-order digits are truncated. */
    private static BigDecimal store(BigDecimal v, int digits, int scale, boolean signed, boolean rounded) {
        BigDecimal r = v.setScale(scale, rounded ? RoundingMode.HALF_UP : RoundingMode.DOWN);
        BigInteger u = r.unscaledValue();
        BigInteger a = u.abs().mod(BigInteger.TEN.pow(digits));
        if (signed && u.signum() < 0) {
            a = a.negate();
        }
        return new BigDecimal(a, scale);
    }

    /** Store with SIZE ERROR: returns null on overflow. */
    private static BigDecimal storeChk(BigDecimal v, int digits, int scale, boolean signed, boolean rounded) {
        BigDecimal r = v.setScale(scale, rounded ? RoundingMode.HALF_UP : RoundingMode.DOWN);
        if (r.unscaledValue().abs().compareTo(BigInteger.TEN.pow(digits)) >= 0) {
            return null;
        }
        return store(r, digits, scale, signed, false);
    }

    private static String dig(BigDecimal v, int digits, int scale) {
        String s = v.setScale(scale, RoundingMode.DOWN).unscaledValue().abs().toString();
        return padDigits(s, digits);
    }

    /** DISPLAY of a numeric (non-edited) item. */
    private static String pretty(BigDecimal v, int digits, int scale, boolean signed) {
        String d = dig(v, digits, scale);
        StringBuilder sb = new StringBuilder();
        if (signed) {
            sb.append(v.signum() < 0 ? '-' : '+');
        }
        if (scale > 0) {
            sb.append(d, 0, digits - scale).append('.').append(d, digits - scale, digits);
        } else {
            sb.append(d);
        }
        return sb.toString();
    }

    private static char srcDigit(String src, int pos) {
        return (pos >= 0 && pos < src.length()) ? src.charAt(pos) : '0';
    }

    /** Port of GnuCOBOL 3.1 cob_move_display_to_edited. */
    private static String edit(String pic, String src, int scale, boolean neg) {
        // A single leading sign is a fixed (non-floating) insertion: it stays in the
        // first position and does not stand for a digit position.
        if (pic.length() > 1 && (pic.charAt(0) == '+' || pic.charAt(0) == '-')
                && pic.indexOf('+', 1) < 0 && pic.indexOf('-', 1) < 0) {
            String rest = edit(pic.substring(1), src, scale, false);
            boolean nonZero = false;
            boolean allBlank = true;
            for (int i = 0; i < rest.length(); i++) {
                char ch = rest.charAt(i);
                if (ch >= '1' && ch <= '9') {
                    nonZero = true;
                }
                if (ch != ' ') {
                    allBlank = false;
                }
            }
            char sg;
            if (allBlank) {
                sg = ' ';
            } else if (neg && nonZero) {
                sg = '-';
            } else {
                sg = pic.charAt(0) == '+' ? '+' : ' ';
            }
            return sg + rest;
        }
        int n = pic.length();
        char[] sym = new char[n];
        int ns = 0;
        int width = 0;
        for (int i = 0; i < n; i++) {
            char c = pic.charAt(i);
            sym[ns++] = c;
            if (c == 'C' || c == 'D') {
                i++;
                width += 2;
            } else if (c != 'V') {
                width++;
            }
        }
        int count = 0;
        boolean countSign = true;
        boolean countCurr = true;
        for (int i = 0; i < ns; i++) {
            char c = sym[i];
            if (c == '9' || c == 'Z' || c == '*') {
                count++;
                countSign = false;
                countCurr = false;
            } else if (countCurr && c == '$') {
                count++;
            } else if (countSign && (c == '+' || c == '-')) {
                count++;
            } else if (c == 'V' || c == '.') {
                break;
            }
        }
        int spos = src.length() - scale - count;
        char[] dst = new char[width];
        java.util.Arrays.fill(dst, ' ');
        int d = 0;
        int end = width;
        int decimalPoint = -1;
        boolean isZero = true;
        boolean suppressZero = true;
        boolean trailingSign = false;
        boolean trailingCurr = false;
        char signSymbol = 0;
        char currSymbol = 0;
        char pad = ' ';
        char x;
        for (int i = 0; i < ns; i++, d++) {
            char c = sym[i];
            switch (c) {
                case '0':
                case '/':
                    dst[d] = c;
                    break;
                case 'B':
                    dst[d] = suppressZero ? pad : 'B';
                    break;
                case '9':
                    x = srcDigit(src, spos++);
                    dst[d] = x;
                    if (x != '0') {
                        isZero = false;
                    }
                    suppressZero = false;
                    trailingSign = true;
                    trailingCurr = true;
                    break;
                case 'V':
                    d--;
                    decimalPoint = d;
                    break;
                case '.':
                    dst[d] = '.';
                    decimalPoint = d;
                    break;
                case ',':
                    dst[d] = suppressZero ? pad : ',';
                    break;
                case 'C':
                case 'D':
                    end = d;
                    if (neg && !isZero) {
                        dst[d] = c;
                        dst[d + 1] = (c == 'C') ? 'R' : 'B';
                    } else {
                        dst[d] = ' ';
                        dst[d + 1] = ' ';
                    }
                    d++;
                    break;
                case 'Z':
                case '*':
                    x = srcDigit(src, spos++);
                    if (x != '0') {
                        isZero = false;
                        suppressZero = false;
                    }
                    pad = (c == '*') ? '*' : ' ';
                    dst[d] = suppressZero ? pad : x;
                    trailingSign = true;
                    trailingCurr = true;
                    break;
                case '+':
                case '-':
                    x = srcDigit(src, spos++);
                    if (x != '0') {
                        isZero = false;
                        suppressZero = false;
                    }
                    if (trailingSign) {
                        if (neg && !isZero) {
                            dst[d] = '-';
                        } else if (c == '+') {
                            dst[d] = '+';
                        } else {
                            dst[d] = ' ';
                        }
                        end--;
                    } else if (d == 0 || suppressZero) {
                        dst[d] = pad;
                        signSymbol = c;
                    } else {
                        dst[d] = x;
                    }
                    break;
                case '$':
                    x = srcDigit(src, spos++);
                    if (x != '0') {
                        isZero = false;
                        suppressZero = false;
                    }
                    if (trailingCurr) {
                        dst[d] = '$';
                        end--;
                    } else if (d == 0 || suppressZero) {
                        dst[d] = pad;
                        currSymbol = '$';
                    } else {
                        dst[d] = x;
                    }
                    break;
                default:
                    dst[d] = '?';
                    break;
            }
        }
        if (suppressZero) {
            if (pad == ' ') {
                java.util.Arrays.fill(dst, ' ');
            } else {
                for (int i = 0; i < width; i++) {
                    if (dst[i] != '.') {
                        dst[i] = pad;
                    }
                }
            }
        } else {
            if (decimalPoint >= 0) {
                for (int i = decimalPoint + 1; i < end; i++) {
                    char ch = dst[i];
                    if (!(ch >= '0' && ch <= '9') && ",+-/BCD".indexOf(ch) < 0) {
                        dst[i] = '0';
                    }
                }
            }
            if (signSymbol != 0 || currSymbol != 0) {
                int p = end - 1;
                for (; p > 0; p--) {
                    if (dst[p] == ' ') {
                        break;
                    }
                }
                if (p < 0) {
                    p = 0;
                }
                if (signSymbol != 0 && currSymbol != 0) {
                    dst[p] = currSymbol;
                    if (p - 1 >= 0) {
                        if (neg && !isZero) {
                            dst[p - 1] = '-';
                        } else if (signSymbol != '-') {
                            dst[p - 1] = '+';
                        } else {
                            dst[p - 1] = ' ';
                        }
                    }
                } else if (signSymbol != 0) {
                    if (neg && !isZero) {
                        dst[p] = '-';
                    } else if (signSymbol != '-') {
                        dst[p] = '+';
                    } else {
                        dst[p] = ' ';
                    }
                } else {
                    dst[p] = currSymbol;
                }
            }
            int cnt = 0;
            for (int i = 0; i < end; i++) {
                if (dst[i] == 'B') {
                    dst[i] = (cnt == 0) ? pad : ' ';
                } else {
                    cnt++;
                }
            }
        }
        return new String(dst);
    }

    // ===================== program =====================

    private static final BigDecimal B1200 = BigDecimal.valueOf(1200);

    private String line = sp(30);
    private boolean endOfInput = false;
    private int loanNo = 0;
    private int errors = 0;

    private boolean loanOk;
    private BigDecimal inPrin = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal inRate = new BigDecimal(BigInteger.ZERO, 2);
    private int inMonths = 0;
    private char inMethod = ' ';

    private BigDecimal mrate = new BigDecimal(BigInteger.ZERO, 6);
    private BigDecimal factor = new BigDecimal(BigInteger.ZERO, 9);
    private BigDecimal balance = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal payment = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal levelPay = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal interest = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal intAlt = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal prinPart = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal fixedPart = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal prinRem = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal totPaid = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal totInt = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal totAlt = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal intDiff = new BigDecimal(BigInteger.ZERO, 2);

    private int exec() throws IOException {
        int rc = 0;
        readLine();
        while (!endOfInput && loanNo < 3) {
            loanNo++;
            loan();
            readLine();
        }
        if (loanNo == 0) {
            display("NO LOAN REQUESTS");
            rc = 8;
        } else if (errors > 0) {
            rc = 4;
        }
        return rc;
    }

    private void readLine() throws IOException {
        line = accept(30);
        if (blank(line) || line.startsWith("END")) {
            endOfInput = true;
        }
    }

    private void loan() {
        loanOk = true;
        String prinX = line.substring(0, 9);
        String rateX = line.substring(9, 13);
        String monthsX = line.substring(13, 16);
        inMethod = line.charAt(16);
        if (!num(prinX) || !num(rateX) || !num(monthsX)) {
            display("LOAN " + loanNo + ": NON-NUMERIC INPUT");
            loanOk = false;
        } else {
            inPrin = new BigDecimal(new BigInteger(prinX), 2);
            inRate = new BigDecimal(new BigInteger(rateX), 2);
            inMonths = Integer.parseInt(monthsX);
            if (inPrin.signum() == 0) {
                display("LOAN " + loanNo + ": ZERO PRINCIPAL");
                loanOk = false;
            }
            if (inMonths < 1 || inMonths > 36) {
                display("LOAN " + loanNo + ": TERM MUST BE 1-36");
                loanOk = false;
            }
        }
        if (!(inMethod == 'L' || inMethod == 'P')) {
            display("LOAN " + loanNo + ": METHOD MUST BE L OR P");
            loanOk = false;
        }
        if (loanOk) {
            balance = store(inPrin, 9, 2, true, false);
            mrate = store(div(inRate, B1200), 6, 6, false, false);
            totPaid = new BigDecimal(BigInteger.ZERO, 2);
            totInt = new BigDecimal(BigInteger.ZERO, 2);
            totAlt = new BigDecimal(BigInteger.ZERO, 2);
            if (inMethod == 'L') {
                levelPayment();
            } else {
                BigDecimal months = BigDecimal.valueOf(inMonths);
                fixedPart = store(div(inPrin, months), 9, 2, false, false);
                prinRem = store(inPrin.subtract(fixedPart.multiply(months)), 5, 2, false, false);
                display("LOAN " + loanNo + " EQUAL PRINCIPAL " + pretty(fixedPart, 9, 2, false)
                        + " REMAINDER " + pretty(prinRem, 5, 2, false));
            }
        }
        if (loanOk) {
            display(" MO      PAYMENT     INTEREST     PRINCIPAL" + "       BALANCE");
            for (int m = 1; !(m > inMonths || !loanOk); m++) {
                month(m);
            }
        }
        if (loanOk) {
            loanTotals();
        } else {
            errors++;
        }
    }

    private void levelPayment() {
        if (inRate.signum() == 0) {
            levelPay = store(div(inPrin, BigDecimal.valueOf(inMonths)), 9, 2, false, true);
        } else {
            factor = new BigDecimal(BigInteger.TEN.pow(9), 9);
            for (int i = 0; i < inMonths; i++) {
                BigDecimal t = factor.multiply(BigDecimal.ONE.add(div(inRate, B1200)));
                factor = store(t, 12, 9, false, true);
            }
            BigDecimal numer = inPrin.multiply(div(inRate, B1200)).multiply(factor);
            BigDecimal denom = factor.subtract(BigDecimal.ONE);
            BigDecimal res = null;
            if (denom.signum() != 0) {
                res = storeChk(div(numer, denom), 9, 2, false, true);
            }
            if (res == null) {
                display("LOAN " + loanNo + ": PAYMENT OVERFLOW");
                loanOk = false;
            } else {
                levelPay = res;
            }
        }
        if (loanOk) {
            String edPay = edit("Z,ZZZ,ZZ9.99", dig(levelPay, 9, 2), 2, false);
            display("LOAN " + loanNo + " LEVEL PAYMENT " + edPay);
        }
    }

    private void month(int m) {
        interest = store(div(balance.multiply(inRate), B1200), 9, 2, false, true);
        intAlt = store(balance.multiply(mrate), 9, 2, false, false);
        if (inMethod == 'L') {
            prinPart = store(levelPay.subtract(interest), 9, 2, true, false);
        } else {
            prinPart = store(fixedPart, 9, 2, true, false);
        }
        if (m == inMonths || prinPart.compareTo(balance) > 0) {
            prinPart = balance;
        }
        BigDecimal pay = storeChk(prinPart.add(interest), 9, 2, false, false);
        if (pay == null) {
            display("LOAN " + loanNo + ": PAYMENT OVERFLOW" + " IN MONTH " + z(m, 3));
            loanOk = false;
        } else {
            payment = pay;
        }
        if (loanOk) {
            balance = store(balance.subtract(prinPart), 9, 2, true, false);
            totPaid = store(totPaid.add(payment), 10, 2, false, false);
            totInt = store(totInt.add(interest), 10, 2, false, false);
            totAlt = store(totAlt.add(intAlt), 10, 2, false, false);
            String edM = edit("ZZ9", z(m, 3), 0, false);
            String edPay = edit("Z,ZZZ,ZZ9.99", dig(payment, 9, 2), 2, false);
            String edInt = edit("Z,ZZZ,ZZ9.99", dig(interest, 9, 2), 2, false);
            String edPrin = edit("Z,ZZZ,ZZ9.99-", dig(prinPart, 9, 2), 2, prinPart.signum() < 0);
            String edBal = edit("Z,ZZZ,ZZ9.99", dig(balance, 9, 2), 2, balance.signum() < 0);
            display(edM + " " + edPay + " " + edInt + " " + edPrin + " " + edBal);
        }
    }

    private void loanTotals() {
        String edTotal = edit("ZZ,ZZZ,ZZ9.99", dig(totPaid, 10, 2), 2, false);
        display("TOTAL PAID      " + edTotal);
        edTotal = edit("ZZ,ZZZ,ZZ9.99", dig(totInt, 10, 2), 2, false);
        display("TOTAL INTEREST  " + edTotal);
        intDiff = store(totInt.subtract(totAlt), 10, 2, true, false);
        String edDiff = edit("+ZZ,ZZ9.99", dig(intDiff, 10, 2), 2, intDiff.signum() < 0);
        display("VS TRUNCATED MONTHLY RATE " + pretty(mrate, 6, 6, false) + ": " + edDiff);
    }

    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        try {
            return new Main(stdin, stdout, workDir).exec();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        } finally {
            stdout.flush();
        }
    }

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Paths.get("").toAbsolutePath());
        System.out.flush();
        System.exit(rc);
    }
}

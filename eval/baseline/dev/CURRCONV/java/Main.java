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

/** Translation of COBOL program CURRCONV. */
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

    private static char srcDigit(String src, int pos) {
        return (pos >= 0 && pos < src.length()) ? src.charAt(pos) : '0';
    }

    /** Port of GnuCOBOL 3.1 cob_move_display_to_edited. */
    private static String edit(String pic, String src, int scale, boolean neg) {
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

    private static final String[] RATE_VALUES = {
        "JPY000100000",
        "USD014925002",
        "EUR016233502",
        "GBP018912752",
        "KRW000011050",
        "BHD039601003",
        "CNY002056302"
    };

    private final String[] rtCode = new String[7];
    private final BigDecimal[] rtRate = new BigDecimal[7];
    private final int[] rtDec = new int[7];

    private String line = sp(30);
    private boolean endOfInput = false;
    private boolean convOverflow = false;
    private int reqNo = 0;
    private int errors = 0;
    private int wsF = 0;
    private int wsT = 0;

    private String inFrom = sp(5);
    private String inTo = sp(5);
    private String inAmtX = sp(9);
    private char inMode = ' ';
    private BigDecimal inAmt = new BigDecimal(BigInteger.ZERO, 2);

    private BigDecimal wsJpy = new BigDecimal(BigInteger.ZERO, 4);
    private BigDecimal wsR0 = new BigDecimal(BigInteger.ZERO, 0);
    private BigDecimal wsR2 = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal wsR3 = new BigDecimal(BigInteger.ZERO, 3);
    private BigDecimal wsFee = new BigDecimal(BigInteger.ZERO, 3);
    private BigDecimal wsCross = new BigDecimal(BigInteger.ZERO, 6);
    private BigDecimal totalJpy = new BigDecimal(BigInteger.ZERO, 0);

    private int exec() throws IOException {
        for (int i = 0; i < 7; i++) {
            String e = RATE_VALUES[i];
            rtCode[i] = e.substring(0, 3);
            rtRate[i] = new BigDecimal(new BigInteger(e.substring(3, 11)), 4);
            rtDec[i] = e.charAt(11) - '0';
        }
        int rc = 0;
        readLine();
        while (!endOfInput && reqNo < 40) {
            reqNo++;
            convert();
            readLine();
        }
        String edTotal = edit("ZZ,ZZZ,ZZZ,ZZ9", dig(totalJpy, 11, 0), 0, false);
        display("REQUESTS " + z(reqNo, 2) + " ERRORS " + z(errors, 2) + " TOTAL JPY VALUE " + edTotal);
        if (errors > 0) {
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

    private void convert() {
        char[] a = line.toCharArray();
        for (int i = 0; i < 10; i++) {
            if (a[i] >= 'a' && a[i] <= 'z') {
                a[i] = (char) (a[i] - 'a' + 'A');
            }
        }
        line = new String(a);
        inFrom = line.substring(0, 5);
        inTo = line.substring(5, 10);
        inAmtX = line.substring(10, 19);
        inMode = line.charAt(19);
        wsF = 0;
        wsT = 0;
        for (int i = 1; i <= 7; i++) {
            String padded = rtCode[i - 1] + "  ";
            if (inFrom.equals(padded)) {
                wsF = i;
            }
            if (inTo.equals(padded)) {
                wsT = i;
            }
        }
        boolean modeRound = (inMode == 'R' || inMode == ' ');
        boolean modeTrunc = (inMode == 'T');
        if (wsF == 0) {
            display(z(reqNo, 2) + " ERROR: UNKNOWN CURRENCY [" + inFrom + "]");
            errors++;
        } else if (wsT == 0) {
            display(z(reqNo, 2) + " ERROR: UNKNOWN CURRENCY [" + inTo + "]");
            errors++;
        } else if (!num(inAmtX)) {
            display(z(reqNo, 2) + " ERROR: AMOUNT NOT NUMERIC");
            errors++;
        } else if (!(modeRound || modeTrunc)) {
            display(z(reqNo, 2) + " ERROR: MODE MUST BE R OR T");
            errors++;
        } else if (wsF == wsT) {
            display(z(reqNo, 2) + " " + rtCode[wsF - 1] + " NO CONVERSION NEEDED");
        } else {
            inAmt = new BigDecimal(new BigInteger(inAmtX), 2);
            calculate(modeRound, modeTrunc);
        }
    }

    private void calculate(boolean modeRound, boolean modeTrunc) {
        convOverflow = false;
        BigDecimal rateF = rtRate[wsF - 1];
        BigDecimal rateT = rtRate[wsT - 1];
        int dec = rtDec[wsT - 1];
        wsJpy = store(inAmt.multiply(rateF), 15, 4, false, false);
        BigDecimal q = div(wsJpy, rateT);
        BigDecimal r;
        if (dec == 0 && modeRound) {
            r = storeChk(q, 9, 0, false, true);
            if (r == null) {
                convOverflow = true;
            } else {
                wsR0 = r;
            }
            wsR3 = store(wsR0, 12, 3, false, false);
        } else if (dec == 0 && modeTrunc) {
            r = storeChk(q, 9, 0, false, false);
            if (r == null) {
                convOverflow = true;
            } else {
                wsR0 = r;
            }
            wsR3 = store(wsR0, 12, 3, false, false);
        } else if (dec == 2 && modeRound) {
            r = storeChk(q, 11, 2, false, true);
            if (r == null) {
                convOverflow = true;
            } else {
                wsR2 = r;
            }
            wsR3 = store(wsR2, 12, 3, false, false);
        } else if (dec == 2 && modeTrunc) {
            r = storeChk(q, 11, 2, false, false);
            if (r == null) {
                convOverflow = true;
            } else {
                wsR2 = r;
            }
            wsR3 = store(wsR2, 12, 3, false, false);
        } else if (dec == 3 && modeRound) {
            r = storeChk(q, 12, 3, false, true);
            if (r == null) {
                convOverflow = true;
            } else {
                wsR3 = r;
            }
        } else {
            r = storeChk(q, 12, 3, false, false);
            if (r == null) {
                convOverflow = true;
            } else {
                wsR3 = r;
            }
        }
        if (convOverflow) {
            display(z(reqNo, 2) + " ERROR: RESULT TOO LARGE FOR " + rtCode[wsT - 1]);
            errors++;
        } else {
            report();
        }
    }

    private void report() {
        BigDecimal rateF = rtRate[wsF - 1];
        BigDecimal rateT = rtRate[wsT - 1];
        int dec = rtDec[wsT - 1];
        String edAmt = edit("Z,ZZZ,ZZ9.99", dig(inAmt, 9, 2), 2, false);
        wsCross = store(div(rateF, rateT), 11, 6, false, true);
        String edCross = edit("ZZ,ZZ9.999999", dig(wsCross, 11, 6), 6, false);
        wsFee = store(div(wsR3, BigDecimal.valueOf(10000)).multiply(BigDecimal.valueOf(15)),
                10, 3, false, true);
        String edFee = edit("Z,ZZZ,ZZ9.999", dig(wsFee, 10, 3), 3, false);
        String r3Digits = dig(wsR3, 12, 3);
        String edR;
        if (dec == 0) {
            edR = edit("ZZZ,ZZZ,ZZ9", r3Digits, 3, false);
        } else if (dec == 3) {
            edR = edit("ZZZ,ZZZ,ZZ9.999", r3Digits, 3, false);
        } else {
            edR = edit("ZZZ,ZZZ,ZZ9.99", r3Digits, 3, false);
        }
        display(z(reqNo, 2) + " " + rtCode[wsF - 1] + edAmt + " = " + rtCode[wsT - 1] + " " + edR
                + " " + inMode);
        display("   CROSS RATE " + edCross + " FEE " + edFee);
        totalJpy = store(totalJpy.add(wsJpy), 11, 0, false, false);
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

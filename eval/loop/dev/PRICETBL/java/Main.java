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

/** Translation of COBOL program PRICETBL. */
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

    private static final String[] ITEM_VALUES = {
        "A100000100125000500011000200000975",
        "B200000100999900100095000100008800",
        "C300001000004505000000405000000033",
        "D400000125000000052400000020225000",
        "E500000100000110000000019999000001"
    };

    private final String[] itCode = new String[5];
    private final String[][] itMinX = new String[5][3];
    private final int[][] itMin = new int[5][3];
    private final BigDecimal[][] itPrice = new BigDecimal[5][3];

    private String line = sp(24);
    private boolean endOfInput = false;
    private int lineNo = 0;
    private int errors = 0;
    private BigDecimal orderTotal = new BigDecimal(BigInteger.ZERO, 2);

    private int exec() throws IOException {
        for (int i = 0; i < 5; i++) {
            String e = ITEM_VALUES[i];
            itCode[i] = e.substring(0, 4);
            for (int t = 0; t < 3; t++) {
                int base = 4 + t * 10;
                itMinX[i][t] = e.substring(base, base + 4);
                itMin[i][t] = Integer.parseInt(itMinX[i][t]);
                itPrice[i][t] = new BigDecimal(new BigInteger(e.substring(base + 4, base + 10)), 2);
            }
        }
        int rc = 0;
        readLine();
        while (!endOfInput && lineNo < 40) {
            lineNo++;
            if (!price()) {
                errors++;
            }
            readLine();
        }
        String edTotal = edit("$$$,$$$,$$9.99", dig(orderTotal, 10, 2), 2, false);
        display("LINES " + z(lineNo, 2) + " ERRORS " + z(errors, 2) + " ORDER TOTAL " + edTotal);
        if (errors > 0) {
            rc = 4;
        }
        return rc;
    }

    private void readLine() throws IOException {
        line = accept(24);
        if (blank(line) || line.startsWith("END")) {
            endOfInput = true;
        }
    }

    /** Paragraphs 2000-PRICE thru 2999-EXIT; returns false when 2900-ERROR was reached. */
    private boolean price() {
        char inClass = line.charAt(0);
        String inItem = line.substring(1, 5);
        String inQtyX = line.substring(5, 9);
        String inCoupon = line.substring(9, 15);
        String ln = z(lineNo, 2);
        String note = sp(16);

        // 2000-PRICE
        if (!(inClass == 'R' || inClass == 'W' || inClass == 'V')) {
            display(ln + " ERROR: BAD CLASS [" + inClass + "]");
            return false;
        }
        if (!num(inQtyX)) {
            display(ln + " ERROR: BAD QUANTITY [" + inQtyX + "]");
            return false;
        }
        int inQty = Integer.parseInt(inQtyX);
        int wsX = 0;
        for (int i = 1; i <= 5; i++) {
            if (itCode[i - 1].equals(inItem)) {
                wsX = i;
            }
        }
        if (wsX == 0) {
            display(ln + " ERROR: UNKNOWN ITEM [" + inItem + "]");
            return false;
        }

        // 2100-TIER
        int wsT = 3;
        while (!(wsT == 0 || inQty >= itMin[wsX - 1][wsT - 1])) {
            wsT--;
        }
        if (wsT == 0) {
            display(ln + " ERROR: " + inItem + " MINIMUM ORDER " + itMinX[wsX - 1][0]);
            return false;
        }
        BigDecimal unitPrice = itPrice[wsX - 1][wsT - 1];
        BigDecimal wsExt = storeChk(BigDecimal.valueOf(inQty).multiply(unitPrice), 9, 2, false, false);
        if (wsExt == null) {
            display(ln + " ERROR: ORDER VALUE TOO LARGE");
            return false;
        }

        // 2200-DISCOUNT
        BigDecimal wsPct;
        if (inClass == 'V') {
            wsPct = new BigDecimal("15.0");
        } else if (inClass == 'W' && inQty >= 1 && inQty <= 99) {
            wsPct = new BigDecimal("5.0");
        } else if (inClass == 'W' && inQty >= 100 && inQty <= 999) {
            wsPct = new BigDecimal("8.5");
        } else if (inClass == 'W' && inQty >= 1000 && inQty <= 9999) {
            wsPct = new BigDecimal("12.5");
        } else if (inClass == 'R' && inQty >= 500 && inQty <= 9999) {
            wsPct = new BigDecimal("2.5");
        } else {
            wsPct = new BigDecimal("0.0");
        }

        // 2300-COUPON
        if (!blank(inCoupon)) {
            if (!inCoupon.substring(0, 2).equals("CP") || !num(inCoupon.substring(2, 4))) {
                note = fix("COUPON INVALID", 16);
            } else {
                int cpnPct = Integer.parseInt(inCoupon.substring(2, 4));
                if (cpnPct < 1 || cpnPct > 30) {
                    note = fix("COUPON RANGE", 16);
                } else if (!inCoupon.substring(4, 6).equals("**")
                        && !inCoupon.substring(4, 6).equals(inItem.substring(0, 2))) {
                    note = fix("COUPON MISMATCH", 16);
                } else {
                    wsPct = store(wsPct.add(BigDecimal.valueOf(cpnPct)), 3, 1, false, false);
                    note = fix("COUPON APPLIED", 16);
                    if (wsPct.compareTo(BigDecimal.valueOf(25)) > 0) {
                        wsPct = new BigDecimal("25.0");
                        note = fix("DISCOUNT CAPPED", 16);
                    }
                }
            }
        }

        // 2400-NET
        BigDecimal wsDisc = store(div(wsExt.multiply(wsPct), BigDecimal.valueOf(100)), 9, 2, false, true);
        BigDecimal wsNet = store(wsExt.subtract(wsDisc), 9, 2, false, false);
        if (wsNet.compareTo(BigDecimal.valueOf(10)) < 0) {
            wsNet = store(wsNet.add(new BigDecimal("2.50")), 9, 2, false, false);
        }
        BigDecimal wsUnitNet = store(div(wsNet, BigDecimal.valueOf(inQty)), 8, 4, false, false);
        orderTotal = store(orderTotal.add(wsNet), 10, 2, false, false);
        String edPrice = edit("Z,ZZ9.99", dig(unitPrice, 6, 2), 2, false);
        String edExt = edit("$$,$$$,$$9.99", dig(wsExt, 9, 2), 2, false);
        String edNet = edit("*,***,**9.99", dig(wsNet, 9, 2), 2, false);
        String edPct = edit("Z9.9", dig(wsPct, 3, 1), 1, false);
        display(ln + " " + inItem + " X " + inQtyX + " TIER " + wsT
                + " @" + edPrice + " =" + edExt + " -" + edPct + "% NET " + edNet);
        display("   UNIT NET " + pretty(wsUnitNet, 8, 4, false) + " " + note);
        return true;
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

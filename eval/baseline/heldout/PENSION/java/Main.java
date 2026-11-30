import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;

public class Main {

    // ------------------------------------------------------------------
    // Runtime helpers
    // ------------------------------------------------------------------
    private final InputStream in;
    private final PrintStream out;
    @SuppressWarnings("unused")
    private final Path workDir;

    private Main(InputStream stdin, PrintStream stdout, Path workDir) {
        this.in = (stdin instanceof BufferedInputStream) ? stdin : new BufferedInputStream(stdin);
        this.out = stdout;
        this.workDir = workDir;
    }

    private void display(String s) {
        byte[] b = (s + "\n").getBytes(StandardCharsets.ISO_8859_1);
        out.write(b, 0, b.length);
    }

    /** ACCEPT into an alphanumeric/group field of the given size. */
    private String accept(int size) {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        try {
            while (true) {
                int c = in.read();
                if (c < 0 || c == '\n') {
                    break;
                }
                bo.write(c);
            }
        } catch (IOException e) {
            // treat as EOF
        }
        String s = new String(bo.toByteArray(), StandardCharsets.ISO_8859_1);
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < size) {
            sb.append(' ');
        }
        sb.setLength(size);
        return sb.toString();
    }

    private static boolean allSpaces(String s) {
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

    private static BigDecimal store(BigDecimal v, int intDigits, int scale, boolean signed, boolean rounded) {
        BigDecimal r = v.setScale(scale, rounded ? RoundingMode.HALF_UP : RoundingMode.DOWN);
        r = r.remainder(BigDecimal.TEN.pow(intDigits));
        if (!signed) {
            r = r.abs();
        }
        return r;
    }

    /** True when the value (after rounding/truncation to scale) does not fit in intDigits. */
    private static boolean overflows(BigDecimal v, int intDigits, int scale, boolean rounded) {
        BigDecimal r = v.setScale(scale, rounded ? RoundingMode.HALF_UP : RoundingMode.DOWN);
        return r.abs().compareTo(BigDecimal.TEN.pow(intDigits)) >= 0;
    }

    /** Division as done by the COBOL runtime decimal arithmetic (38 extra digits, truncated). */
    private static BigDecimal cobDiv(BigDecimal a, BigDecimal b) {
        if (a.signum() == 0) {
            return BigDecimal.ZERO;
        }
        int s = a.scale() - b.scale();
        int shift = 38 + (s < 0 ? -s : 0);
        return a.divide(b, s + shift, RoundingMode.DOWN);
    }

    private static BigDecimal bd(String s) {
        return new BigDecimal(s);
    }

    private static BigDecimal bd(long v) {
        return BigDecimal.valueOf(v);
    }

    private static String zp(long v, int digits) {
        String s = Long.toString(Math.abs(v));
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < digits; i++) {
            sb.append('0');
        }
        sb.append(s);
        return sb.substring(sb.length() - digits);
    }

    /** MOVE numeric value to a numeric-edited picture. */
    private static String edit(String pic, BigDecimal v) {
        StringBuilder pb = new StringBuilder();
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (i + 1 < pic.length() && pic.charAt(i + 1) == '(') {
                int j = pic.indexOf(')', i);
                int n = Integer.parseInt(pic.substring(i + 2, j));
                for (int k = 0; k < n; k++) {
                    pb.append(c);
                }
                i = j;
            } else {
                pb.append(c);
            }
        }
        String p = pb.toString();
        int n = p.length();
        char fl = 0;
        for (char c : new char[] {'+', '-', '$'}) {
            int cnt = 0;
            for (int i = 0; i < n; i++) {
                if (p.charAt(i) == c) {
                    cnt++;
                }
            }
            if (cnt > 1) {
                fl = c;
            }
        }
        int intD = 0;
        int decD = 0;
        boolean afterPoint = false;
        boolean firstFl = true;
        boolean anyNine = false;
        boolean star = false;
        for (int i = 0; i < n; i++) {
            char c = p.charAt(i);
            boolean digit = false;
            if (c == '.' || c == 'V') {
                afterPoint = true;
            } else if (c == '9' || c == 'Z' || c == '*') {
                digit = true;
                if (c == '9') {
                    anyNine = true;
                }
                if (c == '*') {
                    star = true;
                }
            } else if (fl != 0 && c == fl) {
                if (firstFl) {
                    firstFl = false;
                } else {
                    digit = true;
                }
            }
            if (digit) {
                if (afterPoint) {
                    decD++;
                } else {
                    intD++;
                }
            }
        }
        boolean neg = v.signum() < 0;
        String ds = v.abs().setScale(decD, RoundingMode.DOWN).unscaledValue().toString();
        int total = intD + decD;
        StringBuilder dsb = new StringBuilder();
        for (int i = ds.length(); i < total; i++) {
            dsb.append('0');
        }
        dsb.append(ds);
        String digits = dsb.substring(dsb.length() - total);
        boolean allZero = true;
        for (int i = 0; i < digits.length(); i++) {
            if (digits.charAt(i) != '0') {
                allZero = false;
            }
        }
        char fill = star ? '*' : ' ';
        StringBuilder o = new StringBuilder();
        if (allZero && !anyNine && total > 0) {
            for (int i = 0; i < n; i++) {
                char c = p.charAt(i);
                if (c == 'V') {
                    continue;
                }
                if (star && c == '.') {
                    o.append('.');
                } else {
                    o.append(fill);
                }
            }
            return o.toString();
        }
        int di = 0;
        boolean sup = true;
        boolean seenSup = false;
        int lastSup = -1;
        firstFl = true;
        for (int i = 0; i < n; i++) {
            char c = p.charAt(i);
            if (c == 'V') {
                sup = false;
                continue;
            }
            if (fl != 0 && c == fl && firstFl) {
                firstFl = false;
                seenSup = true;
                o.append(' ');
                lastSup = o.length() - 1;
                continue;
            }
            if (c == '9' || c == 'Z' || c == '*' || (fl != 0 && c == fl)) {
                char d = digits.charAt(di++);
                if (c == '9') {
                    sup = false;
                    o.append(d);
                } else if (sup && d == '0') {
                    seenSup = true;
                    o.append(fill);
                    lastSup = o.length() - 1;
                } else {
                    sup = false;
                    o.append(d);
                }
                continue;
            }
            if (c == ',' || c == 'B' || c == '0' || c == '/') {
                if (sup && seenSup) {
                    o.append(fill);
                    lastSup = o.length() - 1;
                } else {
                    o.append(c == 'B' ? ' ' : c);
                }
                continue;
            }
            if (c == '.') {
                sup = false;
                o.append('.');
                continue;
            }
            if (c == '+') {
                o.append(neg ? '-' : '+');
                continue;
            }
            if (c == '-') {
                o.append(neg ? '-' : ' ');
                continue;
            }
            if ((c == 'C' && i + 1 < n && p.charAt(i + 1) == 'R')
                    || (c == 'D' && i + 1 < n && p.charAt(i + 1) == 'B')) {
                if (neg && !allZero) {
                    o.append(c).append(p.charAt(i + 1));
                } else {
                    o.append("  ");
                }
                i++;
                continue;
            }
            o.append(c);
        }
        if (fl != 0 && lastSup >= 0) {
            char sym;
            if (fl == '$') {
                sym = '$';
            } else if (fl == '+') {
                sym = neg ? '-' : '+';
            } else {
                sym = neg ? '-' : ' ';
            }
            o.setCharAt(lastSup, sym);
        }
        return o.toString();
    }

    // ------------------------------------------------------------------
    // WORKING-STORAGE
    // ------------------------------------------------------------------
    private String scnLine = "";
    private String scnId = "    ";
    private String scnAgeX = "  ";
    private String scnRetireX = "  ";
    private String scnBalanceX = "         ";
    private String scnContribX = "      ";
    private String scnRateX = "    ";
    private String scnPayoutX = "  ";

    private int scnAge;
    private int scnRetire;
    private long scnBalance;
    private long scnContrib;
    private BigDecimal scnRate = bd("0.00");
    private int scnPayout;

    private boolean stop = false;
    private boolean valid = true;
    private boolean overflow = false;
    private int readCnt = 0;
    private int badCnt = 0;
    private int overCnt = 0;

    private int years = 0;
    private int yr = 0;
    private int quot = 0;
    private int rem = 0;
    private long monthly = 0;
    private long yearContrib = 0;
    private BigDecimal balR = bd("0.00");
    private BigDecimal balT = bd("0.00");
    private BigDecimal intR = bd("0.00");
    private BigDecimal intT = bd("0.00");
    private BigDecimal diff = bd("0.00");

    private int months = 0;
    private BigDecimal mrate = bd("0.00000000");
    private BigDecimal factor = bd("0.00000000");
    private BigDecimal pension = bd("0.00");
    private long balYen = 0;
    private long level = 0;
    private long oddYen = 0;
    private char grade = ' ';

    private static final BigDecimal TWO = new BigDecimal("2");
    private static final BigDecimal HUNDRED = new BigDecimal("100");

    // ------------------------------------------------------------------
    // PROCEDURE DIVISION
    // ------------------------------------------------------------------
    private int exec() {
        int rc = 0;
        while (!(stop || readCnt >= 60)) {
            nextScenario();
        }
        display("SCENARIOS READ " + zp(readCnt, 3) + " REJECTED " + zp(badCnt, 3)
                + " OVERFLOWED " + zp(overCnt, 3));
        if (badCnt > 0) {
            rc = 4;
        }
        if (overCnt > 0) {
            rc = 16;
        }
        return rc;
    }

    private void nextScenario() {
        scnLine = accept(40);
        scnId = scnLine.substring(0, 4);
        scnAgeX = scnLine.substring(4, 6);
        scnRetireX = scnLine.substring(6, 8);
        scnBalanceX = scnLine.substring(8, 17);
        scnContribX = scnLine.substring(17, 23);
        scnRateX = scnLine.substring(23, 27);
        scnPayoutX = scnLine.substring(27, 29);
        if (allSpaces(scnLine) || scnId.equals("9999")) {
            stop = true;
        } else {
            readCnt = (readCnt + 1) % 1000;
            validate();
            if (valid) {
                accumulate();
                if (!overflow) {
                    annuitise();
                }
            } else {
                badCnt = (badCnt + 1) % 1000;
            }
        }
    }

    private void validate() {
        valid = true;
        if (!isNumeric(scnAgeX) || !isNumeric(scnRetireX)
                || !isNumeric(scnBalanceX) || !isNumeric(scnContribX)
                || !isNumeric(scnRateX) || !isNumeric(scnPayoutX)) {
            display("SCENARIO " + scnId + ": NON-NUMERIC FIELD");
            valid = false;
        } else {
            scnAge = Integer.parseInt(scnAgeX);
            scnRetire = Integer.parseInt(scnRetireX);
            scnBalance = Long.parseLong(scnBalanceX);
            scnContrib = Long.parseLong(scnContribX);
            scnRate = new BigDecimal(scnRateX).movePointLeft(2).setScale(2);
            scnPayout = Integer.parseInt(scnPayoutX);
            if (scnAge < 20 || scnAge > 69) {
                display("SCENARIO " + scnId + ": AGE MUST BE 20-69");
                valid = false;
            }
            if (!(scnRetire > scnAge) || scnRetire > 75) {
                display("SCENARIO " + scnId + ": BAD RETIREMENT AGE");
                valid = false;
            }
            if (scnRate.compareTo(bd("15.00")) > 0) {
                display("SCENARIO " + scnId + ": RATE ABOVE 15.00");
                valid = false;
            }
            if (scnPayout < 5 || scnPayout > 30) {
                display("SCENARIO " + scnId + ": PAYOUT MUST BE 5-30");
                valid = false;
            }
        }
    }

    private void accumulate() {
        overflow = false;
        years = Math.abs(scnRetire - scnAge) % 100;
        balR = bd(scnBalance).setScale(2);
        balT = bd(scnBalance).setScale(2);
        monthly = scnContrib;
        display("SCENARIO " + scnId + " AGE " + zp(scnAge, 2) + " TO "
                + zp(scnRetire, 2) + " AT " + edit("Z9.99", scnRate) + "%");
        yr = 1;
        while (!(yr > years)) {
            yearContrib = (monthly * 12) % 100000000L;
            BigDecimal yc = bd(yearContrib);
            BigDecimal half = cobDiv(yc, TWO);
            intR = store(cobDiv(balR.add(half).multiply(scnRate), HUNDRED), 9, 2, false, true);
            intT = store(cobDiv(balT.add(half).multiply(scnRate), HUNDRED), 9, 2, false, false);
            balT = store(balT.add(yc.add(intT)), 9, 2, false, false);
            BigDecimal nr = balR.add(yc.add(intR));
            if (overflows(nr, 9, 2, false)) {
                overflow = true;
            } else {
                balR = nr.setScale(2, RoundingMode.DOWN);
            }
            if (overflow) {
                display("  YEAR " + zp(yr, 2) + ": FUND EXCEEDS SYSTEM LIMIT");
                overCnt = (overCnt + 1) % 1000;
                break;
            }
            quot = (yr / 5) % 100;
            rem = yr % 5;
            if (rem == 0 || yr == years) {
                display("  YEAR " + zp(yr, 2) + " PAID IN " + edit("ZZ,ZZZ,ZZ9", yc)
                        + " FUND " + edit("ZZZ,ZZZ,ZZ9.99", balR));
            }
            monthly = store(bd(monthly).multiply(bd("1.025")), 7, 0, false, false).longValue();
            yr = (yr + 1) % 100;
        }
        if (!overflow) {
            diff = store(balR.subtract(balT), 7, 2, true, false);
            display("  UNROUNDED LEDGER " + edit("ZZZ,ZZZ,ZZ9.99", balT)
                    + " DIFFERENCE " + edit("----,--9.99", diff));
        }
    }

    private void annuitise() {
        months = (scnPayout * 12) % 1000;
        mrate = store(cobDiv(scnRate, bd(1200)), 1, 8, false, true);
        factor = bd("1.00000000");
        BigDecimal onePlus = BigDecimal.ONE.add(mrate);
        for (int i = 0; i < months; i++) {
            factor = store(factor.multiply(onePlus), 3, 8, false, true);
        }
        boolean sizeError = false;
        BigDecimal denom = factor.subtract(BigDecimal.ONE);
        if (denom.signum() == 0) {
            sizeError = true;
        } else {
            BigDecimal q = cobDiv(balR.multiply(mrate).multiply(factor), denom);
            if (overflows(q, 8, 2, true)) {
                sizeError = true;
            } else {
                pension = q.setScale(2, RoundingMode.HALF_UP).abs();
            }
        }
        if (sizeError) {
            if (months != 0) {
                pension = store(cobDiv(balR, bd(months)), 8, 2, false, false);
            }
            display("  NO INTEREST IN PAYOUT - LEVEL SPLIT USED");
        }
        balYen = store(balR, 9, 0, false, false).longValue();
        if (months != 0) {
            level = (balYen / months) % 1000000000L;
            oddYen = (balYen % months) % 1000;
        }
        if (pension.compareTo(bd(300000)) >= 0) {
            grade = 'A';
        } else if (pension.compareTo(bd(150000)) >= 0) {
            grade = 'B';
        } else if (pension.compareTo(bd(50000)) >= 0) {
            grade = 'C';
        } else {
            grade = 'D';
        }
        display("  MONTHLY PENSION " + edit("ZZ,ZZZ,ZZ9.99", pension) + " FOR "
                + zp(months, 3) + " MONTHS  GRADE " + grade);
        String f = zp(factor.setScale(8, RoundingMode.DOWN).unscaledValue().longValue(), 11);
        display("  CAPITAL ONLY    " + edit("ZZZ,ZZZ,ZZ9", bd(level)) + " ODD YEN "
                + zp(oddYen, 3) + " FACTOR " + f.substring(0, 3) + "." + f.substring(3));
    }

    // ------------------------------------------------------------------
    // Entry points
    // ------------------------------------------------------------------
    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        Main m = new Main(stdin, stdout, workDir);
        int rc = m.exec();
        stdout.flush();
        return rc;
    }

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Path.of("").toAbsolutePath());
        System.exit(rc);
    }
}

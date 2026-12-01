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
            if (c == 'C' || c == 'D') {
                if (neg) {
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
    private String appLine = "";
    private String appPolicy = "        ";
    private String appAgeX = "   ";
    private char appSex = ' ';
    private char appSmoker = ' ';
    private String appPlan = "  ";
    private String appCoverX = "         ";
    private char appMode = ' ';
    private char appRidersX = ' ';

    private boolean done = false;
    private char result = ' ';

    private int lines = 0;
    private int age = 0;
    private long cover = 0;
    private int riders = 0;
    private long units = 0;
    private BigDecimal rate = BigDecimal.ZERO;
    private BigDecimal planFactor = BigDecimal.ZERO;
    private BigDecimal sexFactor = BigDecimal.ZERO;
    private BigDecimal annual = BigDecimal.ZERO;
    private BigDecimal sizeAdj = BigDecimal.ZERO;
    private BigDecimal riderPrem = BigDecimal.ZERO;
    private BigDecimal netAnnual = BigDecimal.ZERO;
    private BigDecimal modalExact = BigDecimal.ZERO;
    private long modalDue = 0;
    private int instalments = 0;
    private long yearCost = 0;

    private int acceptCnt = 0;
    private int declineCnt = 0;
    private int referCnt = 0;
    private int invalidCnt = 0;
    private long totalDue = 0;

    // ------------------------------------------------------------------
    // PROCEDURE DIVISION
    // ------------------------------------------------------------------
    private int exec() {
        int rc = 0;
        while (!(done || lines >= 150)) {
            appLine = accept(26);
            appPolicy = appLine.substring(0, 8);
            appAgeX = appLine.substring(8, 11);
            appSex = appLine.charAt(11);
            appSmoker = appLine.charAt(12);
            appPlan = appLine.substring(13, 15);
            appCoverX = appLine.substring(15, 24);
            appMode = appLine.charAt(24);
            appRidersX = appLine.charAt(25);
            if (allSpaces(appLine) || appPolicy.equals("*END    ")) {
                done = true;
            } else {
                lines = (lines + 1) % 1000;
                rateApplication();
            }
        }
        printSummary();
        if (referCnt > 0) {
            rc = 4;
        }
        if (invalidCnt > 0) {
            rc = 8;
        }
        return rc;
    }

    private void rateApplication() {
        result = ' ';
        editApplication();
        if (result != 'E') {
            findBaseRate();
        }
        if (result == ' ') {
            computePremium();
        }
        if (result == 'A') {
            acceptCnt = (acceptCnt + 1) % 1000;
            printQuote();
        } else if (result == 'D') {
            declineCnt = (declineCnt + 1) % 1000;
            display(appPolicy + " DECLINED - OUTSIDE AGE LIMITS");
        } else if (result == 'R') {
            referCnt = (referCnt + 1) % 1000;
            display(appPolicy + " REFERRED TO UNDERWRITER");
        } else {
            invalidCnt = (invalidCnt + 1) % 1000;
        }
    }

    private void editApplication() {
        if (!isNumeric(appAgeX)) {
            display(appPolicy + " INVALID AGE [" + appAgeX + "]");
            result = 'E';
        }
        if (appSex != 'M' && appSex != 'F') {
            display(appPolicy + " INVALID SEX CODE");
            result = 'E';
        }
        if (!(appSmoker == 'Y' || appSmoker == 'N')) {
            display(appPolicy + " INVALID SMOKER CODE");
            result = 'E';
        }
        if (!isNumeric(appCoverX)) {
            display(appPolicy + " INVALID SUM ASSURED");
            result = 'E';
        } else {
            cover = Long.parseLong(appCoverX);
            if (cover < 1000000L || cover > 300000000L) {
                display(appPolicy + " SUM ASSURED OUT OF RANGE");
                result = 'E';
            }
        }
        if (!(appMode == 'A' || appMode == 'S' || appMode == 'M')) {
            display(appPolicy + " INVALID PAYMENT MODE");
            result = 'E';
        }
        if (appRidersX == ' ') {
            appRidersX = '0';
            appLine = appLine.substring(0, 25) + "0";
        }
        if (appRidersX >= '0' && appRidersX <= '9') {
            riders = appRidersX - '0';
        } else {
            display(appPolicy + " INVALID RIDER COUNT");
            result = 'E';
        }
        if (result != 'E') {
            age = Integer.parseInt(appAgeX);
        }
    }

    private void findBaseRate() {
        boolean n = appSmoker == 'N';
        boolean y = appSmoker == 'Y';
        if (age >= 18 && age <= 29 && n) {
            rate = bd("1.125");
        } else if (age >= 18 && age <= 29 && y) {
            rate = bd("1.840");
        } else if (age >= 30 && age <= 44 && n) {
            rate = bd("2.375");
        } else if (age >= 30 && age <= 44 && y) {
            rate = bd("4.115");
        } else if (age >= 45 && age <= 59 && n) {
            rate = bd("6.905");
        } else if (age >= 45 && age <= 59 && y) {
            rate = bd("12.640");
        } else if (age >= 60 && age <= 70 && n) {
            rate = bd("19.775");
        } else if (age >= 60 && age <= 64 && y) {
            rate = bd("38.255");
        } else if (age >= 65 && age <= 70 && y) {
            result = 'R';
        } else {
            result = 'D';
        }
        switch (appPlan) {
            case "T1":
                planFactor = bd("1.00");
                break;
            case "T2":
                planFactor = bd("1.35");
                break;
            case "W1":
                planFactor = bd("2.85");
                break;
            case "E1":
                planFactor = bd("4.60");
                if (age > 55 && result != 'D') {
                    result = 'R';
                }
                break;
            default:
                display(appPolicy + " UNKNOWN PLAN " + appPlan);
                result = 'E';
                break;
        }
        sexFactor = bd("1.00");
        if (appSex == 'F') {
            sexFactor = bd("0.92");
        }
    }

    private void computePremium() {
        units = (cover / 1000) % 1000000L;
        BigDecimal a = bd(units).multiply(rate).multiply(planFactor).multiply(sexFactor)
                .setScale(2, RoundingMode.HALF_UP);
        if (a.abs().compareTo(bd("999999.99")) > 0) {
            result = 'R';
        } else {
            annual = a.abs();
        }
        if (result == 'R') {
            return;
        }
        if (cover >= 100000000L) {
            sizeAdj = store(annual.multiply(bd("-0.075")), 6, 2, true, true);
        } else if (cover >= 30000000L) {
            sizeAdj = store(annual.multiply(bd("-0.03")), 6, 2, true, true);
        } else if (cover < 3000000L) {
            sizeAdj = store(annual.multiply(bd("0.045")), 6, 2, true, true);
        } else {
            sizeAdj = bd("0.00");
        }
        riderPrem = store(bd(riders).multiply(bd("1250.50")), 5, 2, false, false);
        netAnnual = store(annual.add(sizeAdj).add(riderPrem).add(bd(600)), 7, 2, true, false);
        if (appMode == 'A') {
            modalExact = store(netAnnual, 7, 2, false, false);
            instalments = 1;
        } else if (appMode == 'S') {
            modalExact = store(netAnnual.multiply(bd("0.515")), 7, 2, false, true);
            instalments = 2;
        } else if (appMode == 'M') {
            modalExact = store(netAnnual.multiply(bd("0.0875")), 7, 2, false, true);
            instalments = 12;
        }
        modalDue = store(modalExact, 7, 0, false, false).longValue();
        yearCost = (modalDue * instalments) % 100000000L;
        totalDue = (totalDue + modalDue) % 100000000L;
        result = 'A';
    }

    private void printQuote() {
        display(appPolicy + " AGE " + zp(age, 3) + " " + appSex + appSmoker
                + " PLAN " + appPlan + " COVER " + edit("ZZZ,ZZZ,ZZ9", bd(cover))
                + " RATE " + edit("Z9.999", rate));
        display("   BASE ANNUAL " + edit("ZZZ,ZZ9.99", annual) + "  SIZE ADJ "
                + edit("+ZZZ,ZZ9.99", sizeAdj) + "  RIDERS " + zp(riders, 1));
        display("   NET ANNUAL " + edit("$$,$$$,$$9.99", netAnnual) + "  MODE " + appMode
                + " DUE " + edit("*,***,**9", bd(modalDue)) + " X " + zp(instalments, 2)
                + " = " + edit("ZZ,ZZZ,ZZ9", bd(yearCost)));
    }

    private void printSummary() {
        display("=== RATING SUMMARY ===");
        display("ACCEPTED " + zp(acceptCnt, 3) + " DECLINED " + zp(declineCnt, 3));
        display("REFERRED " + zp(referCnt, 3) + " INVALID  " + zp(invalidCnt, 3));
        display("FIRST INSTALMENTS DUE " + edit("ZZ,ZZZ,ZZ9", bd(totalDue)));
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

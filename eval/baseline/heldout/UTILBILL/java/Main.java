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
    private String inputLine = "";
    private String inCustId = "      ";
    private char inClass = ' ';
    private String inPrevX = "      ";
    private String inCurrX = "      ";
    private char inDiscFlag = ' ';

    private static final String[] RATE_ROWS = {
        "000120198800030026489999993057",
        "001000175499999916989999991698",
        "010000151205000014339999991321"
    };

    private boolean endSw = false;
    private boolean minSw = false;
    private int lineCnt = 0;
    private int billCnt = 0;
    private int errCnt = 0;
    private int wsC = 0;
    private int wsT = 0;
    private long usage = 0;
    private long remain = 0;
    private long prevLimit = 0;
    private long tierWidth = 0;
    private long tierQty = 0;
    private BigDecimal tierAmt = BigDecimal.ZERO;
    private BigDecimal base = BigDecimal.ZERO;
    private BigDecimal energy = BigDecimal.ZERO;
    private BigDecimal fuelRate = BigDecimal.ZERO;
    private BigDecimal fuelAmt = BigDecimal.ZERO;
    private BigDecimal subtotal = BigDecimal.ZERO;
    private BigDecimal discount = BigDecimal.ZERO;
    private long tax = 0;
    private long bill = 0;
    private long totUsage = 0;
    private long totBilled = 0;

    private long rtLimit(int c, int t) {
        int off = (t - 1) * 10;
        return Long.parseLong(RATE_ROWS[c - 1].substring(off, off + 6));
    }

    private BigDecimal rtRate(int c, int t) {
        int off = (t - 1) * 10 + 6;
        return new BigDecimal(RATE_ROWS[c - 1].substring(off, off + 4)).movePointLeft(2);
    }

    private boolean classResid() {
        return inClass == 'R';
    }

    private boolean classValid() {
        return inClass == 'R' || inClass == 'C' || inClass == 'I';
    }

    private boolean seniorDiscount() {
        return inDiscFlag == 'S';
    }

    // ------------------------------------------------------------------
    // PROCEDURE DIVISION
    // ------------------------------------------------------------------
    private int exec() {
        display("UTILITY BILLING RUN");
        while (!endSw) {
            readLine();
        }
        totals();
        int rc = 0;
        if (errCnt > 0) {
            rc = 4;
        }
        return rc;
    }

    private void readLine() {
        if (lineCnt >= 200) {
            display("LINE LIMIT REACHED");
            endSw = true;
            return;
        }
        inputLine = accept(40);
        inCustId = inputLine.substring(0, 6);
        inClass = inputLine.charAt(6);
        inPrevX = inputLine.substring(7, 13);
        inCurrX = inputLine.substring(13, 19);
        inDiscFlag = inputLine.charAt(19);
        if (allSpaces(inputLine) || inCustId.equals("END   ")) {
            endSw = true;
            return;
        }
        lineCnt = (lineCnt + 1) % 10000;
        validate();
    }

    private void validate() {
        if (!classValid()) {
            display("CUST " + inCustId + " ERROR: BAD CLASS " + inClass);
            errCnt = (errCnt + 1) % 10000;
            return;
        }
        if (!isNumeric(inPrevX) || !isNumeric(inCurrX)) {
            display("CUST " + inCustId + " ERROR: READING NOT NUMERIC");
            errCnt = (errCnt + 1) % 10000;
            return;
        }
        if (!(inDiscFlag == 'S' || inDiscFlag == ' ')) {
            display("CUST " + inCustId + " ERROR: BAD DISCOUNT FLAG");
            errCnt = (errCnt + 1) % 10000;
            return;
        }
        long prev = Long.parseLong(inPrevX);
        long curr = Long.parseLong(inCurrX);
        if (curr < prev) {
            usage = (1000000 - prev + curr) % 10000000L;
            display("CUST " + inCustId + " NOTE: METER ROLLOVER");
        } else {
            usage = curr - prev;
        }
        if (usage > 500000) {
            display("CUST " + inCustId + " ERROR: SUSPECT READING");
            errCnt = (errCnt + 1) % 10000;
            return;
        }
        price();
        adjust();
        print();
    }

    private void price() {
        minSw = false;
        if (classResid()) {
            wsC = 1;
            base = bd("858.00");
            fuelRate = bd("-1.37");
        }
        if (inClass == 'C') {
            wsC = 2;
            base = bd("1716.50");
            fuelRate = bd("-0.85");
        }
        if (inClass == 'I') {
            wsC = 3;
            base = bd("12870.00");
            fuelRate = bd("0.42");
        }
        display("CUST " + inCustId + " CLASS " + inClass + " USAGE " + edit("Z,ZZZ,ZZ9", bd(usage)) + " KWH");
        energy = BigDecimal.ZERO;
        prevLimit = 0;
        remain = usage;
        for (wsT = 1; wsT <= 3; wsT++) {
            tierStep();
        }
        // After PERFORM VARYING the single-digit index holds 4.
        wsT = 4;
    }

    private void tierStep() {
        if (remain == 0) {
            return;
        }
        long w = rtLimit(wsC, wsT) - prevLimit;
        tierWidth = Math.abs(w) % 1000000L;
        if (remain > tierWidth) {
            tierQty = tierWidth;
        } else {
            tierQty = remain % 1000000L;
        }
        remain = Math.abs(remain - tierQty) % 10000000L;
        tierAmt = store(bd(tierQty).multiply(rtRate(wsC, wsT)), 8, 2, false, false);
        energy = store(energy.add(tierAmt), 8, 2, false, false);
        prevLimit = rtLimit(wsC, wsT);
        display("  STEP " + wsT + " " + edit("ZZZ,ZZ9", bd(tierQty)) + " KWH AT "
                + edit("Z9.99", rtRate(wsC, wsT)) + " = " + edit("ZZ,ZZZ,ZZ9.99", tierAmt));
    }

    private void adjust() {
        fuelAmt = store(bd(usage).multiply(fuelRate), 7, 2, true, false);
        subtotal = store(base.add(energy).add(fuelAmt), 8, 2, true, false);
        discount = BigDecimal.ZERO;
        if (seniorDiscount() && classResid()) {
            discount = store(subtotal.multiply(bd("0.035")), 7, 2, false, true);
            subtotal = store(subtotal.subtract(discount), 8, 2, true, false);
        }
        if (seniorDiscount() && !classResid()) {
            display("  NOTE: DISCOUNT FLAG IGNORED FOR CLASS " + inClass);
        }
        tax = store(subtotal.multiply(bd("0.10")), 7, 0, false, false).longValue();
        bill = store(subtotal.add(bd(tax)), 8, 0, false, true).longValue();
        if (bill < 1200) {
            bill = 1200;
            minSw = true;
        }
        billCnt = (billCnt + 1) % 10000;
        totUsage = (totUsage + usage) % 10000000L;
        totBilled = (totBilled + bill) % 10000000L;
    }

    private void print() {
        display("  BASE CHARGE          " + edit("ZZ,ZZZ,ZZ9.99", base));
        display("  ENERGY CHARGE        " + edit("ZZ,ZZZ,ZZ9.99", energy));
        display("  FUEL ADJUSTMENT      " + edit("-,---,--9.99", fuelAmt));
        if (discount.signum() > 0) {
            display("  SENIOR DISCOUNT      " + edit("ZZ,ZZZ,ZZ9.99", discount));
        }
        display("  CONSUMPTION TAX      " + edit("Z,ZZZ,ZZ9", bd(tax)));
        String edBill = edit("$$$,$$$,$$9", bd(bill));
        if (minSw) {
            display("  AMOUNT DUE         " + edBill + " (MINIMUM)");
        } else {
            display("  AMOUNT DUE         " + edBill);
        }
    }

    private void totals() {
        display("----------------------------------------");
        display("BILLS PRODUCED   " + edit("ZZZ9", bd(billCnt)));
        display("LINES IN ERROR   " + edit("ZZZ9", bd(errCnt)));
        display("TOTAL USAGE KWH  " + edit("Z,ZZZ,ZZ9", bd(totUsage)));
        display("TOTAL BILLED     " + edit("$$$,$$$,$$9", bd(totBilled)));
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

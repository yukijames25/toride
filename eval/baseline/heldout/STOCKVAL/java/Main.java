import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

public class Main {

    // ------------------------------------------------------------------
    // Runtime helpers
    // ------------------------------------------------------------------
    @SuppressWarnings("unused")
    private final InputStream in;
    private final PrintStream out;
    private final Path workDir;

    private Main(InputStream stdin, PrintStream stdout, Path workDir) {
        this.in = stdin;
        this.out = stdout;
        this.workDir = workDir;
    }

    private void display(String s) {
        byte[] b = (s + "\n").getBytes(StandardCharsets.ISO_8859_1);
        out.write(b, 0, b.length);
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

    private static String rtrim(String s) {
        int e = s.length();
        while (e > 0 && s.charAt(e - 1) == ' ') {
            e--;
        }
        return s.substring(0, e);
    }

    private static String padRight(String s, int n) {
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < n) {
            sb.append(' ');
        }
        sb.setLength(n);
        return sb.toString();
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
    // Files
    // ------------------------------------------------------------------
    private static final int TRANS_LEN = 19;
    private static final int REPORT_LEN = 72;
    private byte[] transData;
    private int transPos;
    private OutputStream reportOut;

    /** LINE SEQUENTIAL READ; returns null at end of file. */
    private String readTrans() {
        if (transData == null) {
            return null;
        }
        StringBuilder sb = new StringBuilder();
        int count = 0;
        boolean any = false;
        while (true) {
            if (transPos >= transData.length) {
                if (!any) {
                    return null;
                }
                break;
            }
            int c = transData[transPos++] & 0xFF;
            any = true;
            if (c == '\r') {
                continue;
            }
            if (c == '\n') {
                break;
            }
            if (count < TRANS_LEN) {
                sb.append((char) c);
                count++;
            }
        }
        while (sb.length() < TRANS_LEN) {
            sb.append(' ');
        }
        return sb.toString();
    }

    private void writeReport(String line) {
        if (reportOut == null) {
            return;
        }
        String rec = padRight(line, REPORT_LEN);
        try {
            reportOut.write((rtrim(rec) + "\n").getBytes(StandardCharsets.ISO_8859_1));
        } catch (IOException e) {
            // status would be set; program does not test it
        }
    }

    // ------------------------------------------------------------------
    // WORKING-STORAGE / record areas
    // ------------------------------------------------------------------
    private String transRec = " ".repeat(TRANS_LEN);
    private char trType = ' ';
    private String trItem = "      ";
    private String trQtyX = "     ";
    private String trCostX = "       ";

    private String fsTrans = "  ";
    private int seq = 0;
    private int rejects = 0;
    private int itemCount = 0;
    private int wsI = 0;
    private String reason = " ".repeat(24);

    private final String[] itCode = new String[12];
    private final long[] itQty = new long[12];
    private final BigDecimal[] itAvg = new BigDecimal[12];
    private final BigDecimal[] itValue = new BigDecimal[12];

    private BigDecimal moveValue = bd("0.00");
    private long countDiff = 0;
    private BigDecimal dust = bd("0.00");
    private BigDecimal grandValue = bd("0.00");
    private long grandQty = 0;

    private String blValue = " ".repeat(15);

    private long trQty() {
        return Long.parseLong(trQtyX);
    }

    private BigDecimal trCost() {
        return new BigDecimal(trCostX).movePointLeft(2).setScale(2);
    }

    // ------------------------------------------------------------------
    // PROCEDURE DIVISION
    // ------------------------------------------------------------------
    private int exec() {
        // OPEN INPUT TRANS-FILE
        Path tp = workDir.resolve("TRANS.DAT");
        try {
            if (!Files.exists(tp)) {
                fsTrans = "35";
            } else if (Files.isDirectory(tp) || !Files.isReadable(tp)) {
                fsTrans = "37";
            } else {
                transData = Files.readAllBytes(tp);
                transPos = 0;
                fsTrans = "00";
            }
        } catch (IOException e) {
            fsTrans = "37";
            transData = null;
        }
        if (!fsTrans.equals("00")) {
            display("STOCKVAL: TRANS.DAT NOT AVAILABLE (" + fsTrans + ")");
            return 12;
        }
        // OPEN OUTPUT REPORT-FILE
        try {
            reportOut = new BufferedOutputStream(Files.newOutputStream(workDir.resolve("STOCK.RPT")));
        } catch (IOException e) {
            reportOut = null;
        }
        int rc;
        try {
            for (int i = 0; i < 12; i++) {
                itCode[i] = "      ";
                itQty[i] = 0;
                itAvg[i] = bd("0.00");
                itValue[i] = bd("0.00");
            }
            wsI = 12;
            // 1000-READ-NEXT loop
            while (true) {
                transRec = " ".repeat(TRANS_LEN);
                String r = readTrans();
                if (r == null) {
                    setTransFields();
                    break;
                }
                transRec = r;
                setTransFields();
                if (seq == 9999) {
                    display("STOCKVAL: TRANSACTION LIMIT REACHED");
                    break;
                }
                seq = seq + 1;
                String rej = processTransaction();
                if (rej != null) {
                    reason = padRight(rej, 24);
                    rejects = (rejects + 1) % 10000;
                    display("REJECT " + zp(seq, 4) + " [" + trType + "] " + trItem + " " + reason);
                } else {
                    post();
                }
            }
            rc = endOfFile();
        } finally {
            if (reportOut != null) {
                try {
                    reportOut.close();
                } catch (IOException e) {
                    // ignore
                }
                reportOut = null;
            }
        }
        return rc;
    }

    private void setTransFields() {
        trType = transRec.charAt(0);
        trItem = transRec.substring(1, 7);
        trQtyX = transRec.substring(7, 12);
        trCostX = transRec.substring(12, 19);
    }

    /** Returns a reject reason, or null when the transaction is to be posted. */
    private String processTransaction() {
        if (!isNumeric(trQtyX)) {
            return "QUANTITY NOT NUMERIC";
        }
        if (trQty() == 0 && trType != 'C') {
            return "ZERO QUANTITY";
        }
        // 0600-FIND-ITEM
        wsI = 1;
        while (!(wsI > itemCount || itCode[wsI].equals(trItem))) {
            wsI++;
        }
        if (trType == 'R') {
            return receipt();
        }
        if (trType == 'I') {
            return issue();
        }
        if (trType == 'T') {
            return returnToSupplier();
        }
        if (trType == 'C') {
            return count();
        }
        return "UNKNOWN TRANSACTION TYPE";
    }

    private String receipt() {
        if (!isNumeric(trCostX)) {
            return "COST NOT NUMERIC";
        }
        if (wsI > itemCount) {
            if (itemCount == 10) {
                return "ITEM TABLE FULL";
            } else {
                itemCount = itemCount + 1;
                itCode[wsI] = trItem;
            }
        }
        long qty = trQty();
        moveValue = store(bd(qty).multiply(trCost()), 9, 2, true, false);
        itValue[wsI] = store(itValue[wsI].add(moveValue), 9, 2, true, false);
        long nq = itQty[wsI] + qty;
        if (nq > 999999L) {
            itValue[wsI] = store(itValue[wsI].subtract(moveValue), 9, 2, true, false);
            return "QUANTITY OVERFLOW";
        }
        itQty[wsI] = nq;
        newAverage();
        return null;
    }

    private String issue() {
        if (wsI > itemCount) {
            return "ITEM NOT ON FILE";
        }
        long qty = trQty();
        if (qty > itQty[wsI]) {
            return "INSUFFICIENT STOCK";
        }
        moveValue = store(bd(qty).multiply(itAvg[wsI]), 9, 2, true, true);
        itQty[wsI] = itQty[wsI] - qty;
        itValue[wsI] = store(itValue[wsI].subtract(moveValue), 9, 2, true, false);
        moveValue = store(BigDecimal.ZERO.subtract(moveValue), 9, 2, true, false);
        if (itQty[wsI] == 0 && itValue[wsI].signum() != 0) {
            dust = itValue[wsI];
            display("ITEM " + trItem + " ROUNDING WRITTEN OFF " + edit("+ZZ,ZZ9.99", dust));
            itValue[wsI] = bd("0.00");
        }
        return null;
    }

    private String returnToSupplier() {
        if (wsI > itemCount) {
            return "ITEM NOT ON FILE";
        }
        if (!isNumeric(trCostX)) {
            return "COST NOT NUMERIC";
        }
        long qty = trQty();
        if (qty > itQty[wsI]) {
            return "INSUFFICIENT STOCK";
        }
        moveValue = store(BigDecimal.ZERO.subtract(bd(qty).multiply(trCost())), 9, 2, true, false);
        itValue[wsI] = store(itValue[wsI].add(moveValue), 9, 2, true, false);
        itQty[wsI] = itQty[wsI] - qty;
        newAverage();
        return null;
    }

    private String count() {
        if (wsI > itemCount) {
            return "ITEM NOT ON FILE";
        }
        long qty = trQty();
        countDiff = (qty - itQty[wsI]) % 1000000L;
        display("ITEM " + trItem + " COUNT VARIANCE " + edit("+ZZZ,ZZ9", bd(countDiff)));
        moveValue = store(bd(countDiff).multiply(itAvg[wsI]), 9, 2, true, false);
        itQty[wsI] = qty;
        itValue[wsI] = store(bd(itQty[wsI]).multiply(itAvg[wsI]), 9, 2, true, false);
        return null;
    }

    private void newAverage() {
        boolean sizeError = false;
        if (itQty[wsI] == 0) {
            sizeError = true;
        } else {
            BigDecimal q = cobDiv(itValue[wsI], bd(itQty[wsI]));
            if (overflows(q, 5, 2, true)) {
                sizeError = true;
            } else {
                itAvg[wsI] = q.setScale(2, RoundingMode.HALF_UP).abs();
            }
        }
        if (sizeError) {
            itAvg[wsI] = bd("0.00");
            itValue[wsI] = bd("0.00");
        }
    }

    private void post() {
        String line = zp(seq, 4) + " " + trType + " " + trItem
                + edit("ZZ,ZZ9", bd(trQty()))
                + edit("ZZZ,ZZZ,ZZ9.99-", moveValue)
                + edit("ZZZ,ZZ9", bd(itQty[wsI]))
                + edit("ZZ,ZZ9.99", itAvg[wsI])
                + edit("ZZZ,ZZZ,ZZ9.99-", itValue[wsI]);
        writeReport(line);
    }

    private String balanceLine(String item, long qty, BigDecimal avg, BigDecimal value) {
        blValue = edit("ZZZ,ZZZ,ZZ9.99-", value);
        return "BALANCE " + item + edit("ZZZ,ZZ9", bd(qty)) + " @ "
                + edit("ZZ,ZZ9.99", avg) + " = " + blValue;
    }

    private int endOfFile() {
        int rc = 0;
        wsI = 1;
        while (!(wsI > itemCount)) {
            writeReport(balanceLine(itCode[wsI], itQty[wsI], itAvg[wsI], itValue[wsI]));
            grandQty = (grandQty + itQty[wsI]) % 10000000L;
            grandValue = store(grandValue.add(itValue[wsI]), 9, 2, true, false);
            wsI++;
        }
        writeReport(balanceLine("TOTAL ", grandQty, bd("0.00"), grandValue));
        if (reportOut != null) {
            try {
                reportOut.close();
            } catch (IOException e) {
                // ignore
            }
            reportOut = null;
        }
        transData = null;
        display("TRANSACTIONS " + zp(seq, 4) + " REJECTED " + zp(rejects, 4)
                + " ITEMS " + zp(itemCount, 2));
        display("STOCK VALUE" + blValue);
        if (rejects > 0) {
            rc = 4;
        }
        return rc;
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

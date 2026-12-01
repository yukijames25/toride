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
    private static final int REP_LEN = 36;
    private byte[] repData;
    private int repPos;
    private OutputStream payOut;

    /** LINE SEQUENTIAL READ; returns null at end of file. */
    private String readRep() {
        if (repData == null) {
            return null;
        }
        StringBuilder sb = new StringBuilder();
        int count = 0;
        boolean any = false;
        while (true) {
            if (repPos >= repData.length) {
                if (!any) {
                    return null;
                }
                break;
            }
            int c = repData[repPos++] & 0xFF;
            any = true;
            if (c == '\r') {
                continue;
            }
            if (c == '\n') {
                break;
            }
            if (count < REP_LEN) {
                sb.append((char) c);
                count++;
            }
        }
        while (sb.length() < REP_LEN) {
            sb.append(' ');
        }
        return sb.toString();
    }

    private void writePay(String rec) {
        if (payOut == null) {
            return;
        }
        try {
            payOut.write((rtrim(rec) + "\n").getBytes(StandardCharsets.ISO_8859_1));
        } catch (IOException e) {
            // ignored: status would be set, program does not test it
        }
    }

    // ------------------------------------------------------------------
    // WORKING-STORAGE / record areas
    // ------------------------------------------------------------------
    private String repRecord = " ".repeat(REP_LEN);
    private String repId = "     ";
    private String repName = "            ";
    private String repSalesDigits = "         ";
    private char repSalesSign = ' ';
    private String repQuotaX = "       ";
    private String repTenureX = "  ";

    private String repStatus = "  ";
    private boolean eof = false;
    private int recsRead = 0;
    private int recsBad = 0;
    private int wsB = 0;

    private static final long[] BR_CEILING = {1000000L, 3000000L, 7000000L, 9999999L};
    private static final BigDecimal[] BR_PERCENT = {
        new BigDecimal("2.500"), new BigDecimal("4.000"), new BigDecimal("6.250"), new BigDecimal("8.125")
    };

    private BigDecimal sales = new BigDecimal("0.00");
    private long floor = 0;
    private BigDecimal slice = new BigDecimal("0.00");
    private BigDecimal sliceComm = new BigDecimal("0.00");
    private BigDecimal comm = new BigDecimal("0.00");
    private BigDecimal tenureMult = new BigDecimal("0.00");
    private BigDecimal attain = new BigDecimal("0.0");
    private char flagBonus = ' ';
    private char flagCap = ' ';
    private char flagClaw = ' ';

    private BigDecimal totSales = new BigDecimal("0.00");
    private BigDecimal totComm = new BigDecimal("0.00");
    private boolean totOverflow = false;

    private static final BigDecimal HUNDRED = new BigDecimal("100");

    // ------------------------------------------------------------------
    // PROCEDURE DIVISION
    // ------------------------------------------------------------------
    private int exec() {
        int rc = 0;
        // OPEN INPUT REP-FILE
        Path repPath = workDir.resolve("SALESREP.DAT");
        try {
            if (!Files.exists(repPath)) {
                repStatus = "35";
            } else if (Files.isDirectory(repPath) || !Files.isReadable(repPath)) {
                repStatus = "37";
            } else {
                repData = Files.readAllBytes(repPath);
                repPos = 0;
                repStatus = "00";
            }
        } catch (IOException e) {
            repStatus = "37";
            repData = null;
        }
        if (!repStatus.equals("00")) {
            display("COMMCALC: CANNOT OPEN SALESREP.DAT, STATUS " + repStatus);
            return 12;
        }
        // OPEN OUTPUT PAY-FILE
        try {
            payOut = new BufferedOutputStream(Files.newOutputStream(workDir.resolve("COMMPAY.DAT")));
        } catch (IOException e) {
            payOut = null;
        }
        try {
            display("REP   NAME               SALES     ATT%" + "     COMMISSION FLG");
            readRepRecord();
            while (!eof) {
                processRep();
            }
            rc = finish();
        } finally {
            if (payOut != null) {
                try {
                    payOut.close();
                } catch (IOException e) {
                    // ignore
                }
                payOut = null;
            }
        }
        return rc;
    }

    private void readRepRecord() {
        repRecord = " ".repeat(REP_LEN);
        String r = readRep();
        if (r == null) {
            eof = true;
        } else {
            repRecord = r;
            recsRead = (recsRead + 1) % 100000;
        }
        repId = repRecord.substring(0, 5);
        repName = repRecord.substring(5, 17);
        repSalesDigits = repRecord.substring(17, 26);
        repSalesSign = repRecord.charAt(26);
        repQuotaX = repRecord.substring(27, 34);
        repTenureX = repRecord.substring(34, 36);
    }

    private void processRep() {
        if (!isNumeric(repSalesDigits)
                || (repSalesSign != '+' && repSalesSign != '-')
                || !isNumeric(repQuotaX)
                || !isNumeric(repTenureX)) {
            display(repId + " *** INVALID RECORD SKIPPED ***");
            recsBad = (recsBad + 1) % 100000;
        } else {
            sales = new BigDecimal(repSalesDigits).movePointLeft(2);
            if (repSalesSign == '-') {
                sales = sales.negate();
            }
            flagBonus = ' ';
            flagCap = ' ';
            flagClaw = ' ';
            comm = new BigDecimal("0.00");
            floor = 0;
            if (sales.signum() < 0) {
                clawback();
            } else {
                for (wsB = 1; wsB <= 4; wsB++) {
                    brackets();
                }
                wsB = 5;
                tenureAndBonus();
            }
            writeOut();
        }
        readRepRecord();
    }

    private void brackets() {
        long ceiling = BR_CEILING[wsB - 1];
        if (sales.compareTo(bd(floor)) > 0) {
            if (sales.compareTo(bd(ceiling)) > 0) {
                slice = store(bd(ceiling - floor), 7, 2, true, false);
            } else {
                slice = store(sales.subtract(bd(floor)), 7, 2, true, false);
            }
            // slice * percent / 100 is exact in decimal
            BigDecimal v = slice.multiply(BR_PERCENT[wsB - 1]).movePointLeft(2);
            sliceComm = store(v, 6, 2, true, true);
            comm = store(comm.add(sliceComm), 6, 2, true, false);
        }
        floor = ceiling;
    }

    private void clawback() {
        BigDecimal v = sales.multiply(BR_PERCENT[0]).movePointLeft(2);
        comm = store(v, 6, 2, true, false);
        flagClaw = 'R';
        attain = new BigDecimal("0.0");
    }

    private void tenureAndBonus() {
        int tenure = Integer.parseInt(repTenureX);
        long quota = Long.parseLong(repQuotaX);
        if (tenure >= 0 && tenure <= 1) {
            tenureMult = bd("1.00");
        } else if (tenure >= 2 && tenure <= 4) {
            tenureMult = bd("1.05");
        } else if (tenure >= 5 && tenure <= 9) {
            tenureMult = bd("1.10");
        } else {
            tenureMult = bd("1.15");
        }
        comm = store(comm.multiply(tenureMult), 6, 2, true, true);
        boolean sizeError = false;
        if (quota == 0) {
            sizeError = true;
        } else {
            BigDecimal q = sales.multiply(HUNDRED).divide(bd(quota), 1, RoundingMode.HALF_UP);
            if (q.abs().compareTo(bd("999.9")) > 0) {
                sizeError = true;
            } else {
                attain = q.abs();
            }
        }
        if (sizeError) {
            attain = bd("999.9");
        }
        if (attain.compareTo(bd("120.0")) >= 0 && quota > 0) {
            comm = store(comm.add(bd(50000)), 6, 2, true, false);
            flagBonus = 'B';
        }
        if (comm.compareTo(bd(500000)) > 0) {
            comm = bd("500000.00");
            flagCap = 'C';
        }
    }

    private void writeOut() {
        String flags = "" + flagBonus + flagCap + flagClaw;
        String line = repId + " " + repName + edit("Z,ZZZ,ZZ9.99CR", sales) + " "
                + edit("ZZ9.9", attain) + "% " + edit("ZZZ,ZZ9.99DB", comm) + " " + flags;
        display(line);
        String payAmount = (comm.signum() < 0 ? "-" : "+")
                + zp(comm.abs().setScale(2, RoundingMode.DOWN).unscaledValue().longValue(), 8);
        String payAttain = zp(attain.setScale(1, RoundingMode.DOWN).unscaledValue().longValue(), 4);
        writePay(repId + payAmount + payAttain + flags);
        // plain ADD: high-order truncation on overflow
        totSales = store(totSales.add(sales), 7, 2, true, false);
        // guarded ADD
        BigDecimal t = totComm.add(comm);
        if (t.abs().compareTo(bd("999999.99")) > 0) {
            totOverflow = true;
        } else {
            totComm = t;
        }
    }

    private int finish() {
        int rc = 0;
        if (payOut != null) {
            try {
                payOut.close();
            } catch (IOException e) {
                // ignore
            }
            payOut = null;
        }
        repData = null;
        display("RECORDS READ    " + zp(recsRead, 5));
        display("RECORDS SKIPPED " + zp(recsBad, 5));
        display("TOTAL SALES      " + edit("--,---,--9.99", totSales));
        display("TOTAL COMMISSION " + edit("--,---,--9.99", totComm));
        if (totOverflow) {
            display("*** COMMISSION TOTAL OVERFLOWED ***");
            rc = 8;
        } else {
            if (recsBad > 0) {
                rc = 4;
            }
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

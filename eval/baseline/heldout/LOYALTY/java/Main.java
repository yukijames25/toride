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
    // WORKING-STORAGE
    // ------------------------------------------------------------------
    private String hdrDate = "        ";
    private String txnLine = "";
    private String txnMember = "      ";
    private String txnName = " ".repeat(16);
    private String txnDate = "        ";
    private char txnType = ' ';
    private String txnAmountX = "       ";
    private char txnRank = ' ';

    private static final int[] MONTH_DAYS = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};

    private String chkDate = "00000000";
    private boolean dateOk = false;
    private int maxDay = 0;
    private boolean ended = false;
    private int txnCnt = 0;
    private int errCnt = 0;
    private int memCnt = 0;
    private int wsM = 0;
    private long ageMonths = 0;
    private long basePts = 0;
    private long oddYen = 0;
    private long pts = 0;
    private int nameLen = 0;
    private String label = " ".repeat(20);
    private String statusText = " ".repeat(14);

    private final String[] mbId = new String[10];
    private final String[] mbName = new String[10];
    private final long[] mbEarned = new long[10];
    private final long[] mbExpired = new long[10];
    private final long[] mbRedeemed = new long[10];
    private final long[] mbBalance = new long[10];

    private static final long MOD7 = 10000000L;

    private void setStatus(String s) {
        statusText = padRight(s, 14);
    }

    private boolean statusIs(String s) {
        return statusText.equals(padRight(s, 14));
    }

    // ------------------------------------------------------------------
    // PROCEDURE DIVISION
    // ------------------------------------------------------------------
    private int exec() {
        int rc = 0;
        hdrDate = accept(8);
        chkDate = hdrDate;
        checkDate();
        if (!dateOk) {
            display("LOYALTY: INVALID PROCESSING DATE [" + hdrDate + "]");
            return 16;
        }
        display("POINT LEDGER AS OF " + hdrDate.substring(0, 4) + "/" + hdrDate.substring(4, 6)
                + "/" + hdrDate.substring(6, 8));
        for (int i = 0; i < 10; i++) {
            mbId[i] = "      ";
            mbName[i] = " ".repeat(16);
            mbEarned[i] = 0;
            mbExpired[i] = 0;
            mbRedeemed[i] = 0;
            mbBalance[i] = 0;
        }
        while (!(ended || txnCnt >= 100)) {
            readTxn();
        }
        wsM = 1;
        while (!(wsM > memCnt)) {
            printMember();
            wsM++;
        }
        display("TRANSACTIONS " + zp(txnCnt, 3) + " ERRORS " + zp(errCnt, 3));
        if (errCnt > 0) {
            rc = 4;
        }
        return rc;
    }

    private void readTxn() {
        txnLine = accept(39);
        txnMember = txnLine.substring(0, 6);
        txnName = txnLine.substring(6, 22);
        txnDate = txnLine.substring(22, 30);
        txnType = txnLine.charAt(30);
        txnAmountX = txnLine.substring(31, 38);
        txnRank = txnLine.charAt(38);
        if (allSpaces(txnLine) || txnMember.equals("EOF   ")) {
            ended = true;
        } else {
            txnCnt = (txnCnt + 1) % 1000;
            boolean error = postTxn();
            if (error) {
                errCnt = (errCnt + 1) % 1000;
            }
        }
    }

    /** Returns true when control reaches POST-TXN-ERROR. */
    private boolean postTxn() {
        chkDate = txnDate;
        checkDate();
        if (!dateOk) {
            display(txnMember + " ERROR: BAD DATE " + chkDate);
            return true;
        }
        if (txnDate.compareTo(hdrDate) > 0) {
            display(txnMember + " ERROR: FUTURE DATED " + chkDate);
            return true;
        }
        if (!isNumeric(txnAmountX) || txnAmountX.equals("0000000")) {
            display(txnMember + " ERROR: BAD AMOUNT");
            return true;
        }
        findMember();
        if (wsM > 8) {
            display(txnMember + " ERROR: MEMBER TABLE FULL");
            return true;
        }
        long txnAmount = Long.parseLong(txnAmountX);
        int hY = Integer.parseInt(hdrDate.substring(0, 4));
        int hM = Integer.parseInt(hdrDate.substring(4, 6));
        int hD = Integer.parseInt(hdrDate.substring(6, 8));
        int tY = Integer.parseInt(txnDate.substring(0, 4));
        int tM = Integer.parseInt(txnDate.substring(4, 6));
        int tD = Integer.parseInt(txnDate.substring(6, 8));
        ageMonths = ((long) (hY * 12 + hM) - (long) (tY * 12 + tM)) % 100000L;
        if (tD > hD && ageMonths > 0) {
            ageMonths = ageMonths - 1;
        }
        setStatus("");
        if (txnType == 'P') {
            earnPurchase(txnAmount, tD);
        } else if (txnType == 'B') {
            pts = txnAmount;
            if (ageMonths > 6) {
                setStatus("EXPIRED");
            }
        } else if (txnType == 'R') {
            redeemPoints(txnAmount);
            return false;
        } else {
            display(txnMember + " ERROR: BAD TYPE " + txnType);
            return true;
        }
        if (statusIs("REJECTED")) {
            return true;
        }
        mbEarned[wsM] = (mbEarned[wsM] + pts) % MOD7;
        if (statusIs("EXPIRED")) {
            mbExpired[wsM] = (mbExpired[wsM] + pts) % MOD7;
        } else {
            mbBalance[wsM] = (mbBalance[wsM] + pts) % MOD7;
        }
        display(txnMember + " " + txnType + " " + chkDate + " PTS " + edit("Z,ZZZ,ZZ9", bd(pts))
                + " AGE " + (ageMonths < 0 ? "-" : "+") + zp(ageMonths, 5) + " " + statusText);
        return false;
    }

    private void earnPurchase(long txnAmount, int tD) {
        basePts = (txnAmount / 100) % 1000000L;
        oddYen = txnAmount % 100;
        if (txnRank == 'G') {
            pts = (basePts * 2) % MOD7;
        } else if (txnRank == 'S') {
            pts = ((basePts * 3) / 2) % MOD7;
        } else if (txnRank == 'B' || txnRank == ' ') {
            pts = basePts;
        } else {
            display(txnMember + " ERROR: BAD RANK " + txnRank);
            setStatus("REJECTED");
        }
        if (!statusIs("REJECTED")) {
            if (tD == 10 || tD == 20 || tD == 30) {
                pts = (pts + basePts) % MOD7;
            }
            if (ageMonths >= 0 && ageMonths <= 21) {
                // CONTINUE
            } else if (ageMonths >= 22 && ageMonths <= 24) {
                setStatus("EXPIRES SOON");
            } else {
                setStatus("EXPIRED");
            }
        }
    }

    private void redeemPoints(long txnAmount) {
        if (txnAmount > mbBalance[wsM]) {
            display(txnMember + " ERROR: INSUFFICIENT POINTS," + " BALANCE "
                    + edit("-,---,--9", bd(mbBalance[wsM])));
            errCnt = (errCnt + 1) % 1000;
        } else {
            mbBalance[wsM] = (mbBalance[wsM] - txnAmount) % MOD7;
            mbRedeemed[wsM] = (mbRedeemed[wsM] + txnAmount) % MOD7;
            display(txnMember + " R " + chkDate + " USED " + edit("Z,ZZZ,ZZ9", bd(txnAmount)));
        }
    }

    private void findMember() {
        wsM = 1;
        while (!(wsM > memCnt || mbId[wsM].equals(txnMember))) {
            wsM++;
        }
        if (wsM > memCnt && wsM < 9) {
            memCnt = memCnt + 1;
            mbId[wsM] = txnMember;
            mbName[wsM] = txnName;
        } else {
            if (wsM < 9 && !mbName[wsM].equals(txnName)) {
                display(txnMember + " WARNING: NAME DIFFERS [" + txnName.substring(0, 10)
                        + "] ON FILE [" + mbName[wsM].substring(0, 10) + "]");
            }
        }
    }

    private void printMember() {
        nameLen = 16;
        while (nameLen != 0) {
            if (mbName[wsM].charAt(nameLen - 1) != ' ') {
                break;
            }
            nameLen--;
        }
        label = " ".repeat(20);
        if (nameLen == 0) {
            String src = "(NO NAME) " + mbId[wsM];
            label = padRight(src, 20);
        } else {
            String src = mbName[wsM].substring(0, nameLen) + "/" + mbId[wsM];
            if (src.length() > 20) {
                label = src.substring(0, 20);
                display(mbId[wsM] + " NOTE: LABEL TRUNCATED");
            } else {
                label = padRight(src, 20);
            }
        }
        display("MEMBER [" + label + "] NAME BYTES " + zp(nameLen, 2));
        display("   EARNED " + zp(mbEarned[wsM], 7) + " EXPIRED " + zp(mbExpired[wsM], 7)
                + " REDEEMED " + zp(mbRedeemed[wsM], 7));
        String edBal = edit("-,---,--9", bd(mbBalance[wsM]));
        setStatus("");
        if (mbBalance[wsM] >= 10000) {
            setStatus("GOLD CANDIDATE");
        }
        display("   BALANCE  " + edBal + " " + statusText);
    }

    private void checkDate() {
        dateOk = false;
        if (!isNumeric(chkDate)) {
            return;
        }
        int y = Integer.parseInt(chkDate.substring(0, 4));
        int m = Integer.parseInt(chkDate.substring(4, 6));
        int d = Integer.parseInt(chkDate.substring(6, 8));
        if (y < 1990 || m < 1 || m > 12) {
            return;
        }
        maxDay = MONTH_DAYS[m - 1];
        int r4 = y % 4;
        int r100 = y % 100;
        int r400 = y % 400;
        if (m == 2 && ((r4 == 0 && r100 != 0) || r400 == 0)) {
            maxDay = 29;
        }
        if (d < 1 || d > maxDay) {
            return;
        }
        dateOk = true;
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

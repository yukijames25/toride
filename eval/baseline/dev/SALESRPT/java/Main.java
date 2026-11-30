import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

/** Translation of COBOL program SALESRPT. */
public class Main {

    // ===================== runtime helpers =====================

    private final PrintStream out;
    private final Path dir;

    private Main(InputStream stdin, PrintStream stdout, Path workDir) {
        this.out = stdout;
        this.dir = workDir;
    }

    private void display(String s) {
        byte[] b = (s + "\n").getBytes(StandardCharsets.ISO_8859_1);
        out.write(b, 0, b.length);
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

    /** LINE SEQUENTIAL read of a whole file into fixed-size records. */
    private static List<String> readRecords(byte[] data, int recSize) {
        List<String> recs = new ArrayList<>();
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < data.length; i++) {
            int c = data[i] & 0xFF;
            if (c == '\r') {
                continue;
            }
            if (c == '\n') {
                recs.add(fix(sb.toString(), recSize));
                sb.setLength(0);
                continue;
            }
            if (sb.length() < recSize) {
                sb.append((char) c);
            }
        }
        if (sb.length() > 0) {
            recs.add(fix(sb.toString(), recSize));
        }
        return recs;
    }

    /** LINE SEQUENTIAL write: trailing spaces removed, newline appended. */
    private static void writeRecord(OutputStream os, String rec) throws IOException {
        int n = rec.length();
        while (n > 0 && rec.charAt(n - 1) == ' ') {
            n--;
        }
        os.write(rec.substring(0, n).getBytes(StandardCharsets.ISO_8859_1));
        os.write('\n');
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

    private OutputStream reportFile;

    private boolean firstRecord = true;
    private boolean grandOverflow = false;
    private String prevRegion = sp(2);
    private int recNo = 0;
    private int rejects = 0;
    private int seqErrors = 0;
    private int regionCount = 0;
    private BigDecimal wsAmount = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal wsCommission = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal regionTotal = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal grandTotal = new BigDecimal(BigInteger.ZERO, 2);
    private BigDecimal commTotal = new BigDecimal(BigInteger.ZERO, 2);
    private String glSigned = sp(13);
    private String glComm = sp(14);

    private int exec() throws IOException {
        int rc = 0;
        Path salesPath = dir.resolve("SALES.DAT");
        String status = "00";
        byte[] data = null;
        if (!Files.exists(salesPath)) {
            status = "35";
        } else if (Files.isDirectory(salesPath) || !Files.isReadable(salesPath)) {
            status = "37";
        } else {
            try {
                data = Files.readAllBytes(salesPath);
            } catch (IOException e) {
                status = "37";
            }
        }
        if (!status.equals("00")) {
            display("CANNOT OPEN SALES.DAT STATUS " + status);
            return 8;
        }
        reportFile = new BufferedOutputStream(Files.newOutputStream(dir.resolve("REPORT.OUT")));
        try {
            writeRecord(reportFile, fix("RG  REP          AMOUNT  COMMISSION  TYPE", 60));
            List<String> recs = readRecords(data, 18);
            for (String rec : recs) {
                record(rec);
            }
            if (!firstRecord) {
                regionBreak();
            }
            grandTotalPara();
        } finally {
            reportFile.close();
        }
        if (grandOverflow) {
            rc = 12;
        } else if (rejects > 0 || seqErrors > 0) {
            rc = 4;
        }
        return rc;
    }

    /** 2000-RECORD thru 2999-EXIT. */
    private void record(String rec) throws IOException {
        recNo = (recNo + 1) % 10000;
        String slRegion = rec.substring(0, 2);
        String slRep = rec.substring(2, 8);
        char[] amt = rec.substring(8, 17).toCharArray();
        char slType = rec.charAt(17);
        if (amt[0] == ' ') {
            amt[0] = '+';
        }
        for (int i = 1; i < 9 && amt[i] == ' '; i++) {
            amt[i] = '0';
        }
        String slAmtX = new String(amt);
        if (!num(slAmtX.substring(1, 9)) || !(amt[0] == '+' || amt[0] == '-')) {
            display("RECORD " + z(recNo, 4) + " REJECTED: BAD AMOUNT [" + slAmtX + "]");
            rejects = (rejects + 1) % 10000;
            return;
        }
        boolean typeSale = slType == 'S';
        boolean typeReturn = slType == 'R';
        if (!(typeSale || typeReturn) || blank(slRegion)) {
            display("RECORD " + z(recNo, 4) + " REJECTED: BAD TYPE/REGION");
            rejects = (rejects + 1) % 10000;
            return;
        }
        if (firstRecord) {
            firstRecord = false;
            prevRegion = slRegion;
        }
        if (!slRegion.equals(prevRegion)) {
            if (slRegion.compareTo(prevRegion) < 0) {
                display("RECORD " + z(recNo, 4) + " REGION " + slRegion
                        + " OUT OF SEQUENCE AFTER " + prevRegion);
                seqErrors = (seqErrors + 1) % 10000;
            }
            regionBreak();
            prevRegion = slRegion;
        }
        BigDecimal v = new BigDecimal(new BigInteger(slAmtX.substring(1, 9)), 2);
        if (amt[0] == '-') {
            v = v.negate();
        }
        wsAmount = v;
        String dlType;
        if (typeReturn) {
            dlType = "RETURN";
            if (wsAmount.signum() > 0) {
                wsAmount = store(wsAmount.negate(), 8, 2, true, false);
            }
        } else {
            dlType = "SALE  ";
        }
        if (wsAmount.signum() <= 0) {
            wsCommission = new BigDecimal(BigInteger.ZERO, 2);
        } else if (wsAmount.compareTo(BigDecimal.valueOf(1000)) < 0) {
            wsCommission = store(wsAmount.multiply(new BigDecimal("0.02")), 7, 2, false, true);
        } else if (wsAmount.compareTo(BigDecimal.valueOf(10000)) < 0) {
            wsCommission = store(wsAmount.multiply(new BigDecimal("0.035")), 7, 2, false, true);
        } else {
            wsCommission = store(wsAmount.multiply(new BigDecimal("0.05")), 7, 2, false, true);
        }
        regionCount = (regionCount + 1) % 1000;
        regionTotal = store(regionTotal.add(wsAmount), 8, 2, true, false);
        commTotal = store(commTotal.add(wsCommission), 9, 2, false, false);
        BigDecimal g = storeChk(grandTotal.add(wsAmount), 9, 2, true, false);
        if (g == null) {
            display("RECORD " + z(recNo, 4) + " GRAND TOTAL OVERFLOW");
            grandOverflow = true;
        } else {
            grandTotal = g;
        }
        String dlAmount = edit("ZZZ,ZZ9.99-", dig(wsAmount, 8, 2), 2, wsAmount.signum() < 0);
        String dlCommission = edit("ZZ,ZZ9.99", dig(wsCommission, 7, 2), 2, false);
        String detail = slRegion + "  " + slRep + "  " + dlAmount + "  " + dlCommission + "  " + dlType;
        writeRecord(reportFile, fix(detail, 60));
    }

    /** 3000-REGION-BREAK thru 3099-EXIT. */
    private void regionBreak() throws IOException {
        String tlLabel = fix("REGION " + prevRegion, 12);
        String tlAmount = edit("$$$$,$$9.99CR", dig(regionTotal, 8, 2), 2, regionTotal.signum() < 0);
        String tlCount = edit("ZZ9", z(regionCount, 3), 0, false);
        String totalLine = tlLabel + tlAmount + "  " + tlCount + " ITEMS";
        writeRecord(reportFile, fix(totalLine, 60));
        if (regionTotal.signum() < 0) {
            display("REGION " + prevRegion + " NET NEGATIVE " + pretty(regionTotal, 8, 2, true));
        }
        // 3050-RESET
        regionTotal = new BigDecimal(BigInteger.ZERO, 2);
        regionCount = 0;
    }

    /** 4000-GRAND-TOTAL. */
    private void grandTotalPara() throws IOException {
        boolean neg = grandTotal.signum() < 0;
        String gd = dig(grandTotal, 9, 2);
        String glAmount = edit("*,***,**9.99-", gd, 2, neg);
        glSigned = edit("++,+++,++9.99", gd, 2, neg);
        glComm = edit("Z,ZZZ,ZZ9.99DB", dig(commTotal, 9, 2), 2, false);
        String grandLine = fix("GRAND TOTAL", 12) + glAmount + "  " + glSigned + "  " + glComm;
        writeRecord(reportFile, fix(grandLine, 60));
        display("RECORDS " + z(recNo, 4) + " REJECTED " + z(rejects, 4)
                + " SEQUENCE ERRORS " + z(seqErrors, 4));
        display("GRAND TOTAL " + glSigned + " COMMISSION " + glComm);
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

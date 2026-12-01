import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;

public class Main {
    private static final Charset L1 = StandardCharsets.ISO_8859_1;

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Paths.get("."));
        System.out.flush();
        System.exit(rc);
    }

    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        try {
            int rc = new Main().doRun(stdout, workDir);
            stdout.flush();
            return rc;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    // ---- helpers -------------------------------------------------------

    private static void emit(PrintStream out, String s) {
        byte[] b = (s + "\n").getBytes(L1);
        out.write(b, 0, b.length);
    }

    private static String fit(String s, int n) {
        if (s.length() >= n) {
            return s.substring(0, n);
        }
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < n) {
            sb.append(' ');
        }
        return sb.toString();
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

    private static long pow10(int digits) {
        long mod = 1;
        for (int i = 0; i < digits; i++) {
            mod *= 10;
        }
        return mod;
    }

    private static String num(long v, int digits) {
        long x = Math.abs(v) % pow10(digits);
        String s = Long.toString(x);
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < digits; i++) {
            sb.append('0');
        }
        sb.append(s);
        return sb.toString();
    }

    private static long truncSigned(long v, int digits) {
        long m = Math.abs(v) % pow10(digits);
        return v < 0 ? -m : m;
    }

    /** Division rounded to nearest, halves away from zero. den must not be zero. */
    private static long roundDiv(long n, long den) {
        boolean neg = (n < 0) != (den < 0);
        long a = Math.abs(n);
        long b = Math.abs(den);
        long q = (2 * a + b) / (2 * b);
        return neg ? -q : q;
    }

    /** Zero-suppression editing for pictures made of Z * 9 , . */
    private static String editZ(long v, String pic) {
        int nd = 0;
        char fill = ' ';
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == 'Z' || c == '9' || c == '*') {
                nd++;
            }
            if (c == '*') {
                fill = '*';
            }
        }
        String d = num(v, nd);
        StringBuilder sb = new StringBuilder();
        boolean sup = true;
        int k = 0;
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == 'Z' || c == '*') {
                char x = d.charAt(k++);
                if (sup && x == '0') {
                    sb.append(fill);
                } else {
                    sup = false;
                    sb.append(x);
                }
            } else if (c == '9') {
                sup = false;
                sb.append(d.charAt(k++));
            } else if (c == ',') {
                sb.append(sup ? fill : ',');
            } else {
                sup = false;
                sb.append(c);
            }
        }
        return sb.toString();
    }

    /** Floating sign editing: pictures like -,---,---,--9 or ---9.9 */
    private static String editFloat(long absVal, boolean neg, String pic, char fc) {
        int nd = 0;
        boolean first = true;
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == fc) {
                if (first) {
                    first = false;
                } else {
                    nd++;
                }
            } else if (c == '9') {
                nd++;
            }
        }
        String d = num(absVal, nd);
        char[] o = new char[pic.length()];
        boolean started = false;
        first = true;
        int k = 0;
        for (int i = 0; i < pic.length(); i++) {
            char c = pic.charAt(i);
            if (c == fc) {
                if (first) {
                    first = false;
                    o[i] = ' ';
                } else {
                    char x = d.charAt(k++);
                    if (started || x != '0') {
                        started = true;
                        o[i] = x;
                    } else {
                        o[i] = ' ';
                    }
                }
            } else if (c == '9') {
                started = true;
                o[i] = d.charAt(k++);
            } else if (c == ',') {
                o[i] = started ? ',' : ' ';
            } else {
                started = true;
                o[i] = c;
            }
        }
        int idx = 0;
        while (idx < o.length && o[idx] == ' ') {
            idx++;
        }
        char sign;
        if (fc == '+') {
            sign = neg ? '-' : '+';
        } else {
            sign = neg ? '-' : ' ';
        }
        if (idx > 0) {
            o[idx - 1] = sign;
        }
        return new String(o);
    }

    /** Signed zoned decimal (trailing overpunch, GnuCOBOL ASCII convention). */
    private static String zonedSigned(long v, int digits) {
        String s = num(v, digits);
        if (v < 0) {
            char last = s.charAt(digits - 1);
            return s.substring(0, digits - 1) + (char) (last + 0x40);
        }
        return s;
    }

    /** LINE SEQUENTIAL read: null at end of file. */
    private static String readRecord(InputStream in, int max) throws IOException {
        StringBuilder sb = new StringBuilder();
        int i = 0;
        while (true) {
            int n = in.read();
            if (n < 0) {
                if (i == 0) {
                    return null;
                }
                break;
            }
            if (n == '\r') {
                continue;
            }
            if (n == '\n') {
                break;
            }
            if (i < max) {
                sb.append((char) n);
                i++;
            }
        }
        return fit(sb.toString(), max);
    }

    /** LINE SEQUENTIAL write: trailing spaces removed, newline appended. */
    private static void writeRecord(OutputStream os, String rec) throws IOException {
        int end = rec.length();
        while (end > 0 && rec.charAt(end - 1) == ' ') {
            end--;
        }
        os.write(rec.substring(0, end).getBytes(L1));
        os.write('\n');
    }

    // ---- program state -------------------------------------------------

    private PrintStream out;
    private OutputStream sum;

    private long wsLine = 0;
    private long wsErrors = 0;
    private int tblCnt = 0;
    private boolean firstRecord = true;

    private String prevRegion = "  ";
    private String prevBranch = "    ";
    private String brName = fit("", 10);

    private long brQty = 0;
    private long brAmt = 0;
    private long brReturns = 0;

    private long rgQty = 0;
    private long rgAmt = 0;
    private long rgBranches = 0;

    private long grQty = 0;
    private long grAmt = 0;

    private final String[] shKey = new String[20];
    private final String[] shName = new String[20];
    private final long[] shAmt = new long[20];

    private int doRun(PrintStream stdout, Path workDir) throws IOException {
        this.out = stdout;
        Path inPath = workDir.resolve("SALESTX.DAT");
        InputStream in = null;
        String fs = "00";
        if (!Files.exists(inPath)) {
            fs = "35";
        } else if (Files.isDirectory(inPath) || !Files.isReadable(inPath)) {
            fs = "37";
        } else {
            try {
                in = new BufferedInputStream(Files.newInputStream(inPath));
            } catch (IOException e) {
                fs = "37";
            }
        }
        if (!fs.equals("00")) {
            emit(out, "SALESAGG: NO INPUT FILE, STATUS " + fs);
            return 12;
        }

        sum = new BufferedOutputStream(Files.newOutputStream(workDir.resolve("SUMMARY.DAT")));
        int returnCode = 0;
        try {
            emit(out, "SALES SUMMARY BY REGION AND BRANCH");
            while (true) {
                String rec = readRecord(in, 34);
                if (rec == null) {
                    break;
                }
                wsLine = (wsLine + 1) % 100000L;
                process(rec);
            }
            if (firstRecord) {
                emit(out, "NO VALID SALES DATA");
                returnCode = 2;
            } else {
                branchBreak();
                regionBreak();
                String gl = fit("** GRAND TOTAL", 24)
                        + editZ(grQty, "ZZ,ZZZ,ZZ9")
                        + editFloat(Math.abs(grAmt), grAmt < 0, "-,---,---,--9", '-');
                emit(out, gl);
                for (int x = 0; x < tblCnt; x++) {
                    share(x);
                }
                if (wsErrors > 0) {
                    emit(out, "LINES SKIPPED " + num(wsErrors, 5));
                    returnCode = 4;
                }
            }
        } finally {
            in.close();
            sum.close();
        }
        return returnCode;
    }

    private void process(String rec) throws IOException {
        String txRegion = rec.substring(0, 2);
        String txBranch = rec.substring(2, 6);
        String txKey = rec.substring(0, 6);
        String txBrName = rec.substring(6, 16);
        String txProduct = rec.substring(16, 21);
        String txQtyX = rec.substring(21, 25);
        char txSign = rec.charAt(25);
        String txAmtX = rec.substring(26, 34);

        if (!isNumeric(txQtyX) || !isNumeric(txAmtX)) {
            emit(out, "LINE " + num(wsLine, 5) + " INVALID DATA - SKIPPED");
            wsErrors = (wsErrors + 1) % 100000L;
            return;
        }
        if (txSign != '+' && txSign != '-' && txSign != ' ') {
            emit(out, "LINE " + num(wsLine, 5) + " INVALID SIGN - SKIPPED");
            wsErrors = (wsErrors + 1) % 100000L;
            return;
        }
        boolean newKey;
        if (firstRecord) {
            firstRecord = false;
            newKey = true;
        } else {
            String prevKey = prevRegion + prevBranch;
            int cmp = txKey.compareTo(prevKey);
            if (cmp < 0) {
                emit(out, "LINE " + num(wsLine, 5) + " OUT OF SEQUENCE - SKIPPED");
                wsErrors = (wsErrors + 1) % 100000L;
                return;
            }
            if (cmp == 0) {
                newKey = false;
            } else {
                if (!txRegion.equals(prevRegion)) {
                    branchBreak();
                    regionBreak();
                } else {
                    branchBreak();
                }
                newKey = true;
            }
        }
        if (newKey) {
            prevRegion = txRegion;
            prevBranch = txBranch;
            brName = txBrName;
        }
        // 2000-ACCUMULATE
        long qty = Long.parseLong(txQtyX);
        long amt = Long.parseLong(txAmtX);
        if (!txProduct.equals("MISC ") && !txProduct.equals("SVC  ")) {
            brQty = (brQty + qty) % 1000000L;
        }
        if (txSign == '-') {
            brAmt = truncSigned(brAmt - amt, 9);
            brReturns = (brReturns + 1) % 1000L;
        } else {
            brAmt = truncSigned(brAmt + amt, 9);
        }
    }

    private void branchBreak() throws IOException {
        long avg;
        if (brQty == 0) {
            avg = 0;
        } else {
            avg = roundDiv(brAmt * 100L, brQty);
            if (Math.abs(avg) > 99999999L) {
                avg = 0;
            }
        }
        StringBuilder bl = new StringBuilder();
        bl.append("  ");
        bl.append(prevRegion);
        bl.append('-');
        bl.append(prevBranch);
        bl.append(' ');
        bl.append(brName);
        bl.append(editZ(brQty, "ZZZ,ZZ9"));
        bl.append(editZ(Math.abs(brAmt), "ZZZZ,ZZZ,ZZ9"));
        bl.append(brAmt < 0 ? '-' : ' ');
        bl.append(editZ(Math.abs(avg), "ZZZ,ZZ9.99"));
        bl.append(avg < 0 ? '-' : ' ');
        bl.append(" RET ");
        bl.append(editZ(brReturns, "ZZ9"));
        emit(out, bl.toString());

        StringBuilder sm = new StringBuilder();
        sm.append(prevRegion);
        sm.append(prevBranch);
        sm.append(brName);
        sm.append(num(brQty, 6));
        sm.append(zonedSigned(brAmt, 9));
        sm.append(num(brReturns, 3));
        writeRecord(sum, sm.toString());

        if (tblCnt < 20) {
            shKey[tblCnt] = prevRegion + prevBranch;
            shName[tblCnt] = brName;
            shAmt[tblCnt] = brAmt;
            tblCnt++;
        }
        rgQty = (rgQty + brQty) % 10000000L;
        rgAmt = truncSigned(rgAmt + brAmt, 9);
        rgBranches = (rgBranches + 1) % 1000L;
        brQty = 0;
        brAmt = 0;
        brReturns = 0;
    }

    private void regionBreak() {
        StringBuilder rl = new StringBuilder();
        rl.append("* REGION ");
        rl.append(prevRegion);
        rl.append(" BRANCHES ");
        rl.append(editZ(rgBranches, "ZZ9"));
        rl.append(editZ(rgQty, "Z,ZZZ,ZZ9"));
        rl.append(editZ(Math.abs(rgAmt), "****,***,**9"));
        rl.append(rgAmt < 0 ? "CR" : "  ");
        emit(out, rl.toString());
        grQty = (grQty + rgQty) % 100000000L;
        grAmt = truncSigned(grAmt + rgAmt, 10);
        rgQty = 0;
        rgAmt = 0;
        rgBranches = 0;
    }

    private void share(int x) {
        String head = "SHARE " + shKey[x] + " " + shName[x].substring(0, 6);
        boolean sizeError = false;
        long sh = 0;
        if (grAmt == 0) {
            sizeError = true;
        } else {
            sh = roundDiv(shAmt[x] * 1000L, grAmt);
            if (Math.abs(sh) > 9999L) {
                sizeError = true;
            }
        }
        if (sizeError) {
            emit(out, head + "   N/A");
            return;
        }
        emit(out, head + editFloat(Math.abs(sh), sh < 0, "---9.9", '-') + "%");
    }
}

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

    private static boolean isSpaces(String s) {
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

    /** Right-justify into n characters, zero filled on the left (JUSTIFIED RIGHT + REPLACING LEADING SPACE BY "0"). */
    private static String rjustZero(String s, int n) {
        if (s.length() > n) {
            s = s.substring(s.length() - n);
        }
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < n; i++) {
            sb.append(' ');
        }
        sb.append(s);
        // REPLACING LEADING SPACE BY "0"
        for (int i = 0; i < sb.length() && sb.charAt(i) == ' '; i++) {
            sb.setCharAt(i, '0');
        }
        return sb.toString();
    }

    /** Floating sign editing: pictures like ---,---,---,--9 */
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

    private long lineNo = 0;
    private long written = 0;
    private long rejected = 0;
    private long skipped = 0;
    private long truncated = 0;
    private long hashTotal = 0;

    private String reason = "";

    // HOST-RECORD (persists between records, as in the original)
    private String hrId = "000000";
    private String hrName = fit("", 12);
    private String hrRegion = fit("", 8);
    private String hrPostal = fit("", 8);
    private long hrBalance = 0;
    private char hrStatus = ' ';
    private char hrNameCut = ' ';

    private int doRun(PrintStream out, Path workDir) throws IOException {
        Path inPath = workDir.resolve("CUSTIN.DAT");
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
            emit(out, "REFORMAT: CUSTIN.DAT NOT FOUND, STATUS " + fs);
            return 12;
        }

        OutputStream os = new BufferedOutputStream(
                Files.newOutputStream(workDir.resolve("CUSTOUT.DAT")));
        int returnCode = 0;
        try {
            while (true) {
                String rec = readRecord(in, 80);
                if (rec == null) {
                    break;
                }
                lineNo = (lineNo + 1) % 10000L;
                convertRecord(rec, out, os);
            }
            StringBuilder tr = new StringBuilder();
            tr.append("999999");
            tr.append(fit("*TRAILER*", 12));
            tr.append(num(written, 6));
            tr.append(num(hashTotal, 11));
            tr.append(hashTotal < 0 ? '-' : '+');
            tr.append(fit("", 10));
            writeRecord(os, tr.toString());
        } finally {
            in.close();
            os.close();
        }

        emit(out, "LINES READ     " + num(lineNo, 4));
        emit(out, "COMMENTS       " + num(skipped, 4));
        emit(out, "WRITTEN        " + num(written, 6));
        emit(out, "REJECTED       " + num(rejected, 4));
        emit(out, "NAMES CUT      " + num(truncated, 4));
        emit(out, "BALANCE TOTAL "
                + editFloat(Math.abs(hashTotal), hashTotal < 0, "---,---,---,--9", '-'));
        if (rejected > 0) {
            returnCode = 4;
        }
        return returnCode;
    }

    private void convertRecord(String rec, PrintStream out, OutputStream os) throws IOException {
        if (rec.charAt(0) == '#') {
            skipped = (skipped + 1) % 10000L;
            return;
        }
        boolean ok = edit(rec, out);
        if (!ok) {
            rejected = (rejected + 1) % 10000L;
            emit(out, "LINE " + num(lineNo, 4) + " REJECTED - " + fit(reason, 22)
                    + " [" + rec.substring(0, 24) + "]");
        } else {
            StringBuilder hr = new StringBuilder();
            hr.append(hrId);
            hr.append(hrName);
            hr.append(hrRegion);
            hr.append(hrPostal);
            hr.append(num(hrBalance, 9));
            hr.append(hrBalance < 0 ? '-' : '+');
            hr.append(hrStatus);
            hr.append(hrNameCut);
            writeRecord(os, hr.toString());
            written = (written + 1) % 1000000L;
            hashTotal = truncSigned(hashTotal + hrBalance, 11);
        }
    }

    /** SPLIT-FIELDS THRU EDIT-EXIT. Returns false when the record is rejected. */
    private boolean edit(String rec, PrintStream out) {
        reason = "";
        // UNSTRING IN-REC DELIMITED BY "," INTO 7 fields TALLYING IN WS-FIELD-CNT
        int[] sizes = {8, 24, 4, 10, 12, 4, 10};
        String[] f = new String[7];
        for (int i = 0; i < 7; i++) {
            f[i] = fit("", sizes[i]);
        }
        int fieldCnt = 0;
        int pos = 0;
        for (int i = 0; i < 7; i++) {
            if (pos >= 80) {
                break;
            }
            int idx = rec.indexOf(',', pos);
            String piece;
            if (idx < 0) {
                piece = rec.substring(pos);
                pos = 81;
            } else {
                piece = rec.substring(pos, idx);
                pos = idx + 1;
            }
            f[i] = fit(piece, sizes[i]);
            fieldCnt++;
        }
        if (fieldCnt != 6) {
            reason = "WRONG FIELD COUNT";
            return false;
        }
        String fId = f[0];
        String fName = f[1];
        String fPref = f[2];
        String fPostal = f[3];
        String fBal = f[4];
        String fStatus = f[5];

        // EDIT-ID
        int len = fId.indexOf(' ');
        if (len < 0) {
            len = 8;
        }
        if (len == 0 || len > 6) {
            reason = "ID LENGTH";
            return false;
        }
        String idRj = rjustZero(fId.substring(0, len), 6);
        if (!isNumeric(idRj)) {
            reason = "ID NOT NUMERIC";
            return false;
        }
        hrId = idRj;

        // EDIT-NAME
        len = 24;
        while (len > 0 && fName.charAt(len - 1) == ' ') {
            len--;
        }
        if (len == 0) {
            reason = "NAME MISSING";
            return false;
        }
        hrName = fName.substring(0, 12);
        hrNameCut = ' ';
        if (len > 12) {
            hrNameCut = 'T';
            truncated = (truncated + 1) % 10000L;
        }

        // EDIT-PREFECTURE
        if (!isNumeric(fPref.substring(0, 2)) || !isSpaces(fPref.substring(2, 4))) {
            reason = "PREFECTURE CODE";
            return false;
        }
        int pref = Integer.parseInt(fPref.substring(0, 2));
        String region;
        if (pref == 1) {
            region = "HOKKAIDO";
        } else if (pref >= 2 && pref <= 7) {
            region = "TOHOKU";
        } else if (pref >= 8 && pref <= 14) {
            region = "KANTO";
        } else if (pref >= 15 && pref <= 23) {
            region = "CHUBU";
        } else if (pref >= 24 && pref <= 30) {
            region = "KINKI";
        } else if (pref >= 31 && pref <= 35) {
            region = "CHUGOKU";
        } else if (pref >= 36 && pref <= 39) {
            region = "SHIKOKU";
        } else if (pref >= 40 && pref <= 47) {
            region = "KYUSHU";
        } else {
            reason = "PREFECTURE RANGE";
            return false;
        }
        hrRegion = fit(region, 8);

        // EDIT-POSTAL
        int hyphens = 0;
        for (int i = 0; i < 10; i++) {
            if (fPostal.charAt(i) == '-') {
                hyphens++;
            }
        }
        String post1 = fit("", 5);
        String post2 = fit("", 5);
        if (hyphens == 0) {
            post1 = fit(fPostal.substring(0, 3), 5);
            post2 = fPostal.substring(3, 8);
        } else {
            int h = fPostal.indexOf('-');
            post1 = fit(fPostal.substring(0, h), 5);
            int p2 = h + 1;
            if (p2 < 10) {
                int h2 = fPostal.indexOf('-', p2);
                if (h2 < 0) {
                    h2 = 10;
                }
                post2 = fit(fPostal.substring(p2, h2), 5);
            }
        }
        if (isNumeric(post1.substring(0, 3)) && isSpaces(post1.substring(3, 5))
                && isNumeric(post2.substring(0, 4)) && post2.charAt(4) == ' '
                && hyphens < 2 && isSpaces(fPostal.substring(8, 10))) {
            hrPostal = post1.substring(0, 3) + "-" + post2.substring(0, 4);
        } else {
            reason = "POSTAL CODE";
            return false;
        }

        // EDIT-BALANCE
        len = fBal.indexOf(' ');
        if (len < 0) {
            len = 12;
        }
        int balStart = 1;
        if (fBal.charAt(0) == '-') {
            balStart = 2;
            len = len - 1;
        }
        if (len == 0 || len > 9) {
            reason = "BALANCE LENGTH";
            return false;
        }
        String balRj = rjustZero(fBal.substring(balStart - 1, balStart - 1 + len), 9);
        if (!isNumeric(balRj)) {
            reason = "BALANCE NOT NUMERIC";
            return false;
        }
        long unsignedBal = Long.parseLong(balRj);
        if (balStart == 2) {
            hrBalance = -unsignedBal;
        } else {
            hrBalance = unsignedBal;
        }

        // EDIT-STATUS
        StringBuilder st = new StringBuilder(fStatus);
        for (int i = 0; i < st.length(); i++) {
            char c = st.charAt(i);
            if (c == 'a') {
                st.setCharAt(i, 'A');
            } else if (c == 's') {
                st.setCharAt(i, 'S');
            } else if (c == 'c') {
                st.setCharAt(i, 'C');
            }
        }
        fStatus = st.toString();
        hrStatus = fStatus.charAt(0);
        boolean known = hrStatus == 'A' || hrStatus == 'S' || hrStatus == 'C';
        if (!isSpaces(fStatus.substring(1, 4)) || !known) {
            reason = "STATUS CODE";
            return false;
        }
        if (hrStatus == 'C' && hrBalance != 0) {
            emit(out, "LINE " + num(lineNo, 4) + " WARNING - CLOSED ACCOUNT WITH BALANCE");
        }
        return true;
    }
}

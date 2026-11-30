import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

/** Translation of COBOL program ADDRFMT. */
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

    /** MOVE to a JUSTIFIED RIGHT alphanumeric item. */
    private static String fixRight(String s, int n) {
        if (s.length() >= n) {
            return s.substring(s.length() - n);
        }
        return sp(n - s.length()) + s;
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

    private static String z(long v, int n) {
        String s = Long.toString(Math.abs(v));
        if (s.length() > n) {
            return s.substring(s.length() - n);
        }
        StringBuilder sb = new StringBuilder(n);
        for (int i = s.length(); i < n; i++) {
            sb.append('0');
        }
        return sb.append(s).toString();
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

    private static String upTo(String s, String dlm) {
        int i = s.indexOf(dlm);
        return i >= 0 ? s.substring(0, i) : s;
    }

    // ===================== program =====================

    private OutputStream labelFile;

    private String wsId = sp(5);
    private String wsName = sp(20);
    private String wsZip = sp(8);
    private String wsPref = sp(8);
    private String wsAddr = sp(30);
    private String wsTel = sp(13);
    private String wsClass = sp(4);
    private int fieldCount = 0;
    private boolean extraData = false;
    private String zip7 = sp(7);
    private int nameLen = 0;
    private int digits = 0;
    private int uptr = 0;
    private int ptr = 0;
    private char mark = ' ';
    private String note = sp(24);
    private String labelName = sp(14);
    private int recNo = 0;
    private int labels = 0;
    private int rejects = 0;

    private int exec() throws IOException {
        int rc = 0;
        Path custPath = dir.resolve("CUST.DAT");
        String status = "00";
        byte[] data = null;
        if (!Files.exists(custPath)) {
            status = "35";
        } else if (Files.isDirectory(custPath) || !Files.isReadable(custPath)) {
            status = "37";
        } else {
            try {
                data = Files.readAllBytes(custPath);
            } catch (IOException e) {
                status = "37";
            }
        }
        if (!status.equals("00")) {
            display("CANNOT OPEN CUST.DAT STATUS " + status);
            return 8;
        }
        labelFile = new BufferedOutputStream(Files.newOutputStream(dir.resolve("LABELS.OUT")));
        try {
            List<String> recs = readRecords(data, 100);
            for (String rec : recs) {
                customer(rec);
            }
        } finally {
            labelFile.close();
        }
        display("RECORDS " + z(recNo, 4) + " LABELS " + z(labels, 4) + " REJECTED " + z(rejects, 4));
        if (rejects > 0) {
            rc = 4;
        }
        return rc;
    }

    private void customer(String custRec) throws IOException {
        // 2000-CUSTOMER
        recNo = (recNo + 1) % 10000;
        wsId = sp(5);
        wsName = sp(20);
        wsZip = sp(8);
        wsPref = sp(8);
        wsAddr = sp(30);
        wsTel = sp(13);
        wsClass = sp(4);
        note = sp(24);
        fieldCount = 0;
        extraData = false;
        int off = 0;
        final int srcSize = 100;
        for (int k = 0; k < 7; k++) {
            if (off >= srcSize) {
                break;
            }
            int p = custRec.indexOf(',', off);
            String piece;
            if (p >= 0) {
                piece = custRec.substring(off, p);
                off = p + 1;
            } else {
                piece = custRec.substring(off);
                off = srcSize;
            }
            switch (k) {
                case 0:
                    wsId = fixRight(piece, 5);
                    break;
                case 1:
                    wsName = fix(piece, 20);
                    break;
                case 2:
                    wsZip = fix(piece, 8);
                    break;
                case 3:
                    wsPref = fix(piece, 8);
                    break;
                case 4:
                    wsAddr = fix(piece, 30);
                    break;
                case 5:
                    wsTel = fix(piece, 13);
                    break;
                default:
                    wsClass = fix(piece, 4);
                    break;
            }
            fieldCount++;
        }
        uptr = off + 1;
        if (uptr <= 100) {
            extraData = true;
        }
        if (fieldCount < 6) {
            display(z(recNo, 4) + " REJECTED: ONLY " + z(fieldCount, 2) + " FIELDS");
            rejects = (rejects + 1) % 10000;
            return;
        }
        // INSPECT WS-ID REPLACING LEADING SPACE BY "0"
        {
            char[] a = wsId.toCharArray();
            for (int i = 0; i < a.length && a[i] == ' '; i++) {
                a[i] = '0';
            }
            wsId = new String(a);
        }
        if (!num(wsId)) {
            display(z(recNo, 4) + " REJECTED: BAD ID [" + wsId + "]");
            rejects = (rejects + 1) % 10000;
            return;
        }

        // 2100-ZIP
        if (wsZip.charAt(3) == '-') {
            zip7 = wsZip.substring(0, 3) + wsZip.substring(4, 8);
        } else {
            zip7 = wsZip.substring(0, 7);
            if (wsZip.charAt(7) != ' ') {
                zip7 = fix("BAD", 7);
            }
        }
        if (!num(zip7)) {
            display(z(recNo, 4) + " REJECTED: BAD ZIP [" + wsZip + "]");
            rejects = (rejects + 1) % 10000;
            return;
        }

        // 2200-NAME
        nameLen = 20;
        while (!(nameLen == 0 || wsName.charAt(nameLen - 1) != ' ')) {
            nameLen--;
        }
        if (nameLen == 0) {
            display(z(recNo, 4) + " REJECTED: NO NAME");
            rejects = (rejects + 1) % 10000;
            return;
        }
        labelName = fix(wsName, 14);
        if (nameLen > 14) {
            note = fix("NAME CUT", 24);
        }

        // 2300-CLASS-AND-TEL
        {
            char[] a = wsClass.toCharArray();
            for (int i = 0; i < a.length; i++) {
                if (a[i] >= 'a' && a[i] <= 'z') {
                    a[i] = (char) (a[i] - 'a' + 'A');
                }
            }
            wsClass = new String(a);
        }
        mark = ' ';
        if (wsClass.equals("VIP ")) {
            mark = '*';
        }
        {
            char[] a = wsTel.toCharArray();
            for (int i = 0; i < a.length; i++) {
                if (a[i] == '(') {
                    a[i] = ' ';
                } else if (a[i] == ')') {
                    a[i] = '-';
                }
            }
            wsTel = new String(a);
        }
        digits = 0;
        for (int i = 0; i < wsTel.length(); i++) {
            char c = wsTel.charAt(i);
            if (c >= '0' && c <= '9') {
                digits++;
            }
        }
        if (digits < 10 || digits > 11) {
            wsTel = fix("NO TEL", 13);
        }

        // 2400-WRITE-LABEL
        String labelRec = fix(mark + wsId + " " + zip7.substring(0, 3) + "-" + zip7.substring(3, 7)
                + "  " + wsTel, 32);
        writeRecord(labelFile, labelRec);

        char[] lr = sp(32).toCharArray();
        int o = 0;
        boolean overflow = false;
        String[] parts = {upTo(wsPref, " "), " ", upTo(wsAddr, "  ")};
        for (String s : parts) {
            if (overflow) {
                break;
            }
            if (s.isEmpty()) {
                continue;
            }
            int room = 32 - o;
            if (s.length() <= room) {
                s.getChars(0, s.length(), lr, o);
                o += s.length();
            } else {
                s.getChars(0, room, lr, o);
                o += room;
                overflow = true;
            }
        }
        ptr = o + 1;
        if (overflow) {
            note = note.substring(0, 9) + "ADDRESS CUT" + note.substring(20);
        }
        writeRecord(labelFile, new String(lr));

        if (wsClass.equals("CO  ")) {
            labelRec = fix(upTo(labelName, "  ") + " ONCHU", 32);
        } else {
            labelRec = fix(upTo(labelName, "  ") + " SAMA", 32);
        }
        writeRecord(labelFile, labelRec);

        StringBuilder dashes = new StringBuilder();
        for (int i = 0; i < 32; i++) {
            dashes.append('-');
        }
        writeRecord(labelFile, dashes.toString());
        labels = (labels + 1) % 10000;
        if (extraData) {
            mark = '+';
        }
        display(z(recNo, 4) + " OK " + wsId + mark + " NAME BYTES " + z(nameLen, 2)
                + " ADDR END " + z(ptr, 2) + " " + note);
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

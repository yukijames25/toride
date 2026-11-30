import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

/** Translation of COBOL program INVUPD (GnuCOBOL 3.1.2 semantics). */
public class Main {

    static final Charset CS = StandardCharsets.ISO_8859_1;

    // ---------- runtime helpers ----------

    static String fit(String s, int n) {
        if (s.length() >= n) {
            return s.substring(0, n);
        }
        StringBuilder sb = new StringBuilder(s);
        while (sb.length() < n) {
            sb.append(' ');
        }
        return sb.toString();
    }

    static boolean isNumeric(String s) {
        if (s.length() == 0) {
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

    static void display(PrintStream out, String s) {
        byte[] b = (s + "\n").getBytes(CS);
        out.write(b, 0, b.length);
    }

    /** Read all records of a LINE SEQUENTIAL file. */
    static List<String> readRecords(Path p, int recLen) throws IOException {
        byte[] data = Files.readAllBytes(p);
        List<String> recs = new ArrayList<String>();
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < data.length; i++) {
            int c = data[i] & 0xFF;
            if (c == '\r') {
                continue;
            }
            if (c == '\n') {
                recs.add(fit(sb.toString(), recLen));
                sb.setLength(0);
                continue;
            }
            sb.append((char) c);
        }
        if (sb.length() > 0) {
            recs.add(fit(sb.toString(), recLen));
        }
        return recs;
    }

    /** WRITE to a LINE SEQUENTIAL file: trailing spaces removed. */
    static void writeRecord(OutputStream os, String rec) throws IOException {
        int end = rec.length();
        while (end > 0 && rec.charAt(end - 1) == ' ') {
            end--;
        }
        os.write(rec.substring(0, end).getBytes(CS));
        os.write('\n');
    }

    static String digits(BigDecimal v, int total, int scale) {
        String u = v.abs().setScale(scale, RoundingMode.DOWN).unscaledValue().toString();
        StringBuilder sb = new StringBuilder();
        for (int i = u.length(); i < total; i++) {
            sb.append('0');
        }
        sb.append(u);
        String s = sb.toString();
        if (s.length() > total) {
            s = s.substring(s.length() - total);
        }
        return s;
    }

    static String numN(long n, int width) {
        long m = 1;
        for (int i = 0; i < width; i++) {
            m *= 10;
        }
        String s = Long.toString(Math.abs(n) % m);
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < width; i++) {
            sb.append('0');
        }
        sb.append(s);
        return sb.toString();
    }

    static String editL(String pic, long value, int srcDigits) {
        return edit(pic, BigDecimal.valueOf(value), srcDigits, 0);
    }

    /** MOVE numeric TO numeric-edited (pic fully expanded). */
    static String edit(String pic, BigDecimal value, int srcDigits, int srcScale) {
        // A single leading sign is a fixed (non-floating) insertion: it stays in the
        // first position and does not stand for a digit position.
        if (pic.length() > 1 && (pic.charAt(0) == '+' || pic.charAt(0) == '-')
                && pic.indexOf('+', 1) < 0 && pic.indexOf('-', 1) < 0) {
            String rest = edit(pic.substring(1), value.abs(), srcDigits, srcScale);
            boolean nonZero = false;
            boolean allBlank = true;
            for (int i = 0; i < rest.length(); i++) {
                char ch = rest.charAt(i);
                if (ch >= '1' && ch <= '9') {
                    nonZero = true;
                }
                if (ch != ' ') {
                    allBlank = false;
                }
            }
            char sg;
            if (allBlank) {
                sg = ' ';
            } else if (value.signum() < 0 && nonZero) {
                sg = '-';
            } else {
                sg = pic.charAt(0) == '+' ? '+' : ' ';
            }
            return sg + rest;
        }
        boolean neg = value.signum() < 0;
        String src = digits(value, srcDigits, srcScale);
        int n = pic.length();
        int count = 0;
        boolean countSign = true;
        boolean countCurr = true;
        for (int i = 0; i < n; i++) {
            char c = pic.charAt(i);
            if (c == '9' || c == 'Z' || c == '*') {
                count++;
                countSign = false;
                countCurr = false;
            } else if (countCurr && c == '$') {
                count++;
            } else if (countSign && (c == '+' || c == '-')) {
                count++;
            } else if (c == '.') {
                break;
            }
        }
        int si = src.length() - srcScale - count;
        char[] out = new char[n];
        java.util.Arrays.fill(out, ' ');
        int end = n;
        boolean isZero = true;
        boolean suppress = true;
        boolean trailingSign = false;
        boolean trailingCurr = false;
        char pad = ' ';
        char signSymbol = 0;
        char currSymbol = 0;
        boolean signFirst = false;
        for (int d = 0; d < n; d++) {
            char c = pic.charAt(d);
            if (c == '9') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                out[d] = x;
                if (x != '0') {
                    isZero = false;
                }
                suppress = false;
                trailingSign = true;
                trailingCurr = true;
            } else if (c == '.') {
                out[d] = '.';
            } else if (c == ',') {
                out[d] = suppress ? pad : ',';
            } else if (c == 'C' || c == 'D') {
                end = d;
                if (neg && !isZero) {
                    out[d] = c;
                    if (d + 1 < n) {
                        out[d + 1] = (c == 'C') ? 'R' : 'B';
                    }
                } else {
                    out[d] = ' ';
                    if (d + 1 < n) {
                        out[d + 1] = ' ';
                    }
                }
                d++;
            } else if (c == 'Z' || c == '*') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                pad = (c == '*') ? '*' : ' ';
                out[d] = suppress ? pad : x;
                trailingSign = true;
                trailingCurr = true;
            } else if (c == '+' || c == '-') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                if (trailingSign) {
                    if (neg && !isZero) {
                        out[d] = '-';
                    } else if (c == '+') {
                        out[d] = '+';
                    } else {
                        out[d] = ' ';
                    }
                    end--;
                } else if (d == 0 || suppress) {
                    out[d] = pad;
                    signSymbol = c;
                    if (currSymbol == 0) {
                        signFirst = true;
                    }
                } else {
                    out[d] = x;
                }
            } else if (c == '$') {
                char x = (si >= 0 && si < src.length()) ? src.charAt(si) : '0';
                si++;
                if (x != '0') {
                    isZero = false;
                    suppress = false;
                }
                if (trailingCurr) {
                    out[d] = '$';
                    end--;
                } else if (d == 0 || suppress) {
                    out[d] = pad;
                    currSymbol = '$';
                } else {
                    out[d] = x;
                }
            } else {
                out[d] = '?';
            }
        }
        if (signSymbol != 0) {
            if (neg && !isZero) {
                signSymbol = '-';
            } else if (signSymbol != '+') {
                signSymbol = ' ';
            }
        }
        if (suppress) {
            for (int d = 0; d < n; d++) {
                if (pad == ' ' || out[d] != '.') {
                    out[d] = pad;
                }
            }
        }
        if (signSymbol != 0 || currSymbol != 0) {
            int d = end - 1;
            for (; d > 0; d--) {
                if (out[d] == ' ') {
                    break;
                }
            }
            if (d < 0) {
                d = 0;
            }
            if (signSymbol != 0 && currSymbol != 0) {
                if (signFirst) {
                    out[d] = currSymbol;
                    if (d - 1 >= 0) {
                        out[d - 1] = signSymbol;
                    }
                } else {
                    out[d] = signSymbol;
                    if (d - 1 >= 0) {
                        out[d - 1] = currSymbol;
                    }
                }
            } else if (signSymbol != 0) {
                out[d] = signSymbol;
            } else {
                out[d] = currSymbol;
            }
        }
        return new String(out);
    }

    // ---------- program ----------

    public static int run(InputStream stdin, PrintStream stdout, Path workDir) {
        try {
            return runProgram(stdout, workDir);
        } catch (IOException e) {
            return 1;
        } finally {
            stdout.flush();
        }
    }

    static List<String> openInput(Path p, int recLen) {
        if (!Files.exists(p) || !Files.isRegularFile(p) || !Files.isReadable(p)) {
            return null;
        }
        try {
            return readRecords(p, recLen);
        } catch (IOException e) {
            return null;
        }
    }

    static int runProgram(PrintStream out, Path workDir) throws IOException {
        String[] tbItem = new String[21];
        String[] tbDesc = new String[21];
        int[] tbQty = new int[21];
        int[] tbReord = new int[21];
        boolean[] tbDeleted = new boolean[21];
        int itemCount = 0;
        int tranCount = 0;
        int rejects = 0;
        int unitsMoved = 0;
        int returnCode = 0;

        // 1000-LOAD-MASTER
        Path masterPath = workDir.resolve("MASTER.DAT");
        List<String> master = openInput(masterPath, 27);
        if (master == null) {
            String st = Files.exists(masterPath) ? "37" : "35";
            display(out, "CANNOT OPEN MASTER.DAT STATUS " + st);
            return 8;
        }
        for (String rec : master) {
            // 1100-STORE-MASTER
            String mrItem = rec.substring(0, 6);
            String mrDesc = rec.substring(6, 18);
            String mrQtyX = rec.substring(18, 23);
            String mrReordX = rec.substring(23, 27);
            if (!isNumeric(mrQtyX) || !isNumeric(mrReordX)) {
                display(out, "MASTER " + mrItem + " IGNORED: NOT NUMERIC");
            } else if (itemCount >= 20) {
                display(out, "MASTER " + mrItem + " IGNORED: TABLE FULL");
            } else {
                itemCount++;
                tbItem[itemCount] = mrItem;
                tbDesc[itemCount] = mrDesc;
                tbQty[itemCount] = Integer.parseInt(mrQtyX);
                tbReord[itemCount] = Integer.parseInt(mrReordX);
                tbDeleted[itemCount] = false;
            }
        }

        List<String> trans = openInput(workDir.resolve("TRANS.DAT"), 28);
        if (trans == null) {
            display(out, "NO TRANS.DAT - MASTER COPIED UNCHANGED");
        } else {
            for (String rec : trans) {
                // 2000-APPLY-TRANS
                tranCount = (tranCount + 1) % 10000;
                String tc = "TRANS " + numN(tranCount, 4);
                char trType = rec.charAt(0);
                String trItem = rec.substring(1, 7);
                char trSign = rec.charAt(7);
                String trQtyX = rec.substring(8, 13);
                String trDesc = rec.substring(7, 19);
                String trNewQty = rec.substring(19, 24);
                String trNewReord = rec.substring(24, 28);

                if (trItem.equals("TEST  ")) {
                    display(out, tc + " TEST RECORD SKIPPED");
                    continue;
                }
                // 2100-FIND-ITEM
                int found = 0;
                for (int i = 1; i <= itemCount && found == 0; i++) {
                    if (tbItem[i].equals(trItem) && !tbDeleted[i]) {
                        found = i;
                    }
                }
                if (trType == 'N') {
                    if (found == 0) {
                        // 3000-NEW-ITEM
                        if (!isNumeric(trNewQty) || !isNumeric(trNewReord) || itemCount >= 20) {
                            display(out, tc + " " + trItem + " REJECTED: BAD NEW ITEM OR TABLE FULL");
                            rejects = (rejects + 1) % 10000;
                        } else {
                            itemCount++;
                            tbItem[itemCount] = trItem;
                            tbDesc[itemCount] = trDesc;
                            tbQty[itemCount] = Integer.parseInt(trNewQty);
                            tbReord[itemCount] = Integer.parseInt(trNewReord);
                            tbDeleted[itemCount] = false;
                            display(out, tc + " " + trItem + " ADDED");
                        }
                    } else {
                        display(out, tc + " " + trItem + " REJECTED: ALREADY EXISTS");
                        rejects = (rejects + 1) % 10000;
                    }
                } else if ((trType == 'R' || trType == 'I' || trType == 'A') && found >= 1) {
                    // 4000-QUANTITY
                    if (!isNumeric(trQtyX) || !(trSign == '+' || trSign == '-' || trSign == ' ')) {
                        display(out, tc + " " + trItem + " REJECTED: BAD QUANTITY");
                        rejects = (rejects + 1) % 10000;
                    } else {
                        int trQty = Integer.parseInt(trQtyX);
                        int delta = trQty;
                        if (trType == 'I' || (trType == 'A' && trSign == '-')) {
                            delta = -delta;
                        }
                        int newQty = tbQty[found] + delta;
                        String edDelta = editL("+ZZ,ZZ9", delta, 5);
                        if (newQty < 0) {
                            display(out, tc + " " + trItem + " REJECTED: INSUFFICIENT STOCK "
                                    + "-" + numN(newQty, 6));
                            rejects = (rejects + 1) % 10000;
                        } else if (newQty > 99999) {
                            display(out, tc + " " + trItem + " REJECTED: QUANTITY OVERFLOW");
                            rejects = (rejects + 1) % 10000;
                        } else {
                            tbQty[found] = newQty;
                            String edQty = editL("ZZ,ZZ9", tbQty[found], 5);
                            display(out, tc + " " + trItem + " " + trType + " " + edDelta
                                    + " ON HAND " + edQty);
                            unitsMoved = (unitsMoved + trQty) % 100000;
                        }
                    }
                } else if (trType == 'D' && found >= 1) {
                    // 4500-DELETE
                    if (tbQty[found] != 0) {
                        display(out, tc + " " + trItem + " REJECTED: STOCK NOT ZERO");
                        rejects = (rejects + 1) % 10000;
                    } else {
                        tbDeleted[found] = true;
                        display(out, tc + " " + trItem + " DELETED");
                    }
                } else if (trType == 'R' || trType == 'I' || trType == 'A' || trType == 'D') {
                    display(out, tc + " " + trItem + " REJECTED: UNKNOWN ITEM");
                    rejects = (rejects + 1) % 10000;
                } else {
                    display(out, tc + " REJECTED: BAD TYPE [" + trType + "]");
                    rejects = (rejects + 1) % 10000;
                }
            }
        }

        // 5000-WRITE-MASTER
        OutputStream nf = new BufferedOutputStream(Files.newOutputStream(workDir.resolve("NEWMAST.DAT")));
        try {
            for (int i = 1; i <= itemCount; i++) {
                if (!tbDeleted[i]) {
                    String rec = tbItem[i] + tbDesc[i] + numN(tbQty[i], 5) + numN(tbReord[i], 4);
                    writeRecord(nf, rec);
                    if (tbQty[i] < tbReord[i]) {
                        display(out, "REORDER " + tbItem[i] + " " + tbDesc[i] + " ON HAND "
                                + editL("ZZ,ZZ9", tbQty[i], 5));
                    }
                }
            }
        } finally {
            nf.close();
        }

        display(out, "TRANSACTIONS " + numN(tranCount, 4) + " REJECTED " + numN(rejects, 4)
                + " UNITS MOVED " + numN(unitsMoved, 5));
        if (rejects > 0) {
            returnCode = 4;
        }
        return returnCode;
    }

    public static void main(String[] args) {
        int rc = run(System.in, System.out, Paths.get("").toAbsolutePath());
        System.out.flush();
        System.exit(rc);
    }
}

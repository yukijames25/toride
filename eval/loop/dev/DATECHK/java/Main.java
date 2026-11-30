import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;

/** Translation of COBOL program DATECHK. */
public class Main {

    // ===================== runtime helpers =====================

    private final BufferedInputStream in;
    private final PrintStream out;
    @SuppressWarnings("unused")
    private final Path dir;

    private Main(InputStream stdin, PrintStream stdout, Path workDir) {
        this.in = new BufferedInputStream(stdin);
        this.out = stdout;
        this.dir = workDir;
    }

    private void display(String s) {
        byte[] b = (s + "\n").getBytes(StandardCharsets.ISO_8859_1);
        out.write(b, 0, b.length);
    }

    /** ACCEPT into an alphanumeric item of the given size. */
    private String accept(int size) throws IOException {
        StringBuilder sb = new StringBuilder();
        while (sb.length() < 8191) {
            int c = in.read();
            if (c < 0) {
                if (sb.length() == 0) {
                    sb.append(' ');
                }
                break;
            }
            if (c == '\n') {
                break;
            }
            sb.append((char) (c & 0xFF));
        }
        return fix(sb.toString(), size);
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

    private static final int[] DIM = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    private static final String[] DOW = {"MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"};

    private String line = sp(24);
    private String dateX = sp(8);
    private int dtYear;
    private int dtMonth;
    private int dtDay;
    private boolean endOfInput = false;
    private boolean dateValid = false;
    private boolean leapYear = false;
    private int lineNo = 0;
    private int errors = 0;
    private int maxDay = 0;
    private int serial = 0;
    private int serial1 = 0;

    private int exec() throws IOException {
        int rc = 0;
        readLine();
        while (!endOfInput && lineNo < 30) {
            lineNo++;
            pair();
            readLine();
        }
        display("LINES " + z(lineNo, 2) + " INVALID DATES " + z(errors, 2));
        if (errors > 0) {
            rc = 4;
        }
        return rc;
    }

    private void readLine() throws IOException {
        line = accept(24);
        if (blank(line) || line.startsWith("END")) {
            endOfInput = true;
        }
    }

    private void pair() {
        String inDate1 = line.substring(0, 8);
        String inDate2 = line.substring(8, 16);
        dateX = inDate1;
        checkDate();
        if (!dateValid) {
            return;
        }
        serial1 = serial;
        if (blank(inDate2)) {
            return;
        }
        dateX = inDate2;
        checkDate();
        if (!dateValid) {
            return;
        }
        int diff = serial - serial1;
        int absDiff = Math.abs(diff);
        String edDiff = edit("+ZZZ,ZZ9", z(absDiff, 6), 0, diff < 0);
        int weeks = absDiff / 7;
        int days = absDiff % 7;
        String noteText;
        if (diff == 0) {
            noteText = "SAME DAY";
        } else if (diff > 0 && absDiff > 365) {
            noteText = "OVER A YEAR ON";
        } else if (diff > 0 && absDiff <= 365) {
            noteText = "LATER";
        } else if (diff < 0 && absDiff > 365) {
            noteText = "OVER A YEAR BACK";
        } else {
            noteText = "EARLIER";
        }
        String note = fix(noteText, 16);
        String diffDisp = (diff < 0 ? "-" : "+") + z(absDiff, 6);
        display("  DAYS " + edDiff + " (" + diffDisp + ") = " + z(weeks, 5)
                + " WEEKS " + z(days, 1) + " DAYS " + note);
    }

    private void checkDate() {
        dateValid = true;
        leapYear = false;
        if (!num(dateX)) {
            display(z(lineNo, 2) + " [" + dateX + "] NOT NUMERIC");
            dateValid = false;
        } else {
            dtYear = Integer.parseInt(dateX.substring(0, 4));
            dtMonth = Integer.parseInt(dateX.substring(4, 6));
            dtDay = Integer.parseInt(dateX.substring(6, 8));
            if (dtYear < 1900 || dtYear > 2099) {
                display(z(lineNo, 2) + " [" + dateX + "] BAD YEAR");
                dateValid = false;
            } else {
                if (!(dtMonth >= 1 && dtMonth <= 12)) {
                    display(z(lineNo, 2) + " [" + dateX + "] BAD MONTH");
                    dateValid = false;
                }
            }
        }
        if (dateValid) {
            int r4 = dtYear % 4;
            int r100 = dtYear % 100;
            int r400 = dtYear % 400;
            if (r4 == 0 && (r100 != 0 || r400 == 0)) {
                leapYear = true;
            }
            maxDay = DIM[dtMonth - 1];
            if (leapYear && dtMonth == 2) {
                maxDay++;
            }
            if (dtDay < 1 || dtDay > maxDay) {
                display(z(lineNo, 2) + " [" + dateX + "] BAD DAY, MAX " + z(maxDay, 2));
                dateValid = false;
            }
        }
        if (dateValid) {
            serialAndReport();
        } else {
            errors++;
        }
    }

    private void serialAndReport() {
        int y1 = dtYear - 1;
        int l4 = y1 / 4;
        int l100 = y1 / 100;
        int l400 = y1 / 400;
        serial = (dtYear - 1900) * 365 + l4 - l100 + l400 - 460 + dtDay;
        for (int m = 1; m < dtMonth; m++) {
            serial += DIM[m - 1];
        }
        if (leapYear && dtMonth > 2) {
            serial++;
        }
        int dowIx = ((serial - 1) % 7) + 1;
        String text;
        if (dtMonth == 1 && dtDay >= 1 && dtDay <= 3) {
            text = "NEW YEAR";
        } else if (dtMonth == 5 && dtDay >= 3 && dtDay <= 5) {
            text = "GOLDEN WK";
        } else if (dtMonth == 12 && dtDay >= 29 && dtDay <= 31) {
            text = "YEAR END";
        } else if (dtMonth == 2 && dtDay == 29) {
            text = "LEAP DAY";
        } else {
            if (dowIx == 6 || dowIx == 7) {
                text = "WEEKEND";
            } else {
                text = "BUSINESS";
            }
        }
        display(z(lineNo, 2) + " " + dateX.substring(0, 4) + "/" + dateX.substring(4, 6) + "/"
                + dateX.substring(6, 8) + " " + DOW[dowIx - 1] + " SERIAL " + z(serial, 6) + " "
                + fix(text, 10));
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

import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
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
            int rc = doRun(new BufferedInputStream(stdin), stdout);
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

    private static String accept(InputStream in, int size) throws IOException {
        StringBuilder sb = new StringBuilder();
        while (true) {
            int c = in.read();
            if (c < 0 || c == '\n') {
                break;
            }
            sb.append((char) c);
        }
        return fit(sb.toString(), size);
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

    private static String num(long v, int digits) {
        long mod = 1;
        for (int i = 0; i < digits; i++) {
            mod *= 10;
        }
        long x = Math.abs(v) % mod;
        String s = Long.toString(x);
        StringBuilder sb = new StringBuilder();
        for (int i = s.length(); i < digits; i++) {
            sb.append('0');
        }
        sb.append(s);
        return sb.toString();
    }

    private static String upper(String s) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c >= 'a' && c <= 'z') {
                c = (char) (c - 'a' + 'A');
            }
            sb.append(c);
        }
        return sb.toString();
    }

    // ---- program -------------------------------------------------------

    private static final int[] BANK_WEIGHT = {3, 1, 3, 1, 3, 1};

    private static int doRun(InputStream in, PrintStream out) throws IOException {
        int lines = 0;
        int validCnt = 0;
        int invalidCnt = 0;
        int formatCnt = 0;
        boolean finished = false;
        int returnCode = 0;

        while (!finished && lines < 200) {
            String line = accept(in, 40);
            String inScheme = line.substring(0, 5);
            char inSep = line.charAt(5);
            String inNumber = line.substring(6, 30);
            if (isSpaces(line) || inScheme.equals("QUIT ")) {
                finished = true;
                continue;
            }
            lines++;
            boolean formatOk = true;
            String errorText = "";
            String scheme = upper(inScheme);
            boolean isLuhn = scheme.equals("LUHN ");
            boolean isMod11 = scheme.equals("MOD11");
            boolean isBank7 = scheme.equals("BANK7");

            // C-EXTRACT-DIGITS
            char[] digits = new char[20];
            for (int i = 0; i < 20; i++) {
                digits[i] = ' ';
            }
            int len = 0;
            int hyphens = 0;

            extract:
            {
                if (inSep != ' ' || inNumber.charAt(0) == ' ') {
                    errorText = "NUMBER MUST START IN COLUMN 7";
                    formatOk = false;
                    break extract;
                }
                // UNSTRING IN-NUMBER DELIMITED BY ALL SPACE INTO WS-PART-1 WS-PART-2
                String part1;
                String part2 = fit("", 24);
                int pos = inNumber.indexOf(' ');
                if (pos < 0) {
                    part1 = inNumber;
                } else {
                    part1 = fit(inNumber.substring(0, pos), 24);
                    while (pos < 24 && inNumber.charAt(pos) == ' ') {
                        pos++;
                    }
                    if (pos < 24) {
                        int e = inNumber.indexOf(' ', pos);
                        if (e < 0) {
                            e = 24;
                        }
                        part2 = fit(inNumber.substring(pos, e), 24);
                    }
                }
                if (!isSpaces(part2)) {
                    errorText = "EMBEDDED BLANK IN NUMBER";
                    formatOk = false;
                    break extract;
                }
                for (int i = 0; i < 24; i++) {
                    if (part1.charAt(i) == '-') {
                        hyphens++;
                    }
                }
                for (int p = 1; p <= 24; p++) {
                    char ch = part1.charAt(p - 1);
                    if (ch == '-' || ch == ' ') {
                        // CONTINUE
                    } else if ((ch >= '0' && ch <= '9')
                            || ((ch == 'X' || ch == 'x') && isMod11)) {
                        if (len == 20) {
                            errorText = "MORE THAN 20 DIGITS";
                            formatOk = false;
                        } else {
                            len++;
                            digits[len - 1] = ch;
                        }
                    } else {
                        errorText = "BAD CHARACTER AT POSITION " + num(p, 2);
                        formatOk = false;
                    }
                    if (!formatOk) {
                        break;
                    }
                }
                for (int i = 0; i < 20; i++) {
                    if (digits[i] == 'x') {
                        digits[i] = 'X';
                    }
                }
            }

            char expected = ' ';
            if (formatOk) {
                if (isLuhn) {
                    // D-LUHN
                    if (len < 12 || len > 19) {
                        errorText = "LUHN NEEDS 12-19 DIGITS";
                        formatOk = false;
                    } else {
                        int sum = 0;
                        boolean dbl = true;
                        for (int p = len - 1; p >= 1; p--) {
                            int d = digits[p - 1] - '0';
                            int product;
                            if (dbl) {
                                product = d * 2;
                                if (product > 9) {
                                    product -= 9;
                                }
                                dbl = false;
                            } else {
                                product = d;
                                dbl = true;
                            }
                            sum += product;
                        }
                        int rem = sum % 10;
                        int checkN = 10 - rem;
                        if (checkN == 10) {
                            checkN = 0;
                        }
                        expected = (char) ('0' + checkN);
                    }
                } else if (isMod11) {
                    // E-MOD11
                    if (len != 10) {
                        errorText = "MOD11 NEEDS 10 CHARACTERS";
                        formatOk = false;
                    } else if (!isNumeric(new String(digits, 0, 9))) {
                        errorText = "X ALLOWED ONLY AS CHECK DIGIT";
                        formatOk = false;
                    } else {
                        int sum = 0;
                        for (int p = 1; p <= 9; p++) {
                            int d = digits[p - 1] - '0';
                            sum += d * (11 - p);
                        }
                        int rem = sum % 11;
                        int checkN = 11 - rem;
                        if (checkN == 11) {
                            expected = '0';
                        } else if (checkN == 10) {
                            expected = 'X';
                        } else {
                            expected = (char) ('0' + checkN);
                        }
                    }
                } else if (isBank7) {
                    // F-BANK7
                    if (len != 7) {
                        errorText = "BANK7 NEEDS 7 DIGITS";
                        formatOk = false;
                    } else {
                        int sum = 0;
                        for (int p = 1; p <= 6; p++) {
                            int d = digits[p - 1] - '0';
                            sum += d * BANK_WEIGHT[p - 1];
                        }
                        int rem = sum % 10;
                        if (rem == 0) {
                            expected = '0';
                        } else {
                            expected = (char) ('0' + (10 - rem));
                        }
                    }
                } else {
                    errorText = "UNKNOWN SCHEME";
                    formatOk = false;
                }
            }

            if (!formatOk) {
                formatCnt++;
                emit(out, inScheme + " [" + inNumber + "] FORMAT ERROR: " + fit(errorText, 30));
            } else {
                // G-REPORT
                char actual = digits[len - 1];
                char[] mask = new char[20];
                for (int i = 0; i < 20; i++) {
                    mask[i] = ' ';
                }
                for (int i = 0; i < len - 4; i++) {
                    mask[i] = '*';
                }
                for (int i = len - 4; i < len; i++) {
                    mask[i] = digits[i];
                }
                String head = scheme + " " + new String(mask) + " LEN " + num(len, 2)
                        + " HYPHENS " + num(hyphens, 2);
                if (actual == expected) {
                    validCnt++;
                    emit(out, head + " VALID");
                } else {
                    invalidCnt++;
                    emit(out, head + " INVALID - CHECK DIGIT " + actual + " EXPECTED " + expected);
                }
            }
        }

        emit(out, "VALID " + num(validCnt, 3) + " INVALID " + num(invalidCnt, 3)
                + " FORMAT ERRORS " + num(formatCnt, 3));
        if (formatCnt > 0) {
            returnCode = 8;
        } else if (invalidCnt > 0) {
            returnCode = 4;
        }
        return returnCode;
    }
}

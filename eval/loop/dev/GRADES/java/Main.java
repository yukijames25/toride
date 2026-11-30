import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;

/** Translation of COBOL program GRADES (GnuCOBOL 3.1.2 semantics). */
public class Main {

    static final Charset CS = StandardCharsets.ISO_8859_1;
    static final BigDecimal HUNDRED = new BigDecimal(100);

    // ---------- runtime helpers ----------

    /** ACCEPT from stdin: one line, without the newline; EOF gives "". */
    static String acceptLine(InputStream in) throws IOException {
        StringBuilder sb = new StringBuilder();
        while (true) {
            int c = in.read();
            if (c < 0 || c == '\n') {
                break;
            }
            sb.append((char) c);
        }
        return sb.toString();
    }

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

    static boolean allSpaces(String s) {
        for (int i = 0; i < s.length(); i++) {
            if (s.charAt(i) != ' ') {
                return false;
            }
        }
        return true;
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

    /** COBOL decimal division: at least 38 extra digits, truncated. */
    static BigDecimal div(BigDecimal a, BigDecimal b) {
        if (a.signum() == 0) {
            return BigDecimal.ZERO;
        }
        int s = a.scale() - b.scale();
        if (s < 0) {
            s = 0;
        }
        return a.divide(b, s + 38, RoundingMode.DOWN);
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

    /** MOVE numeric TO numeric-edited (pic fully expanded). */
    static String edit(String pic, BigDecimal value, int srcDigits, int srcScale) {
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
            return runProgram(stdin, stdout);
        } catch (IOException e) {
            return 1;
        } finally {
            stdout.flush();
        }
    }

    static boolean endOfInput(String line) {
        return allSpaces(line) || line.startsWith("END");
    }

    static int runProgram(InputStream stdin, PrintStream out) throws IOException {
        InputStream in = new BufferedInputStream(stdin);
        String[] stName = new String[22];
        int[] stScore = new int[22];
        char[] stGrade = new char[22];
        int lineCount = 0;
        int count = 0;
        int absent = 0;
        int errors = 0;
        int sum = 0;
        int pass = 0;
        int returnCode = 0;

        String line = fit(acceptLine(in), 20);
        boolean eof = endOfInput(line);
        while (!eof && lineCount < 30) {
            lineCount++;
            // 2000-STORE
            String name = line.substring(0, 10);
            String scoreX = line.substring(10, 13);
            String prefix = "LINE " + numN(lineCount, 2) + " " + name;
            if (scoreX.equals("ABS")) {
                absent++;
            } else if (scoreX.equals("   ")) {
                display(out, prefix + " ERROR: MISSING SCORE");
                errors++;
            } else {
                // INSPECT ... REPLACING LEADING SPACE BY "0"
                char[] sc = scoreX.toCharArray();
                for (int i = 0; i < sc.length; i++) {
                    if (sc[i] == ' ') {
                        sc[i] = '0';
                    } else {
                        break;
                    }
                }
                scoreX = new String(sc);
                if (!isNumeric(scoreX)) {
                    display(out, prefix + " ERROR: SCORE NOT NUMERIC");
                    errors++;
                } else {
                    int score = Integer.parseInt(scoreX);
                    if (score > 100) {
                        display(out, prefix + " ERROR: SCORE OVER 100");
                        errors++;
                    } else if (count >= 20) {
                        display(out, prefix + " IGNORED: TABLE FULL");
                    } else {
                        count++;
                        stName[count] = name;
                        stScore[count] = score;
                        sum += score;
                        char g;
                        if (score >= 90) {
                            g = 'A';
                        } else if (score >= 80) {
                            g = 'B';
                        } else if (score >= 70) {
                            g = 'C';
                        } else if (score >= 60) {
                            g = 'D';
                        } else {
                            g = 'F';
                        }
                        stGrade[count] = g;
                        if (g != 'F') {
                            pass++;
                        }
                    }
                }
            }
            line = fit(acceptLine(in), 20);
            eof = endOfInput(line);
        }

        if (count == 0) {
            display(out, "NO VALID SCORES");
            return 8;
        }

        // 3000-SORT
        for (int i = 1; i < count; i++) {
            for (int j = 1; j <= count - i; j++) {
                if (stScore[j] < stScore[j + 1]) {
                    String tn = stName[j];
                    int ts = stScore[j];
                    char tg = stGrade[j];
                    stName[j] = stName[j + 1];
                    stScore[j] = stScore[j + 1];
                    stGrade[j] = stGrade[j + 1];
                    stName[j + 1] = tn;
                    stScore[j + 1] = ts;
                    stGrade[j + 1] = tg;
                }
            }
        }

        // 4000-RANKING
        display(out, "RK  SHORT NAME       SCR G KEY   BAR");
        int rank = 0;
        String stars = "**********";
        for (int i = 1; i <= count; i++) {
            if (i == 1) {
                rank = 1;
            } else if (stScore[i] != stScore[i - 1]) {
                rank = i;
            }
            String edRank = edit("Z9", new BigDecimal(rank), 2, 0);
            String edScore = edit("ZZ9", new BigDecimal(stScore[i]), 3, 0);
            String shortName = stName[i].substring(4, 10);
            String key = numN(stScore[i], 3) + "  ";
            int barLen = stScore[i] / 10;
            String text = edRank + " " + shortName + " " + stName[i] + " " + edScore + " "
                    + stGrade[i] + " " + key;
            if (barLen == 0) {
                display(out, text);
            } else {
                display(out, text + " " + stars.substring(0, barLen));
            }
        }

        // 5000-STATISTICS
        int avgInt = sum / count;
        int avgRem = sum % count;
        BigDecimal quotient = div(new BigDecimal(sum), new BigDecimal(count));
        BigDecimal avgR = quotient.setScale(1, RoundingMode.HALF_UP);
        BigDecimal avgT = quotient.setScale(1, RoundingMode.DOWN);
        int half = count / 2;
        int odd = count % 2;
        BigDecimal median;
        if (odd == 1) {
            median = new BigDecimal(stScore[half + 1]);
        } else {
            median = div(new BigDecimal(stScore[half] + stScore[half + 1]), new BigDecimal(2))
                    .setScale(1, RoundingMode.DOWN);
        }
        BigDecimal passPct = div(new BigDecimal(pass), new BigDecimal(count)).multiply(HUNDRED)
                .setScale(1, RoundingMode.HALF_UP);
        display(out, "STUDENTS " + numN(count, 2) + " ABSENT " + numN(absent, 2)
                + " ERRORS " + numN(errors, 2));
        display(out, "SUM " + numN(sum, 5) + " QUOTIENT " + numN(avgInt, 3)
                + " REMAINDER " + numN(avgRem, 2));
        display(out, "AVERAGE ROUNDED   " + edit("ZZ9.9", avgR, 4, 1));
        display(out, "AVERAGE TRUNCATED " + edit("ZZ9.9", avgT, 4, 1));
        display(out, "MEDIAN            " + edit("ZZ9.9", median, 4, 1));
        display(out, "PASS RATE PERCENT " + edit("ZZ9.9", passPct, 4, 1));
        int spread = stScore[1] - stScore[count];
        display(out, "HIGH " + numN(stScore[1], 3) + " LOW " + numN(stScore[count], 3)
                + " SPREAD " + numN(spread, 3));
        if (errors > 0) {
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

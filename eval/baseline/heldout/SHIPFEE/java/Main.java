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

    private static String rjust(String s, int n) {
        if (s.length() >= n) {
            return s.substring(s.length() - n);
        }
        StringBuilder sb = new StringBuilder();
        while (sb.length() < n - s.length()) {
            sb.append(' ');
        }
        sb.append(s);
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

    // ---- program -------------------------------------------------------

    private static final String ZONE_LETTERS = "ABCDE";
    private static final String TARIFF_DATA =
            "008000100001300017000220003100"
          + "009000115001500019500250003500"
          + "011000140001800023500300004200"
          + "014000175002250029000370005100"
          + "020000260003400045000580007900";
    private static final int[] BAND_LIMIT = {2, 5, 10, 20, 30, 50, 99};

    private static int tariff(int z, int b) {
        int off = (z - 1) * 30 + (b - 1) * 5;
        return Integer.parseInt(TARIFF_DATA.substring(off, off + 5));
    }

    private static int doRun(InputStream in, PrintStream out) throws IOException {
        int lineNo = 0;
        int quoted = 0;
        int refused = 0;
        long runTotal = 0;
        boolean eof = false;
        int returnCode = 0;

        emit(out, "ORDER  ZONE   WT V  BASE SURCH    INS  FUEL" + "     TOTAL  SERVICE");

        while (!eof && lineNo != 120) {
            String line = accept(in, 40);
            String ordNo = line.substring(0, 6);
            if (isSpaces(line) || ordNo.equals("//    ")) {
                eof = true;
                continue;
            }
            lineNo++;
            char zone = line.charAt(6);
            if (zone >= 'a' && zone <= 'e') {
                zone = (char) (zone - 'a' + 'A');
            }
            String weightX = line.substring(7, 13);
            String dimsX = line.substring(13, 22);
            char service = line.charAt(22);
            if (service == 's') {
                service = 'S';
            } else if (service == 'e') {
                service = 'E';
            } else if (service == 'c') {
                service = 'C';
            }
            String insuredX = line.substring(23, 30);

            String why = null;
            String quoteLine = null;
            long gross = 0;

            quote:
            {
                if (!isNumeric(weightX) || !isNumeric(dimsX)) {
                    why = "WEIGHT OR SIZE NOT NUMERIC";
                    break quote;
                }
                if (isSpaces(insuredX)) {
                    insuredX = "0000000";
                }
                if (!isNumeric(insuredX)) {
                    why = "INSURED VALUE NOT NUMERIC";
                    break quote;
                }
                int z = ZONE_LETTERS.indexOf(zone);
                if (z < 0) {
                    z = 5;
                }
                if (z > 4) {
                    why = "UNKNOWN ZONE";
                    break quote;
                }
                z = z + 1;
                long weight = Long.parseLong(weightX);
                if (weight == 0) {
                    why = "ZERO WEIGHT";
                    break quote;
                }
                long[] dim = new long[3];
                long girth = 0;
                boolean zeroDim = false;
                for (int d = 0; d < 3; d++) {
                    dim[d] = Long.parseLong(dimsX.substring(d * 3, d * 3 + 3));
                    if (dim[d] == 0) {
                        zeroDim = true;
                    }
                    girth += dim[d];
                }
                if (zeroDim) {
                    why = "ZERO DIMENSION";
                    break quote;
                }
                if (girth > 260) {
                    why = "OVERSIZE (L+W+H OVER 260)";
                    break quote;
                }
                long volG = (dim[0] * dim[1] * dim[2] / 5) % 100000000L;
                long chgG;
                char volMark;
                if (volG > weight) {
                    chgG = volG;
                    volMark = 'V';
                } else {
                    chgG = weight;
                    volMark = ' ';
                }
                long chgKg = chgG / 1000;
                long oddG = chgG % 1000;
                if (oddG > 0) {
                    chgKg++;
                }
                if (chgKg > 50) {
                    why = "OVER 50 KG CHARGEABLE";
                    break quote;
                }
                int b = 1;
                while (!(b > 6 || chgKg <= BAND_LIMIT[b - 1])) {
                    b++;
                }
                long base = tariff(z, b);

                long surcharge = 0;
                String svcName;
                if (service == 'S') {
                    svcName = "STANDARD";
                } else if (service == 'E') {
                    if (zone == 'E') {
                        why = "NO EXPRESS TO ZONE E";
                        break quote;
                    }
                    surcharge = (base * 275 * 2 + 1000) / 2000;
                    surcharge = surcharge % 100000L;
                    svcName = "EXPRESS";
                } else if (service == 'C' && b >= 1 && b <= 2) {
                    surcharge = 220;
                    svcName = "COOL";
                } else if (service == 'C' && b >= 3 && b <= 4) {
                    surcharge = 440;
                    svcName = "COOL";
                } else if (service == 'C') {
                    why = "COOL LIMITED TO 20 KG";
                    break quote;
                } else {
                    why = "UNKNOWN SERVICE";
                    break quote;
                }

                long insFee = 0;
                long insured = Long.parseLong(insuredX);
                if (insured > 300000) {
                    long excess = insured - 300000;
                    long units = (excess * 4 / 10000) % 100000L;
                    insFee = (units * 10) % 1000000L;
                }
                long fuel = ((base + surcharge) * 35 / 1000) % 100000L;
                long net = (base + surcharge + insFee + fuel) % 10000000L;
                gross = ((net * 110 + 50) / 100) % 10000000L;

                StringBuilder q = new StringBuilder();
                q.append(ordNo);
                q.append(" Z-");
                q.append(zone);
                q.append(editZ(chgKg, "ZZZZ9"));
                q.append("KG ");
                q.append(volMark);
                q.append(editZ(base, "ZZ,ZZ9"));
                q.append(editZ(surcharge, "ZZ,ZZ9"));
                q.append(editZ(insFee, "ZZZ,ZZ9"));
                q.append(editZ(fuel, "ZZ,ZZ9"));
                q.append(editZ(gross, "Z,ZZZ,ZZ9"));
                q.append(' ');
                q.append(rjust(svcName, 8));
                quoteLine = q.toString();
            }

            if (why != null) {
                emit(out, ordNo + " REFUSED: " + fit(why, 28));
                refused = (refused + 1) % 1000;
            } else {
                emit(out, quoteLine);
                quoted = (quoted + 1) % 1000;
                runTotal = (runTotal + gross) % 100000000L;
            }
        }

        emit(out, "QUOTED " + num(quoted, 3) + " REFUSED " + num(refused, 3)
                + " VALUE " + editZ(runTotal, "ZZ,ZZZ,ZZ9"));
        if (refused > 0) {
            returnCode = 4;
        }
        return returnCode;
    }
}
